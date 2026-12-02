"""Probe whether qtframelesskit Acrylic gives a real blurred desktop behind.

This is a UI-technology preflight, not part of the product UI.
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from capture_final_p0a import minimize_covering, restore_windows, set_topmost

from chronoglass.ui.icons import make_app_icon
from chronoglass.ui.theme import app_font, build_stylesheet, set_mode

OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)


class Pattern(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        screen = QGuiApplication.primaryScreen().geometry()
        self.setGeometry(screen)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()
        bands = ["#F4D35E", "#EE964B", "#F95738", "#0D3B66", "#3A86FF", "#8338EC", "#06D6A0"]
        band_w = rect.width() // len(bands) + 1
        for i, color in enumerate(bands):
            p.fillRect(QRect(i * band_w, 0, band_w + 1, rect.height()), QColor(color))
        p.setPen(QPen(QColor("#FFFFFF"), 10))
        for i in range(12):
            p.drawLine(0, 80 + i * 62, rect.width(), 20 + i * 62)
        # Keep the pattern bright; the Acrylic tint should be the only dark layer.
        p.end()


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(app_font())
    app.setWindowIcon(make_app_icon())
    set_mode("dark")
    app.setStyleSheet(build_stylesheet())
    stage = Pattern()
    stage.show()
    QTest.qWait(300)
    set_topmost(int(stage.winId()))

    from qtframelesskit import FramelessAcrylicDialog

    try:
        dialog = FramelessAcrylicDialog(
            parent=None,
            hint=[],
            flags=[],
            gradientColor="FFFFFF10",
        )
        dialog.setTitleBarVisible(False)
        dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        dialog.setAutoFillBackground(False)
        dialog.setStyleSheet("background: transparent; border: none;")
    except Exception as exc:
        print("ACRYLIC DIALOG FAILED:", exc, flush=True)
        return 1
    dialog.resize(720, 430)
    screen = QGuiApplication.primaryScreen().geometry()
    dialog.move(screen.center().x() - 360, screen.center().y() - 215)
    label = QLabel(
        "ACRYLIC / 26H2\n如果背景色带被柔化，说明这里是真背景模糊。\nThis label is intentionally transparent."
    )
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet("color:#FFFFFF; font-size:20px; font-weight:600; background:transparent;")
    layout = dialog.layout()
    if layout is None:
        layout = QVBoxLayout(dialog)
    layout.addWidget(label)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    QTest.qWait(700)
    set_topmost(int(dialog.winId()))
    QTest.qWait(500)

    dpr = QGuiApplication.primaryScreen().devicePixelRatio()
    full = QGuiApplication.primaryScreen().grabWindow(0)
    r = dialog.frameGeometry()
    x = max(0, int(r.x() * dpr) - 30)
    y = max(0, int(r.y() * dpr) - 30)
    w = min(full.width() - x, int(r.width() * dpr) + 60)
    h = min(full.height() - y, int(r.height() * dpr) + 60)
    path = OUT / "p0a_acrylic_probe.png"
    full.copy(x, y, w, h).save(str(path), "PNG")
    print(f"saved {path} {w}x{h}", flush=True)
    dialog.close()
    stage.close()
    QTest.qWait(200)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
