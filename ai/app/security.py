"""API-key authentication and log redaction."""

from __future__ import annotations

import logging
import re
import secrets
import sys

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from sqlalchemy.engine import make_url

from app.config import get_settings


API_KEY_HEADER = "X-API-Key"
MIN_API_KEY_LENGTH = 32
PLACEHOLDER_PREFIXES = ("change-me", "changeme", "replace", "your-", "example")
# Liveness only: returns no business data and must work for container probes.
PUBLIC_PATHS = frozenset({"/api/v1/health"})
REDACTED = "***"


class ApiKeyConfigurationError(RuntimeError):
    """Raised when the configured API keys are missing or unsafe."""


# --------------------------------------------------------------------------- #
# Key configuration
# --------------------------------------------------------------------------- #
def parse_api_keys(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def validate_api_keys(keys: list[str]) -> list[str]:
    if not keys:
        raise ApiKeyConfigurationError("AI_API_KEY is not configured")
    for key in keys:
        if len(key) < MIN_API_KEY_LENGTH:
            raise ApiKeyConfigurationError(
                f"AI_API_KEY must be at least {MIN_API_KEY_LENGTH} characters"
            )
        if key.lower().startswith(PLACEHOLDER_PREFIXES):
            raise ApiKeyConfigurationError("AI_API_KEY is still a placeholder value")
    return keys


def configured_api_keys() -> list[str]:
    """Validated keys from settings; raises ApiKeyConfigurationError when unsafe."""
    secret = get_settings().ai_api_key
    return validate_api_keys(parse_api_keys(secret.get_secret_value() if secret else None))


def key_matches(supplied: str, keys: list[str]) -> bool:
    """Constant-time comparison against every configured key (no early exit)."""
    candidate = supplied.encode("utf-8")
    results = [secrets.compare_digest(candidate, key.encode("utf-8")) for key in keys]
    return any(results)


api_key_scheme = APIKeyHeader(
    name=API_KEY_HEADER,
    auto_error=False,
    description="Shared secret issued to the backend service.",
)


def require_api_key(
    request: Request, supplied: str | None = Depends(api_key_scheme)
) -> None:
    """Global dependency: every route needs a valid key unless listed as public."""
    if request.url.path in PUBLIC_PATHS:
        return
    try:
        keys = configured_api_keys()
    except ApiKeyConfigurationError:
        # Fail closed. Same answer whatever key was sent, so nothing leaks.
        raise HTTPException(
            status_code=503, detail="API key authentication is not configured"
        ) from None
    if not supplied or not key_matches(supplied, keys):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )


# --------------------------------------------------------------------------- #
# Log redaction
# --------------------------------------------------------------------------- #
_URL_CREDENTIALS = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.\-]*://)(?P<user>[^:/\s@]*):(?P<pw>[^@\s/]+)@")
_KEY_VALUE = re.compile(
    r"(?i)\b(?P<name>password|passwd|pwd|secret|token|api[_-]?key|x-api-key)"
    r"(?P<sep>\s*[=:]\s*)(?P<value>[^\s;&,]+)"
)


def build_redactor(secret_values: list[str] | None = None):
    """Return ``redact(text)`` masking URL credentials, key=value secrets and
    any exact secret value (API keys, database password)."""
    literals = sorted(
        {value for value in (secret_values or []) if value and len(value) >= 4},
        key=len,
        reverse=True,
    )

    def redact(text: str) -> str:
        text = _URL_CREDENTIALS.sub(
            lambda m: f"{m['scheme']}{m['user']}:{REDACTED}@", text
        )
        text = _KEY_VALUE.sub(lambda m: f"{m['name']}{m['sep']}{REDACTED}", text)
        for literal in literals:
            text = text.replace(literal, REDACTED)
        return text

    return redact


class RedactingFormatter(logging.Formatter):
    """Wraps another formatter and redacts the final text, tracebacks included."""

    def __init__(self, redact, inner: logging.Formatter | None = None) -> None:
        inner = inner or logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"
        )
        super().__init__()
        self._redact = redact
        self._inner = inner

    def format(self, record: logging.LogRecord) -> str:
        return self._redact(self._inner.format(record))


def collect_secret_values() -> list[str]:
    """Every secret the process knows, for exact-match redaction."""
    settings = get_settings()
    values: list[str] = []
    if settings.ai_api_key is not None:
        values.extend(parse_api_keys(settings.ai_api_key.get_secret_value()))
    if settings.database_url is not None:
        raw = settings.database_url.get_secret_value()
        try:
            password = make_url(raw).password
        except Exception:  # noqa: BLE001 - malformed URL: nothing to extract
            password = None
        if password:
            values.append(password)
    return values


def configure_logging(level: str = "INFO", secret_values: list[str] | None = None) -> None:
    """Install redacting formatters on the root and uvicorn handlers (idempotent)."""
    redact = build_redactor(secret_values if secret_values is not None else collect_secret_values())
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        root.addHandler(logging.StreamHandler(sys.stderr))
    loggers = [root] + [
        logging.getLogger(name) for name in ("uvicorn", "uvicorn.error", "uvicorn.access")
    ]
    for logger in loggers:
        for handler in logger.handlers:
            current = handler.formatter
            inner = current._inner if isinstance(current, RedactingFormatter) else current
            handler.setFormatter(RedactingFormatter(redact, inner))
    # Never log request headers or bodies from third-party debug output.
    for noisy in ("httpx", "httpcore", "sqlalchemy.engine"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
