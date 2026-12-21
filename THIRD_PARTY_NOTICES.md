# Third-party notices

NovaTube bundles or depends on the following components.

| Component | Licence | Notes |
|---|---|---|
| Qt for Python (PySide6, Shiboken6) and Qt 6 incl. Qt WebEngine (Chromium) | LGPL-3.0 (Qt), plus Chromium's BSD-style and third-party licences | Used as dynamically linked libraries. When distributing builds, follow the LGPL obligations (for example, ship the licence texts and allow replacing the Qt libraries; the one-folder build makes this straightforward). |
| Barlow and Barlow Semi Condensed typefaces (Jeremy Tribby) | SIL Open Font License 1.1 | `novatube/resources/fonts/OFL.txt` |
| requests, urllib3, idna, certifi, charset-normalizer | Apache-2.0 / MIT / BSD / MPL-2.0 | HTTP client |
| keyring, pywin32-ctypes | MIT / BSD-3-Clause | Windows Credential Manager access |
| tzdata | Apache-2.0 | Pacific-time quota day |
| numpy (optional) | BSD-3-Clause | Audio visualiser |
| PyAudioWPatch (optional) | MIT (PortAudio: MIT) | WASAPI loopback capture |

YouTube and the YouTube logo are trademarks of Google LLC. NovaTube is not affiliated with Google or YouTube.
