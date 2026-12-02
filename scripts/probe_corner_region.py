"""Probe a custom 16px window region on top of DWM rounding (UI experiment)."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from capture_final_p0a import CaptureStage, minimize_covering, restore_windows, set_topmost

from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
user32.SetWindowRgn.restype = ctypes.c_int
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    stage = CaptureStage()
    stage.show()
    stage.lower()
    window = ChronoGlassMainWindow()
    window.show()
    window.raise_()
    QTest.qWait(800)
    try:
        window._show_animation.stop()
    except Exception:
        pass
    window.setWindowOpacity(1.0)
    hwnd = int(window.winId())
    dpr = window.devicePixelRatioF()
    width = int(window.width() * dpr)
    height = int(window.height() * dpr)
    radius = int(16 * dpr)
    rgn = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, radius * 2, radius * 2)
    result = user32.SetWindowRgn(hwnd, rgn, True)
    print(f"SetWindowRgn result={result} hwnd={hwnd} size={width}x{height} radius={radius}", flush=True)
    QTest.qWait(400)
    set_topmost(hwnd)
    our_pid = int(ctypes.windll.kernel32.GetCurrentProcessId())
    hidden = minimize_covering(window.frameGeometry(), our_pid)
    QTest.qWait(300)
    screen = QGuiApplication.primaryScreen()
    full = screen.grabWindow(0)
    rect = window.frameGeometry()
    x = max(0, int(rect.x() * dpr) - 30)
    y = max(0, int(rect.y() * dpr) - 30)
    w = min(full.width() - x, int(rect.width() * dpr) + 60)
    h = min(full.height() - y, int(rect.height() * dpr) + 60)
    path = OUT / "p0a_corner_region_probe.png"
    full.copy(x, y, w, h).save(str(path), "PNG")
    print(f"saved {path} {w}x{h}", flush=True)
    restore_windows(hidden)
    stage.close()
    window.close()
    QTest.qWait(100)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
