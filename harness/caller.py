"""
Telephony gateway + the outbound guard.

The guard is the single most important safety property of this whole harness:
we will only ever dial TEST_TARGET_E164. Any other destination raises before a
call is placed (spec gate TEST_TARGET_GATE / invariant I1).

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import time
from pathlib import Path

import requests
from twilio.rest import Client

from .config import TEST_TARGET_E164, Settings


class OutboundBlocked(RuntimeError):
    """Raised when something tries to dial a destination other than the approved target."""


def assert_allowed_destination(destination: str, caller: str) -> None:
    if destination != TEST_TARGET_E164:
        raise OutboundBlocked(
            f"Refusing to dial {destination!r}: only {TEST_TARGET_E164} is permitted."
        )
    if not caller or not caller.startswith("+"):
        raise OutboundBlocked(f"Invalid CALLER_E164 {caller!r}: must be E.164 (starts with '+').")


class Telephony:
    def __init__(self, settings: Settings):
        self.s = settings
        self.client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

    def place_call(self, scenario_id: str, call_id: str) -> str:
        """Place the outbound call. Returns the Twilio call SID."""
        assert_allowed_destination(TEST_TARGET_E164, self.s.caller_e164)
        twiml_url = f"{self.s.public_url}/twiml/{scenario_id}?call_id={call_id}"
        call = self.client.calls.create(
            to=TEST_TARGET_E164,
            from_=self.s.caller_e164,
            url=twiml_url,
            method="POST",
            record=True,                  # capture both legs
            recording_channels="dual",    # patient vs agent on separate channels
        )
        return call.sid

    def wait_for_completion(self, call_sid: str, timeout_s: int = 240, poll_s: float = 3.0) -> str:
        """Block until the call reaches a terminal status. Returns the final status."""
        terminal = {"completed", "busy", "failed", "no-answer", "canceled"}
        deadline = time.time() + timeout_s
        status = "queued"
        while time.time() < deadline:
            status = self.client.calls(call_sid).fetch().status
            if status in terminal:
                return status
            time.sleep(poll_s)
        return status

    def download_recording(self, call_sid: str, out_path: Path,
                           wait_s: int = 60) -> Path | None:
        """Download the call's recording as mp3. Returns the path, or None if none was produced."""
        recording_sid = None
        deadline = time.time() + wait_s
        while time.time() < deadline:
            recs = self.client.recordings.list(call_sid=call_sid, limit=1)
            if recs:
                recording_sid = recs[0].sid
                break
            time.sleep(2)
        if not recording_sid:
            return None

        url = (
            f"https://api.twilio.com/2010-04-01/Accounts/"
            f"{self.s.twilio_account_sid}/Recordings/{recording_sid}.mp3"
        )
        # Twilio creates the Recording record before the MP3 is actually available.
        # Retry the download until it succeeds or we run out of time.
        while time.time() < deadline:
            resp = requests.get(url, auth=(self.s.twilio_account_sid, self.s.twilio_auth_token), timeout=60)
            if resp.status_code == 200:
                out_path.write_bytes(resp.content)
                return out_path
            if resp.status_code in (404, 429, 500, 502, 503, 504):
                time.sleep(2)
                continue
            resp.raise_for_status()
        return None
