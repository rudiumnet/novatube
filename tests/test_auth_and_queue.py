import base64
import hashlib
import threading
import urllib.request
from urllib.parse import parse_qs, urlparse

from novatube.services.authentication import oauth
from novatube.services.playback.queue import PlaybackQueue
from novatube.services.youtube.models import Video


def test_pkce_pair_matches_s256():
    verifier, challenge = oauth.pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert challenge == expected and 43 <= len(verifier) <= 128


def test_loopback_flow_end_to_end(fake_http, fake_response):
    def router(method, url, kw):
        assert url == "https://oauth2.googleapis.com/token"
        data = kw["data"]
        assert data["grant_type"] == "authorization_code" and data["code"] == "CODE123"
        assert data["code_verifier"] and data["redirect_uri"].startswith("http://127.0.0.1:")
        return fake_response(200, {"access_token": "AT", "expires_in": 3599, "refresh_token": "RT", "scope": "x"})

    def fake_browser(url):
        query = parse_qs(urlparse(url).query)
        assert query["code_challenge_method"] == ["S256"] and query["access_type"] == ["offline"]
        redirect = query["redirect_uri"][0]
        state = query["state"][0]

        def hit():
            urllib.request.urlopen(f"{redirect}?state={state}&code=CODE123", timeout=5).read()

        threading.Thread(target=hit, daemon=True).start()

    flow = oauth.LoopbackFlow(oauth.OAuthClient("cid", "secret"), fake_http(router), fake_browser)
    tokens = flow.run(timeout=10)
    assert tokens.access_token == "AT" and tokens.refresh_token == "RT"


def test_client_json_parsing():
    client = oauth.parse_client_json('{"installed": {"client_id": "abc.apps.googleusercontent.com", "client_secret": "s"}}')
    assert client.client_id.startswith("abc") and client.client_secret == "s"


def test_queue_semantics(qapp):
    q = PlaybackQueue(None)
    vids = [Video(id=f"v{i}", title=str(i)) for i in range(4)]
    q.replace(vids, 1)
    assert q.index == 1 and q.peek_next().id == "v2"
    q.play_next(Video(id="x"))
    assert [v.id for v in q.items] == ["v0", "v1", "x", "v2", "v3"]
    assert q.advance().id == "x"
    q.remove("v1")
    assert q.index == 1 and q.items[q.index].id == "x"
    q.move("v3", 0)
    assert q.items[q.index].id == "x"
    assert q.back().id == "v0"
