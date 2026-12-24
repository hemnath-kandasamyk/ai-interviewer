"""Input validation helpers used across services and UI components."""
from __future__ import annotations

import re

# Control characters except newline / tab / carriage return
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ROLE_ALLOWED = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 &/().,+#\-']*$")

MAX_RESUME_BYTES_HARD_CAP = 25 * 1024 * 1024  # 25 MB absolute ceiling
MIN_ROLE_LENGTH = 2
MAX_ROLE_LENGTH = 80


def sanitize_text(text: str | None) -> str:
    """Remove control characters that can break prompts or HTML output."""
    if not text:
        return ""
    return _CONTROL_CHARS.sub(" ", str(text))


def validate_resume_file(filename: str | None, data: bytes | None, max_mb: int = 5) -> tuple[bool, str]:
    """Validate an uploaded resume before parsing.

    Returns ``(is_valid, error_message)``.
    """
    if not filename:
        return False, "No file was selected. Please upload your resume as a PDF."

    if not filename.lower().endswith(".pdf"):
        return False, "Only PDF resumes are accepted. Please upload a .pdf file."

    if data is None or len(data) == 0:
        return False, "The uploaded file is empty. Please upload a valid PDF resume."

    max_bytes = min(max_mb * 1024 * 1024, MAX_RESUME_BYTES_HARD_CAP)
    if len(data) > max_bytes:
        return False, f"The file is too large ({len(data) / (1024 * 1024):.1f} MB). Maximum allowed size is {max_mb} MB."

    # Every PDF starts with the %PDF- magic header (allow tiny leading whitespace/BOM).
    if b"%PDF-" not in data[:1024]:
        return False, "This file is not a valid PDF. Please upload a genuine PDF resume."

    return True, ""


def validate_role(role: str | None) -> tuple[bool, str]:
    """Validate the job role entered by the candidate."""
    cleaned = (role or "").strip()
    if not cleaned:
        return False, "Please enter or select a job role to continue."

    if len(cleaned) < MIN_ROLE_LENGTH:
        return False, "That role name is too short. Please enter a more descriptive job role."

    if len(cleaned) > MAX_ROLE_LENGTH:
        return False, f"Role name is too long. Keep it under {MAX_ROLE_LENGTH} characters."

    if not _ROLE_ALLOWED.match(cleaned):
        return False, "Role name contains unsupported characters. Use letters, numbers, spaces and simple punctuation."

    return True, ""


def clamp_score(value: object, low: int = 0, high: int = 100, default: int = 0) -> int:
    """Coerce a model-provided score into an integer within [low, high]."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return int(max(low, min(high, round(number))))


def validate_audio(audio_bytes: bytes | None) -> tuple[bool, str]:
    """Basic validation for recorded microphone audio."""
    if not audio_bytes:
        return False, "No audio was recorded. Record your answer or type it in the text box."

    if len(audio_bytes) < 512:
        return False, "The recording is too short to contain a spoken answer. Please try again."

    return True, ""
