"""Application configuration, session-state management and shared helpers."""
from __future__ import annotations

import html
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets" / "images"

# ---------------------------------------------------------------------------
# Application stages (see PRD section 10)
# ---------------------------------------------------------------------------
STAGE_UPLOAD_RESUME = "UPLOAD_RESUME"
STAGE_SELECT_ROLE = "SELECT_ROLE"
STAGE_INTERVIEW = "INTERVIEW"
STAGE_GENERATE_RESULT = "GENERATE_RESULT"
STAGE_COMPLETED = "COMPLETED"

STAGES = [
    STAGE_UPLOAD_RESUME,
    STAGE_SELECT_ROLE,
    STAGE_INTERVIEW,
    STAGE_GENERATE_RESULT,
    STAGE_COMPLETED,
]

STAGE_LABELS = {
    STAGE_UPLOAD_RESUME: "Resume Upload",
    STAGE_SELECT_ROLE: "Role Selection",
    STAGE_INTERVIEW: "AI Interview",
    STAGE_GENERATE_RESULT: "Evaluating",
    STAGE_COMPLETED: "Interview Result",
}

# Interview modes
MODE_GUIDED = "guided"   # Built-in guided voice interview (Groq + browser/Groq TTS)
MODE_AVATAR = "avatar"   # Beyond Presence live video avatar

# Interview statuses
STATUS_NOT_STARTED = "not_started"
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETED = "completed"
STATUS_GENERATING = "generating_result"
STATUS_FAILED = "failed"

# Example roles suggested in the PRD
ROLE_OPTIONS = [
    "Java Developer",
    "Python Developer",
    "Full Stack Developer",
    "Frontend Developer",
    "Backend Developer",
    "AI/ML Engineer",
    "Data Analyst",
    "Software Engineer",
]

CUSTOM_ROLE_OPTION = "Other (enter custom role)"

