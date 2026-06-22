"""
JSON Schema for a sealed call artifact. Validated by validator.py before a call counts
toward the submission corpus. Mirrors the PVAEH object model (CallSession, TranscriptTurn,
BugCandidate, CallVerdict).

PVAEH v1.0  -  CollTech / Andre Collier
"""

CALL_ARTIFACT_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "PVAEH Call Artifact",
    "type": "object",
    "required": [
        "call_id", "caller_e164", "test_target_e164", "scenario_id",
        "terminal_state", "recording_path", "transcript_path",
        "transcript", "bugs", "verdict",
    ],
    "properties": {
        "call_id": {"type": "string"},
        "caller_e164": {"type": "string", "pattern": r"^\+\d{6,15}$"},
        "test_target_e164": {"type": "string", "const": "+18054398008"},
        "scenario_id": {"type": "string"},
        "start_time": {"type": ["string", "null"]},
        "end_time": {"type": ["string", "null"]},
        "call_duration_seconds": {"type": ["number", "null"]},
        "terminal_state": {"type": "string"},
        "recording_path": {"type": ["string", "null"]},
        "transcript_path": {"type": "string"},
        "interaction": {"type": "object"},
        "transcript": {
            "type": "object",
            "required": ["turns"],
            "properties": {
                "turns": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["turn_id", "speaker", "start_ms", "end_ms", "text"],
                        "properties": {
                            "turn_id": {"type": "integer"},
                            "speaker": {"enum": ["PATIENT", "AGENT"]},
                            "start_ms": {"type": "integer"},
                            "end_ms": {"type": "integer"},
                            "text": {"type": "string"},
                            "interruption_flag": {"type": "boolean"},
                            "confidence": {"type": ["number", "null"]},
                        },
                    },
                }
            },
        },
        "bugs": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "bug_id", "category", "severity", "observed_behavior",
                    "expected_behavior", "transcript_evidence", "timestamp_range", "status",
                ],
                "properties": {
                    "bug_id": {"type": "string"},
                    "category": {"type": "string"},
                    "severity": {"enum": ["low", "medium", "high", "critical"]},
                    "observed_behavior": {"type": "string"},
                    "expected_behavior": {"type": "string"},
                    "transcript_evidence": {"type": "string"},
                    "timestamp_range": {"type": "string"},
                    "confidence": {"type": ["number", "null"]},
                    "status": {"enum": ["confirmed", "suspected", "inconclusive"]},
                },
            },
        },
        "verdict": {
            "type": "object",
            "required": ["release_state", "seal_state", "audit_state"],
            "properties": {
                "conversation_coherence_status": {"type": "string"},
                "audio_quality_status": {"type": "string"},
                "transcript_completeness_status": {"type": "string"},
                "scenario_coverage_status": {"type": "string"},
                "bug_evidence_status": {"type": "string"},
                "release_state": {"type": "string"},
                "seal_state": {"enum": ["UNSEALED", "SEALED", "INVALID"]},
                "audit_state": {"enum": ["NOT_WRITTEN", "WRITTEN"]},
            },
        },
    },
}
