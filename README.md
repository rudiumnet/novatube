# NovaTube

**A customizable Windows desktop client for YouTube**, built with Python and PySide6, with its own
visual identity, navigation and video player. NovaTube uses YouTube as its content and video-hosting platform
through the official **YouTube Data API v3** and **IFrame Player API**.

> NovaTube is an unofficial, independent project. It is not affiliated with, endorsed by or sponsored by YouTube or Google.

| Home | Watch page | Channel |
|---|---|---|
| ![Home](docs/screenshots/home_dark.png) | ![Watch](docs/screenshots/watch_aqz-KE-bpKQ_dark.png) | ![Channel](docs/screenshots/channel_dark.png) |
| ![Home light](docs/screenshots/home_light.png) | ![Watch light](docs/screenshots/watch_WhWc3b3KhnY_light.png) | |

*Screenshots come from the offline demo mode in a sandbox that blocks YouTube's servers, so thumbnails show
NovaTube's placeholders and the player shows its "couldn't reach YouTube" state. On a normal connection the
thumbnails and video load.*

---

## Features

**Shell & design**
- Frameless window with its own title bar, snap-aware move/resize, Windows 11 rounded corners and shadow.
- NovaTube branding (red play mark, *Nova* + *Tube* wordmark), dark **and** light themes, live switching
  (no restart), "follow Windows" option and an accent-intensity setting.
- Collapsible sidebar (remembered), back/forward history (also mouse buttons), toasts, banners for offline /
  quota states, single-instance handling.

**Home**
- Featured carousel (crossfade, auto-advance, Watch Now / More Info).
- Category tiles: Gaming, Music, Tech, Movies & Series, Live, Game Dev, More.
- **Continue Watching** shelf with progress bars.
- **For You** feed built locally from subscriptions, watch history, trending and your interests, with weights,
  hidden channels/videos ("Not interested", "Don't recommend channel"), Shorts/watched filters and three card densities.

**The NovaTube player**
- YouTube's official embedded player (IFrame API) inside a framed cinema surface with an integrated **control
  dock**: volume + slider, a hexagonal play/pause key flanked by previous/next, seek bar with **chapter markers**,
  buffered range and hover preview, time / remaining time, HD badge, playback settings, mini player, theater, fullscreen.
- **Quick-tools rail**: audio visualiser, captions, audio options, enhancements.
- Real **audio visualiser** using Windows WASAPI loopback (optional packages; spectrum of what your PC plays).
- Speed control, captions on/off + language, loop, autoplay-next with a countdown, resume where you left off.
- **Theater mode**, **fullscreen** with auto-hiding controls, **picture-in-picture mini player** that keeps
  playing (same player moved into an always-on-top window, no reload).
- Configurable keyboard shortcuts and mouse behaviour (double-click, wheel).
- Remembered volume, mute, speed, captions and layout.
- Below the player: title, views, date, tag chips, channel row with **Subscribe/Follow** and **Join**,
  like/dislike, share, save, Watch Later, more; expandable description with clickable links, #hashtags and
  timestamps; video facts; a **chapter strip** that seeks and highlights the current chapter.
- Sidebar with **Watch Next**, **Queue** (reorder, remove, shuffle, clear) and **Related** tabs.

**Channels, search, library**
- Channel pages: banner, avatar, handle, subscribers, videos, description, Subscribe/Follow, Join, tabs
  **Home** (trailer, latest uploads, featured playlists), **Videos** (Latest / Popular), **Shorts**,
  **Playlists**, **Community ↗**, **About** (description, links, stats) and in-channel search.
- Global search with suggestions (your history + optional online suggestions), filters (type, upload date,
  duration, sort), video/channel/playlist results, YouTube URLs pasted into the box open directly.
- Subscriptions feed, Discover (trending by category, live, game dev), Playlists (local + YouTube),
  Watch Later, History (watch + search, pause, per-item removal), Liked videos, notifications for new uploads.

**Settings** — Appearance, Playback, Interface, Search, Notifications, Account & API (API key test, quota
meter, OAuth client import), Storage (cache sizes, clear, export/import JSON), Keyboard shortcuts (editable,
conflict detection), About.

---

## Quick start (Windows)

Requirements: **Windows 10/11**, **Python 3.11+** (tested on 3.11 and 3.13), an internet connection.

```powershell
cd NovaTube
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Try it without any setup: `python main.py --demo` (sample Blender open movies, no API calls; your library in
demo mode is temporary).

Other flags: `--debug` (verbose log), `--data-dir PATH`, `--self-test` (checks that Qt WebEngine and the player page work, exits 0/1).

### 1. YouTube Data API key (required)

1. In [Google Cloud Console](https://console.cloud.google.com/projectcreate) create a project.
2. Enable **[YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com)**.
3. **APIs & Services → Credentials → Create credentials → API key** (optionally restrict it to the YouTube Data API v3).
4. Paste it on NovaTube's welcome screen (or *Settings → Account & API*). NovaTube validates it with a 1-unit request
   and stores it in **Windows Credential Manager**.

The default quota is **10,000 units/day**. NovaTube shows an estimate in *Settings → Account & API*.

### 2. Google sign-in (optional: subscribe, like, YouTube playlists, liked videos)

1. **APIs & Services → OAuth consent screen**: user type *External*, fill in the app name, add yourself under
   **Test users**. Scope used: `https://www.googleapis.com/auth/youtube`.
