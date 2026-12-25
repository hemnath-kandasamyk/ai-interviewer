"""Beyond Presence API integration - the virtual AI avatar interviewer.

Uses the Beyond Presence REST API (https://docs.bey.dev) to create a disposable
Managed Agent whose system prompt contains the Groq-generated personalised
interview plan, embeds it in the interview room, and afterwards retrieves the
conversation transcript for Groq-powered evaluation.

The API key is only ever used server-side (in this Streamlit backend module) and
is never sent to the browser - the iframe only receives the public agent ID.
"""
from __future__ import annotations

import re
from typing import Any

import requests

from utils.helpers import get_settings, truncate_text


class BeyondServiceError(Exception):
    """Raised when the Beyond Presence API is unavailable or returns an error."""


def _headers() -> dict[str, str]:
    settings = get_settings()
    if not settings.beyond_api_key:
        raise BeyondServiceError(
            "BEYOND_API_KEY is not configured. Add your Beyond Presence API key to the .env file to enable the live avatar."
        )
    return {
        "x-api-key": settings.beyond_api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def is_configured() -> bool:
    return bool(get_settings().beyond_api_key)


def _request(method: str, path: str, *, json_body: dict[str, Any] | None = None, params: dict[str, Any] | None = None, timeout: int = 30) -> Any:
    settings = get_settings()
    url = f"{settings.beyond_base_url}{path}"
    try:
        response = requests.request(method, url, headers=_headers(), json=json_body, params=params, timeout=timeout)
    except requests.exceptions.Timeout as exc:
        raise BeyondServiceError("Beyond Presence API timed out. Please check your connection and try again.") from exc
    except requests.exceptions.RequestException as exc:
        raise BeyondServiceError("Could not reach the Beyond Presence API. Check your internet connection and try again.") from exc

    if response.status_code in (200, 201, 202, 204):
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return None

    detail = ""
    try:
        payload = response.json()
        detail = payload.get("detail", "") if isinstance(payload, dict) else ""
        if not isinstance(detail, str):
            detail = str(detail)
    except ValueError:
        detail = truncate_text(response.text, 160)

    status = response.status_code
    if status == 401:
        message = "Beyond Presence rejected the API key. Check BEYOND_API_KEY in your .env file."
    elif status == 402:
        message = f"Beyond Presence: {detail or 'your plan usage limit has been reached or the feature requires an upgrade.'}"
    elif status == 403:
        message = "Beyond Presence: you do not have permission to access this resource."
    elif status == 404:
        message = f"Beyond Presence resource not found: {detail or 'please check the configuration.'}"
    elif status == 422:
        message = f"Beyond Presence rejected the request: {truncate_text(detail or 'invalid parameters.', 200)}"
    elif status == 429:
        message = "Beyond Presence concurrency limit reached. Close other avatar sessions or try again shortly."
    elif status >= 500:
        message = "Beyond Presence is temporarily unavailable. Please try again in a moment."
    else:
        message = f"Beyond Presence API error ({status}): {truncate_text(detail, 200)}"
    raise BeyondServiceError(message)


# ---------------------------------------------------------------------------
# Avatars & agents
# ---------------------------------------------------------------------------
def list_avatars(limit: int = 50) -> list[dict[str, Any]]:
    data = _request("GET", "/v1/avatars", params={"limit": limit})
    if isinstance(data, dict):
        items = data.get("data", [])
        return [a for a in items if isinstance(a, dict)]
    if isinstance(data, list):
        return [a for a in data if isinstance(a, dict)]
    return []


def resolve_avatar_id() -> str:
    """Use BEYOND_AVATAR_ID if set, otherwise pick the first available avatar."""
    settings = get_settings()
    if settings.beyond_avatar_id:
        return settings.beyond_avatar_id
    avatars = list_avatars()
    available = [a for a in avatars if a.get("status") in (None, "available")] or avatars
    if not available:
        raise BeyondServiceError(
            "No avatars are available on this Beyond Presence account. Create one in Beyond Studio "
            "or set BEYOND_AVATAR_ID in your .env file."
        )
    avatar_id = str(available[0].get("id") or "").strip()
    if not avatar_id:
        raise BeyondServiceError("Could not determine an avatar ID from your Beyond Presence account.")
    return avatar_id


def create_interview_agent(
    *,
    system_prompt: str,
    greeting: str,
    max_session_minutes: int = 20,
    language: str = "en",
) -> dict[str, str]:
    """Create a single-use Beyond Presence Managed Agent for this interview.

    Returns ``{"id": agent_id, "embed_url": "https://bey.chat/<agent_id>"}``.
    """
    avatar_id = resolve_avatar_id()
    payload = {
        "name": "Aria - AI Interviewer",
        "avatar_id": avatar_id,
        "system_prompt": (system_prompt or "")[:9900],
        "greeting": truncate_text(greeting, 900),
        "max_session_length_minutes": max(5, min(90, int(max_session_minutes))),
        "language": (language or "en").strip() or "en",
    }
    data = _request("POST", "/v1/agents", json_body=payload, timeout=45)
    if not isinstance(data, dict) or not data.get("id"):
        raise BeyondServiceError("Beyond Presence did not return an agent ID. Please try again.")
    agent_id = str(data["id"])
    return {"id": agent_id, "embed_url": get_agent_embed_url(agent_id)}


def get_agent_embed_url(agent_id: str) -> str:
    safe_id = re.sub(r"[^A-Za-z0-9_\-]", "", agent_id or "")
    return f"https://bey.chat/{safe_id}"


def delete_agent(agent_id: str | None) -> bool:
    """Best-effort cleanup of a disposable agent."""
    if not agent_id:
        return False
    try:
        _request("DELETE", f"/v1/agents/{agent_id}", timeout=15)
        return True
    except BeyondServiceError:
        return False


# ---------------------------------------------------------------------------
# Conversations & transcripts
# ---------------------------------------------------------------------------
def list_conversations(limit: int = 50) -> list[dict[str, Any]]:
    data = _request("GET", "/v1/conversations", params={"limit": limit})
    if isinstance(data, dict):
        items = data.get("data", [])
        return [c for c in items if isinstance(c, dict)]
    if isinstance(data, list):
        return [c for c in data if isinstance(c, dict)]
    return []


def find_latest_conversation_for_agent(agent_id: str) -> dict[str, Any] | None:
    """Find the most recent conversation belonging to the given agent."""
    if not agent_id:
        return None
    for conversation in list_conversations(limit=50):
        if str(conversation.get("agent_id") or "") == str(agent_id):
            return conversation
    return None


def get_conversation_messages(conversation_id: str) -> list[dict[str, Any]]:
    data = _request("GET", f"/v1/conversations/{conversation_id}/messages")
    if isinstance(data, list):
        return [m for m in data if isinstance(m, dict)]
    if isinstance(data, dict):
        items = data.get("data") or data.get("messages") or []
        if isinstance(items, list):
            return [m for m in items if isinstance(m, dict)]
    return []


def fetch_interview_transcript(agent_id: str) -> tuple[str | None, list[dict[str, Any]]]:
    """Locate the conversation for an agent and return (conversation_id, messages)."""
    conversation = find_latest_conversation_for_agent(agent_id)
    if not conversation:
        return None, []
    conversation_id = str(conversation.get("id") or "")
    if not conversation_id:
        return None, []
    messages = get_conversation_messages(conversation_id)
    return conversation_id, messages
