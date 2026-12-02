"""Native Windows toast with a QSystemTrayIcon fallback."""

from __future__ import annotations

import logging

from PySide6.QtWidgets import QSystemTrayIcon

logger = logging.getLogger(__name__)

try:
    from windows_toasts import Toast, WindowsToaster

    WINDOWS_TOASTS_AVAILABLE = True
    WINDOWS_TOASTS_ERROR = ""
except Exception as exc:  # pragma: no cover - dependency is pinned but fail safe
    Toast = None  # type: ignore[assignment]
    WindowsToaster = None  # type: ignore[assignment]
    WINDOWS_TOASTS_AVAILABLE = False
    WINDOWS_TOASTS_ERROR = str(exc)
    logger.warning("windows-toasts unavailable: %s", exc)


class Notifier:
    def __init__(self, tray: QSystemTrayIcon | None = None) -> None:
        self.tray = tray
        self.native_available = False
        self._toaster = None
        if WINDOWS_TOASTS_AVAILABLE:
            try:
                self._toaster = WindowsToaster("ChronoGlass")
                self.native_available = True
            except Exception:
                logger.exception("Could not create WindowsToaster")
                self.native_available = False

    def _icon(self, tone: str) -> QSystemTrayIcon.MessageIcon:
        if tone == "danger":
            return QSystemTrayIcon.MessageIcon.Critical
        if tone in ("warning", "accent"):
            return QSystemTrayIcon.MessageIcon.Warning
        return QSystemTrayIcon.MessageIcon.Information

    def notify(self, title: str, message: str, tone: str = "accent") -> bool:
        """Show a native toast; fall back to the tray, never crash."""
        logger.info("NOTIFY [%s] %s | %s", tone, title, message)
        if self.native_available and self._toaster is not None:
            try:
                toast = Toast()
                toast.text_fields = [title, message]
                self._toaster.show_toast(toast)
                return True
            except Exception:
                logger.exception("Native toast failed; falling back to tray")
                self.native_available = False
        if self.tray is not None and self.tray.isVisible():
            try:
                self.tray.showMessage(title, message, self._icon(tone), 5000)
                return True
            except Exception:
                logger.exception("Tray notification failed")
        return False
