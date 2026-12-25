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
# Application stages
# ---------------------------------------------------------------------------
STAGE_LANDING = "LANDING"
STAGE_UPLOAD_RESUME = "UPLOAD_RESUME"
STAGE_SELECT_ROLE = "SELECT_ROLE"
STAGE_INTERVIEW = "INTERVIEW"
STAGE_INTERVIEW_DONE = "INTERVIEW_DONE"
STAGE_GENERATE_RESULT = "GENERATE_RESULT"
STAGE_COMPLETED = "COMPLETED"

STAGES = [
    STAGE_LANDING,
    STAGE_UPLOAD_RESUME,
    STAGE_SELECT_ROLE,
    STAGE_INTERVIEW,
    STAGE_INTERVIEW_DONE,
    STAGE_GENERATE_RESULT,
    STAGE_COMPLETED,
]

STAGE_LABELS = {
    STAGE_LANDING: "Welcome",
    STAGE_UPLOAD_RESUME: "Resume Upload",
    STAGE_SELECT_ROLE: "Role Selection",
    STAGE_INTERVIEW: "AI Interview",
    STAGE_INTERVIEW_DONE: "Interview Complete",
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

# ---------------------------------------------------------------------------
# Role catalogue & interview configuration
# ---------------------------------------------------------------------------
DEFAULT_ROLE = "Software Engineer"

ROLE_OPTIONS = [
    "Python Developer",
    "Java Developer",
    "Full Stack Developer",
    "Frontend Developer",
    "Backend Developer",
    "Data Analyst",
    "Data Scientist",
    "Machine Learning Engineer",
    "AI Engineer",
    "Software Engineer",
    "DevOps Engineer",
    "Database Developer",
]

# Short descriptions + Material Symbols icon names for the role cards.
ROLE_CATALOG: dict[str, dict[str, str]] = {
    "Python Developer": {"icon": "code", "blurb": "Python, APIs, automation and backend services."},
    "Java Developer": {"icon": "coffee", "blurb": "JVM, Spring, object-oriented services and systems."},
    "Full Stack Developer": {"icon": "layers", "blurb": "Frontend, APIs, databases and end-to-end delivery."},
    "Frontend Developer": {"icon": "web", "blurb": "React, UI engineering, accessibility and performance."},
    "Backend Developer": {"icon": "dns", "blurb": "APIs, databases, scalability and system design."},
    "Data Analyst": {"icon": "query_stats", "blurb": "SQL, dashboards, statistics and business insights."},
    "Data Scientist": {"icon": "science", "blurb": "Statistics, experimentation, ML and data storytelling."},
    "Machine Learning Engineer": {"icon": "model_training", "blurb": "ML pipelines, model training, evaluation and MLOps."},
    "AI Engineer": {"icon": "smart_toy", "blurb": "LLM applications, RAG, agents and AI integration."},
    "Software Engineer": {"icon": "terminal", "blurb": "Algorithms, system design, debugging and clean code."},
    "DevOps Engineer": {"icon": "cloud", "blurb": "CI/CD, cloud infrastructure, containers and reliability."},
    "Database Developer": {"icon": "storage", "blurb": "SQL, schema design, indexing, tuning and data integrity."},
}

INTERVIEW_TYPES = ["Technical", "HR", "Behavioral", "Mixed"]
DIFFICULTY_LEVELS = ["Beginner", "Intermediate", "Advanced"]
LANGUAGE_OPTIONS = ["English", "Tamil"]
LANGUAGE_CODES = {"English": "en", "Tamil": "ta"}

DEFAULT_INTERVIEW_TYPE = "Mixed"
DEFAULT_DIFFICULTY = "Intermediate"
DEFAULT_LANGUAGE = "English"

QUESTION_COUNT_OPTIONS = [5, 10, 15]
DURATION_OPTIONS = [10, 20, 30, 45]

# Streamlit widget keys that mirror the interview_config dict.
CONFIG_WIDGET_KEYS: dict[str, str] = {
    "config_type": "interview_type",
    "config_difficulty": "difficulty",
    "config_count": "num_questions",
    "config_duration": "duration_minutes",
    "config_language": "language",
}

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


def role_slug(role: str) -> str:
    """Stable slug used for role-card widget keys and CSS classes."""
    return re.sub(r"[^a-z0-9]+", "_", (role or "role").strip().lower()).strip("_") or "role"


def role_meta(role: str | None) -> dict[str, str]:
    """Return the icon/blurb metadata for a role (generic values for custom roles)."""
    if role and role in ROLE_CATALOG:
        return ROLE_CATALOG[role]
    return {"icon": "work", "blurb": "Custom role — questions tailored to this position."}


def question_count_options(settings: Settings | None = None) -> list[int]:
    """Allowed question counts, always including the configured environment default."""
    settings = settings or get_settings()
    options = list(QUESTION_COUNT_OPTIONS)
    if settings.question_limit not in options:
        options.append(settings.question_limit)
    return sorted(options)


def duration_options(settings: Settings | None = None) -> list[int]:
    """Allowed interview durations, always including the configured environment default."""
    settings = settings or get_settings()
    options = list(DURATION_OPTIONS)
    if settings.max_duration_minutes not in options:
        options.append(settings.max_duration_minutes)
    return sorted(options)


def default_interview_config(settings: Settings | None = None) -> dict[str, Any]:
    """Original default interview configuration (also used by Reset to Defaults)."""
    settings = settings or get_settings()
    return {
        "job_role": DEFAULT_ROLE,
        "interview_type": DEFAULT_INTERVIEW_TYPE,
        "difficulty": DEFAULT_DIFFICULTY,
        "num_questions": settings.question_limit,
        "duration_minutes": settings.max_duration_minutes,
        "language": DEFAULT_LANGUAGE,
    }


def normalize_interview_config(config: dict[str, Any] | None, settings: Settings | None = None) -> dict[str, Any]:
    """Merge a stored config with defaults and coerce every value into a valid option."""
    settings = settings or get_settings()
    defaults = default_interview_config(settings)
    raw = config if isinstance(config, dict) else {}

    interview_type = raw.get("interview_type")
    if interview_type not in INTERVIEW_TYPES:
        interview_type = defaults["interview_type"]

    difficulty = raw.get("difficulty")
    if difficulty not in DIFFICULTY_LEVELS:
        difficulty = defaults["difficulty"]

    language = raw.get("language")
    if language not in LANGUAGE_OPTIONS:
        language = defaults["language"]

    count_options = question_count_options(settings)
    try:
        num_questions = int(raw.get("num_questions", defaults["num_questions"]))
    except (TypeError, ValueError):
        num_questions = defaults["num_questions"]
    if num_questions not in count_options:
        num_questions = defaults["num_questions"]

    duration_values = duration_options(settings)
    try:
        duration_minutes = int(raw.get("duration_minutes", defaults["duration_minutes"]))
    except (TypeError, ValueError):
        duration_minutes = defaults["duration_minutes"]
    if duration_minutes not in duration_values:
        duration_minutes = defaults["duration_minutes"]

    job_role = str(raw.get("job_role") or "").strip() or defaults["job_role"]

    return {
        "job_role": job_role,
        "interview_type": interview_type,
        "difficulty": difficulty,
        "num_questions": num_questions,
        "duration_minutes": duration_minutes,
        "language": language,
    }


def language_code(language: str | None) -> str:
    """Map a configured language label to its ISO-639-1 code."""
    return LANGUAGE_CODES.get(language or DEFAULT_LANGUAGE, "en")


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
_SESSION_DEFAULTS: dict[str, Any] = {
    # Navigation
    "stage": STAGE_LANDING,
    # Stage 1: resume
    "resume_data": None,
    "resume_text": None,
    "resume_file_hash": None,
    "resume_file_info": None,
    "resume_preview_png": None,
    "resume_upload_nonce": 0,
    "resume_analysis_error": None,
    "resume_demo_mode": False,
    # Stage 2: role + interview configuration
    "selected_role": DEFAULT_ROLE,
    "interview_config": None,
    "role_error": None,
    "config_notice": None,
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
    # Room controls
    "mic_muted": False,
    "camera_on": True,
    "captions_on": False,
    # Beyond Presence avatar state
    "avatar_agent_id": None,
    "avatar_embed_url": None,
    "avatar_error": None,
    "avatar_conversation_id": None,
    # Stage 4: completion + result
    "final_report": None,
    "final_report_error": None,
    "report_demo_mode": False,
    "report_generation_started": False,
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
    "report_generation_started",
    "mic_muted",
    "camera_on",
    "captions_on",
]


def init_session_state() -> None:
    """Populate all required session-state variables with defaults."""
    settings = get_settings()
    for key, value in _SESSION_DEFAULTS.items():
        if key not in st.session_state:
            if isinstance(value, dict):
                st.session_state[key] = value.copy()
            elif isinstance(value, list):
                st.session_state[key] = value.copy()
            else:
                st.session_state[key] = value

    if not isinstance(st.session_state.get("interview_config"), dict):
        st.session_state["interview_config"] = default_interview_config(settings)
    else:
        st.session_state["interview_config"] = normalize_interview_config(st.session_state["interview_config"], settings)

    # Widget keys mirror the config so segmented controls start on the defaults.
    for widget_key, field in CONFIG_WIDGET_KEYS.items():
        if widget_key not in st.session_state:
            st.session_state[widget_key] = st.session_state["interview_config"][field]


def get_interview_config() -> dict[str, Any]:
    """Return the current normalized interview configuration from session state."""
    settings = get_settings()
    config = normalize_interview_config(st.session_state.get("interview_config"), settings)
    role = st.session_state.get("selected_role")
    if role:
        config["job_role"] = str(role).strip()
    return config


def sync_config_from_widgets() -> dict[str, Any]:
    """Copy the configuration widgets into ``interview_config`` and return it."""
    settings = get_settings()
    current = normalize_interview_config(st.session_state.get("interview_config"), settings)
    raw: dict[str, Any] = dict(current)
    for widget_key, field in CONFIG_WIDGET_KEYS.items():
        value = st.session_state.get(widget_key)
        if value is not None:
            raw[field] = value
    config = normalize_interview_config(raw, settings)
    role = st.session_state.get("selected_role")
    config["job_role"] = str(role).strip() if role else ""
    st.session_state["interview_config"] = config
    return config


def reset_interview_config() -> dict[str, Any]:
    """Restore every configuration value (including job role) to its original default.

    Only the interview configuration is touched — the uploaded resume stays intact.
    Designed to be used as a Streamlit ``on_click`` callback.
    """
    settings = get_settings()
    defaults = default_interview_config(settings)
    st.session_state["interview_config"] = defaults.copy()
    st.session_state["selected_role"] = defaults["job_role"]
    for widget_key, field in CONFIG_WIDGET_KEYS.items():
        st.session_state[widget_key] = defaults[field]
    # Clear role-entry UI state so it reflects the restored default role.
    if "custom_role_input" in st.session_state:
        st.session_state["custom_role_input"] = ""
    if "role_search" in st.session_state:
        st.session_state["role_search"] = ""
    st.session_state["role_error"] = None
    st.session_state["config_notice"] = True
    return defaults


def format_file_size(size_bytes: int | float | None) -> str:
    """Human-readable file size for uploaded resume metadata."""
    try:
        size = float(size_bytes or 0)
    except (TypeError, ValueError):
        size = 0.0
    if size < 1024:
        return f"{int(size)} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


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
