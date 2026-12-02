"""Shared painting helpers for the liquid-glass surface.

These helpers deliberately avoid QGraphicsBlurEffect for *background* blur.
QGraphicsBlurEffect only blurs a widget's own pixels; the real behind-window
blur comes from DWM Mica/Acrylic.  Here we compose translucent fills, soft
hand-painted shadows, a faint noise layer and a 1px top highlight.
"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QBrush,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from .theme import Theme, qcolor, rgba

_NOISE_PIXMAP: QPixmap | None = None


def noise_pixmap() -> QPixmap:
    global _NOISE_PIXMAP
    if _NOISE_PIXMAP is not None:
        return _NOISE_PIXMAP
    size = 96
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    rng = random.Random(20261109)
    for y in range(size):
        for x in range(size):
            if rng.random() < 0.34:
                alpha = rng.randint(8, 42)
                image.setPixelColor(x, y, QColor(255, 255, 255, alpha))
    _NOISE_PIXMAP = QPixmap.fromImage(image)
    return _NOISE_PIXMAP


def round_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def paint_soft_shadow(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    color: QColor,
    spread: float = 18.0,
    steps: int = 10,
) -> None:
    """A cheap, smooth approximation of a blurred drop shadow."""
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    for index in range(steps, 0, -1):
        t = index / steps
        grow = spread * t
        alpha = int(color.alpha() * (1.0 - t) ** 1.7 * 0.22)
        if alpha <= 0:
            continue
        shadow_color = QColor(color)
        shadow_color.setAlpha(alpha)
        painter.setBrush(shadow_color)
        painter.drawRoundedRect(rect.adjusted(-grow, -grow * 0.35, grow, grow), radius + grow, radius + grow)
    painter.restore()


def paint_surface(
    painter: QPainter,
    rect: QRectF,
    radius: float,
    theme: Theme,
    *,
    fill_alpha: int | None = None,
    border_alpha: int | None = None,
    hover: float = 0.0,
    shadow: bool = False,
    accent_glow: str | None = None,
    noise: bool = True,
    base_color: str | None = None,
) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if shadow:
        paint_soft_shadow(
            painter,
            rect,
            radius,
            QColor(0, 0, 0, theme.shadow_alpha),
            spread=18.0,
            steps=11,
        )
    path = round_path(rect, radius)
    painter.setClipPath(path)

    base = qcolor(base_color or theme.field, theme.card_alpha if fill_alpha is None else fill_alpha)
    if hover > 0:
        base = qcolor(base_color or theme.field, int((theme.card_alpha + (theme.card_hover_alpha - theme.card_alpha) * hover)))
    if fill_alpha is not None:
        base.setAlpha(fill_alpha)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    top = QColor(base)
    bottom = QColor(base)
    top.setAlpha(min(255, int(base.alpha() * 1.10)))
    bottom.setAlpha(max(0, int(base.alpha() * 0.82)))
    gradient.setColorAt(0.0, top)
    gradient.setColorAt(1.0, bottom)
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(rect, radius, radius)

    if accent_glow:
        glow = QRadialGradient(QPointF(rect.left() + rect.width() * 0.12, rect.top()), rect.width() * 0.8)
        c = QColor(accent_glow)
        c.setAlpha(20)
        glow.setColorAt(0.0, c)
        c2 = QColor(accent_glow)
        c2.setAlpha(0)
        glow.setColorAt(1.0, c2)
        painter.setBrush(glow)
        painter.drawRoundedRect(rect, radius, radius)

    if noise:
        painter.setOpacity(theme.noise_alpha / 255.0)
        painter.drawTiledPixmap(rect.toRect(), noise_pixmap())
        painter.setOpacity(1.0)

    border = qcolor(theme.text, theme.border_alpha if border_alpha is None else border_alpha)
    if hover > 0:
        border.setAlpha(min(255, int(border.alpha() + (theme.strong_border_alpha - border.alpha()) * hover)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(border, 1.0))
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    # The tiny catch-light along the top edge is what makes a flat translucent
    # rectangle read as a piece of glass rather than a grey box.
    highlight = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
    white = QColor(255, 255, 255, 44 if theme.is_dark else 150)
    transparent = QColor(255, 255, 255, 0)
    highlight.setColorAt(0.0, transparent)
    highlight.setColorAt(0.18, white)
    highlight.setColorAt(0.72, QColor(255, 255, 255, 18 if theme.is_dark else 85))
    highlight.setColorAt(1.0, transparent)
    painter.setPen(QPen(QBrush(highlight), 1.0))
    painter.drawLine(QPointF(rect.left() + radius, rect.top() + 0.9), QPointF(rect.right() - radius, rect.top() + 0.9))

    painter.restore()


def paint_window_body(
    painter: QPainter,
    rect: QRectF,
    theme: Theme,
    phase: float = 0.0,
    window_alpha: int | None = None,
) -> None:
    """Paint the translucent window base and animated aurora colour fields."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    radius = 16.0
    path = round_path(rect, radius)
    painter.setClipPath(path)

    alpha = theme.window_alpha if window_alpha is None else max(0, min(255, window_alpha))
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, qcolor(theme.window_top, alpha))
    base.setColorAt(0.55, qcolor(theme.window_bottom, min(255, alpha + 8)))
    base.setColorAt(1.0, qcolor(theme.window_top, max(0, alpha - 16)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    # Soft colour fields.  Their motion is very slow (one full drift ~24s).
    fields = (
        (theme.accent, 0.18, 0.12, 0.56, 0.30, 44),
        (theme.accent_2, 0.83, 0.22, 0.44, 0.54, 34),
        ("#9D7BFF" if theme.is_dark else "#B49AFF", 0.64, 0.90, 0.62, 0.38, 26),
    )
    for index, (color, cx, cy, dx, dy, alpha) in enumerate(fields):
        drift = phase * 2.0 * 3.14159265 + index * 1.7
        x = rect.left() + rect.width() * (cx + dx * 0.06 * math.sin(drift))
        y = rect.top() + rect.height() * (cy + dy * 0.05 * math.cos(drift * 0.83))
        radius_x = rect.width() * (0.40 + 0.04 * index)
        radius_y = rect.height() * (0.40 + 0.03 * index)
        radial = QRadialGradient(QPointF(x, y), max(radius_x, radius_y))
        c = QColor(color)
        c.setAlpha(alpha if theme.is_dark else max(10, alpha // 2))
        radial.setColorAt(0.0, c)
        c2 = QColor(color)
        c2.setAlpha(0)
        radial.setColorAt(1.0, c2)
        painter.setBrush(radial)
        painter.drawEllipse(QPointF(x, y), radius_x, radius_y)

    if theme.is_dark:
        painter.setOpacity(theme.noise_alpha / 255.0 * 1.2)
        painter.drawTiledPixmap(rect.toRect(), noise_pixmap())
        painter.setOpacity(1.0)

    border = qcolor(theme.text, 24 if theme.is_dark else 42)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(border, 1.0))
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    painter.restore()


def paint_focus_ring(painter: QPainter, rect: QRectF, radius: float, color: QColor) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(color, 1.4)
    pen.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius, radius)
    painter.restore()