_PLACEHOLDER_KEYS = {
    "",
    "your_groq_api_key_here",
    "your_beyond_api_key_here",
    "your_api_key_here",
    "changeme",
    "none",
    "null",
}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def _clean_secret(value: str | None) -> str:
    cleaned = (value or "").strip().strip('"').strip("'")
    if cleaned.lower() in _PLACEHOLDER_KEYS:
        return ""
    return cleaned


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(str(os.getenv(name, default)).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(str(os.getenv(name, default)).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_model: str
    groq_stt_model: str
    groq_tts_model: str
    groq_tts_voice: str
    stt_language: str
    beyond_api_key: str
    beyond_avatar_id: str
    beyond_base_url: str
    question_limit: int
    max_duration_minutes: int
    resume_max_mb: float

    @property
    def ai_available(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def beyond_available(self) -> bool:
        return bool(self.beyond_api_key)

    @property
    def demo_mode(self) -> bool:
        """True when no Groq key is configured and the app runs in offline demo mode."""
        return not self.ai_available


def get_settings() -> Settings:
    """Read configuration from environment variables (loaded from .env at startup)."""
    return Settings(
        groq_api_key=_clean_secret(os.getenv("GROQ_API_KEY")),
        groq_model=(os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b").strip(),
        groq_stt_model=(os.getenv("GROQ_STT_MODEL") or "whisper-large-v3-turbo").strip(),
        groq_tts_model=(os.getenv("GROQ_TTS_MODEL") or "canopylabs/orpheus-v1-english").strip(),
        groq_tts_voice=(os.getenv("GROQ_TTS_VOICE") or "hannah").strip(),
        stt_language=(os.getenv("STT_LANGUAGE") or "en").strip(),
        beyond_api_key=_clean_secret(os.getenv("BEYOND_API_KEY")),
        beyond_avatar_id=(os.getenv("BEYOND_AVATAR_ID") or "").strip(),
        beyond_base_url=(os.getenv("BEYOND_BASE_URL") or "https://api.bey.dev").strip().rstrip("/"),
        question_limit=_env_int("INTERVIEW_QUESTION_COUNT", 10, 3, 20),
        max_duration_minutes=_env_int("INTERVIEW_MAX_DURATION_MINUTES", 20, 5, 90),
        resume_max_mb=_env_float("RESUME_MAX_SIZE_MB", 5.0, 1.0, 25.0),
    )


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
_SESSION_DEFAULTS: dict[str, Any] = {
    # Navigation
    "stage": STAGE_UPLOAD_RESUME,
    # Stage 1: resume
    "resume_data": None,
    "resume_text": None,
    "resume_file_hash": None,
    "resume_analysis_error": None,
    "resume_demo_mode": False,
    # Stage 2: role
    "selected_role": None,
    # Stage 3: interview
    "interview_id": None,
    "interview_mode": MODE_GUIDED,
    "questions": [],
    "responses": [],
    "current_question_index": 0,
    "current_question": None,
    "interview_status": STATUS_NOT_STARTED,
    "interview_plan": None,
    "greeting": "",
    "interview_started_at": None,
    "interview_ended_at": None,
    "consent_given": False,
    "question_audio": {},
    "audio_played_for": None,
    "browser_spoken_for": None,
    "audio_play_count": 0,
    "confirm_end": False,
    "interview_demo_mode": False,
    "interview_error": None,
    "pending_lead_in": "",
    "transcript_text": "",
    # Beyond Presence avatar state
    "avatar_agent_id": None,
    "avatar_embed_url": None,
    "avatar_error": None,
    "avatar_conversation_id": None,
    # Stage 4: result
    "final_report": None,
    "final_report_error": None,
    "report_demo_mode": False,
}

# Keys cleared when starting a fresh interview attempt (resume + role are kept)
_INTERVIEW_RESET_KEYS = [
    "interview_id",
    "interview_mode",
    "questions",
    "responses",
    "current_question_index",
    "current_question",
    "interview_status",
    "interview_plan",
    "greeting",
    "interview_started_at",
    "interview_ended_at",
    "consent_given",
    "question_audio",
    "audio_played_for",
    "browser_spoken_for",
    "audio_play_count",
    "confirm_end",
    "interview_demo_mode",
    "interview_error",
    "pending_lead_in",
    "transcript_text",
    "avatar_agent_id",
    "avatar_embed_url",
    "avatar_error",
    "avatar_conversation_id",
    "final_report",
    "final_report_error",
    "report_demo_mode",
]


def init_session_state() -> None:
    """Populate all required session-state variables with defaults (PRD section 10)."""
    for key, value in _SESSION_DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value.copy() if isinstance(value, (dict, list)) else value


def cleanup_avatar_agent() -> None:
    """Best-effort deletion of an unused disposable Beyond Presence agent.

    Called before the interview/avatar state is reset so abandoned avatar
    rooms do not keep counting against the Beyond Presence concurrency limit.
    """
    try:
        agent_id = st.session_state.get("avatar_agent_id")
    except Exception:  # pragma: no cover - bare mode / no session context
        return
    if not agent_id:
        return
    try:
        from services import beyond_service  # local import avoids a circular import

        beyond_service.delete_agent(agent_id)
    except Exception:  # pragma: no cover - cleanup must never break the UI
        pass
    try:
        st.session_state["avatar_agent_id"] = None
        st.session_state["avatar_embed_url"] = None
    except Exception:  # pragma: no cover
        pass


def reset_interview_state() -> None:
    """Reset interview + result state while keeping the parsed resume and role."""
    cleanup_avatar_agent()
    for key in _INTERVIEW_RESET_KEYS:
        default = _SESSION_DEFAULTS[key]
        st.session_state[key] = default.copy() if isinstance(default, (dict, list)) else default


def clear_all_session() -> None:
    """Clear the entire session (used by 'Start New Interview')."""
    cleanup_avatar_agent()
    st.session_state.clear()
    init_session_state()


def next_follow_up_id(questions: list[dict[str, Any]] | None) -> str:
    """Return a unique id for a follow-up question so widgets/audio keys never collide."""
    existing = {str(q.get("id")) for q in (questions or []) if isinstance(q, dict)}
    number = len(existing) + 1
    while f"f{number}" in existing:
        number += 1
    return f"f{number}"


def new_interview_id() -> str:
    return f"INT-{uuid.uuid4().hex[:10].upper()}"


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def esc(value: Any) -> str:
    """HTML-escape a value for safe injection into custom HTML blocks."""
    return html.escape("" if value is None else str(value), quote=True)


def inline_html(markup: str) -> str:
    """Flatten a trusted HTML fragment onto a single line for ``st.markdown``.

    Streamlit renders Markdown before emitting HTML. Blank lines or extra
    indentation inside a multi-line HTML fragment can therefore end the raw
    HTML block and turn the rest into an indented code block (leaking tags as
    text). Collapsing each line and dropping blank lines keeps the fragment a
    single raw HTML block, even when it is embedded inside another block.
    """
    return " ".join(line.strip() for line in str(markup or "").splitlines() if line.strip())


def truncate_text(text: str | None, max_chars: int = 400) -> str:
    """Collapse whitespace and truncate text with an ellipsis."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "…"


def format_duration(seconds: float | int | None) -> str:
    """Format seconds as MM:SS."""
    total = max(0, int(seconds or 0))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def parse_json_response(text: str | None) -> dict[str, Any]:
    """Parse a JSON object from an LLM response (tolerates code fences / extra text)."""
    if not text or not isinstance(text, str):
        raise ValueError("Empty model response")

    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate)

    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("No JSON object found in response") from None
        data = json.loads(candidate[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("Model response is not a JSON object")
    return data


def pair_transcript_to_qa(messages: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """Convert a Beyond Presence conversation transcript into question/answer pairs.

    Messages are chronological dicts with ``sender`` ('ai' | 'user') and ``message``.
    Consecutive AI messages before a candidate reply are merged into one question,
    and consecutive candidate messages into one answer.
    """
    pairs: list[dict[str, str]] = []
    question_parts: list[str] = []
    answer_parts: list[str] = []

    def flush() -> None:
        nonlocal question_parts, answer_parts
        question = " ".join(p.strip() for p in question_parts if p and p.strip())
        answer = " ".join(p.strip() for p in answer_parts if p and p.strip())
        if question and answer:
            pairs.append({"question": question, "answer": answer})
        question_parts, answer_parts = [], []

    for item in messages or []:
        if not isinstance(item, dict):
            continue
        sender = str(item.get("sender") or item.get("role") or "").strip().lower()
        text = str(item.get("message") or item.get("text") or item.get("content") or "").strip()
        if not text:
            continue
        if sender in ("ai", "assistant", "agent", "interviewer"):
            if question_parts and answer_parts:
                flush()
            question_parts.append(text)
        else:
            answer_parts.append(text)

    if question_parts and answer_parts:
        flush()

    return pairs


def format_transcript(messages: list[dict[str, Any]] | None) -> str:
    """Render a Beyond Presence transcript as readable text for evaluation."""
    lines: list[str] = []
    for item in messages or []:
        if not isinstance(item, dict):
            continue
        sender = str(item.get("sender") or item.get("role") or "").strip().lower()
        text = str(item.get("message") or item.get("text") or item.get("content") or "").strip()
        if not text:
            continue
        speaker = "Interviewer" if sender in ("ai", "assistant", "agent", "interviewer") else "Candidate"
        lines.append(f"{speaker}: {text}")
    return "\n".join(lines)


def load_asset_text(filename: str) -> str:
    """Return the text contents of an asset (e.g. SVG) or an empty string."""
    path = ASSETS_DIR / filename
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def strip_leading_question_number(question: str) -> str:
    """Remove numbering like '1.' or 'Q1:' that LLMs sometimes prepend to questions."""
    cleaned = (question or "").strip()
    cleaned = re.sub(r"^(?:Q\s*\d+\s*[\.\):\-]?\s*|\d+\s*[\.\)]\s*)", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def elapsed_seconds() -> int:
    """Seconds elapsed since the interview started (0 when not started)."""
    started = st.session_state.get("interview_started_at")
    if not started:
        return 0
    ended = st.session_state.get("interview_ended_at")
    return max(0, int((ended or time.time()) - started))
