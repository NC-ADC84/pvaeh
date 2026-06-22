"""
Python runtime validator: the PVAEH THRESHOLD GATES, as code.

Each gate returns (passed, message). The validator never *fixes* an artifact; it reports
honestly so the verdict and registry status stay truthful (primary invariant: registry
status is honest).

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

from pathlib import Path

import jsonschema

from .config import TEST_TARGET_E164
from .schema import CALL_ARTIFACT_SCHEMA

Gate = tuple[bool, str]


def gate_schema(artifact: dict) -> Gate:
    try:
        jsonschema.validate(artifact, CALL_ARTIFACT_SCHEMA)
        return True, "schema valid"
    except jsonschema.ValidationError as e:
        return False, f"schema invalid: {e.message}"


def gate_test_target(artifact: dict) -> Gate:
    ok = artifact.get("test_target_e164") == TEST_TARGET_E164
    return ok, "destination is approved target" if ok else "destination is NOT the approved target"


def gate_caller_id(artifact: dict) -> Gate:
    c = artifact.get("caller_e164", "")
    ok = bool(c) and c.startswith("+")
    return ok, "caller is E.164" if ok else "caller missing or not E.164"


def gate_audio(artifact: dict) -> Gate:
    p = artifact.get("recording_path")
    if not p:
        return False, "no recording path"
    if not Path(p).suffix.lower().lstrip(".") in {"mp3", "ogg"}:
        return False, f"recording not mp3/ogg: {p}"
    if not Path(p).exists():
        return False, f"recording file missing on disk: {p}"
    return True, "recording present (mp3/ogg)"


def gate_transcript(artifact: dict) -> Gate:
    turns = artifact.get("transcript", {}).get("turns", [])
    speakers = {t["speaker"] for t in turns if t.get("text")}
    has_ts = all(("start_ms" in t and "end_ms" in t) for t in turns)
    if "PATIENT" in speakers and "AGENT" in speakers and has_ts and turns:
        return True, f"transcript has both speakers + timestamps ({len(turns)} turns)"
    return False, "transcript missing a speaker, turns, or timestamps"


def gate_bug_evidence(bug: dict) -> Gate:
    """A bug may only be 'confirmed' if it carries full evidence (BUG_EVIDENCE_GATE)."""
    needed = ("transcript_evidence", "timestamp_range", "expected_behavior", "observed_behavior")
    have = all(bug.get(k) for k in needed)
    return have, "evidence complete" if have else "evidence incomplete -> downgrade to suspected"


def gate_minimum_corpus(completed_call_count: int) -> Gate:
    ok = completed_call_count >= 10
    return ok, f"{completed_call_count}/10 completed calls"


def validate_call_artifact(artifact: dict) -> dict[str, Gate]:
    """Run every per-call gate. Returns a dict of gate_name -> (passed, message)."""
    return {
        "schema": gate_schema(artifact),
        "test_target": gate_test_target(artifact),
        "caller_id": gate_caller_id(artifact),
        "audio": gate_audio(artifact),
        "transcript": gate_transcript(artifact),
    }


def all_passed(gates: dict[str, Gate]) -> bool:
    return all(passed for passed, _ in gates.values())
