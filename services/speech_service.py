"""Speech processing: Groq Whisper speech-to-text and Groq Orpheus text-to-speech.

The candidate's recorded microphone audio (from ``st.audio_input``) is sent to
Groq Whisper for transcription. Interviewer questions are voiced with Groq TTS
(Orpheus) when available; the UI falls back to the browser's speech synthesis
when TTS is unavailable (for example in offline demo mode or before the TTS
model terms are accepted in the Groq console).
"""
from __future__ import annotations

import re
import time

from services.groq_service import _get_client, _map_groq_error
from utils.helpers import get_settings, truncate_text


class SpeechToTextError(Exception):
    """Raised when recorded audio cannot be transcribed."""


# When Groq rejects TTS for a configuration reason (for example the Orpheus
# terms not being accepted yet) retrying for every question only adds latency.
# Pause TTS attempts for a while so the browser-speech fallback is instant.
_TTS_COOLDOWN_SECONDS = 900
_tts_retry_after: float = 0.0
_tts_block_reason: str = ""


def reset_tts_cache() -> None:
    """Clear the TTS failure cooldown (used by tests or after accepting model terms)."""
    global _tts_retry_after, _tts_block_reason
    _tts_retry_after = 0.0
    _tts_block_reason = ""


def tts_fallback_reason() -> str:
    """Short reason why TTS is currently skipped (empty string when not blocked)."""
    if _tts_retry_after and time.time() < _tts_retry_after:
        return _tts_block_reason or "Groq TTS is temporarily unavailable."
    return ""


def transcribe_audio(audio_bytes: bytes, filename: str = "answer.wav", language: str | None = None) -> str:
    """Transcribe recorded candidate audio to text using Groq Whisper."""
    if not audio_bytes:
        raise SpeechToTextError("No audio was recorded. Please record your answer or type it instead.")

    settings = get_settings()
    if not settings.groq_api_key:
        raise SpeechToTextError(
            "Speech-to-text needs a Groq API key. Add GROQ_API_KEY to your .env file, or type your answer instead."
        )

    # Groq Whisper expects a filename with a supported extension
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename or "answer.wav")
    if "." not in safe_name:
        safe_name += ".wav"

    client = _get_client(settings)
    try:
        kwargs = {
            "file": (safe_name, audio_bytes),
            "model": settings.groq_stt_model,
            "response_format": "json",
            "temperature": 0.0,
        }
        language_code = (language or settings.stt_language or "").strip()
        if language_code:
            kwargs["language"] = language_code
        transcription = client.audio.transcriptions.create(**kwargs)
    except Exception as exc:
        mapped = _map_groq_error(exc)
        raise SpeechToTextError(str(mapped)) from exc

    text = getattr(transcription, "text", None)
    if text is None and isinstance(transcription, dict):
        text = transcription.get("text")
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    return cleaned


def synthesize_speech(text: str) -> bytes | None:
    """Generate interviewer speech audio (WAV bytes) with Groq Orpheus TTS.

    Returns ``None`` when TTS is unavailable or fails - the UI then falls back
    to browser speech synthesis or on-screen text. Never raises.
    """
    settings = get_settings()
    if not settings.groq_api_key or not (text or "").strip():
        return None
    if _tts_retry_after and time.time() < _tts_retry_after:
        return None

    spoken_text = truncate_text(text, 600)
    try:
        client = _get_client(settings)
        response = client.audio.speech.create(
            model=settings.groq_tts_model,
            voice=settings.groq_tts_voice,
            input=spoken_text,
            response_format="wav",
        )
        read = getattr(response, "read", None)
        if callable(read):
            audio = read()
        else:
            audio = getattr(response, "content", None)
        if isinstance(audio, (bytes, bytearray)) and len(audio) > 0:
            return bytes(audio)
    except Exception as exc:
        # TTS is a progressive enhancement: fall back silently to browser speech / text.
        _remember_tts_failure(exc)
        return None
    return None


def _remember_tts_failure(exc: Exception) -> None:
    """Cooldown only for configuration-type TTS errors (missing terms, bad model/voice, auth)."""
    global _tts_retry_after, _tts_block_reason
    status = getattr(exc, "status_code", None)
    message = str(exc).lower()
    config_error = (
        status in (400, 401, 403, 404)
        or "terms acceptance" in message
        or "model_terms_required" in message
        or "decommissioned" in message
        or "does not exist" in message
    )
    if not config_error:
        return
    if "terms acceptance" in message or "model_terms_required" in message:
        _tts_block_reason = (
            "Groq Orpheus TTS needs one-time model terms acceptance in the Groq console; "
            "using browser speech meanwhile."
        )
    else:
        _tts_block_reason = "Groq TTS is unavailable for the current model/voice settings; using browser speech."
    _tts_retry_after = time.time() + _TTS_COOLDOWN_SECONDS


def speech_available() -> bool:
    return bool(get_settings().groq_api_key)


__all__ = [
    "GroqServiceError",
    "SpeechToTextError",
    "reset_tts_cache",
    "speech_available",
    "synthesize_speech",
    "transcribe_audio",
    "tts_fallback_reason",
]
