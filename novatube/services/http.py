"""Thread-safe HTTP client (one requests.Session per worker thread) with retries."""
from __future__ import annotations

import threading
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from novatube.app import config


class NetworkError(Exception):
    """The request could not reach the server (offline, DNS, timeout, TLS)."""


class HttpClient:
    def __init__(self, user_agent: str = config.USER_AGENT, timeout: tuple[float, float] = (6.0, 20.0)):
        self.user_agent = user_agent
        self.timeout = timeout
        self._local = threading.local()
        self.offline_hint = False  # last request failed at network level

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            retry = Retry(
                total=2, connect=2, read=1, backoff_factor=0.4,
                status_forcelist=(502, 503, 504), allowed_methods=frozenset({"GET"}),
                raise_on_status=False,
            )
            adapter = HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=retry)
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            session.headers["User-Agent"] = self.user_agent
            self._local.session = session
        return session

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        try:
            response = self._session().request(method, url, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            self.offline_hint = True
            raise NetworkError(str(exc)) from exc
        except requests.RequestException as exc:
            raise NetworkError(str(exc)) from exc
        self.offline_hint = False
        return response

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> requests.Response:
        return self.request("POST", url, **kwargs)

    def get_bytes(self, url: str, max_bytes: int = 8_000_000) -> bytes:
        response = self.get(url, stream=True)
        if response.status_code != 200:
            response.close()
            raise NetworkError(f"HTTP {response.status_code} for {url}")
        chunks, size = [], 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > max_bytes:
                response.close()
                raise NetworkError("Response too large")
            chunks.append(chunk)
        return b"".join(chunks)
