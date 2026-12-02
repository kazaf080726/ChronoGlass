"""Global hotkeys Ctrl+Alt+P / Ctrl+Alt+R on Windows.

Other desktop tools sometimes reserve Ctrl+Alt+P (screen recorders, remote
support).  If the primary combination is taken we keep the feature usable with
Ctrl+Alt+Shift+P and report the fallback instead of failing silently.
"""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_P = 0x50
VK_R = 0x52
HOTKEY_PAUSE = 0xB001
HOTKEY_RESUME = 0xB002
ERROR_HOTKEY_ALREADY_REGISTERED = 1409


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        try:
            data = bytes(event_type)
            if data not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                return False, 0
            msg = wintypes.MSG.from_address(int(message))
            if msg.message != WM_HOTKEY:
                return False, 0
            self._callback(int(msg.wParam))
            return True, 0
        except Exception:
            logger.exception("Hotkey native filter failed")
            return False, 0


class HotkeyManager(QObject):
    pause_requested = Signal()
    resume_requested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._filter: _Filter | None = None
        self._hwnd: int = 0
        self._registered: list[int] = []
        self.pause_label = "Ctrl+Alt+P"
        self.resume_label = "Ctrl+Alt+R"
        self.used_fallback = False
        self.last_error = ""

    def _dispatch(self, hotkey_id: int) -> None:
        logger.info("Hotkey pressed: id=%s", hotkey_id)
        if hotkey_id == HOTKEY_PAUSE:
            self.pause_requested.emit()
        elif hotkey_id == HOTKEY_RESUME:
            self.resume_requested.emit()

    def _register_one(self, user32, hotkey_id: int, mods: int, vk: int) -> bool:
        user32.RegisterHotKey.restype = wintypes.BOOL
        ctypes.set_last_error(0)
        return bool(user32.RegisterHotKey(self._hwnd, hotkey_id, mods, vk))

    def register(self, hwnd: int) -> tuple[bool, str]:
        self.unregister()
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._hwnd = int(hwnd)
        self._filter = _Filter(self._dispatch)
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is None:
            return False, "QApplication 尚未创建"
        app.installNativeEventFilter(self._filter)
        modifiers = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
        fallback_mods = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT
        failures: list[str] = []

        if self._register_one(user32, HOTKEY_PAUSE, modifiers, VK_P):
            self.pause_label = "Ctrl+Alt+P"
            self._registered.append(HOTKEY_PAUSE)
            logger.info("Registered global hotkey Ctrl+Alt+P")
        elif self._register_one(user32, HOTKEY_PAUSE, fallback_mods, VK_P):
            self.pause_label = "Ctrl+Alt+Shift+P"
            self._registered.append(HOTKEY_PAUSE)
            self.used_fallback = True
            logger.warning("Ctrl+Alt+P occupied; registered Ctrl+Alt+Shift+P instead")
        else:
            error = ctypes.get_last_error()
            self.pause_label = "未注册"
            failures.append(f"暂停热键注册失败 (WinError {error})")
            logger.warning("Could not register pause hotkey: %s", error)

        if self._register_one(user32, HOTKEY_RESUME, modifiers, VK_R):
            self.resume_label = "Ctrl+Alt+R"
            self._registered.append(HOTKEY_RESUME)
            logger.info("Registered global hotkey Ctrl+Alt+R")
        elif self._register_one(user32, HOTKEY_RESUME, fallback_mods, VK_R):
            self.resume_label = "Ctrl+Alt+Shift+R"
            self._registered.append(HOTKEY_RESUME)
            self.used_fallback = True
            logger.warning("Ctrl+Alt+R occupied; registered Ctrl+Alt+Shift+R instead")
        else:
            error = ctypes.get_last_error()
            self.resume_label = "未注册"
            failures.append(f"恢复热键注册失败 (WinError {error})")
            logger.warning("Could not register resume hotkey: %s", error)

        if failures:
            self.last_error = "；".join(failures)
            self.unregister()
            return False, self.last_error
        message = f"{self.pause_label} 暂停，{self.resume_label} 恢复"
        if self.used_fallback:
            message += "（Ctrl+Alt+P 被其它程序占用，已自动使用备用组合）"
        return True, message

    def unregister(self) -> None:
        if self._filter is not None:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self._filter)
            self._filter = None
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        for hotkey_id in self._registered:
            try:
                user32.UnregisterHotKey(self._hwnd, hotkey_id)
            except Exception:
                logger.exception("UnregisterHotKey failed")
        self._registered.clear()
        self.used_fallback = False

    @property
    def registered(self) -> bool:
        return len(self._registered) == 2
