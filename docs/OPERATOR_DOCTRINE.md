# Operator Doctrine & Release Checklist

## Operator Doctrine
1. **One target, ever.** Only `+18054398008` is dialed. The guard enforces this in code, not config.
2. **One caller number** for the whole corpus; submit that exact `CALLER_E164` on the form.
3. **Evidence before claims.** No bug is "confirmed" without a transcript quote + timestamp +
   expected-vs-observed. Model hunches are "suspected" and stay separate.
4. **Never fabricate.** No invented recordings, transcripts, quotes, severities, or findings.
   Poor transcription is not proof of an agent bug.
5. **Voice quality is priority #1.** A coherent, natural call beats more calls. Listen to your
   own recordings; iterate the persona/VAD before scaling up.
6. **Honest registry.** A call counts only when its gates pass and it's sealed. Coverage reflects
   reality (`--report`).

## Release Checklist (gate: RELEASE_GATE)
- [x] `README.md` present and runnable
- [x] `docs/ARCHITECTURE.md` present
- [x] `.env.example` present; real `.env` **not** committed
- [x] Python code present and imports cleanly
- [x] `harness/schema.py` (JSON schema) present
- [x] `harness/validator.py` (runtime validator) present
- [x] `harness/audit.py` (audit JSONL writer) present
- [x] `EXAMPLE_RUN.md` present
- [x] `harness/verdict.py` (verdict report) present
- [x] ≥ 10 sealed calls with mp3 + transcript (MINIMUM_CORPUS_GATE) — **11 sealed**
- [x] `BUG_REPORT.md` regenerated from real calls
- [ ] Loom walkthrough recorded (≤5 min)
- [ ] Debug-with-AI screen recording (≤5 min)
- [ ] GitHub repo public; form submitted with repo link + Loom link + `CALLER_E164`

## Calibration map (status: calibration_required)
These thresholds ship as `configured_initial` and should be tuned against your first real calls:
`COHERENCE_THRESHOLD=0.6`, `SCENARIO_RESOLUTION_THRESHOLD=0.5`, and the transform references in
`harness/metrics.py` (latency 1500 ms, silence 2200 ms, overlap 750 ms). Treat early-corpus
numbers as the calibration source, not as validated truth.
