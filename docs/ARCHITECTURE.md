# Architecture

**What it does.** The harness places an outbound phone call to the Pretty Good AI test line,
plays the role of a patient through a full conversation, records both sides, transcribes them
with timestamps, then analyzes the transcript for bugs and quality failures. The phone leg is
**Twilio** (outbound call + bidirectional Media Stream + dual-channel recording). The patient is
the **OpenAI Realtime API** in speech-to-speech mode. `harness/server.py` is a thin bridge: it
forwards Twilio's G.711 μ-law audio straight into the Realtime input buffer and streams Realtime
audio deltas straight back to Twilio. Because both ends speak μ-law @ 8 kHz, there is **no
resampling or STT/TTS round-trip in the live path** — that is the deliberate choice behind clean
turn-taking, low latency, and natural barge-in, which is the first thing the evaluation checks.

**Why these choices.** A speech-to-speech model gives better pacing, interruption handling, and
prosody than a stitched STT→LLM→TTS pipeline, and it collapses three moving parts into one
WebSocket — fewer places for awkward pauses or glitches to creep in. Turn-taking and barge-in are
delegated to the Realtime session's semantic VAD (`interrupt_response=True`); when the agent
starts talking over the patient, the bridge sends Twilio a `clear` and cancels the in-flight
response so the line stays natural. Each scenario compiles a persona + goal + steering notes into
the session instructions, so the patient actively drives toward a test outcome rather than acting
like a scripted benchmark runner. After the call, a separate text model judges the transcript and
proposes bugs; an **evidence gate** keeps the registry honest by only promoting a candidate to
"confirmed" when it carries a verbatim agent quote, a timestamp, and an expected-vs-observed
contrast — suspected (model-only) issues are kept strictly separate. The artifact is validated
against a JSON schema and a set of gates (approved-target, caller-id, audio-present,
transcript-complete), written to an append-only JSONL audit ledger, and sealed; submission
readiness is a corpus-level state requiring ≥10 sealed calls.

**Safety property.** The dial target `+18054398008` is hard-coded in `harness/config.py`, not
read from the environment, and `harness/caller.py` refuses any other destination before a call is
ever created. A typo in `.env` cannot redirect a call to a real person.

**Layout.**
```
harness/
  config.py      env + hard-coded target + paths
  scenarios.py   10 scenarios, personas, patient-instruction builder
  server.py      FastAPI: TwiML + Twilio<->Realtime media bridge (barge-in, transcripts, hang_up)
  caller.py      Twilio outbound + outbound guard + mp3 recording download
  transcripts.py timestamped dual-speaker transcript -> txt + json
  metrics.py     interaction-scale normalization transform
  analyze.py     LLM judge: coherence/resolution scores + evidence-gated bug candidates
  validator.py   the gates, as code
  schema.py      JSON schema for a call artifact
  audit.py       append-only JSONL ledger + seal
  verdict.py     per-call verdict + corpus coverage + BUG_REPORT.md
  run.py         orchestrator / CLI
```
