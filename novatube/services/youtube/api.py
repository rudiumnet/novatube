"""Low-level YouTube Data API v3 client: authentication, quota accounting, error mapping."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol

from novatube.app import config
from novatube.database.repository import QuotaRepository
from novatube.services.http import HttpClient
from novatube.services.youtube.errors import (
    ApiDisabledError, ApiError, AuthExpiredError, AuthRequiredError, ForbiddenError, InvalidKeyError,
    NotConfiguredError, NotFoundError, QuotaExceededError,
)

log = logging.getLogger(__name__)

# Documented quota costs (https://developers.google.com/youtube/v3/determine_quota_cost).
COSTS: dict[str, int] = {
    "search.list": 100,
    "videos.rate": 50,
    "subscriptions.insert": 50,
    "subscriptions.delete": 50,
    "playlistItems.insert": 50,
    "playlistItems.delete": 50,
    "playlists.insert": 50,
    "playlists.update": 50,
    "playlists.delete": 50,
}

_METHODS = {"list": "GET", "getRating": "GET", "insert": "POST", "rate": "POST", "delete": "DELETE", "update": "PUT"}
_SUB_PATHS = {"rate", "getRating"}


class TokenProvider(Protocol):
    def is_signed_in(self) -> bool: ...
    def get_access_token(self) -> str | None: ...
    def invalidate(self) -> None: ...


def _pacific_day() -> str:
    """Quota resets at midnight Pacific Time."""
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:  # tzdata missing: approximate with PST
        now = datetime.now(timezone.utc) - timedelta(hours=8)
    return now.strftime("%Y-%m-%d")


class QuotaTracker:
    """Local estimate of quota units spent today (Google doesn't expose live usage to clients)."""

    def __init__(self, repo: QuotaRepository | None, daily_limit: int = config.DEFAULT_DAILY_QUOTA):
        self._repo = repo
        self._lock = threading.Lock()
        self._memory: dict[str, int] = {}
        self.daily_limit = daily_limit
        self.listeners: list[Callable[[int], None]] = []

    def add(self, units: int) -> None:
        day = _pacific_day()
        with self._lock:
            if self._repo is not None:
                try:
                    self._repo.add(day, units)
                except Exception:
                    log.exception("Could not record quota usage")
            self._memory[day] = self._memory.get(day, 0) + units
        used = self.used_today()
        for listener in list(self.listeners):
            try:
                listener(used)
            except Exception:
                pass

    def used_today(self) -> int:
        day = _pacific_day()
        if self._repo is not None:
            try:
                return self._repo.get(day)
            except Exception:
                pass
        return self._memory.get(day, 0)


class YouTubeApi:
    def __init__(
        self,
        http: HttpClient,
        api_key: Callable[[], str | None],
        tokens: TokenProvider | None,
        quota: QuotaTracker,
        base_url: str = config.YOUTUBE_API_BASE,
    ):
        self.http = http
        self._api_key = api_key
        self.tokens = tokens
        self.quota = quota
        self.base_url = base_url.rstrip("/")

    # ------------------------------------------------------------------ public
    def has_credentials(self) -> bool:
        return bool(self._api_key()) or bool(self.tokens and self.tokens.is_signed_in())

    def call(self, op: str, params: dict[str, Any] | None = None, *, body: dict | None = None,
             auth: str = "auto") -> dict[str, Any]:
        """Perform an API operation such as ``"videos.list"`` or ``"subscriptions.insert"``.

        ``auth``: "auto" uses the API key when present (falling back to OAuth), "required"
        always uses the signed-in account, "key" insists on the API key.
        """
        resource, _, verb = op.partition(".")
        method = _METHODS.get(verb, "GET")
        path = f"{resource}/{verb}" if verb in _SUB_PATHS else resource
        url = f"{self.base_url}/{path}"
        query = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        cost = COSTS.get(op, 1)

        for attempt in (1, 2):
            headers = {"Accept": "application/json"}
            use_token = self._use_token(auth)
            if use_token:
                token = self.tokens.get_access_token() if self.tokens else None
                if not token:
                    raise AuthRequiredError()
                headers["Authorization"] = f"Bearer {token}"
                query.pop("key", None)
            else:
                key = self._api_key()
                if not key:
                    raise NotConfiguredError()
                query["key"] = key
            response = self.http.request(method, url, params=query, json=body, headers=headers)
            self.quota.add(cost)
            if response.status_code == 401 and use_token and attempt == 1 and self.tokens:
                self.tokens.invalidate()
                continue
            return self._handle(response, op)
        raise AuthExpiredError()

    # ------------------------------------------------------------------ internals
    def _use_token(self, auth: str) -> bool:
        signed_in = bool(self.tokens and self.tokens.is_signed_in())
        if auth == "required":
            if not signed_in:
                raise AuthRequiredError()
            return True
        if auth == "key":
            return False
        return not self._api_key() and signed_in

    @staticmethod
    def _handle(response, op: str) -> dict[str, Any]:
        status = response.status_code
        if status == 204 or (200 <= status < 300 and not response.content):
            return {}
        try:
            data = response.json()
        except ValueError:
            data = {}
        if 200 <= status < 300:
            return data
        error = (data or {}).get("error") or {}
        errors = error.get("errors") or [{}]
        reason = (errors[0] or {}).get("reason", "") or error.get("status", "")
        message = error.get("message", "") or f"HTTP {status}"
        log.warning("YouTube API %s failed: %s %s (%s)", op, status, reason, message)
        if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"):
            raise QuotaExceededError(reason=reason, status=status)
        if reason in ("keyInvalid", "keyExpired") or "API key not valid" in message or "API key expired" in message:
            raise InvalidKeyError(reason=reason, status=status)
        if reason in ("accessNotConfigured", "SERVICE_DISABLED") or "has not been used in project" in message:
            raise ApiDisabledError(reason=reason, status=status)
        if status == 401:
            raise AuthExpiredError(reason=reason, status=status)
        if status == 404 or reason.endswith("NotFound"):
            raise NotFoundError(message, reason=reason, status=status)
        if status == 403:
            raise ForbiddenError(message, reason=reason, status=status)
        raise ApiError(message, reason=reason, status=status)
