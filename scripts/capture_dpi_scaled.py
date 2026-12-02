"""Capture the prototype at a Qt scale factor on the controlled stage.

This is a rendering/responsive simulation.  It uses QT_SCALE_FACTOR on the
host's 1600x900 display; real Windows system-DPI acceptance still needs a
display configured at 125%/150%/200%.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from capture_final_p0a import CaptureStage, minimize_covering, restore_windows, set_topmost
from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.main_window import ChronoGlassMainWindow
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode, set_performance_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> int:
    label = os.environ.get("CHRONO_DPI_LABEL", "unknown")
    scale = float(os.environ.get("QT_SCALE_FACTOR", "1"))
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    set_performance_mode(False)
    app.setStyleSheet(build_stylesheet())

    stage = CaptureStage()
    stage.show()
    stage.lower()
    QTest.qWait(100)
    window = ChronoGlassMainWindow()
    window.show()
    window.raise_()
    window.activateWindow()
    QTest.qWait(700)
    try:
        window._show_animation.stop()
    except Exception:
        pass
    window.setWindowOpacity(1.0)
    QTest.qWait(200)
    our_pid = int(__import__("ctypes").windll.kernel32.GetCurrentProcessId())
    set_topmost(int(window.winId()))
    minimized = minimize_covering(window.frameGeometry(), our_pid)
    QTest.qWait(300)

    screen = QGuiApplication.primaryScreen()
    full = screen.grabWindow(0)
    dpr = full.devicePixelRatioF() or screen.devicePixelRatio()
    rect = window.frameGeometry()
    logical_margin = 8 if scale >= 1.9 else 18
    px_margin = int(logical_margin * dpr)
    x = max(0, int(rect.x() * dpr) - px_margin)
    y = max(0, int(rect.y() * dpr) - px_margin)
    w = min(full.width() - x, int(rect.width() * dpr) + px_margin * 2)
    h = min(full.height() - y, int(rect.height() * dpr) + px_margin * 2)
    path = OUT / f"p0a_dpi_{label}.png"
    full.copy(x, y, w, h).save(str(path), "PNG")
    print(
        f"label={label} scale={scale} logical_screen={screen.geometry().width()}x{screen.geometry().height()} "
        f"window={window.width()}x{window.height()} dpr={dpr:.2f} full={full.width()}x{full.height()} "
        f"crop=({x},{y},{w},{h}) file={path}",
        flush=True,
    )
    restore_windows(minimized)
    stage.close()
    window.close()
    QTest.qWait(100)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
