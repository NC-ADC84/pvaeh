"""
Transcript builder: timestamped, speaker-separated turns -> .txt (human) + .json (machine).

Timestamps are call-relative milliseconds derived from event arrival time. They are honest
approximations for ordering and evidence pointers, not frame-accurate word timings. The raw
audio recording (from Twilio) is the ground-truth artifact; the transcript is the index into it.

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class TranscriptTurn:
    turn_id: int
    speaker: str            # "PATIENT" (our bot) | "AGENT" (their system)
    start_ms: int
    end_ms: int
    text: str
    interruption_flag: bool = False
    confidence: float | None = None


@dataclass
class Transcript:
    call_id: str
    scenario_id: str
    turns: list[TranscriptTurn] = field(default_factory=list)
    _t0: float = field(default_factory=time.time)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _ms(self) -> int:
        return int((time.time() - self._t0) * 1000)

    def add(self, speaker: str, text: str, *, interruption: bool = False,
            confidence: float | None = None, start_ms: int | None = None) -> TranscriptTurn:
        text = (text or "").strip()
        with self._lock:
            now = self._ms()
            turn = TranscriptTurn(
                turn_id=len(self.turns) + 1,
                speaker=speaker,
                start_ms=now if start_ms is None else start_ms,
                end_ms=now,
                text=text,
                interruption_flag=interruption,
                confidence=confidence,
            )
            self.turns.append(turn)
            return turn

    # --- formatting -------------------------------------------------------
    @staticmethod
    def _stamp(ms: int) -> str:
        s, ms = divmod(ms, 1000)
        m, s = divmod(s, 60)
        return f"{m:02d}:{s:02d}.{ms:03d}"

    def to_text(self) -> str:
        header = (
            f"# Transcript  call_id={self.call_id}  scenario={self.scenario_id}\n"
            f"# Speakers: PATIENT = our test bot, AGENT = Pretty Good AI receptionist\n"
            f"# Timestamps are mm:ss.mmm, call-relative.\n\n"
        )
        lines = []
        for t in self.turns:
            tag = f"[{self._stamp(t.start_ms)}] {t.speaker}"
            if t.interruption_flag:
                tag += " (interrupts)"
            lines.append(f"{tag}: {t.text}")
        return header + "\n".join(lines) + "\n"

    def to_dict(self) -> dict:
        return {
            "call_id": self.call_id,
            "scenario_id": self.scenario_id,
            "turns": [asdict(t) for t in self.turns],
        }

    def save(self, txt_path: Path, json_path: Path) -> None:
        txt_path.write_text(self.to_text(), encoding="utf-8")
        json_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    def has_both_speakers(self) -> bool:
        speakers = {t.speaker for t in self.turns if t.text}
        return "PATIENT" in speakers and "AGENT" in speakers
