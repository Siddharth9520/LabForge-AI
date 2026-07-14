"""
config.py — LabForge AI
Centralised environment and application settings management.
All credentials are loaded exclusively from environment variables (/.env file).
Never hardcode secrets here.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests
from dotenv import load_dotenv

# ── Load .env from project root ──────────────────────────────────────────────
_ENV_PATH = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=False)

# ── Logging configuration ─────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("labforge.config")


# ── IAM token cache (module-level, shared across all settings instances) ──────

_IAM_TOKEN_ENDPOINT = "https://iam.cloud.ibm.com/identity/token"

# Cache: keyed by api_key to support multiple credentials in the same process.
# Value: {"access_token": str, "expires_at": float (Unix timestamp)}
_iam_token_cache: dict[str, dict[str, object]] = {}

# Refresh the token this many seconds before it actually expires to avoid
# using a token that expires mid-request.
_IAM_REFRESH_BUFFER_SECONDS = 60


def get_iam_access_token(api_key: str) -> str:
    """
    Exchange an IBM Cloud API key for an IAM access token.

    - On first call, POSTs to the IAM token endpoint and caches the result.
    - On subsequent calls, returns the cached token if it is still valid
      (with a 60-second early-refresh buffer).
    - Automatically refreshes when the cached token is expired or about to expire.

    Args:
        api_key: IBM Cloud API key (value of ORCHESTRATE_API_KEY env var).

    Returns:
        A valid IAM access_token string ready for use as a Bearer token.

    Raises:
        RuntimeError if the IAM token exchange fails.
    """
    cached = _iam_token_cache.get(api_key)
    now = time.time()

    if cached and now < (cached["expires_at"] - _IAM_REFRESH_BUFFER_SECONDS):  # type: ignore[operator]
        logger.debug("IAM token cache hit - expires in %.0fs", cached["expires_at"] - now)  # type: ignore[operator]
        return cached["access_token"]  # type: ignore[return-value]

    logger.info("Requesting new IAM access token from %s", _IAM_TOKEN_ENDPOINT)

    try:
        response = requests.post(
            _IAM_TOKEN_ENDPOINT,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                "apikey": api_key,
            },
            timeout=30,
        )
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"IAM token request failed: {exc}") from exc

    if response.status_code != 200:
        raise RuntimeError(
            f"IAM token exchange failed - HTTP {response.status_code}: {response.text[:300]}"
        )

    data = response.json()
    access_token: str = data["access_token"]
    # IBM IAM tokens include an "expiration" field (Unix timestamp).
    # Fall back to 60 minutes from now if the field is absent.
    expires_at: float = float(data.get("expiration", now + 3600))

    _iam_token_cache[api_key] = {
        "access_token": access_token,
        "expires_at": expires_at,
    }

    logger.info(
        "IAM access token acquired - expires at %.0f (in %.0fs)",
        expires_at,
        expires_at - now,
    )
    return access_token


# ── Settings dataclass ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class OrchestrateSettings:
    """IBM watsonx Orchestrate API configuration."""

    url: str
    api_key: str
    agent_id: str
    live_environment_id: str

    # HTTP client knobs
    request_timeout: int = 90          # seconds per individual attempt
    max_retries: int = 3               # total retry attempts on transient errors
    backoff_factor: float = 1.5        # exponential backoff multiplier
    retry_status_codes: tuple[int, ...] = field(
        default_factory=lambda: (429, 500, 502, 503, 504)
    )

    @property
    def chat_endpoint(self) -> str:
        """
        Fully-qualified chat completions endpoint targeting the LIVE agent.

        FIXED: previously missing the /orchestrate/{agent_id}/ path segment,
        which caused WXO-PROXY-14009E ("requested resource does not exist").
        """
        return (
            f"{self.url.rstrip('/')}/v1/orchestrate/{self.agent_id}/chat/completions"
        )

    @property
    def headers(self) -> dict[str, str]:
        """
        Standard HTTP headers for all Orchestrate API calls.

        The IBM Cloud API key is NOT sent directly as a Bearer token.
        Instead, it is exchanged for an IAM access token via get_iam_access_token(),
        which handles caching and automatic refresh on expiry.
        """
        access_token = get_iam_access_token(self.api_key)
        return {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }


@dataclass(frozen=True)
class AppSettings:
    """General Streamlit application settings."""

    app_name: str = "LabForge AI"
    # FIXED: em dash "—" replaced with a plain hyphen; the core PDF font
    # (helvetica) cannot render em dashes and was crashing PDF export.
    app_tagline: str = "AI Lab Manual & Experiment Generator - Engineering Mechanics"
    version: str = "1.0.0"
    problem_statement: str = "PS-11 - AI Lab Manual & Experiment Generator using RAG"
    page_icon: str = "🔬"
    layout: str = "wide"
    max_chat_history: int = 200        # max messages kept in session state


# ── Factory function ──────────────────────────────────────────────────────────

def get_orchestrate_settings() -> OrchestrateSettings:
    """
    Build OrchestrateSettings from environment variables.
    Raises RuntimeError if any required variable is missing.
    """
    required: dict[str, str] = {
        "ORCHESTRATE_URL": os.environ.get("ORCHESTRATE_URL", ""),
        "ORCHESTRATE_API_KEY": os.environ.get("ORCHESTRATE_API_KEY", ""),
        "AGENT_ID": os.environ.get("AGENT_ID", ""),
        "LIVE_ENVIRONMENT_ID": os.environ.get("LIVE_ENVIRONMENT_ID", ""),
    }

    missing = [k for k, v in required.items() if not v.strip()]
    if missing:
        raise RuntimeError(
            f"Missing required environment variables: {', '.join(missing)}. "
            "Copy .env.example to .env and fill in your credentials."
        )

    logger.info(
        "Orchestrate settings loaded - URL: %s | Agent ID: %s | Env: %s",
        required["ORCHESTRATE_URL"],
        required["AGENT_ID"],
        required["LIVE_ENVIRONMENT_ID"],
    )

    return OrchestrateSettings(
        url=required["ORCHESTRATE_URL"],
        api_key=required["ORCHESTRATE_API_KEY"],
        agent_id=required["AGENT_ID"],
        live_environment_id=required["LIVE_ENVIRONMENT_ID"],
    )


# Singleton app settings (no secrets, safe to import anywhere)
APP_SETTINGS = AppSettings()