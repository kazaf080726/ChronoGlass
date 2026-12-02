"""Single source of truth for the application version and display names."""

from __future__ import annotations

__version__ = "0.4.2"

APP_NAME = "ChronoGlass"
APP_NAME_ZH = "时序播放器"
APP_TITLE = f"{APP_NAME} · {APP_NAME_ZH}"

# Fixed public release source.  These values are deliberately not editable in
# the UI: users only click "check for updates".
GITHUB_OWNER = "kazaf080726"
GITHUB_REPO = "ChronoGlass"
UPDATE_REPO = f"{GITHUB_OWNER}/{GITHUB_REPO}"
RELEASE_ZIP_NAME = "ChronoGlass-win64.zip"
RELEASE_EXE_NAME = "ChronoGlass-win64.exe"
