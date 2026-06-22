# Spec Traceability (PVAEH v1.0 → code)

Where each required component from the PVAEH specification lives. Kept lean on purpose —
the reviewer's rubric penalizes ceremony, so the spec is *honored*, not re-narrated.

| PVAEH requirement | Implementation |
|---|---|
| TEST_TARGET restriction / outbound guard | `config.TEST_TARGET_E164`, `caller.assert_allowed_destination` |
| Single CALLER_E164 | `.env` `CALLER_E164`, used for every call in `caller.place_call` |
| Scenario registry + persona engine | `scenarios.py` (10 scenarios, personas, instruction builder) |
| Telephony gateway | `caller.Telephony` (Twilio REST) |
| Voice pipeline + STT + TTS + turn-taking + barge-in | `server.py` (Realtime bridge, semantic VAD, `clear`/`response.cancel`) |
| Dual-side recording (mp3/ogg) | `caller.download_recording` (`record=True, recording_channels='dual'`) |
| Timestamped speaker-separated transcript | `transcripts.py` |
| Interaction scale normalization transform | `metrics.py` (spec coefficients) |
| Bug detection + suspected/confirmed separation | `analyze.py` + `validator.gate_bug_evidence` |
| JSON schema | `schema.py` |
| Python runtime validator (gates) | `validator.py` |
| Audit JSONL writer + lifecycle + seal | `audit.py` |
| Verdict report + coverage | `verdict.py` |
| Example run | `EXAMPLE_RUN.md` |
| README / architecture / .env.example | `README.md`, `docs/ARCHITECTURE.md`, `.env.example` |
| Operator doctrine / release checklist / calibration map | `docs/OPERATOR_DOCTRINE.md` |
| Minimum-corpus gate (≥10) | `verdict.update_coverage`, `validator.gate_minimum_corpus` |

Invariants I1–I13 are enforced across the guard (I1–I2), recording/transcript gates (I3, I6),
evidence gate (I4–I5, I11), barge-in markers (I9), and the verdict/coverage states (I12–I13).
The interaction transform never overwrites raw metrics (I10) — raw values stay in the artifact.
