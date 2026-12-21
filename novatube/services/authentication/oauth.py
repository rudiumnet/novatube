"""Google OAuth 2.0 for installed apps: system browser + loopback redirect + PKCE (RFC 8252/7636).

The user signs in on accounts.google.com in their own browser; NovaTube never sees the
password. Google redirects to http://127.0.0.1:<port>/ where a one-shot local server
receives the authorization code, which is exchanged for tokens.
"""
from __future__ import annotations

import base64
import hashlib
import html
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlparse

from novatube.app import config
from novatube.services.http import HttpClient

log = logging.getLogger(__name__)


class OAuthError(Exception):
    pass


class OAuthCancelled(OAuthError):
    pass


@dataclass
class OAuthClient:
    client_id: str
    client_secret: str


@dataclass
class TokenSet:
    access_token: str
    expires_at: float
    refresh_token: str = ""
    scope: str = ""

    @classmethod
    def from_response(cls, data: dict, previous_refresh: str = "") -> "TokenSet":
        return cls(
            access_token=data["access_token"],
            expires_at=time.time() + float(data.get("expires_in", 3600)),
            refresh_token=data.get("refresh_token") or previous_refresh,
            scope=data.get("scope", ""),
        )


def pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_auth_url(client_id: str, redirect_uri: str, challenge: str, state: str,
                   scopes: tuple[str, ...] = config.OAUTH_SCOPES) -> str:
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "access_type": "offline",
        "prompt": "consent select_account",
    }
    return f"{config.GOOGLE_AUTH_URL}?{urlencode(query)}"


_DONE_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>NovaTube</title>
<style>body{{background:#101114;color:#fff;font-family:Segoe UI,Arial,sans-serif;display:flex;align-items:center;
justify-content:center;height:100vh;margin:0}}.c{{text-align:center}}h1{{font-size:28px;margin:0 0 8px}}
b{{color:#FF202B}}p{{color:#A5A7AF}}</style></head><body><div class="c"><h1>Nova<b>Tube</b></h1>
<p>{message}</p><p>You can close this tab and return to NovaTube.</p></div></body></html>"""


class _CallbackServer(HTTPServer):
    result: dict[str, str] | None = None
    expected_state: str = ""


class _Handler(BaseHTTPRequestHandler):
    server: _CallbackServer

    def do_GET(self):  # noqa: N802 (http.server API)
        parsed = urlparse(self.path)
        if parsed.path not in ("/", ""):
            self.send_response(404)
            self.end_headers()
            return
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if params.get("state") != self.server.expected_state:
            message = "Sign-in failed: the response did not match this request."
            self.server.result = {"error": "state_mismatch"}
        elif "error" in params:
            message = "Sign-in was cancelled." if params["error"] == "access_denied" else f"Sign-in failed: {params['error']}"
            self.server.result = {"error": params["error"]}
        elif "code" in params:
            message = "You're signed in."
            self.server.result = {"code": params["code"]}
        else:
            self.send_response(400)
            self.end_headers()
            return
        body = _DONE_PAGE.format(message=html.escape(message)).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):  # silence default stderr logging
        return


class LoopbackFlow:
    def __init__(self, client: OAuthClient, http: HttpClient, open_browser: Callable[[str], None],
                 scopes: tuple[str, ...] = config.OAUTH_SCOPES):
        self.client = client
        self.http = http
        self.open_browser = open_browser
        self.scopes = scopes
        self.cancel_event = threading.Event()

    def run(self, timeout: float = 300.0) -> TokenSet:
        """Blocking: open the browser, wait for the redirect, exchange the code."""
        verifier, challenge = pkce_pair()
        state = secrets.token_urlsafe(24)
        server = _CallbackServer(("127.0.0.1", 0), _Handler)
        server.expected_state = state
        server.timeout = 0.5
        redirect_uri = f"http://127.0.0.1:{server.server_address[1]}/"
        try:
            self.open_browser(build_auth_url(self.client.client_id, redirect_uri, challenge, state, self.scopes))
            deadline = time.time() + timeout
            while server.result is None:
                if self.cancel_event.is_set():
                    raise OAuthCancelled("Sign-in cancelled")
                if time.time() > deadline:
                    raise OAuthError("Timed out waiting for Google sign-in")
                server.handle_request()
        finally:
            server.server_close()
        result = server.result or {}
        if "error" in result:
            if result["error"] == "access_denied":
                raise OAuthCancelled("Access was not granted")
            raise OAuthError(f"Google returned an error: {result['error']}")
        return self.exchange(result["code"], verifier, redirect_uri)

    def exchange(self, code: str, verifier: str, redirect_uri: str) -> TokenSet:
        response = self.http.post(config.GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": self.client.client_id,
            "client_secret": self.client.client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        })
        data = _json(response)
        if response.status_code != 200 or "access_token" not in data:
            raise OAuthError(data.get("error_description") or data.get("error") or f"HTTP {response.status_code}")
        tokens = TokenSet.from_response(data)
        if not tokens.refresh_token:
            raise OAuthError("Google did not return a refresh token; remove NovaTube's access in your Google account and try again.")
        return tokens


def refresh_tokens(http: HttpClient, client: OAuthClient, refresh_token: str) -> TokenSet:
    response = http.post(config.GOOGLE_TOKEN_URL, data={
        "client_id": client.client_id,
        "client_secret": client.client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    })
    data = _json(response)
    if response.status_code != 200 or "access_token" not in data:
        error = data.get("error", f"HTTP {response.status_code}")
        raise OAuthError(error)
    return TokenSet.from_response(data, previous_refresh=refresh_token)


def revoke_token(http: HttpClient, token: str) -> None:
    try:
        http.post(config.GOOGLE_REVOKE_URL, data={"token": token},
                  headers={"Content-Type": "application/x-www-form-urlencoded"})
    except Exception as exc:  # revocation is best-effort
        log.info("Token revoke failed: %s", exc)


def parse_client_json(text: str) -> OAuthClient:
    """Accept the client_secret_*.json file downloaded from Google Cloud Console."""
    import json

    data = json.loads(text)
    section = data.get("installed") or data.get("web") or data
    client_id = section.get("client_id", "")
    client_secret = section.get("client_secret", "")
    if not client_id or not client_secret:
        raise OAuthError("This file doesn't contain an OAuth client ID and secret.")
    return OAuthClient(client_id, client_secret)


def _json(response) -> dict:
    try:
        return response.json()
    except ValueError:
        return {}
