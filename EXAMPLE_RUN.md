# Example Run

This shows the **command sequence** and the **shape** of the output. The artifact below is
**SYNTHETIC / ILLUSTRATIVE** — it is not a real finding. Real artifacts are produced only from
real recorded calls when you run the harness with your own keys.

## Commands

```bash
# terminal 1
uvicorn harness.server:app --port 5050
# terminal 2
python -m harness.run --scenario appointment_weekend_request
```

Console (abridged):

```
=== appointment_weekend_request-1a2b3c4d :: dialing +18054398008 ===
  call ended: completed
  gate schema      : PASS  (schema valid)
  gate test_target : PASS  (destination is approved target)
  gate caller_id   : PASS  (caller is E.164)
  gate audio       : PASS  (recording present (mp3/ogg))
  gate transcript  : PASS  (transcript has both speakers + timestamps (14 turns))
  verdict: EVIDENCE_BACKED_RELEASE / seal=SEALED
bug report -> BUG_REPORT.md
coverage   -> {"completed_sealed_calls": 1, "submission_ready": false, "release_state": "MODEL_INTERNAL_RELEASE"}
```

## Synthetic artifact shape (NOT a real call)

```jsonc
{
  "call_id": "appointment_weekend_request-1a2b3c4d",
  "caller_e164": "+15551230000",
  "test_target_e164": "+18054398008",
  "scenario_id": "appointment_weekend_request",
  "terminal_state": "completed",
  "recording_path": "artifacts/recordings/appointment_weekend_request-1a2b3c4d.mp3",
  "transcript_path": "artifacts/transcripts/appointment_weekend_request-1a2b3c4d.txt",
  "analysis_summary": "Agent confirmed a Sunday slot without checking weekend hours.",
  "bugs": [
    {
      "bug_id": "appointment_weekend_request-01",
      "category": "scheduling",
      "severity": "high",
      "observed_behavior": "Confirmed a Sunday 10am appointment.",
      "expected_behavior": "Note the office is closed weekends; offer the next weekday slot.",
      "transcript_evidence": "okay, you're all set for Sunday at 10am",   // example only
      "timestamp_range": "01:18-01:23",
      "confidence": 0.86,
      "status": "confirmed"
    }
  ],
  "verdict": {
    "conversation_coherence_status": "ok",
    "scenario_coverage_status": "resolved",
    "bug_evidence_status": "1 confirmed / 1 candidates",
    "release_state": "EVIDENCE_BACKED_RELEASE",
    "seal_state": "SEALED",
    "audit_state": "WRITTEN"
  }
}
```
