# Patient Voice-Agent Evaluation Harness (PVAEH)

A Python bot that **calls the Pretty Good AI test line, acts like a real patient, records and
transcribes the call, and reports bugs it finds in the agent's responses.**

It uses **Twilio Media Streams** for the phone leg and the **OpenAI Realtime API**
(speech-to-speech) for the patient. Audio is G.711 μ-law @ 8 kHz on both sides, so there's no
transcoding in the hot path — which keeps turn-taking and latency clean (the thing the reviewer
checks first).

> Author: CollTech / Andre Collier · dial target is hard-coded to `+18054398008` and cannot be
> changed via config.

---

## How it works (30-second version)

```
run.py ──(Twilio REST: place call, record=dual)──▶  +1 805 439 8008  (PGAI agent)
                                                          │ audio (μ-law 8k)
                          Twilio Media Stream  ◀──────────┘
                                   │  WebSocket
                            server.py  (bridge)
                                   │  μ-law passthrough
                          OpenAI Realtime API  ──▶  the "patient" (persona + goal + barge-in)
```

After the call: download the recording (mp3), assemble the timestamped dual-speaker transcript,
run an LLM judge for bugs + scores, validate against the gates, write the audit log, seal the
artifact, and regenerate `BUG_REPORT.md`.

See `docs/ARCHITECTURE.md` for the design rationale.

---

## Setup

You need: Python 3.10+, a Twilio account with a voice-capable number, an OpenAI API key with
Realtime access, and a tunnel (ngrok) so Twilio can reach your local server.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in your keys + CALLER_E164 + PUBLIC_URL
```

Start the tunnel and point `PUBLIC_URL` in `.env` at it:

```bash
ngrok http 5050               # copy the https URL into PUBLIC_URL (no trailing slash)
```

## Run (single command after setup)

```bash
python run_corpus.py --run
```

That starts the media bridge, runs all ten scenarios, stops the bridge, and rebuilds
`BUG_REPORT.md` + coverage.

If you prefer two terminals:

```bash
# terminal 1 — the media bridge
uvicorn harness.server:app --host 0.0.0.0 --port 5050

# terminal 2 — place calls
python -m harness.run --scenario appointment_simple      # one call
python -m harness.run --scenario all                     # the full 10-scenario corpus
python -m harness.run --scenario medication_refill -n 3  # repeat one scenario
python -m harness.run --report                           # rebuild BUG_REPORT.md + coverage
```

Or use the Makefile: `make server` then `make calls` (runs all ten).

Outputs land in:
- `artifacts/recordings/<call_id>.mp3` — audio (both sides)
- `artifacts/transcripts/<call_id>.txt|.json` — timestamped, speaker-separated
- `artifacts/calls/<call_id>.json` — sealed call artifact (validated against `harness/schema.py`)
- `artifacts/audit/<call_id>.audit.jsonl` — lifecycle ledger
- `BUG_REPORT.md` — aggregated, evidence-backed
- `artifacts/archive/` — pre-fix / synthetic / unsealed artifacts kept for honesty

---

## The ten scenarios

`appointment_simple`, `appointment_weekend_request` (closed-weekend trap),
`appointment_reschedule`, `appointment_cancel`, `medication_refill`, `insurance_question`,
`location_and_hours`, `unclear_request_repair`, `interruption_barge_in`, `conflicting_request`.

Each carries a persona, a goal, expected agent behavior, and steering notes so the patient
*drives* the call instead of answering passively. Defined in `harness/scenarios.py`.

---

## Notes / honesty

- **Bugs are only ever reported from real, recorded calls.** The LLM judge proposes candidates;
  a candidate is labelled `confirmed` only if it carries a verbatim agent quote + a timestamp +
  expected-vs-observed behavior. Otherwise it stays `suspected`. Nothing is fabricated.
- **Transcript timestamps** are call-relative event times — good for ordering and as pointers
  into the audio, not frame-accurate word timings. The mp3 is the ground truth.
- **Model string:** defaults to `gpt-realtime` with the "flat" session format. If you see a
  `session.update` audio-format error, set `REALTIME_SESSION_STYLE=nested` (and, if needed,
  `REALTIME_MODEL=gpt-realtime-2`) in `.env`.
- **Cost:** a full 10-call run is typically a few dollars of Twilio + OpenAI usage.

## Still on you (can't be automated here)
- The Loom walkthrough (≤5 min) and the screen recording of debugging-with-AI.
- Submitting the GitHub link + your single `CALLER_E164` on the PGAI form.
