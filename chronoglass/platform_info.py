"""Small, defensive Windows capability helpers.

Nothing in this module is allowed to crash the application.  Windows 11 26H2
is new enough that a build number alone is never treated as proof that a DWM
feature will render correctly; every caller gets a real return value.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

WIN11_22H2_BUILD = 22621
WIN11_24H2_BUILD = 26100
WIN11_26H2_BUILD = 26300


def _windows_version() -> tuple[int, int, int]:
    try:
        version = sys.getwindowsversion()
        return int(version.major), int(version.minor), int(version.build)
    except Exception:
        return 0, 0, 0


def _read_ubr() -> int:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "UBR")
            return int(value)
    except Exception:
        return 0


def _read_display_version() -> str:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "DisplayVersion")
            return str(value)
    except Exception:
        return ""


def transparency_enabled() -> bool:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "EnableTransparency")
            return bool(value)
    except Exception:
        return False


def composition_enabled() -> bool:
    try:
        enabled = ctypes.c_int(0)
        dwmapi = ctypes.windll.dwmapi
        result = dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
        return result == 0 and bool(enabled.value)
    except Exception:
        logger.exception("DwmIsCompositionEnabled failed")
        return False


def try_enable_per_monitor_v2() -> bool:
    """Best-effort explicit PMv2 before Qt creates its windows.

    Qt 6 normally does this itself.  Setting it here also helps a packaged
    executable whose manifest may be minimal.  A failure (for example because
    Qt already set it) is harmless.
    """
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == -4
        user32 = ctypes.windll.user32
        result = user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return bool(result)
    except Exception:
        return False


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _is_frozen() -> bool:
    """True for Nuitka/PyInstaller-style builds, false for a Python venv."""
    if getattr(sys, "frozen", False):
        return True
    if "__compiled__" in globals():
        return True
    executable = Path(sys.executable).name.lower()
    return not (executable.startswith("python") or executable.startswith("pythonw"))


def _write_probe(target: Path) -> bool:
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def data_root() -> Path:
    """Portable data directory, with a LocalAppData fallback.

    P0-B persists config/backups/state here.  Tests may set
    ``CHRONOGLASS_DATA_DIR`` to isolate themselves.
    """
    override = os.environ.get("CHRONOGLASS_DATA_DIR")
    if override:
        target = Path(override)
        target.mkdir(parents=True, exist_ok=True)
        return target
    if getattr(sys, "frozen", False) or "__compiled__" in globals() or _is_frozen():
        base = Path(sys.executable).resolve().parent
    else:
        base = project_root()
    target = base / "data"
    if _write_probe(target):
        return target
    fallback = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChronoGlass" / "data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def logs_root() -> Path:
    """Log directory next to the app, with test override and fallback."""
    override = os.environ.get("CHRONOGLASS_LOG_DIR")
    if override:
        target = Path(override)
        target.mkdir(parents=True, exist_ok=True)
        return target
    if getattr(sys, "frozen", False) or "__compiled__" in globals() or _is_frozen():
        target = Path(sys.executable).resolve().parent / "logs"
    else:
        target = project_root() / "logs"
    if _write_probe(target):
        return target
    fallback = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChronoGlass" / "logs"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


@dataclass(frozen=True)
class PlatformReport:
    build: int
    ubr: int
    display_version: str
    is_windows: bool
    is_win11: bool
    is_26h2: bool
    composition: bool
    transparency: bool

    @property
    def version_text(self) -> str:
        suffix = f".{self.ubr}" if self.ubr else ""
        return f"{self.display_version or 'Windows'} · Build {self.build}{suffix}"

    @property
    def badge(self) -> str:
        if self.is_26h2:
            return "26H2"
        if self.build >= WIN11_24H2_BUILD:
            return "24H2+"
        if self.is_win11:
            return "Windows 11"
        return "Windows"


def detect_platform() -> PlatformReport:
    major, _minor, build = _windows_version()
    is_windows = sys.platform == "win32"
    is_win11 = is_windows and build >= 22000
    is_26h2 = is_windows and build >= WIN11_26H2_BUILD
    return PlatformReport(
        build=build,
        ubr=_read_ubr(),
        display_version=_read_display_version(),
        is_windows=is_windows,
        is_win11=is_win11,
        is_26h2=is_26h2,
        composition=composition_enabled() if is_windows else False,
        transparency=transparency_enabled() if is_windows else False,
    )
