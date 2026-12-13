"""Thread-safe HTTP bridge from Backend Flask (8000) to FastAPI AI Service (8001).

Uses stdlib ``urllib.request`` so Backend needs zero extra pip dependencies.
Always fails safe: network errors, timeouts, 401/429/503 return ``(False, meta, code)``
so Manager screens gracefully degrade to SQL/rule fallbacks instead of HTTP 500.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from flask import current_app

logger = logging.getLogger(__name__)

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, Any]] = {}
_CIRCUIT_OPEN_UNTIL: dict[str, float] = {}
_CIRCUIT_COOLDOWN_SECONDS = 3.0
_OFFLINE_REASON = "Dịch vụ phân tích dự báo hiện tạm thời không phản hồi; hệ thống đang sử dụng số liệu vận hành nội bộ."


def invalidate_ai_cache(prefix: str = "") -> None:
    """Clear cached AI responses and reset circuit breaker state."""
    with _CACHE_LOCK:
        if not prefix:
            _CACHE.clear()
            _CIRCUIT_OPEN_UNTIL.clear()
            return
        stale = [k for k in _CACHE if k.startswith(prefix)]
        for k in stale:
            _CACHE.pop(k, None)


class AiClient:
    """Service-to-service client sending X-API-Key and X-Internal-Caller headers."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float | None = None,
        cache_ttl: int | None = None,
    ) -> None:
        cfg = current_app.config if current_app else {}
        self.base_url = (base_url if base_url is not None else cfg.get("AI_BASE_URL", "http://127.0.0.1:8001")).rstrip("/")
        self.api_key = (api_key if api_key is not None else cfg.get("AI_API_KEY", "")).strip()
        self.timeout = float(timeout if timeout is not None else cfg.get("AI_TIMEOUT_SECONDS", 10.0))
        self.cache_ttl = int(cache_ttl if cache_ttl is not None else cfg.get("AI_CACHE_TTL_SECONDS", 60))

    @property
    def configured(self) -> bool:
        return bool(self.base_url and len(self.api_key) >= 32)

    def _headers(self, *, include_auth: bool = True, is_json: bool = False) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Internal-Caller": "neko-backend",
        }
        if include_auth and self.api_key:
            headers["X-API-Key"] = self.api_key
        if is_json:
            headers["Content-Type"] = "application/json"
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        include_auth: bool = True,
        timeout: float | None = None,
        _retry: bool = False,
    ) -> tuple[bool, dict[str, Any], int]:
        """Execute an HTTP call to FastAPI AI and return ``(ok, data, http_status)``."""
        if include_auth and not self.configured:
            return False, {
                "available": False,
                "reason": "Dịch vụ phân tích dự báo chưa được cấu hình kết nối; hệ thống đang dùng số liệu nội bộ.",
            }, 503

        now_mono = time.monotonic()
        with _CACHE_LOCK:
            open_until = _CIRCUIT_OPEN_UNTIL.get(self.base_url, 0.0)
        if open_until > now_mono:
            return False, {"available": False, "reason": _OFFLINE_REASON}, 503

        rel = path if path.startswith("/api/") else f"/api/v1/{path.lstrip('/')}"
        url = f"{self.base_url}{rel}"
        if params:
            clean_params = {k: v for k, v in params.items() if v is not None}
            if clean_params:
                url = f"{url}?{urllib.parse.urlencode(clean_params)}"

        raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            url,
            data=raw_body,
            headers=self._headers(include_auth=include_auth, is_json=payload is not None),
            method=method.upper(),
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                text = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(text) if text else {}
                with _CACHE_LOCK:
                    _CIRCUIT_OPEN_UNTIL.pop(self.base_url, None)
                return True, parsed if isinstance(parsed, dict) else {"data": parsed}, int(resp.status)
        except urllib.error.HTTPError as exc:
            if method.upper() == 'GET' and exc.code in (429, 502, 503, 504) and not _retry:
                exc.close()
                time.sleep(0.2)
                return self.request(method, path, params=params, payload=payload,
                                    include_auth=include_auth, timeout=timeout, _retry=True)
            body_text = ""
            try:
                body_text = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            detail = "Dịch vụ phân tích dự báo tạm thời không sẵn sàng."
            if body_text:
                try:
                    err_json = json.loads(body_text)
                    detail = str(err_json.get("detail") or err_json.get("message") or detail)
                except ValueError:
                    pass
            logger.warning("AI HTTP %s on %s: %s", exc.code, rel, detail)
            return False, {"available": False, "reason": detail, "http_status": int(exc.code)}, int(exc.code)
        except Exception as exc:
            if method.upper() == 'GET' and isinstance(exc, (OSError, urllib.error.URLError)) and not _retry:
                time.sleep(0.2)
                return self.request(method, path, params=params, payload=payload,
                                    include_auth=include_auth, timeout=timeout, _retry=True)
            logger.warning("AI connection error on %s: %s (circuit opened %ss)", rel, type(exc).__name__, int(_CIRCUIT_COOLDOWN_SECONDS))
            with _CACHE_LOCK:
                _CIRCUIT_OPEN_UNTIL[self.base_url] = time.monotonic() + _CIRCUIT_COOLDOWN_SECONDS
            return False, {
                "available": False,
                "reason": _OFFLINE_REASON,
            }, 503

    def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        use_cache: bool = True,
        ttl: int | None = None,
        include_auth: bool = True,
    ) -> tuple[bool, dict[str, Any], int]:
        cache_key = ""
        effective_ttl = self.cache_ttl if ttl is None else ttl
        if use_cache and effective_ttl > 0:
            qs = urllib.parse.urlencode(sorted((k, str(v)) for k, v in (params or {}).items() if v is not None))
            cache_key = f"GET:{path}?{qs}"
            now = time.monotonic()
            with _CACHE_LOCK:
                hit = _CACHE.get(cache_key)
                if hit and hit[0] > now:
                    return True, hit[1], 200

        ok, data, status = self.request("GET", path, params=params, include_auth=include_auth)
        if ok and cache_key:
            with _CACHE_LOCK:
                _CACHE[cache_key] = (time.monotonic() + effective_ttl, data)
        return ok, data, status

    def post(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        use_cache: bool = False,
        cache_key: str | None = None,
        ttl: int | None = None,
    ) -> tuple[bool, dict[str, Any], int]:
        effective_ttl = self.cache_ttl if ttl is None else ttl
        if use_cache and cache_key and effective_ttl > 0:
            now = time.monotonic()
            with _CACHE_LOCK:
                hit = _CACHE.get(cache_key)
                if hit and hit[0] > now:
                    return True, hit[1], 200

        ok, data, status = self.request("POST", path, payload=payload)
        if ok and use_cache and cache_key and effective_ttl > 0:
            with _CACHE_LOCK:
                _CACHE[cache_key] = (time.monotonic() + effective_ttl, data)
        return ok, data, status


def get_ai_client() -> AiClient:
    return AiClient()
