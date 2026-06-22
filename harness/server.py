"""
The live call surface.

Two endpoints:
  GET/POST /twiml/{scenario_id}   -> TwiML telling Twilio to open a Media Stream to us
  WS       /media-stream          -> bidirectional bridge: Twilio <-> OpenAI Realtime

Audio is G.711 mu-law @ 8kHz on BOTH sides, so no resampling is needed: Twilio media
payloads are forwarded straight into the Realtime input buffer, and Realtime audio deltas
are forwarded straight back to Twilio. Turn-taking, barge-in, and STT are handled by the
Realtime session (semantic VAD). We capture both transcripts as they arrive.

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import asyncio
import json

import websockets
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import PlainTextResponse
from twilio.rest import Client as TwilioClient
from twilio.twiml.voice_response import Connect, VoiceResponse

from .config import TRANSCRIPTS_DIR, load_settings
from .scenarios import SCENARIOS, build_patient_instructions
from .transcripts import Transcript

settings = load_settings()
app = FastAPI(title="PVAEH media bridge")

# Live transcripts keyed by call_id, so run.py can grab them after the call.
LIVE_TRANSCRIPTS: dict[str, Transcript] = {}

OPENAI_WS = "wss://api.openai.com/v1/realtime?model={model}"

# The patient may end the call itself via this tool.
HANG_UP_TOOL = {
    "type": "function",
    "name": "hang_up",
    "description": "End the phone call once the patient's goal is resolved, refused, escalated, "
                   "transferred, or has clearly failed. Call this after saying a short goodbye.",
    "parameters": {"type": "object", "properties": {}},
}


def _session_update(instructions: str) -> dict:
    """Build session.update for either the flat (preview/gpt-realtime) or nested (GA-2) API style."""
    turn_detection = {"type": "semantic_vad", "interrupt_response": True}
    if settings.realtime_session_style == "nested":
        return {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "instructions": instructions,
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcmu"},
                        "turn_detection": turn_detection,
                        "transcription": {"model": "whisper-1"},
                    },
                    "output": {"format": {"type": "audio/pcmu"}, "voice": settings.realtime_voice},
                },
                "tools": [HANG_UP_TOOL],
            },
        }
    # flat (default)
    return {
        "type": "session.update",
        "session": {
            "turn_detection": turn_detection,
            "input_audio_format": "g711_ulaw",
            "output_audio_format": "g711_ulaw",
            "input_audio_transcription": {"model": "whisper-1"},
            "voice": settings.realtime_voice,
            "instructions": instructions,
            "modalities": ["audio", "text"],
            "tools": [HANG_UP_TOOL],
            "tool_choice": "auto",
            "temperature": 0.8,
        },
    }


@app.get("/health")
def health() -> dict:
    return {"ok": True, "model": settings.realtime_model, "style": settings.realtime_session_style}


@app.api_route("/twiml/{scenario_id}", methods=["GET", "POST"])
async def twiml(scenario_id: str, request: Request) -> PlainTextResponse:
    call_id = request.query_params.get("call_id", "unknown")
    vr = VoiceResponse()
    connect = Connect()
    stream = connect.stream(url=f"{settings.ws_base}/media-stream")
    stream.parameter(name="scenario_id", value=scenario_id)
    stream.parameter(name="call_id", value=call_id)
    vr.append(connect)
    return PlainTextResponse(str(vr), media_type="application/xml")


@app.websocket("/media-stream")
async def media_stream(twilio_ws: WebSocket) -> None:
    await twilio_ws.accept()

    state = {
        "stream_sid": None,
        "call_sid": None,
        "scenario_id": None,
        "call_id": None,
        "transcript": None,
        "agent_speaking": False,   # True while we're playing patient audio that agent could barge into
        "should_hang_up": False,
    }

    oa_url = OPENAI_WS.format(model=settings.realtime_model)
    headers = [("Authorization", f"Bearer {settings.openai_api_key}")]
    # The preview/beta Realtime API used OpenAI-Beta: realtime=v1. The GA endpoint
    # (gpt-realtime-2 / nested session style) rejects that header.
    if settings.realtime_session_style == "flat":
        headers.append(("OpenAI-Beta", "realtime=v1"))

    async with websockets.connect(oa_url, extra_headers=headers, max_size=None) as openai_ws:

        async def pump_twilio_to_openai() -> None:
            async for raw in twilio_ws.iter_text():
                msg = json.loads(raw)
                event = msg.get("event")

                if event == "start":
                    start = msg["start"]
                    params = start.get("customParameters", {}) or {}
                    state["stream_sid"] = start["streamSid"]
                    state["call_sid"] = start.get("callSid")
                    state["scenario_id"] = params.get("scenario_id", "unknown")
                    state["call_id"] = params.get("call_id", "unknown")

                    scenario = SCENARIOS.get(state["scenario_id"])
                    instructions = (
                        build_patient_instructions(scenario)
                        if scenario else "You are a patient calling a clinic. Be brief and natural."
                    )
                    tr = Transcript(call_id=state["call_id"], scenario_id=state["scenario_id"])
                    state["transcript"] = tr
                    LIVE_TRANSCRIPTS[state["call_id"]] = tr

                    await openai_ws.send(json.dumps(_session_update(instructions)))
                    # Let the practice's agent greet first. If it stays silent, semantic VAD plus
                    # the kickoff timer below nudges the patient to open the conversation.
                    asyncio.create_task(_kickoff_if_silent(openai_ws, state))

                elif event == "media":
                    await openai_ws.send(json.dumps({
                        "type": "input_audio_buffer.append",
                        "audio": msg["media"]["payload"],   # already base64 g711_ulaw
                    }))

                elif event == "stop":
                    break

        async def pump_openai_to_twilio() -> None:
            async for raw in openai_ws:
                ev = json.loads(raw)
                etype = ev.get("type", "")
                tr: Transcript | None = state["transcript"]

                # ---- patient audio out to the call ----
                if etype in ("response.audio.delta", "response.output_audio.delta"):
                    delta = ev.get("delta")
                    if delta and state["stream_sid"]:
                        state["agent_speaking"] = True
                        await twilio_ws.send_text(json.dumps({
                            "event": "media",
                            "streamSid": state["stream_sid"],
                            "media": {"payload": delta},
                        }))

                # ---- barge-in: the agent started talking while we were ----
                elif etype == "input_audio_buffer.speech_started":
                    if state["agent_speaking"] and state["stream_sid"]:
                        await twilio_ws.send_text(json.dumps({
                            "event": "clear", "streamSid": state["stream_sid"],
                        }))
                        # Tell the model to stop its current response too.
                        await openai_ws.send(json.dumps({"type": "response.cancel"}))
                        state["agent_speaking"] = False

                elif etype in ("response.audio.done", "response.output_audio.done", "response.done"):
                    state["agent_speaking"] = False

                # ---- transcripts ----
                # AGENT = the far end (their receptionist), transcribed from input audio.
                elif etype == "conversation.item.input_audio_transcription.completed":
                    if tr:
                        tr.add("AGENT", ev.get("transcript", ""))
                # PATIENT = our bot's own spoken output.
                elif etype in (
                    "response.audio_transcript.done",
                    "response.output_audio_transcript.done",
                ):
                    if tr:
                        tr.add("PATIENT", ev.get("transcript", ""))

                # ---- patient decided to hang up ----
                elif etype == "response.function_call_arguments.done" and ev.get("name") == "hang_up":
                    state["should_hang_up"] = True
                    _end_call(state["call_sid"])
                    break

                elif etype == "error":
                    print("OpenAI error event:", json.dumps(ev.get("error", ev)))

        await asyncio.gather(pump_twilio_to_openai(), pump_openai_to_twilio(),
                             return_exceptions=True)

    # Persist the transcript to disk so a separate orchestrator process can pick it up.
    tr: Transcript | None = state["transcript"]
    call_id = state["call_id"]
    if tr is not None and call_id:
        tr.save(TRANSCRIPTS_DIR / f"{call_id}.txt", TRANSCRIPTS_DIR / f"{call_id}.json")


async def _kickoff_if_silent(openai_ws, state, delay: float = 4.0) -> None:
    """If no agent audio has produced a patient turn within `delay`s, have the patient open."""
    await asyncio.sleep(delay)
    tr: Transcript | None = state["transcript"]
    if tr and not tr.turns and not state["should_hang_up"]:
        await openai_ws.send(json.dumps({
            "type": "response.create",
            "response": {"instructions": "The line seems open but quiet. Greet and start with your opening line."},
        }))


def _end_call(call_sid: str | None) -> None:
    if not call_sid:
        return
    try:
        client = TwilioClient(settings.twilio_account_sid, settings.twilio_auth_token)
        client.calls(call_sid).update(status="completed")
    except Exception as exc:  # pragma: no cover - best-effort hangup
        print(f"hang_up failed for {call_sid}: {exc}")
