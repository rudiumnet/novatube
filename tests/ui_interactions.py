"""Developer tool: drive the watch page through its modes headlessly and save screenshots."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("NOVATUBE_DATA_DIR", "/tmp/novatube-interact")


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
    out.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6 import QtWebEngineWidgets  # noqa: F401
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["novatube-interact"])
    from novatube.app.context import build_context
    from novatube.ui.main_window import MainWindow
    from novatube.ui.themes import fonts
    from novatube.ui.themes.theme_manager import ThemeManager

    fonts.load_fonts()
    app.setFont(fonts.ui_font(14))
    ctx = build_context(demo=True)
    ctx.theme = ThemeManager(ctx.settings)
    ctx.theme.apply()
    win = MainWindow(ctx)
    win.resize(1600, 980)
    win.show()
    win.start()

    def pump(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.02)

    def shot(name: str, widget=None) -> None:
        (widget or win).grab().save(str(out / f"{name}.png"))
        print("saved", name)

    failures = []

    def step(name, fn):
        try:
            fn()
            pump(1.2)
            print("ok", name)
        except Exception:
            import traceback

            traceback.print_exc()
            failures.append(name)

    pump(2)
    page_videos = ctx.youtube.trending().items
    step("queue", lambda: (ctx.queue.add_many(page_videos[3:6]), ctx.play(page_videos[0])))
    watch = win.pages["watch"]
    step("theater", watch.toggle_theater)
    shot("watch_theater")
    step("theater off", watch.toggle_theater)
    step("fullscreen", watch.toggle_fullscreen)
    shot("watch_fullscreen")
    step("fullscreen off", lambda: watch._set_fullscreen(False))
    step("settings popover", lambda: watch.player.dock.settings.click())
    shot("watch_settings_popover")
    step("close popovers", lambda: [w.hide() for w in app.topLevelWidgets() if w.__class__.__name__.endswith("Popover")])
    step("audio popover", lambda: watch.player.rail.audio.click())
    step("close popovers", lambda: [w.hide() for w in app.topLevelWidgets() if w.__class__.__name__.endswith("Popover")])
    step("enhance popover", lambda: watch.player.rail.enhance.click())
    step("close popovers", lambda: [w.hide() for w in app.topLevelWidgets() if w.__class__.__name__.endswith("Popover")])
    step("captions toggle", watch.player.toggle_captions)
    step("speed", lambda: watch.player.speed_step(1))
    step("volume", lambda: watch.player.change_volume(-10))
    step("queue tab", lambda: watch.side.show_tab(1))
    shot("watch_queue_tab")
    step("related tab", lambda: watch.side.show_tab(2))
    step("next", watch.play_next)
    step("previous", watch.play_previous)
    step("mini", watch.mini_from_page)
    if watch.mini is not None:
        shot("mini_player", watch.mini)
    shot("home_with_mini")
    step("expand mini", watch._expand_from_mini)
    step("ended -> countdown", lambda: watch._ended())
    shot("watch_upnext")
    step("cancel countdown", watch._cancel_countdown)
    step("notifications popover", lambda: win.top_bar.bell.click())
    shot("notifications")
    step("close popovers", lambda: [w.hide() for w in app.topLevelWidgets() if w.__class__.__name__.endswith("Popover")])
    step("search filters", lambda: win.top_bar.search.filter_btn.click())
    shot("search_filters")
    step("close popovers", lambda: [w.hide() for w in app.topLevelWidgets() if w.__class__.__name__.endswith("Popover")])
    step("light theme", lambda: ctx.settings.set("appearance.theme", "light"))
    step("home light", lambda: ctx.router.navigate("home"))
    shot("home_light")
    step("watch light", lambda: ctx.play(page_videos[1]))
    shot("watch_light")
    step("channel light", lambda: ctx.open_channel("UCSMOQeBJ2RAnuFungnQOxLg"))
    shot("channel_light")
    step("vivid", lambda: (ctx.settings.set("appearance.theme", "dark"), ctx.settings.set("appearance.accent_intensity", "vivid")))
    step("collapse sidebar", win.toggle_sidebar)
    step("density compact", lambda: ctx.settings.set("interface.card_density", "compact"))
    step("home compact", lambda: ctx.router.navigate("home"))
    shot("home_compact_collapsed")
    step("feed dialog", lambda: None)
    step("export", lambda: ctx.library.export_data())
    step("back", ctx.router.back)
    step("settings pages", lambda: [ctx.router.navigate("settings", section=s) or pump(0.3) for s in
                                    ("appearance", "playback", "interface", "search", "notifications", "account",
                                     "storage", "shortcuts", "about")])
    shot("settings_shortcuts")
    win.close()
    pump(0.5)
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
