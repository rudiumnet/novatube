"""Service container shared by the UI, plus small conveniences used everywhere."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Callable

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from novatube.app import config
from novatube.app.navigation import Router
from novatube.app.settings import Settings
from novatube.database.db import Database
from novatube.database.repository import Repositories
from novatube.services.authentication.account import AccountManager
from novatube.services.authentication.secrets import MemorySecretStore, SecretStore
from novatube.services.cache.images import ImageLoader
from novatube.services.http import HttpClient
from novatube.services.library import LibraryService
from novatube.services.network import NetworkMonitor
from novatube.services.notifications import NotificationCenter
from novatube.services.playback.queue import PlaybackQueue
from novatube.services.recommendations.engine import RecommendationEngine
from novatube.services.tasks import TaskRunner
from novatube.services.youtube import parsing
from novatube.services.youtube.api import QuotaTracker, YouTubeApi
from novatube.services.youtube.errors import NotFoundError, friendly_message
from novatube.services.youtube.models import Video
from novatube.services.youtube.service import ServiceEvents, YouTubeService

if TYPE_CHECKING:
    from novatube.ui.themes.theme_manager import ThemeManager

log = logging.getLogger(__name__)


class AppContext:
    def __init__(self, *, db: Database, repos: Repositories, settings: Settings, tasks: TaskRunner, http: HttpClient,
                 secrets: SecretStore, account: AccountManager, youtube: YouTubeService, images: ImageLoader,
                 library: LibraryService, queue: PlaybackQueue, recommendations: RecommendationEngine,
                 notifications: NotificationCenter, network: NetworkMonitor, demo: bool):
        self.db = db
        self.repos = repos
        self.settings = settings
        self.tasks = tasks
        self.http = http
        self.secrets = secrets
        self.account = account
        self.youtube = youtube
        self.images = images
        self.library = library
        self.queue = queue
        self.recommendations = recommendations
        self.notifications = notifications
        self.network = network
        self.demo = demo
        self.router = Router()
        self.theme: "ThemeManager | None" = None
        # Wired by the main window:
        self.toast_handler: Callable[..., None] | None = None
        self.sign_in_prompt: Callable[[str], None] | None = None

    # ------------------------------------------------------------------ helpers
    def run(self, fn: Callable[..., Any], *args: Any, on_done=None, on_error=None, owner: QObject | None = None,
            **kwargs: Any):
        return self.tasks.submit(fn, *args, on_done=on_done, on_error=on_error, owner=owner, **kwargs)

    def toast(self, text: str, kind: str = "info", action_text: str = "", action: Callable[[], None] | None = None) -> None:
        if self.toast_handler is not None:
            self.toast_handler(text, kind, action_text, action)
        else:
            log.info("toast: %s", text)

    def error_toast(self, exc: BaseException, prefix: str = "") -> None:
        message = friendly_message(exc)
        self.toast(f"{prefix}{message}" if prefix else message, "error")

    def is_configured(self) -> bool:
        return self.demo or self.youtube.is_configured()

    def signed_in(self) -> bool:
        return (not self.demo) and self.account.is_signed_in()

    def require_sign_in(self, reason: str) -> bool:
        """True when signed in; otherwise offers sign-in and returns False."""
        if self.signed_in():
            return True
        if self.sign_in_prompt is not None:
            self.sign_in_prompt(reason)
        else:
            self.toast(reason)
        return False

    # ------------------------------------------------------------------ navigation shortcuts
    def play(self, video: Video, start: float | None = None, from_queue: bool = False) -> None:
        self.router.navigate("watch", video_id=video.id, video=video, start=start, from_queue=from_queue)

    def play_id(self, video_id: str, start: float | None = None) -> None:
        self.router.navigate("watch", video_id=video_id, video=None, start=start, from_queue=False)

    def play_all(self, videos: list[Video], start_index: int = 0, shuffle: bool = False) -> None:
        if not videos:
            return
        first = self.queue.replace(videos, start_index)
        if shuffle:
            self.queue.shuffle_upcoming()
        if first is not None:
            self.play(first, from_queue=True)

    def open_channel(self, channel_id: str = "", handle: str = "") -> None:
        if channel_id or handle:
            self.router.navigate("channel", channel_id=channel_id, handle=handle)

    def search(self, query: str, **filters: Any) -> None:
        self.router.navigate("search", query=query, **filters)

    def open_url(self, url: str) -> None:
        """Route YouTube links inside NovaTube; open everything else in the system browser."""
        if url.startswith("nova://"):
            return
        target = parsing.parse_youtube_url(url)
        if target:
            kind, ident, start = target
            if kind == "video":
                self.play_id(ident, start or None)
                return
            if kind == "channel":
                self.open_channel(ident)
                return
            if kind == "handle":
                self.open_channel(handle=ident)
                return
            if kind == "playlist":
                self.router.navigate("playlist", source="youtube", playlist_id=ident)
                return
        QDesktopServices.openUrl(QUrl(url))

    def open_external(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def copy(self, text: str, message: str = "Copied to clipboard") -> None:
        QGuiApplication.clipboard().setText(text)
        self.toast(message)

    # ------------------------------------------------------------------ lifecycle
    def shutdown(self) -> None:
        self.tasks.shutdown()
        self.images.shutdown()
        try:
            self.repos.api_cache.purge()
        except Exception:
            pass
        self.db.close()


def _profile_fetcher(youtube: YouTubeService) -> Callable[[], dict[str, Any]]:
    def fetch() -> dict[str, Any]:
        try:
            channel = youtube.my_channel()
        except NotFoundError:
            return {"channel_id": "", "title": "Google account", "handle": "", "avatar": ""}
        return {"channel_id": channel.id, "title": channel.title, "handle": channel.handle, "avatar": channel.avatar(88)}

    return fetch


def build_context(demo: bool = False, in_memory: bool = False) -> AppContext:
    memory = in_memory or demo
    db = Database(":memory:" if memory else config.database_path())
    repos = Repositories(db)
    settings = Settings(repos.settings)
    tasks = TaskRunner(max_workers=8)
    http = HttpClient()
    secrets: SecretStore = MemorySecretStore() if memory else SecretStore(config.user_data_dir())
    account = AccountManager(secrets, settings, http, tasks)
    events = ServiceEvents()
    if demo:
        from novatube.services.youtube.demo import DemoYouTubeService
        youtube: YouTubeService = DemoYouTubeService(http, settings, events)
    else:
        api = YouTubeApi(http, account.api_key, account, QuotaTracker(repos.quota))
        youtube = YouTubeService(api, repos.api_cache, http, settings, events)
    account.profile_fetcher = _profile_fetcher(youtube)
    account.on_signed_out.append(youtube.clear_account_cache)
    images = ImageLoader(http, config.image_cache_dir())
    library = LibraryService(repos, settings)
    queue = PlaybackQueue(repos.queue)
    recommendations = RecommendationEngine(youtube, library, settings, account)
    notifications = NotificationCenter(repos, settings, tasks, youtube, recommendations)
    network = NetworkMonitor()
    return AppContext(
        db=db, repos=repos, settings=settings, tasks=tasks, http=http, secrets=secrets, account=account,
        youtube=youtube, images=images, library=library, queue=queue, recommendations=recommendations,
        notifications=notifications, network=network, demo=demo,
    )
