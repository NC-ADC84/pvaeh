"""
Configuration + the one non-negotiable safety constant: the only number we may call.

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Hard-coded assessment target. This is the *only* destination the harness is
# permitted to dial (spec invariant I1 / CALL RESTRICTION POLICY). It is NOT
# read from the environment on purpose, so a typo in .env can never redirect a
# call to a real person.
# ---------------------------------------------------------------------------
TEST_TARGET_E164 = "+18054398008"

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"
RECORDINGS_DIR = ARTIFACTS / "recordings"
TRANSCRIPTS_DIR = ARTIFACTS / "transcripts"
CALLS_DIR = ARTIFACTS / "calls"          # per-call JSON artifacts
AUDIT_DIR = ARTIFACTS / "audit"

for _d in (RECORDINGS_DIR, TRANSCRIPTS_DIR, CALLS_DIR, AUDIT_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _require(name: str) -> str:
    val = os.getenv(name, "").strip()
    if not val:
        raise RuntimeError(
            f"Missing required env var {name}. Copy .env.example to .env and fill it in."
        )
    return val


@dataclass(frozen=True)
class Settings:
    # Telephony (Twilio)
    twilio_account_sid: str
    twilio_auth_token: str
    caller_e164: str            # CALLER_E164 — single number used for ALL test calls
    public_url: str             # public https base (ngrok) Twilio can reach; no trailing slash

    # OpenAI Realtime
    openai_api_key: str
    realtime_model: str
    realtime_voice: str
    realtime_session_style: str  # "flat" (preview/gpt-realtime) or "nested" (gpt-realtime-2 GA)
    analysis_model: str          # text model used for post-call bug analysis

    # Server
    host: str
    port: int

    @property
    def ws_base(self) -> str:
        # wss://host derived from public_url
        return self.public_url.replace("https://", "wss://").replace("http://", "ws://")


def load_settings() -> Settings:
    return Settings(
        twilio_account_sid=_require("TWILIO_ACCOUNT_SID"),
        twilio_auth_token=_require("TWILIO_AUTH_TOKEN"),
        caller_e164=_require("CALLER_E164"),
        public_url=_require("PUBLIC_URL").rstrip("/"),
        openai_api_key=_require("OPENAI_API_KEY"),
        realtime_model=os.getenv("REALTIME_MODEL", "gpt-realtime"),
        realtime_voice=os.getenv("REALTIME_VOICE", "alloy"),
        realtime_session_style=os.getenv("REALTIME_SESSION_STYLE", "flat").lower(),
        analysis_model=os.getenv("ANALYSIS_MODEL", "gpt-4o"),
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "5050")),
    )
