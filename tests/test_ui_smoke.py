"""End-to-end UI smoke tests (demo data, offscreen). Each runs in its own process because Qt
WebEngine must start and shut down with a fresh QApplication."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str], timeout: int = 420) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update({"QT_QPA_PLATFORM": "offscreen", "QTWEBENGINE_DISABLE_SANDBOX": "1",
                "NOVATUBE_DATA_DIR": tempfile.mkdtemp(prefix="novatube-ui-")})
    return subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)


@pytest.mark.slow
def test_every_page_renders(tmp_path):
    targets = ["home", "fill", "watch:aqz-KE-bpKQ", "discover", "subscriptions", "playlists", "watch_later", "history",
               "liked", "channel", "search:blender", "settings:account", "setup", "playlist:PLDEMO1"]
    result = _run(["tests/ui_snapshot.py", str(tmp_path), *targets])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert len(list(tmp_path.glob("*.png"))) == len(targets) - 1


@pytest.mark.slow
def test_player_modes_and_interactions(tmp_path):
    result = _run(["tests/ui_interactions.py", str(tmp_path)])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAILURES: []" in result.stdout


@pytest.mark.slow
def test_self_test_flag():
    result = _run(["main.py", "--self-test"], timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SELF-TEST OK" in result.stdout
