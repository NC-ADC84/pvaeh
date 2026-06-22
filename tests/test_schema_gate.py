"""
Regression test for the schema gate ordering bug in harness.run.

The schema gate requires the saved call artifact to contain a "verdict" object.
Before the fix, run_one validated the artifact before adding verdict, so the
schema gate always failed with "'verdict' is a required property". After the
fix, run_one builds the verdict, adds it to the artifact, then validates, so
the schema gate reflects the real artifact contract.

This test mocks Telephony and the OpenAI analyzer, runs run_one end-to-end,
and asserts the schema gate passes and the saved artifact is valid.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from uuid import uuid4

# Ensure the repo root is importable.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import run, server
from harness.config import CALLS_DIR, RECORDINGS_DIR, TRANSCRIPTS_DIR, AUDIT_DIR, load_settings
from harness.validator import validate_call_artifact


class FakeTelephony:
    def __init__(self, settings):
        self._settings = settings

    def place_call(self, scenario_id: str, call_id: str) -> str:
        return f"CA{uuid4().hex[:32]}"

    def wait_for_completion(self, call_sid: str, timeout_s: int = 240, poll_s: float = 3.0) -> str:
        return "completed"

    def download_recording(self, call_sid: str, out_path: Path, wait_s: int = 60) -> Path | None:
        # Write a tiny valid MP3 header so the recording gate sees a real file.
        out_path.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 128)
        return out_path


def fake_analyze(transcript: dict, *, api_key: str, model: str) -> dict:
    return {
        "conversation_coherence_score": 0.75,
        "scenario_resolution_score": 0.6,
        "summary": "Agent handled the call.",
        "bugs": [],
    }


def make_transcript(call_id: str, scenario_id: str) -> dict:
    return {
        "call_id": call_id,
        "scenario_id": scenario_id,
        "turns": [
            {"turn_id": 1, "speaker": "AGENT", "start_ms": 0, "end_ms": 1200, "text": "Hello, how can I help?"},
            {"turn_id": 2, "speaker": "PATIENT", "start_ms": 1500, "end_ms": 3500, "text": "Hi, I need to schedule a follow-up."},
            {"turn_id": 3, "speaker": "AGENT", "start_ms": 4000, "end_ms": 7000, "text": "I can help with that."},
        ],
    }


def test_schema_gate_passes_with_verdict():
    settings = load_settings()
    tele = FakeTelephony(settings)

    scenario_id = "appointment_simple"
    call_id = f"test_schema_gate-{uuid4().hex[:8]}"

    tr = make_transcript(call_id, scenario_id)
    from harness.transcripts import Transcript
    transcript_obj = Transcript(call_id=call_id, scenario_id=scenario_id)
    for turn in tr["turns"]:
        transcript_obj.add(turn["speaker"], turn["text"])
    server.LIVE_TRANSCRIPTS[call_id] = transcript_obj

    original_new_call_id = run._new_call_id
    original_analyze = run.analyze_transcript
    run._new_call_id = lambda scenario_id: call_id
    run.analyze_transcript = fake_analyze
    try:
        artifact = run.run_one(scenario_id, settings, tele)
    finally:
        run._new_call_id = original_new_call_id
        run.analyze_transcript = original_analyze
        server.LIVE_TRANSCRIPTS.pop(call_id, None)

    assert artifact is not None, "run_one returned None"
    assert "verdict" in artifact, "artifact missing verdict field"

    gates = validate_call_artifact(artifact)
    schema_ok, schema_msg = gates["schema"]
    assert schema_ok, f"schema gate failed: {schema_msg}"

    assert artifact["verdict"]["seal_state"] == "SEALED", "expected SEALED for all-pass gates"
    assert artifact["verdict"]["release_state"] == "EVIDENCE_BACKED_RELEASE", "expected EVIDENCE_BACKED_RELEASE"

    # Verify the saved artifact on disk matches.
    saved_path = CALLS_DIR / f"{call_id}.json"
    assert saved_path.exists(), f"saved artifact not found at {saved_path}"
    saved = json.loads(saved_path.read_text())
    assert saved.get("verdict", {}).get("seal_state") == "SEALED"

    # Cleanup generated artifacts.
    for p in [saved_path, RECORDINGS_DIR / f"{call_id}.mp3", TRANSCRIPTS_DIR / f"{call_id}.txt", TRANSCRIPTS_DIR / f"{call_id}.json"]:
        if p.exists():
            p.unlink()
    audit_dir = AUDIT_DIR / call_id
    if audit_dir.exists():
        shutil.rmtree(audit_dir)

    print(f"PASS: schema gate now passes for {call_id}; artifact sealed.")


if __name__ == "__main__":
    test_schema_gate_passes_with_verdict()
