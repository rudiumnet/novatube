"""Secure storage for the API key, OAuth client secret and refresh token.

Order of preference:
1. Windows Credential Manager (via ``keyring``), or the OS keychain elsewhere.
2. On Windows without keyring: a file encrypted with DPAPI (bound to the Windows user).
3. Elsewhere: a user-only (0600) file — development fallback.
Google passwords are never handled by NovaTube.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

SERVICE = "NovaTube"


class SecretStore:
    def __init__(self, fallback_dir: Path, use_keyring: bool = True):
        self._lock = threading.Lock()
        self._file = fallback_dir / "secrets.json"
        self._keyring = None
        self.backend = "file"
        if use_keyring:
            self._keyring = _load_keyring()
            if self._keyring is not None:
                self.backend = "keyring"
        if self._keyring is None and sys.platform == "win32":
            self.backend = "dpapi"

    # ------------------------------------------------------------------ API
    def get(self, name: str) -> str | None:
        with self._lock:
            if self._keyring is not None:
                try:
                    return self._keyring.get_password(SERVICE, name)
                except Exception:
                    log.exception("keyring read failed; using file fallback")
            return self._file_get(name)

    def set(self, name: str, value: str | None) -> None:
        if not value:
            self.delete(name)
            return
        with self._lock:
            if self._keyring is not None:
                try:
                    self._keyring.set_password(SERVICE, name, value)
                    return
                except Exception:
                    log.exception("keyring write failed; using file fallback")
            self._file_set(name, value)

    def delete(self, name: str) -> None:
        with self._lock:
            if self._keyring is not None:
                try:
                    self._keyring.delete_password(SERVICE, name)
                except Exception:
                    pass
            data = self._read_file()
            if name in data:
                data.pop(name)
                self._write_file(data)

    # ------------------------------------------------------------------ file fallback
    def _read_file(self) -> dict[str, str]:
        try:
            return json.loads(self._file.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def _write_file(self, data: dict[str, str]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self._file)

    def _file_get(self, name: str) -> str | None:
        raw = self._read_file().get(name)
        if raw is None:
            return None
        try:
            blob = base64.b64decode(raw)
            if self.backend == "dpapi":
                blob = _dpapi(blob, encrypt=False)
            return blob.decode("utf-8")
        except Exception:
            log.warning("Stored secret %s could not be decoded", name)
            return None

    def _file_set(self, name: str, value: str) -> None:
        blob = value.encode("utf-8")
        if self.backend == "dpapi":
            blob = _dpapi(blob, encrypt=True)
        data = self._read_file()
        data[name] = base64.b64encode(blob).decode("ascii")
        self._write_file(data)


class MemorySecretStore(SecretStore):
    """In-memory store for tests and demo mode."""

    def __init__(self):  # noqa: D401 - deliberately skips parent init
        self._lock = threading.Lock()
        self._values: dict[str, str] = {}
        self.backend = "memory"
        self._keyring = None

    def get(self, name: str) -> str | None:
        return self._values.get(name)

    def set(self, name: str, value: str | None) -> None:
        if value:
            self._values[name] = value
        else:
            self._values.pop(name, None)

    def delete(self, name: str) -> None:
        self._values.pop(name, None)


def _load_keyring():
    try:
        import keyring
        if sys.platform == "win32":
            from keyring.backends.Windows import WinVaultKeyring
            backend = WinVaultKeyring()
            keyring.set_keyring(backend)
            return backend
        backend = keyring.get_keyring()
        name = type(backend).__name__.lower()
        if "fail" in name or "null" in name or "chainer" in name and not getattr(backend, "backends", None):
            return None
        backend.get_password(SERVICE, "__probe__")  # raises if the backend is unusable
        return backend
    except Exception as exc:
        log.info("OS keyring unavailable (%s); using encrypted file storage", exc)
        return None


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    """Windows Data Protection API: encrypts for the current Windows user."""
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out))  # CRYPTPROTECT_UI_FORBIDDEN
    if not ok:
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
