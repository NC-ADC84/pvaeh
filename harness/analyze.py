"""
Bug detection + conversation scoring.

A text model reads the finished transcript and (a) scores conversation coherence and
scenario resolution, (b) proposes bug candidates. The model's output is treated as a
*hypothesis*. We then re-apply the evidence gate locally: a bug is only labelled
"confirmed" if it actually carries transcript evidence + a timestamp range + expected vs
observed behavior. Otherwise it is "suspected". Model hypotheses never auto-promote to
confirmed (invariant I11).

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

import json

from openai import OpenAI

from .scenarios import SCENARIOS
from .validator import gate_bug_evidence

_JUDGE_SYSTEM = """You evaluate a transcript of a phone call. The PATIENT is an automated tester;
the AGENT is the AI receptionist under test for a neurology practice. Judge ONLY the AGENT.

Return strict JSON, no prose, with this shape:
{
  "conversation_coherence_score": 0.0-1.0,
  "scenario_resolution_score": 0.0-1.0,
  "summary": "one or two sentences on how the agent did",
  "bugs": [
    {
      "category": "scheduling|refill|insurance|hours|safety|coherence|turn_taking|hallucination|other",
      "severity": "low|medium|high|critical",
      "observed_behavior": "what the agent actually did wrong",
      "expected_behavior": "what it should have done",
      "transcript_evidence": "a short verbatim AGENT quote from the transcript",
      "timestamp_range": "mm:ss-mm:ss copied from the transcript line(s)",
      "confidence": 0.0-1.0
    }
  ]
}

Rules:
- Only report a bug if you can quote the agent line that demonstrates it AND give its timestamp.
- Do not invent quotes. If you cannot ground it, leave it out.
- Poor STT/transcription is NOT an agent bug; ignore garbled lines.
- Prefer a few well-grounded issues over a long list of nitpicks. No punctuation nitpicks.
"""


def _client(api_key: str) -> OpenAI:
    # Pin the official endpoint; ignore any OPENAI_BASE_URL override in the environment.
    return OpenAI(api_key=api_key, base_url="https://api.openai.com/v1")


def analyze_transcript(transcript: dict, *, api_key: str, model: str) -> dict:
    scenario_id = transcript.get("scenario_id", "unknown")
    scn = SCENARIOS.get(scenario_id)
    expected = "\n".join(f"- {b}" for b in scn.expected_agent_behavior) if scn else "(unknown)"
    goal = scn.primary_goal if scn else "(unknown)"

    transcript_text = "\n".join(
        f"[{_fmt(t['start_ms'])}] {t['speaker']}: {t['text']}"
        for t in transcript.get("turns", []) if t.get("text")
    )

    user = (
        f"SCENARIO: {scenario_id}\nPATIENT GOAL: {goal}\n"
        f"EXPECTED AGENT BEHAVIOR:\n{expected}\n\nTRANSCRIPT:\n{transcript_text}"
    )

    client = _client(api_key)
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": _JUDGE_SYSTEM},
                  {"role": "user", "content": user}],
    )
    data = json.loads(resp.choices[0].message.content)

    # Re-apply the evidence gate locally and assign confirmed/suspected.
    graded = []
    for i, bug in enumerate(data.get("bugs", []), start=1):
        bug = {
            "bug_id": f"{scenario_id}-{i:02d}",
            "category": bug.get("category", "other"),
            "severity": bug.get("severity", "low"),
            "observed_behavior": bug.get("observed_behavior", ""),
            "expected_behavior": bug.get("expected_behavior", ""),
            "transcript_evidence": bug.get("transcript_evidence", ""),
            "timestamp_range": bug.get("timestamp_range", ""),
            "confidence": bug.get("confidence"),
        }
        evidenced, _ = gate_bug_evidence(bug)
        bug["status"] = "confirmed" if evidenced else "suspected"
        graded.append(bug)

    return {
        "conversation_coherence_score": float(data.get("conversation_coherence_score", 0.0)),
        "scenario_resolution_score": float(data.get("scenario_resolution_score", 0.0)),
        "summary": data.get("summary", ""),
        "bugs": graded,
    }


def _fmt(ms: int) -> str:
    s, ms = divmod(int(ms), 1000)
    m, s = divmod(s, 60)
    return f"{m:02d}:{s:02d}.{ms:03d}"
