"""
Append-only audit ledger (JSONL). Every meaningful lifecycle event is written here so a
call's history is reconstructable after the fact (spec: "No audit, no trust").

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .config import AUDIT_DIR

SEAL = "\u03a9\u260c\u221e\u0398"  # Ω☌∞Θ

LIFECYCLE = [
    "configuration_loaded", "destination_validated", "scenario_loaded", "call_started",
    "conversation_active", "recording_active", "transcript_active", "scenario_resolved",
    "artifact_compiled", "issue_detection_complete", "runtime_validation",
    "audit_jsonl_written", "verdict_report_generated", "coverage_updated",
    "submission_ready", "sealed", "audited",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditLog:
    def __init__(self, call_id: str):
        self.path = AUDIT_DIR / f"{call_id}.audit.jsonl"

    def write(self, event: str, **fields) -> None:
        rec = {"ts": _now(), "event": event, **fields}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")

    def seal(self, **fields) -> None:
        self.write("sealed", seal=SEAL, **fields)
