import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NOVATUBE_DATA_DIR", tempfile.mkdtemp(prefix="novatube-test-"))
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6 import QtWebEngineWidgets  # noqa: F401  (must be imported before QApplication)
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["novatube-tests"])
    yield app


class FakeResponse:
    def __init__(self, status=200, payload=None, content=None, encoding="utf-8"):
        self.status_code = status
        self._payload = payload
        self.encoding = encoding
        if content is not None:
            self.content = content
        else:
            self.content = b"" if payload is None else json.dumps(payload).encode()

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeHttp:
    """Records requests and answers from a routing function."""

    def __init__(self, router):
        self.router = router
        self.calls = []
        self.offline_hint = False

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.router(method, url, kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)


@pytest.fixture
def fake_response():
    return FakeResponse


@pytest.fixture
def fake_http():
    return FakeHttp
