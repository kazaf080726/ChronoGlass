"""P1 global hotkey registration + WM_HOTKEY dispatch test."""
from __future__ import annotations

import ctypes
import sys
import tempfile
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.core.config_store import ConfigStore
from chronoglass.core.hotkeys import HOTKEY_PAUSE, HOTKEY_RESUME, WM_HOTKEY
from chronoglass.core.models import AppConfig
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(name)
    print(("[PASS] " if condition else "[FAIL] ") + name + (" " + str(detail) if detail else ""), flush=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="chronoglass_p1_hotkey_"))
    store = ConfigStore(tmp / "data")
    store.save(AppConfig(), reason="seed")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    window = ChronoGlassMainWindow(store, store.load())
    window.show()
    QTest.qWait(400)
    manager = window._hotkey_manager
    check("热键管理器存在", manager is not None)
    if manager is None:
        window._quit_app()
        return 1
    check("暂停/恢复热键均已注册", manager.registered)
    check("热键标签可用", bool(manager.pause_label) and bool(manager.resume_label), (manager.pause_label, manager.resume_label))
    hwnd = int(window.winId())
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.PostMessageW(hwnd, WM_HOTKEY, HOTKEY_PAUSE, 0)
    QTest.qWait(300)
    check("WM_HOTKEY 暂停生效", window._paused_all is True)
    user32.PostMessageW(hwnd, WM_HOTKEY, HOTKEY_RESUME, 0)
    QTest.qWait(300)
    check("WM_HOTKEY 恢复生效", window._paused_all is False)
    out = ROOT / "docs" / "p1_hotkey_test.log"
    out.write_text(
        f"P1 hotkey test\nresult: {len(PASS)} passed, {len(FAIL)} failed\n"
        f"pause={manager.pause_label} resume={manager.resume_label} fallback={manager.used_fallback}\n\n"
        + "\n".join("[PASS] " + name for name in PASS)
        + "\n"
        + "\n".join("[FAIL] " + name for name in FAIL),
        encoding="utf-8",
    )
    print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed", flush=True)
    window._quit_app()
    QTest.qWait(200)
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
