"""
Orchestrator / CLI entry point.

  python -m harness.run --scenario appointment_simple     # one call
  python -m harness.run --scenario all                    # one call per scenario (>=10)
  python -m harness.run --scenario medication_refill -n 3 # repeat a scenario
  python -m harness.run --report                          # rebuild BUG_REPORT.md + coverage only

Requires the media bridge server (harness.server) to be reachable at PUBLIC_URL. See README.

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from dataclasses import asdict

from .analyze import analyze_transcript
from .audit import AuditLog
from .caller import Telephony
from .config import CALLS_DIR, RECORDINGS_DIR, TEST_TARGET_E164, TRANSCRIPTS_DIR, load_settings
from .scenarios import SCENARIOS
from .server import LIVE_TRANSCRIPTS  # in-process when server + run share a process; see README note
from .validator import all_passed, validate_call_artifact
from .verdict import build_verdict, update_coverage, write_bug_report


def _new_call_id(scenario_id: str) -> str:
    return f"{scenario_id}-{uuid.uuid4().hex[:8]}"


def run_one(scenario_id: str, settings, tele: Telephony) -> dict | None:
    if scenario_id not in SCENARIOS:
        print(f"  ! unknown scenario {scenario_id}")
        return None

    call_id = _new_call_id(scenario_id)
    audit = AuditLog(call_id)
    audit.write("configuration_loaded", scenario_id=scenario_id)
    audit.write("destination_validated", target=TEST_TARGET_E164, caller=settings.caller_e164)

    print(f"\n=== {call_id} :: dialing {TEST_TARGET_E164} ===")
    call_sid = tele.place_call(scenario_id, call_id)
    audit.write("call_started", call_sid=call_sid)

    status = tele.wait_for_completion(call_sid)
    audit.write("scenario_resolved", terminal_state=status)
    print(f"  call ended: {status}")

    # Recording
    rec_path = RECORDINGS_DIR / f"{call_id}.mp3"
    saved = tele.download_recording(call_sid, rec_path)
    audit.write("recording_active", recording_path=str(saved) if saved else None)

    # Transcript (written to disk by the bridge process on call end). Wait briefly for it.
    txt_path = TRANSCRIPTS_DIR / f"{call_id}.txt"
    json_path = TRANSCRIPTS_DIR / f"{call_id}.json"
    tr = LIVE_TRANSCRIPTS.pop(call_id, None)
    if tr is not None:          # same-process case (server + run in one process)
        tr.save(txt_path, json_path)
    else:                        # separate-process case: poll for the bridge's flush
        for _ in range(10):
            if json_path.exists():
                break
            time.sleep(1)
    if not json_path.exists():
        print("  ! no transcript captured — is the bridge server running and reachable?")
        transcript = {"call_id": call_id, "scenario_id": scenario_id, "turns": []}
    else:
        transcript = json.loads(json_path.read_text())
    audit.write("transcript_active", turns=len(transcript.get("turns", [])))

    # Analysis (bug detection + scoring)
    analysis = analyze_transcript(
        transcript, api_key=settings.openai_api_key, model=settings.analysis_model
    )
    audit.write("issue_detection_complete",
                bugs=len(analysis["bugs"]),
                confirmed=sum(b["status"] == "confirmed" for b in analysis["bugs"]))

    # Assemble artifact
    artifact = {
        "call_id": call_id,
        "caller_e164": settings.caller_e164,
        "test_target_e164": TEST_TARGET_E164,
        "scenario_id": scenario_id,
        "terminal_state": status,
        "recording_path": str(saved) if saved else None,
        "transcript_path": str(txt_path),
        "transcript": transcript,
        "analysis_summary": analysis["summary"],
        "bugs": analysis["bugs"],
    }

    # Verdict depends on gate results, but the schema gate requires the verdict
    # field to be present. Compute gates first (schema will fail because verdict is
    # missing), build the verdict, then validate the complete artifact again so the
    # schema gate reflects the real artifact contract.
    pre_gates = validate_call_artifact({**artifact})
    # Add a preliminary verdict so the schema gate can validate the full artifact.
    artifact["verdict"] = build_verdict(pre_gates, analysis)

    gates = validate_call_artifact({**artifact})
    # The real verdict must reflect the final gate results, not the preliminary
    # pass where schema failed because verdict was missing.
    artifact["verdict"] = build_verdict(gates, analysis)
    audit.write("runtime_validation", gates={k: v[0] for k, v in gates.items()})
    for name, (ok, msg) in gates.items():
        print(f"  gate {name:12s}: {'PASS' if ok else 'FAIL'}  ({msg})")

    audit.write("verdict_report_generated", **{k: artifact["verdict"][k]
                for k in ("release_state", "seal_state")})

    out_path = CALLS_DIR / f"{call_id}.json"
    out_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    audit.write("audit_jsonl_written", artifact=str(out_path))
    if all_passed(gates):
        audit.seal(call_id=call_id)
    print(f"  verdict: {artifact['verdict']['release_state']} / seal={artifact['verdict']['seal_state']}")
    return artifact


def main() -> None:
    ap = argparse.ArgumentParser(description="PVAEH orchestrator")
    ap.add_argument("--scenario", help="scenario id or 'all'")
    ap.add_argument("-n", "--repeat", type=int, default=1, help="repeat the scenario N times")
    ap.add_argument("--report", action="store_true", help="only rebuild BUG_REPORT.md + coverage")
    args = ap.parse_args()

    if args.report:
        path = write_bug_report()
        cov = update_coverage()
        print(f"bug report -> {path}")
        print(f"coverage   -> {json.dumps(cov)}")
        return

    if not args.scenario:
        ap.error("--scenario is required (or use --report)")

    settings = load_settings()
    tele = Telephony(settings)

    targets = list(SCENARIOS) if args.scenario == "all" else [args.scenario] * args.repeat
    for sid in targets:
        try:
            run_one(sid, settings, tele)
        except Exception as exc:
            print(f"  !! {sid} failed: {exc}")
        time.sleep(2)  # be gentle between calls

    path = write_bug_report()
    cov = update_coverage()
    print(f"\nbug report -> {path}")
    print(f"coverage   -> {json.dumps(cov)}")


if __name__ == "__main__":
    main()
