"""Tiny vector icon set drawn with QPainter — no external asset dependency."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def _pen(painter: QPainter, color: QColor, width: float) -> None:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def draw_icon(
    painter: QPainter,
    name: str,
    rect: QRectF | QRect,
    color: QColor | str,
    width: float = 1.7,
) -> None:
    """Draw a 24x24-grid icon into ``rect``."""
    if isinstance(color, str):
        color = QColor(color)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.x(), rect.y())
    painter.scale(rect.width() / 24.0, rect.height() / 24.0)
    _pen(painter, color, width)

    if name == "clock":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawLine(QPointF(12, 7.5), QPointF(12, 12.4))
        painter.drawLine(QPointF(12, 12.4), QPointF(15.2, 14.3))
    elif name == "play":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        path = QPainterPath()
        path.moveTo(8.4, 5.7)
        path.lineTo(18.4, 12.0)
        path.lineTo(8.4, 18.3)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "pause":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(7.2, 5.5, 3.3, 13), 1.2, 1.2)
        painter.drawRoundedRect(QRectF(13.5, 5.5, 3.3, 13), 1.2, 1.2)
    elif name == "plus":
        painter.drawLine(QPointF(12, 5), QPointF(12, 19))
        painter.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == "close":
        painter.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        painter.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif name == "check":
        path = QPainterPath()
        path.moveTo(5.2, 12.3)
        path.lineTo(10.1, 17.0)
        path.lineTo(18.9, 7.4)
        painter.drawPath(path)
    elif name == "edit":
        path = QPainterPath()
        path.moveTo(5.0, 19.0)
        path.lineTo(5.9, 14.3)
        path.lineTo(15.6, 4.6)
        path.quadTo(16.7, 3.5, 17.8, 4.6)
        path.quadTo(18.9, 5.7, 17.8, 6.8)
        path.lineTo(8.1, 16.5)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(14.5, 5.7), QPointF(17.2, 8.4))
    elif name == "trash":
        painter.drawLine(QPointF(5.0, 7.0), QPointF(19.0, 7.0))
        painter.drawLine(QPointF(9.2, 7.0), QPointF(9.8, 4.8))
        painter.drawLine(QPointF(9.8, 4.8), QPointF(14.2, 4.8))
        painter.drawLine(QPointF(14.2, 4.8), QPointF(14.8, 7.0))
        path = QPainterPath()
        path.moveTo(6.8, 7.0)
        path.lineTo(7.6, 19.2)
        path.quadTo(7.7, 20.4, 8.9, 20.4)
        path.lineTo(15.1, 20.4)
        path.quadTo(16.3, 20.4, 16.4, 19.2)
        path.lineTo(17.2, 7.0)
        painter.drawPath(path)
        painter.drawLine(QPointF(10.4, 10.2), QPointF(10.7, 17.2))
        painter.drawLine(QPointF(13.6, 10.2), QPointF(13.3, 17.2))
    elif name == "skip":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        path = QPainterPath()
        path.moveTo(6.0, 5.8)
        path.lineTo(15.8, 12.0)
        path.lineTo(6.0, 18.2)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawRoundedRect(QRectF(17.2, 5.6, 1.9, 12.8), 0.9, 0.9)
    elif name == "settings":
        for y, knob in ((7.0, 9.2), (12.0, 15.2), (17.0, 8.0)):
            painter.drawLine(QPointF(4.2, y), QPointF(19.8, y))
            painter.setBrush(color)
            painter.drawEllipse(QPointF(knob, y), 2.1, 2.1)
    elif name == "sun":
        painter.drawEllipse(QRectF(8, 8, 8, 8))
        for i in range(8):
            angle = math.radians(i * 45)
            inner = 6.9
            outer = 4.4
            painter.drawLine(
                QPointF(12 + math.cos(angle) * inner, 12 + math.sin(angle) * inner),
                QPointF(12 + math.cos(angle) * outer, 12 + math.sin(angle) * outer),
            )
    elif name == "moon":
        path = QPainterPath()
        path.moveTo(16.8, 16.4)
        path.cubicTo(11.3, 18.2, 6.7, 13.8, 8.3, 8.1)
        path.cubicTo(9.1, 5.4, 11.4, 4.1, 13.4, 4.2)
        path.cubicTo(10.3, 5.8, 9.3, 9.7, 11.1, 12.6)
        path.cubicTo(12.6, 15.0, 14.9, 16.2, 16.8, 16.4)
        path.closeSubpath()
        painter.drawPath(path)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(18.0, 6.0), 0.9, 0.9)
    elif name == "bolt":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        path = QPainterPath()
        path.moveTo(13.4, 2.8)
        path.lineTo(5.2, 13.4)
        path.lineTo(11.0, 13.4)
        path.lineTo(9.7, 21.2)
        path.lineTo(18.9, 10.1)
        path.lineTo(12.8, 10.1)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "file":
        path = QPainterPath()
        path.moveTo(6.0, 3.6)
        path.lineTo(14.4, 3.6)
        path.lineTo(19.0, 8.3)
        path.lineTo(19.0, 20.4)
        path.lineTo(6.0, 20.4)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(14.2, 3.8), QPointF(14.2, 8.5))
        painter.drawLine(QPointF(14.2, 8.5), QPointF(18.8, 8.5))
        painter.drawLine(QPointF(9.2, 12.5), QPointF(15.8, 12.5))
        painter.drawLine(QPointF(9.2, 16.0), QPointF(14.1, 16.0))
    elif name == "video":
        painter.drawRoundedRect(QRectF(3.4, 5.8, 17.2, 12.4), 2.4, 2.4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        path = QPainterPath()
        path.moveTo(10.1, 9.0)
        path.lineTo(15.4, 12.0)
        path.lineTo(10.1, 15.0)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "music":
        painter.drawLine(QPointF(9.0, 17.6), QPointF(9.0, 6.0))
        painter.drawLine(QPointF(9.0, 6.0), QPointF(18.0, 4.2))
        painter.drawLine(QPointF(18.0, 4.2), QPointF(18.0, 15.8))
        painter.setBrush(color)
        painter.drawEllipse(QRectF(5.6, 16.2, 5.4, 4.4))
        painter.drawEllipse(QRectF(14.6, 14.2, 5.4, 4.4))
    elif name == "presentation":
        painter.drawRoundedRect(QRectF(3.8, 4.4, 16.4, 11.4), 1.8, 1.8)
        painter.drawLine(QPointF(12, 15.8), QPointF(12, 19.6))
        painter.drawLine(QPointF(8.0, 19.8), QPointF(16.0, 19.8))
        painter.drawLine(QPointF(7.2, 12.8), QPointF(10.4, 9.2))
        painter.drawLine(QPointF(10.4, 9.2), QPointF(13.0, 11.7))
        painter.drawLine(QPointF(13.0, 11.7), QPointF(16.8, 7.5))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.8, 6.6)
        path.lineTo(10.0, 6.6)
        path.lineTo(12.0, 8.8)
        path.lineTo(20.2, 8.8)
        path.lineTo(20.2, 19.0)
        path.lineTo(3.8, 19.0)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "chevron-down":
        path = QPainterPath()
        path.moveTo(7.0, 9.4)
        path.lineTo(12.0, 14.4)
        path.lineTo(17.0, 9.4)
        painter.drawPath(path)
    elif name == "chevron-right":
        path = QPainterPath()
        path.moveTo(9.4, 6.8)
        path.lineTo(14.4, 12.0)
        path.lineTo(9.4, 17.2)
        painter.drawPath(path)
    elif name == "calendar":
        painter.drawRoundedRect(QRectF(4.0, 5.6, 16.0, 14.6), 2.0, 2.0)
        painter.drawLine(QPointF(4.2, 10.0), QPointF(19.8, 10.0))
        painter.drawLine(QPointF(8.4, 3.8), QPointF(8.4, 7.2))
        painter.drawLine(QPointF(15.6, 3.8), QPointF(15.6, 7.2))
        painter.setBrush(color)
        for x in (8.0, 12.0, 16.0):
            for y in (13.2, 16.4):
                painter.drawEllipse(QPointF(x, y), 1.0, 1.0)
    elif name == "more":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for x in (6.2, 12.0, 17.8):
            painter.drawEllipse(QPointF(x, 12.0), 1.35, 1.35)
    elif name == "monitor":
        painter.drawRoundedRect(QRectF(3.4, 4.8, 17.2, 11.8), 1.9, 1.9)
        painter.drawLine(QPointF(12.0, 16.6), QPointF(12.0, 19.8))
        painter.drawLine(QPointF(8.0, 19.8), QPointF(16.0, 19.8))
    elif name == "refresh":
        path = QPainterPath()
        path.arcMoveTo(QRectF(5.0, 5.0, 14.0, 14.0), 35)
        path.arcTo(QRectF(5.0, 5.0, 14.0, 14.0), 35, 285)
        painter.drawPath(path)
        painter.drawLine(QPointF(17.3, 4.2), QPointF(17.9, 9.1))
        painter.drawLine(QPointF(17.9, 9.1), QPointF(13.1, 8.4))
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12.0, 3.4)
        path.lineTo(19.0, 6.2)
        path.lineTo(18.1, 14.0)
        path.cubicTo(17.4, 17.4, 14.8, 19.4, 12.0, 20.6)
        path.cubicTo(9.2, 19.4, 6.6, 17.4, 5.9, 14.0)
        path.lineTo(5.0, 6.2)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(8.9, 12.1), QPointF(11.2, 14.4))
        painter.drawLine(QPointF(11.2, 14.4), QPointF(15.5, 9.4))
    elif name == "sparkles":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for cx, cy, r in ((8.0, 8.0, 2.0), (16.0, 6.4, 1.2), (15.0, 15.5, 1.8), (7.2, 16.6, 1.0)):
            path = QPainterPath()
            path.moveTo(cx, cy - r * 2.2)
            path.quadTo(cx + r * 0.55, cy - r * 0.25, cx + r * 2.0, cy)
            path.quadTo(cx + r * 0.55, cy + r * 0.25, cx, cy + r * 2.2)
            path.quadTo(cx - r * 0.55, cy + r * 0.25, cx - r * 2.0, cy)
            path.quadTo(cx - r * 0.55, cy - r * 0.25, cx, cy - r * 2.2)
            painter.drawPath(path)
    elif name == "timer":
        painter.drawEllipse(QRectF(4.4, 5.4, 15.2, 15.2))
        painter.drawLine(QPointF(12, 8.2), QPointF(12, 12.6))
        painter.drawLine(QPointF(12, 12.6), QPointF(15.0, 14.6))
        painter.drawLine(QPointF(9.4, 3.2), QPointF(14.6, 3.2))
    else:
        # A calm fallback so an unknown icon never crashes or renders blank.
        painter.drawEllipse(QRectF(6, 6, 12, 12))

    painter.restore()


def icon_pixmap(name: str, size: int, color: QColor | str, width: float = 1.7) -> QPixmap:
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    draw_icon(painter, name, QRectF(0, 0, size, size), color, width)
    painter.end()
    return pm


def make_app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        outer = QRectF(0.5, 0.5, size - 1, size - 1)
        gradient = QLinearGradient(outer.topLeft(), outer.bottomRight())
        gradient.setColorAt(0.0, QColor("#8AA6FF"))
        gradient.setColorAt(0.55, QColor("#6CD9FF"))
        gradient.setColorAt(1.0, QColor("#5DE3C5"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(outer, size * 0.27, size * 0.27)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(7, 15, 26, 215))
        inner = QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64)
        painter.drawEllipse(inner)
        painter.setPen(
            QPen(QColor("#F5F9FF"), max(1.0, size * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawArc(
            QRectF(size * 0.28, size * 0.28, size * 0.44, size * 0.44),
            35 * 16,
            275 * 16,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F5F9FF"))
        path = QPainterPath()
        path.moveTo(size * 0.48, size * 0.39)
        path.lineTo(size * 0.68, size * 0.50)
        path.lineTo(size * 0.48, size * 0.62)
        path.closeSubpath()
        painter.drawPath(path)
        painter.end()
        icon.addPixmap(pm)
    return icon
