"""
Single-command runner for the PVAEH submission corpus.

Usage (after setup):
    python run_corpus.py --run

This script:
  1. Starts the media bridge (harness.server) in a background process.
  2. Waits for it to be healthy.
  3. Runs all ten scenarios via harness.run --scenario all.
  4. Shuts the bridge down cleanly.
  5. Rebuilds BUG_REPORT.md and coverage.

If you prefer two terminals, use `make server` in one and `make calls` in another.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 5050
HEALTH_URL = f"http://127.0.0.1:{PORT}/health"


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1) as resp:
            return resp.status == 200
    except Exception:
        return False


def wait_for_bridge(timeout: float = 30.0, poll: float = 0.5) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_healthy():
            return True
        time.sleep(poll)
    return False


def run_all() -> int:
    print("[run_corpus] starting media bridge...")
    bridge = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "harness.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=ROOT,
    )

    try:
        if not wait_for_bridge():
            print("[run_corpus] bridge did not become healthy")
            return 1
        print("[run_corpus] bridge healthy")

        print("[run_corpus] running all scenarios...")
        result = subprocess.run(
            [sys.executable, "-m", "harness.run", "--scenario", "all"],
            cwd=ROOT,
        )
        return result.returncode
    finally:
        print("[run_corpus] stopping bridge...")
        bridge.terminate()
        try:
            bridge.wait(timeout=10)
        except subprocess.TimeoutExpired:
            bridge.kill()
            bridge.wait()


def main() -> int:
    ap = argparse.ArgumentParser(description="PVAEH single-command corpus runner")
    ap.add_argument("--run", action="store_true", help="start bridge, run all scenarios, stop bridge (default: show help)")
    args = ap.parse_args()
    if not args.run:
        ap.print_help()
        return 0
    return run_all()


if __name__ == "__main__":
    sys.exit(main())
