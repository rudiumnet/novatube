"""Real audio visualisation from the system output (Windows WASAPI loopback).

The embedded YouTube player is a cross-origin iframe, so its audio samples can't be read
directly. Instead NovaTube listens to what the PC is playing through the default output
device (loopback capture) and turns it into spectrum bands. This is optional: it needs the
``PyAudioWPatch`` and ``numpy`` packages and only works on Windows. Note that it reflects
*all* sound the PC plays, not only NovaTube.
"""
from __future__ import annotations

import logging
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

BANDS = 24


def availability() -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "System-audio visualisation uses Windows WASAPI loopback, so it's only available on Windows."
    try:
        import numpy  # noqa: F401
        import pyaudiowpatch  # noqa: F401
    except ImportError:
        return False, "Install the optional packages PyAudioWPatch and numpy to enable the visualiser."
    return True, ""


def loopback_devices() -> list[str]:
    ok, _ = availability()
    if not ok:
        return []
    import pyaudiowpatch as pyaudio

    names: list[str] = []
    pa = pyaudio.PyAudio()
    try:
        for info in pa.get_loopback_device_info_generator():
            names.append(str(info.get("name", "")))
    except Exception as exc:
        log.info("Listing loopback devices failed: %s", exc)
    finally:
        pa.terminate()
    return names


class AudioVisualizer(QObject):
    levels = Signal(list)
    status = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.gain = 1.0
        self.device = ""

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, device: str = "", gain: float = 1.0) -> bool:
        ok, reason = availability()
        if not ok:
            self.status.emit(reason)
            return False
        self.device, self.gain = device, gain
        if self.running:
            return True
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="nova-visualizer", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    def _run(self) -> None:
        import numpy as np
        import pyaudiowpatch as pyaudio

        pa = pyaudio.PyAudio()
        stream = None
        try:
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            speakers = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
            device = None
            for loop in pa.get_loopback_device_info_generator():
                name = str(loop.get("name", ""))
                if (self.device and self.device == name) or (not self.device and speakers["name"] in name):
                    device = loop
                    break
            if device is None:
                self.status.emit("No loopback device found for the current speakers.")
                return
            rate = int(device["defaultSampleRate"])
            channels = max(1, int(device["maxInputChannels"]))
            frames = 1024
            stream = pa.open(format=pyaudio.paFloat32, channels=channels, rate=rate, input=True,
                             input_device_index=device["index"], frames_per_buffer=frames)
            self.status.emit(f"Listening to {device['name']}")
            window = np.hanning(frames).astype(np.float32)
            freqs = np.fft.rfftfreq(frames, 1.0 / rate)
            edges = np.geomspace(40, min(16000, rate / 2 - 1), BANDS + 1)
            bins = [np.where((freqs >= lo) & (freqs < hi))[0] for lo, hi in zip(edges[:-1], edges[1:])]
            smoothed = np.zeros(BANDS, dtype=np.float32)
            last_emit = 0.0
            while not self._stop.is_set():
                try:
                    data = stream.read(frames, exception_on_overflow=False)
                except OSError as exc:
                    self.status.emit(f"Audio capture stopped: {exc}")
                    break
                samples = np.frombuffer(data, dtype=np.float32)
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)
                if samples.size < frames:
                    continue
                spectrum = np.abs(np.fft.rfft(samples[:frames] * window))
                bands = np.array([spectrum[b].mean() if b.size else 0.0 for b in bins], dtype=np.float32)
                db = 20 * np.log10(bands * self.gain + 1e-6)
                level = np.clip((db + 60.0) / 60.0, 0.0, 1.0)
                smoothed = np.where(level > smoothed, level * 0.7 + smoothed * 0.3, smoothed * 0.82)
                now = time.monotonic()
                if now - last_emit >= 1 / 30:
                    last_emit = now
                    try:
                        self.levels.emit([float(v) for v in smoothed])
                    except RuntimeError:
                        break
        except Exception as exc:
            log.exception("Visualizer failed")
            try:
                self.status.emit(f"Visualizer error: {exc}")
            except RuntimeError:
                pass
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            pa.terminate()
