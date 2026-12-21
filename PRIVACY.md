# NovaTube privacy notice

NovaTube is a desktop application that uses **YouTube API Services**. By using NovaTube you agree to the
[YouTube Terms of Service](https://www.youtube.com/t/terms); Google's handling of data is described in the
[Google Privacy Policy](https://policies.google.com/privacy).

## What NovaTube stores, and where

All data stays **on your computer** in `%LOCALAPPDATA%\NovaTube`. NovaTube has no servers and sends nothing
to its authors.

- **Settings, library and caches** (SQLite): watch and search history, resume positions, local playlists,
  Watch Later, play queue, locally followed channels, hidden videos/channels, notifications, cached YouTube
  metadata (refreshed or deleted automatically; you can clear it in *Settings → Storage*), thumbnail images.
- **Credentials** in Windows Credential Manager: your YouTube Data API key, your OAuth client secret and the
  OAuth refresh token. NovaTube never asks for or stores your Google password.
- **Player profile**: cookies and cache of YouTube's embedded player (like a browser would).

## What is sent to Google / YouTube

- API requests needed for what you do (search, video details, channels, playlists; with sign-in: subscriptions,
  ratings, playlist edits), authenticated with your own API key or Google account.
- Video playback through YouTube's embedded player, which identifies NovaTube via the HTTP Referer.
- Public channel RSS feeds (uploads of channels you follow or subscribe to).
- If *Online suggestions* is on: the text you type in the search box, to Google's suggestion service.

## Your controls

- Clear history, search history, caches or everything in *Settings → Storage*; export or import your data.
- Pause watch history on the History page.
- Sign out in *Settings → Account & API*; revoke NovaTube's access anytime at
  [Google Account → Third-party connections](https://myaccount.google.com/connections).
- Deleting `%LOCALAPPDATA%\NovaTube` and the `NovaTube` entries in Credential Manager removes everything.
