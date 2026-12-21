"""Developer tool: render NovaTube pages headlessly (demo data) and save screenshots.

    QT_QPA_PLATFORM=offscreen python tests/ui_snapshot.py out_dir home watch:aqz-KE-bpKQ channel search:blender ...
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("NOVATUBE_DATA_DIR", "/tmp/novatube-snap")


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    targets = sys.argv[2:] or ["home"]
    theme_mode = os.environ.get("SNAP_THEME", "dark")
    size = os.environ.get("SNAP_SIZE", "1600x980").split("x")

    from PySide6.QtCore import QCoreApplication, Qt, QTimer
    from PySide6 import QtWebEngineWidgets  # noqa: F401
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["novatube-snap"])
    from novatube.app.context import build_context
    from novatube.ui.main_window import MainWindow
    from novatube.ui.themes import fonts
    from novatube.ui.themes.theme_manager import ThemeManager

    fonts.load_fonts()
    app.setFont(fonts.ui_font(14))
    ctx = build_context(demo=True)
    ctx.settings.set("appearance.theme", theme_mode)
    ctx.theme = ThemeManager(ctx.settings)
    ctx.theme.apply()
    window = MainWindow(ctx)
    window.resize(int(size[0]), int(size[1]))
    window.show()
    window.start()

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.02)

    pump(2.0)
    errors = 0
    for target in targets:
        name, _, arg = target.partition(":")
        try:
            if name == "home":
                ctx.router.navigate("home")
            elif name == "watch":
                ctx.play_id(arg or "aqz-KE-bpKQ")
            elif name == "channel":
                ctx.open_channel(arg or "UCSMOQeBJ2RAnuFungnQOxLg")
            elif name == "search":
                ctx.search(arg or "blender", kind="all")
            elif name == "playlist":
                ctx.router.navigate("playlist", source="youtube", playlist_id=arg or "PLDEMO1")
            elif name == "settings":
                ctx.router.navigate("settings", section=arg or "appearance")
            elif name == "discover":
                ctx.router.navigate("discover", category=arg or "")
            elif name == "theme":
                ctx.settings.set("appearance.theme", arg or "light")
            elif name == "mini":
                ctx.router.navigate("home")
            elif name == "fill":
                # put demo content into the local library for screenshots
                for v in ctx.youtube.trending().items[:5]:
                    ctx.library.record_view(v)
                    ctx.library.save_progress(v.id, (v.duration or 600) * 0.4, v.duration)
                    ctx.library.add_to_playlist(ctx.library.watch_later_id, v)
                ctx.queue.add_many(ctx.youtube.trending().items[2:5])
                ctx.repos.notifications.add("upload", "Blender (demo) uploaded", "Coffee Run - Blender Open Movie",
                                            "PVGeM40dABA", "UCSMOQeBJ2RAnuFungnQOxLg", "")
                ctx.notifications.changed.emit()
                continue
            else:
                ctx.router.navigate(name)
        except Exception as exc:  # report and continue
            import traceback
            traceback.print_exc()
            errors += 1
            continue
        pump(float(os.environ.get("SNAP_WAIT", "2.5")))
        file = out / f"{target.replace(':', '_').replace('/', '_')}_{theme_mode}.png"
        window.grab().save(str(file))
        print("saved", file)
    window.close()
    pump(0.3)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