2. **Credentials → Create credentials → OAuth client ID → Application type: Desktop app**. Download the JSON.
3. *Settings → Account & API → Import client_secret.json…*, then **Sign in with Google**.

Sign-in opens Google's page in your browser (loopback redirect + PKCE); NovaTube never sees your password. The
refresh token is stored in Windows Credential Manager and can be revoked at
[Google Account → Third-party connections](https://myaccount.google.com/connections).
While your consent screen is in **Testing**, Google expires refresh tokens after **7 days** — just sign in again
(or publish the app to production).

Without signing in you can still **Follow** channels locally (uploads come from public channel feeds), keep
**local playlists**, **Watch Later** and **History**.

---

## Building the executable

```powershell
packaging\build.bat            # one-file  -> dist\NovaTube.exe
packaging\build.bat --onedir   # one-folder -> dist\NovaTube\NovaTube.exe (starts faster)
```

`build.ps1` creates `.venv`, installs `requirements.txt` + `requirements-dev.txt`, runs the tests and calls
PyInstaller with `packaging/novatube.spec` (icon, Windows version resource, bundled resources, UPX off, unused Qt
translations trimmed). No separate Python install is needed on the target PC.

Notes:
- Qt WebEngine (Chromium) is ~200 MB of the bundle. The **one-file** build unpacks itself to `%TEMP%` on every launch,
  so it starts a few seconds slower; the **one-folder** build is recommended for daily use.
- After building, `dist\NovaTube.exe --self-test` should print `SELF-TEST OK`.
- Regenerate the icon with `python packaging/make_icon.py`.
- If you distribute builds, set your own reverse-DNS client ID in `novatube/app/config.py` (`APP_ID`).

## Where your data lives

Everything goes to `%LOCALAPPDATA%\NovaTube` — never next to the executable:

| Path | Contents |
|---|---|
| `novatube.db` | SQLite: settings, history, search history, local playlists, Watch Later, queue, follows, hidden items, API cache, notifications, quota counter |
| `cache\images` | Thumbnail cache (trimmed to 400 MB) |
| `webengine` | The embedded player's browser profile (cookies, HTTP cache) |
| `logs\novatube.log` | Rotating log |
| Windows Credential Manager (`NovaTube`) | API key, OAuth client secret, refresh token |

---

## Keyboard shortcuts (defaults, editable in Settings)

| Key | Action | Key | Action |
|---|---|---|---|
| Space / K | Play / pause | F | Fullscreen |
| ← / → | −5 s / +5 s | T | Theater mode |
| J / L | −10 s / +10 s | I | Mini player |
| ↑ / ↓ | Volume | C | Captions |
| M | Mute | Shift+N / Shift+P | Next / previous |
| Shift+> / Shift+< | Speed up / down | 0–9 | Jump to 0–90 % |
| Ctrl+K or / | Search | Alt+← / Alt+→ | Back / forward |
| Ctrl+B | Sidebar | Ctrl+Shift+L | Theme |
| Ctrl+, | Settings | F5 / F11 | Refresh / fullscreen window |

Player keys are only active while a player is on screen, so Space and the arrow keys scroll normally elsewhere.

---

## How NovaTube stays within YouTube's rules — and what that means

NovaTube follows the **YouTube API Services Terms** and **Required Minimum Functionality (RMF)**. Some of the
requested ideas run into platform rules or API gaps; here is what NovaTube does instead:

| Topic | Platform reality | NovaTube's approach |
|---|---|---|
| Controls on top of the video | RMF forbids overlays, frames or other elements in front of any part of the embedded player. | The dock sits **under** the video and the tools rail **beside** it, inside NovaTube's frame. Error/idle messages replace the player surface rather than covering it. |
| Client identification | RMF requires an HTTPS `Referer` identifying the app. | The player page is loaded with base URL `https://com.novatube.desktop/`, so Chromium sends that Referer (verified). Requests to that pseudo-host are blocked locally. |
| Quality selection | The IFrame API's quality functions no longer work. | Quality is **Auto** (shown honestly with an explanation); larger player sizes get higher resolutions; optional YouTube built-in controls expose YouTube's own quality menu. |
| Captions | Runtime caption switching isn't part of the documented API. | Uses documented `cc_load_policy` / `cc_lang_pref`; toggling reloads the player at the same position. |
| Video "enhancements" | The player may not be modified. | Enhancements act **around** the player: ambient glow from thumbnail colours, dimming the UI, resume, pause-on-minimise. The picture is never altered. |
| Audio visualiser | The iframe's audio can't be read. | Real spectrum from Windows WASAPI loopback of your PC's output (optional packages). |
| Picture-in-picture | Browser PiP can't target the cross-origin video. | NovaTube's own always-on-top mini-player window (the live player moves into it). |
| Autoplay | Automatic playback only while the player is visible. | Autoplay-next waits until the player (or mini player) is visible. |
| Ads, restrictions | Must not be bypassed. | Untouched; clicks on the video still reach YouTube's player. |
| Downloads | Not available via the API and against YouTube's Terms of Service. | Not included. |
| Verification badges | Not exposed by the Data API. | Not shown (no guessing). |
| Dislike counts | Hidden by YouTube since 2021. | Dislike works as an action; only like counts are shown. |
| Related videos | `relatedToVideoId` was retired in 2023. | Related = topic search (100 units, cached 24 h); Watch Next = queue + channel uploads + your feed. |
| Home feed / recommendations | No personal home feed in the API. | Local, transparent recommendation engine you can tune. |
| Watch history, Watch Later | Not accessible through the API. | Stored locally by NovaTube. |
| Notifications | No API. | New uploads detected from public channel RSS feeds (no quota). |
| Community posts, memberships, channel link section | Not available via the API. | Community tab and **Join** open youtube.com; About links are extracted from the channel description. |
| Chapter thumbnails | No frames at arbitrary times. | Chapters are parsed from the description using YouTube's rules; card images use YouTube's auto-generated stills nearest to each chapter (falls back to the thumbnail). |

**Quota costs (documented):** search 100 · most list calls 1 · rate / subscribe / playlist edits 50. NovaTube caches
responses in SQLite (with stale fallback when offline or out of quota), merges identical in-flight requests and
uses RSS feeds wherever possible.

**About the name and logo:** YouTube's branding guidelines forbid using "YouTube" or variants in app names and marks or trade dress
that are confusingly similar to YouTube's (including colour combinations and product icons). That's fine for personal use, but if
you plan to publish NovaTube or request a quota audit, consider a name and mark that don't echo "…Tube" and a red play button.
The name, colours and logo live in `config.py`, `ui/themes/palette.py` and `ui/themes/icons.py`.

---

## Architecture

```
main.py                     entry point
novatube/
  app/          application bootstrap, config & paths, settings, router, shortcuts, service context
  database/     SQLite (thread-local connections, WAL), migrations, repositories, local models
  services/
    youtube/    REST client (quota, errors), cached high-level service, models, parsing, RSS, demo backend
    authentication/  OAuth 2.0 loopback + PKCE, secure secret storage, account manager
    playback/   queue, WASAPI visualiser
    recommendations/ For You engine
    cache/      image loader (memory LRU + disk)
    library.py  history, Watch Later, local playlists, follows, hidden items, export/import
    notifications.py, network.py, tasks.py (thread pool -> UI thread), http.py
  ui/
    themes/     palettes, stylesheet generator, icon set, fonts, theme manager
    components/ cards, thumbnails, grids, top bar, sidebar, popovers, toasts, menus, tabs…
    player/     WebEngine host + JS bridge, NovaPlayer, dock, controls, popovers, chapters, side panel, mini player
    pages/      home, discover, subscriptions, playlists, history, liked, channel, watch, search, settings, setup
    dialogs/    playlist, feed customisation, video info, sign-in
  resources/    fonts (Barlow, OFL), player page
packaging/      PyInstaller spec, version info, build scripts, icon generator
tests/          unit tests + headless end-to-end UI tests
```

Network and disk work runs on worker threads (`TaskRunner`), and results come back to the UI thread through Qt
signals, so the UI never blocks.

## Tests

```powershell
$env:QT_QPA_PLATFORM="offscreen"; python -m pytest            # everything (~2 min)
python -m pytest -m "not slow"                                # unit tests only
```

The slow tests start the real UI (demo data, offscreen) in separate processes: they render every page and drive the
player through theater, fullscreen, mini player, popovers, queue, autoplay countdown and theme switches.

## Troubleshooting

- **Player shows "Error 153 / configuration error"**: the embed didn't get a Referer. Don't load the player page
  from a file; NovaTube already sets it. Check proxies or extensions that strip Referer headers.
- **"Daily quota is used up"**: cached content keeps working; quota resets at midnight Pacific Time.
- **Sign-in expires weekly**: your OAuth consent screen is in *Testing* (see above).
- **Antivirus flags the one-file exe**: one-file PyInstaller apps unpack to `%TEMP%`; prefer the one-folder build.
- Logs: *Settings → About → Open log folder*.

## Legal

By using NovaTube you agree to the [YouTube Terms of Service](https://www.youtube.com/t/terms). NovaTube uses YouTube
API Services; see the [Google Privacy Policy](https://policies.google.com/privacy) and [PRIVACY.md](PRIVACY.md).
Third-party licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
