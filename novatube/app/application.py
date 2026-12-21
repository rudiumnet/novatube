"""Application bootstrap: Qt/WebEngine setup, single instance, services, theme and main window."""
from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
import traceback

from novatube.app import config
from novatube.app.logging_setup import setup_logging

log = logging.getLogger("novatube")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="NovaTube", add_help=True)
    parser.add_argument("--demo", action="store_true", help="offline demo content, no API key needed")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    parser.add_argument("--data-dir", help="use a different user data folder")
    parser.add_argument("--allow-multiple", action="store_true", help="skip the single-instance check")
    parser.add_argument("--self-test", action="store_true",
                        help="start headless-safe demo, load the player page and exit 0 if the web engine bridge works")
    args, _unknown = parser.parse_known_args(argv[1:])
    return args


def _configure_webengine() -> None:
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    extra = ["--autoplay-policy=no-user-gesture-required"]
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join([flags, *[f for f in extra if f not in flags]]).strip()


class SingleInstance:
    """Second launches hand over to the running window instead of starting another copy."""

    def __init__(self):
        from PySide6.QtNetwork import QLocalServer, QLocalSocket

        self.name = f"NovaTube-{getpass.getuser()}"
        self.server: QLocalServer | None = None
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        self.already_running = socket.waitForConnected(300)
        if self.already_running:
            socket.write(b"activate")
            socket.flush()
            socket.waitForBytesWritten(300)
            socket.disconnectFromServer()
            return
        QLocalServer.removeServer(self.name)
        self.server = QLocalServer()
        self.server.listen(self.name)

    def on_activate(self, callback) -> None:
        if self.server is None:
            return

        def accept() -> None:
            conn = self.server.nextPendingConnection()
            if conn is not None:
                conn.waitForReadyRead(200)
                conn.readAll()
                conn.disconnectFromServer()
            callback()

        self.server.newConnection.connect(accept)


def run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = parse_args(argv)
    if args.data_dir:
        os.environ["NOVATUBE_DATA_DIR"] = args.data_dir
    if args.self_test:
        args.demo = True
    setup_logging(args.debug)
    log.info("Starting NovaTube %s (frozen=%s)", config.APP_VERSION, config.is_frozen())
    _configure_webengine()

    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6 import QtWebEngineWidgets  # noqa: F401  (must be imported before QApplication exists)
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QMessageBox

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    from novatube.ui.window.frameless import set_app_user_model_id

    set_app_user_model_id("NovaTube.Desktop")
    app = QApplication(argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.ORG_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    app.setQuitOnLastWindowClosed(True)

    instance = None
    if not args.allow_multiple and not args.demo:
        instance = SingleInstance()
        if instance.already_running:
            log.info("NovaTube is already running; activated the existing window")
            return 0

    from novatube.app.context import build_context
    from novatube.ui.main_window import MainWindow
    from novatube.ui.themes import fonts, icons
    from novatube.ui.themes.theme_manager import ThemeManager

    app.setWindowIcon(icons.app_icon())
    fonts.load_fonts()
    app.setFont(fonts.ui_font(14))
    ctx = build_context(demo=args.demo)
    ctx.theme = ThemeManager(ctx.settings)
    ctx.theme.apply()

    window = MainWindow(ctx)

    def excepthook(exc_type, exc, tb) -> None:
        log.error("Unhandled exception:\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        if issubclass(exc_type, KeyboardInterrupt):
            app.quit()
            return
        try:
            ctx.toast(f"Unexpected error: {exc}", "error")
        except Exception:
            QMessageBox.critical(None, "NovaTube", f"Unexpected error:\n{exc}")

    sys.excepthook = excepthook
    window.restore_geometry()
    window.show_restored()
    if instance is not None:
        instance.on_activate(window.bring_to_front)
    window.start()
    if args.self_test:
        _schedule_self_test(app, ctx, window)
    code = app.exec()
    from novatube.ui.player.engine import shutdown_profile

    shutdown_profile()
    ctx.shutdown()
    log.info("NovaTube exited with code %s", code)
    return code


def _schedule_self_test(app, ctx, window) -> None:
    """Open the watch page and wait for the embedded player page's JS bridge (proves WebEngine works)."""
    from PySide6.QtCore import QTimer

    result = {"ok": False}

    def start() -> None:
        ctx.play_id("aqz-KE-bpKQ")
        watch = window.pages.get("watch")
        engine = watch.player.engine if watch is not None else None
        if engine is None:
            finish("player engine was not created")
            return
        if engine.ready:
            finish("")
            return
        engine.bridge.js_ready.connect(lambda: finish(""))

    def finish(error: str) -> None:
        if result.get("done"):
            return
        result["done"] = True
        result["ok"] = not error
        message = "SELF-TEST OK: web engine, player page and bridge are working" if not error else f"SELF-TEST FAILED: {error}"
        log.info(message)
        print(message, flush=True)
        app.exit(0 if not error else 1)

    QTimer.singleShot(1500, start)
    QTimer.singleShot(30000, lambda: finish("timed out waiting for the player page"))
