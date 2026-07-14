"""
api.py — LabForge AI
IBM watsonx Orchestrate REST API client.

Responsibilities:
  • Send chat messages to the LIVE deployed Orchestrate agent.
  • Maintain thread_id across turns for multi-turn conversation context.
  • Bearer-token authentication from config.
  • Request timeout handling.
  • Retry with exponential backoff on transient HTTP errors.
  • Structured logging of every request and error.
  • Strict targeting of the LIVE environment (never the draft environment).
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from requests.exceptions import ConnectionError, ReadTimeout, Timeout
from urllib3.util.retry import Retry

from config import OrchestrateSettings, get_orchestrate_settings

logger = logging.getLogger("labforge.api")


# ── HTTP Session factory ──────────────────────────────────────────────────────

def _build_session(settings: OrchestrateSettings) -> requests.Session:
    """
    Create a requests.Session pre-configured with:
      - Retry adapter (handles network-level retries transparently).
      - Default headers with Bearer token.
    NOTE: HTTP-level retries (via urllib3) cover connection/read errors.
          Application-level retries in `chat()` cover non-2xx status codes
          that urllib3 does not automatically retry (e.g., 429, 500).
    """
    session = requests.Session()
    session.headers.update(settings.headers)

    retry_policy = Retry(
        total=settings.max_retries,
        backoff_factor=settings.backoff_factor,
        status_forcelist=list(settings.retry_status_codes),
        allowed_methods=["POST"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_policy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    return session


# ── Payload builder ───────────────────────────────────────────────────────────

def _build_payload(
    user_message: str,
    settings: OrchestrateSettings,
    thread_id: str,
    conversation_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Build the JSON body for the watsonx Orchestrate chat completions endpoint.

    The payload explicitly specifies:
      - agent_id          → targets our specific deployed agent
      - environment_id    → LIVE_ENVIRONMENT_ID (not draft)
      - thread_id         → preserves multi-turn context on the server side
      - messages          → full conversation history + current user turn
    """
    messages: list[dict[str, str]] = []

    if conversation_history:
        # Include prior turns so the agent has full context
        messages.extend(conversation_history)

    messages.append({"role": "user", "content": user_message})

    return {
        "agent_id": settings.agent_id,
        "environment_id": settings.live_environment_id,   # LIVE — never draft
        "thread_id": thread_id,
        "messages": messages,
        "stream": False,
    }


# ── Core chat function ────────────────────────────────────────────────────────

def chat(
    user_message: str,
    thread_id: str,
    conversation_history: list[dict[str, str]] | None = None,
    settings: OrchestrateSettings | None = None,
) -> dict[str, Any]:
    """
    Send a user message to the IBM watsonx Orchestrate agent and return
    the parsed response dictionary.

    Args:
        user_message:          The latest user input string.
        thread_id:             Session-scoped thread identifier for multi-turn context.
        conversation_history:  Previous messages in [{"role":…,"content":…}] format.
        settings:              OrchestrateSettings; loaded from env if None.

    Returns:
        A dict with keys:
          "assistant_message" (str)  — the agent's reply text
          "thread_id"         (str)  — updated/confirmed thread_id
          "raw_response"      (dict) — the full API JSON response

    Raises:
        OrchestrateAPIError on non-retryable failures.
        OrchestrateTimeoutError on timeout.
    """
    if settings is None:
        settings = get_orchestrate_settings()

    session = _build_session(settings)
    payload = _build_payload(user_message, settings, thread_id, conversation_history)

    logger.info(
        "→ Orchestrate request | thread_id=%s | agent=%s | env=%s | msg_length=%d",
        thread_id,
        settings.agent_id,
        settings.live_environment_id,
        len(user_message),
    )

    last_exception: Exception | None = None

    for attempt in range(1, settings.max_retries + 1):
        try:
            response = session.post(
                settings.chat_endpoint,
                json=payload,
                timeout=settings.request_timeout,
            )

            if response.status_code == 200:
                data: dict[str, Any] = response.json()
                assistant_text = _extract_assistant_text(data)
                logger.info(
                    "← Orchestrate response | thread_id=%s | attempt=%d | reply_length=%d",
                    thread_id,
                    attempt,
                    len(assistant_text),
                )
                return {
                    "assistant_message": assistant_text,
                    "thread_id": thread_id,
                    "raw_response": data,
                }

            # Retryable server-side errors
            if response.status_code in settings.retry_status_codes and attempt < settings.max_retries:
                wait = settings.backoff_factor ** attempt
                logger.warning(
                    "Retryable HTTP %d on attempt %d/%d — waiting %.1fs",
                    response.status_code,
                    attempt,
                    settings.max_retries,
                    wait,
                )
                time.sleep(wait)
                continue

            # Non-retryable HTTP error
            logger.error(
                "Orchestrate API error | status=%d | body=%s",
                response.status_code,
                response.text[:500],
            )
            raise OrchestrateAPIError(
                status_code=response.status_code,
                message=f"API returned HTTP {response.status_code}: {response.text[:300]}",
            )

        except (Timeout, ReadTimeout, ConnectionError) as exc:
            last_exception = exc
            wait = settings.backoff_factor ** attempt
            logger.warning(
                "Network error on attempt %d/%d (%s) — waiting %.1fs",
                attempt,
                settings.max_retries,
                type(exc).__name__,
                wait,
            )
            if attempt < settings.max_retries:
                time.sleep(wait)
            else:
                raise OrchestrateTimeoutError(
                    f"Request timed out after {settings.max_retries} attempts."
                ) from last_exception

    # Should not reach here, but guard anyway
    raise OrchestrateAPIError(
        status_code=0,
        message="All retry attempts exhausted without a successful response.",
    )


# ── Response parser ───────────────────────────────────────────────────────────

def _extract_assistant_text(response_data: dict[str, Any]) -> str:
    """
    Extract the assistant's reply text from the Orchestrate API response.
    Handles both OpenAI-compatible and Orchestrate-native response shapes.
    """
    try:
        # OpenAI-compatible shape: choices[0].message.content
        choices = response_data.get("choices") or []
        if choices:
            return choices[0]["message"]["content"]

        # Orchestrate native shape: output or response
        for key in ("output", "response", "answer", "text", "content"):
            if key in response_data:
                return str(response_data[key])

        # Fallback: stringify the whole response
        logger.warning("Unexpected response shape — returning raw JSON as string.")
        return str(response_data)

    except (KeyError, IndexError, TypeError) as exc:
        logger.error("Failed to parse assistant response: %s | data=%s", exc, response_data)
        raise OrchestrateAPIError(
            status_code=0,
            message=f"Could not parse agent response: {exc}",
        ) from exc


# ── Thread ID generator ───────────────────────────────────────────────────────

def new_thread_id() -> str:
    """Generate a fresh UUID4 string to use as a new conversation thread_id."""
    return str(uuid.uuid4())


# ── Custom exceptions ─────────────────────────────────────────────────────────

class OrchestrateAPIError(Exception):
    """Raised when the Orchestrate API returns a non-retryable error."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class OrchestrateTimeoutError(Exception):
    """Raised when all retry attempts are exhausted due to timeouts."""
