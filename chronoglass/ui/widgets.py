"""Reusable liquid-glass widgets for the ChronoGlass prototype.

Every custom widget paints itself; standard form controls are styled globally
in theme.py.  The widgets read the current theme at paint time, so a theme
switch only requires a repaint and a stylesheet rebuild.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import draw_icon, icon_pixmap, make_app_icon
from .painting import (
    paint_focus_ring,
    paint_soft_shadow,
    paint_surface,
    paint_window_body,
    noise_pixmap,
)
from .theme import (
    make_font,
    performance_mode,
    qcolor,
    rgba,
    theme,
)


def _duration(ms: int) -> int:
    return 0 if performance_mode() else ms


def _elide(text: str, font: QFont, width: int) -> str:
    return QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideMiddle, max(1, width))


def _tone_colors(tone: str) -> tuple[QColor, QColor]:
    t = theme()
    mapping = {
        "accent": t.accent,
        "success": t.success,
        "warning": t.warning,
        "danger": t.danger,
        "neutral": t.muted,
        "faint": t.faint,
    }
    base = QColor(mapping.get(tone, t.muted))
    fill = QColor(base)
    fill.setAlpha(24 if t.is_dark else 28)
    border = QColor(base)
    border.setAlpha(58 if t.is_dark else 80)
    return fill, border


class BrandMark(QWidget):
    def __init__(self, size: int = 44, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._pixmap = make_app_icon().pixmap(QSize(size, size))

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(0, 0, self._pixmap)


class GlassCard(QWidget):
    """A translucent rounded surface with an optional soft shadow and hover."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        radius: int = 12,
        shadow: bool = True,
        hoverable: bool = True,
    ) -> None:
        super().__init__(parent)
        self._radius = float(radius)
        self._shadow = shadow
        self._hoverable = hoverable
        self._hover = 0.0
        self._accent_glow: str | None = None
        self._surface_inset = 8 if shadow else 0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(_duration(180))
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)
        self._content = QVBoxLayout(self)
        pad = self._surface_inset
        self._content.setContentsMargins(pad + 20, pad + 18, pad + 20, pad + 17)
        self._content.setSpacing(12)
        self._base_margins = self._content.contentsMargins()
        self._surface_rect = QRectF()

    @property
    def content_layout(self) -> QVBoxLayout:
        return self._content

    def set_accent_glow(self, color: str | None) -> None:
        self._accent_glow = color
        self.update()

    def _on_hover_value(self, value: Any) -> None:
        self._hover = float(value)
        if self._hoverable:
            lift = int(round(5.0 * self._hover))
            margins = self._base_margins
            self._content.setContentsMargins(
                margins.left(),
                margins.top() - lift,
                margins.right(),
                margins.bottom() + lift,
            )
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.setDuration(_duration(180))
        self._hover_anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        if self._hoverable:
            self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        if self._hoverable:
            self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        inset = self._surface_inset
        lift = 4.0 * self._hover if self._hoverable else 0.0
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        rect.translate(0, -lift)
        self._surface_rect = rect
        paint_surface(
            painter,
            rect,
            self._radius,
            theme(),
            hover=self._hover,
            shadow=self._shadow and not performance_mode(),
            accent_glow=self._accent_glow,
        )
        if self.hasFocus():
            paint_focus_ring(painter, rect, self._radius, qcolor(theme().accent, 160))


class GlassComboBox(QComboBox):
    """QComboBox with a theme-drawn chevron (QSS hides the native arrow)."""

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        color = qcolor(t.muted if self.isEnabled() else t.faint)
        draw_icon(
            painter,
            "chevron-down",
            QRectF(self.width() - 22, self.height() / 2 - 7, 12, 12),
            color,
            1.6,
        )
        painter.end()


class GlassButton(QAbstractButton):
    """Custom-painted primary / secondary / ghost / danger button."""

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        variant: str = "secondary",
        icon: str | None = None,
        radius: float = 10.0,
        height: int = 40,
        min_width: int = 0,
    ) -> None:
        super().__init__(parent)
        self._variant = variant
        self._icon_name = icon
        self._radius = radius
        self._hover = 0.0
        self._pressed = False
        self._fixed_height = height
        self._min_width = min_width
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedHeight(height)
        self.setMinimumWidth(min_width)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(_duration(150))
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self.update()

    def set_icon(self, icon: str | None) -> None:
        self._icon_name = icon
        self.updateGeometry()
        self.update()

    def _on_hover(self, value: Any) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.setDuration(_duration(150))
        self._hover_anim.start()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._animate(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event: QEvent) -> None:  # noqa: N802
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QEvent) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        font = make_font(13, QFont.Weight.Medium)
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(self.text()) + 34
        if self._icon_name:
            width += 22
        return QSize(max(self._min_width, width + 16), self._fixed_height)

    def _font(self) -> QFont:
        return make_font(13, QFont.Weight.DemiBold if self._variant == "primary" else QFont.Weight.Medium)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)
        if self._pressed:
            rect.translate(0, 1.0)
        enabled = self.isEnabled()
        alpha = 1.0 if enabled else 0.38
        painter.setOpacity(alpha)

        if self._variant == "primary":
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, qcolor(t.accent, 255))
            gradient.setColorAt(0.55, qcolor(t.accent_2, 235))
            gradient.setColorAt(1.0, qcolor(t.accent, 245))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
            painter.drawRoundedRect(rect, self._radius, self._radius)
            # A warm inner light and an outer coloured halo.
            glow = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
            glow.setColorAt(0.0, QColor(255, 255, 255, 62))
            glow.setColorAt(0.45, QColor(255, 255, 255, 0))
            painter.setBrush(glow)
            painter.drawRoundedRect(rect, self._radius, self._radius)
            if not performance_mode():
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(qcolor(t.accent, 18), 6.0 + 2.0 * self._hover))
                painter.drawRoundedRect(rect.adjusted(-2, -1, 2, 3), self._radius + 2, self._radius + 2)
            text_color = QColor(t.on_accent)
        else:
            if self._variant == "danger":
                fill = qcolor(t.danger, 25 if t.is_dark else 34)
                border = qcolor(t.danger, 85)
                text_color = qcolor(t.danger)
            elif self._variant == "ghost":
                fill = qcolor(t.field, 0)
                border = qcolor(t.field, 0)
                text_color = qcolor(t.text)
            elif self._variant == "subtle":
                fill = qcolor(t.field, 14 if t.is_dark else 100)
                border = qcolor(t.text, 24 if t.is_dark else 42)
                text_color = qcolor(t.text)
            else:
                fill = qcolor(t.field, 20 if t.is_dark else 155)
                border = qcolor(t.text, 28 if t.is_dark else 48)
                text_color = qcolor(t.text)
            if self._hover > 0:
                fill.setAlpha(min(255, fill.alpha() + int(20 * self._hover)))
                border.setAlpha(min(255, border.alpha() + int(36 * self._hover)))
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, self._radius, self._radius)
            top = QColor(255, 255, 255, 32 if t.is_dark else 150)
            painter.setPen(QPen(top, 1.0))
            painter.drawLine(rect.left() + self._radius, rect.top() + 1, rect.right() - self._radius, rect.top() + 1)

        font = self._font()
        painter.setFont(font)
        painter.setPen(text_color)
        metrics = QFontMetrics(font)
        text_width = metrics.horizontalAdvance(self.text())
        icon_size = 16.0
        gap = 8 if self._icon_name else 0
        total = text_width + (icon_size + gap if self._icon_name else 0)
        start_x = rect.center().x() - total / 2.0
        if self._icon_name:
            icon_rect = QRectF(start_x, rect.center().y() - icon_size / 2.0, icon_size, icon_size)
            draw_icon(painter, self._icon_name, icon_rect, text_color, 1.8)
            start_x += icon_size + gap
        text_rect = QRectF(start_x, rect.top(), text_width + 2, rect.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

        if self.hasFocus():
            paint_focus_ring(painter, rect, self._radius, qcolor(t.accent, 210))
        painter.end()


class IconButton(QAbstractButton):
    def __init__(
        self,
        icon: str,
        parent: QWidget | None = None,
        *,
        size: int = 30,
        icon_size: int = 16,
        tooltip: str = "",
        tone: str = "muted",
        radius: float = 9.0,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon
        self._icon_size = icon_size
        self._tone = tone
        self._radius = radius
        self._hover = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or icon)

    def set_icon(self, icon: str) -> None:
        self._icon_name = icon
        self.update()

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect())
        if self._hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(t.field, 24 if t.is_dark else 100))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), self._radius, self._radius)
            painter.setPen(QPen(qcolor(t.text, 24), 1.0))
            painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), self._radius, self._radius)
        color_map = {
            "muted": t.muted,
            "text": t.text,
            "accent": t.accent,
            "danger": t.danger,
            "warning": t.warning,
            "success": t.success,
        }
        color = qcolor(color_map.get(self._tone, t.muted))
        if not self.isEnabled():
            color.setAlpha(90)
        painter.setOpacity(1.0 if self.isEnabled() else 0.6)
        draw_icon(
            painter,
            self._icon_name,
            QRectF(
                (self.width() - self._icon_size) / 2.0,
                (self.height() - self._icon_size) / 2.0,
                self._icon_size,
                self._icon_size,
            ),
            color,
            1.7,
        )
        if self.hasFocus():
            paint_focus_ring(painter, rect.adjusted(2, 2, -2, -2), self._radius - 2, qcolor(t.accent, 190))


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None, *, checked: bool = False) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(_duration(210))
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)

    def _on_anim(self, value: Any) -> None:
        self._pos = max(0.0, min(1.0, float(value)))
        self.update()

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        target = 1.0 if checked else 0.0
        if performance_mode():
            self._pos = target
            self.update()
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(0.8, 2.8, -0.8, -2.8)
        track_off = qcolor(t.text, 26 if t.is_dark else 40)
        track_on = qcolor(t.accent, 210)
        blend = QColor(
            int(track_off.red() + (track_on.red() - track_off.red()) * self._pos),
            int(track_off.green() + (track_on.green() - track_off.green()) * self._pos),
            int(track_off.blue() + (track_on.blue() - track_off.blue()) * self._pos),
            int(track_off.alpha() + (track_on.alpha() - track_off.alpha()) * self._pos),
        )
        painter.setPen(QPen(qcolor(t.text, 28 if t.is_dark else 44), 1.0))
        painter.setBrush(blend)
        painter.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
        knob_size = rect.height() - 2.0
        x = rect.left() + 1.0 + (rect.width() - knob_size - 2.0) * self._pos
        knob_rect = QRectF(x, rect.top() + 1.0, knob_size, knob_size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 242 if self._pos > 0.5 else 225))
        painter.drawEllipse(knob_rect)
        if self._pos > 0.15:
            glow = QRadialGradient(knob_rect.center(), knob_size * 1.8)
            c = QColor(t.accent_2)
            c.setAlpha(int(40 * self._pos))
            glow.setColorAt(0, c)
            c2 = QColor(t.accent_2)
            c2.setAlpha(0)
            glow.setColorAt(1, c2)
            painter.setBrush(glow)
            painter.drawEllipse(knob_rect.center(), knob_size * 1.8, knob_size * 1.8)
        if self.hasFocus():
            paint_focus_ring(painter, rect, rect.height() / 2.0, qcolor(t.accent, 180))


class StatusPill(QWidget):
    def __init__(
        self,
        text: str = "",
        tone: str = "neutral",
        parent: QWidget | None = None,
        *,
        dot: bool = True,
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._tone = tone
        self._dot = dot
        self._font = make_font(11, QFont.Weight.Medium)
        self.setFixedHeight(24)
        self._recalc()

    def _recalc(self) -> None:
        width = QFontMetrics(self._font).horizontalAdvance(self._text) + 22
        if self._dot:
            width += 11
        self.setMinimumWidth(width)
        self.setMaximumWidth(max(width, 240))

    def set_data(self, text: str, tone: str = "neutral") -> None:
        self._text = text
        self._tone = tone
        self._recalc()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.minimumWidth(), 24)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fill, border = _tone_colors(self._tone)
        t = theme()
        rect = QRectF(self.rect()).adjusted(0.5, 1.0, -0.5, -1.0)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 7.0, 7.0)
        base = QColor(
            {
                "accent": t.accent,
                "success": t.success,
                "warning": t.warning,
                "danger": t.danger,
                "neutral": t.muted,
                "faint": t.faint,
            }.get(self._tone, t.muted)
        )
        x = 10.0
        if self._dot:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(base)
            painter.drawEllipse(QRectF(x, rect.center().y() - 2.4, 4.8, 4.8))
            x += 10.0
        painter.setPen(qcolor(
            {
                "accent": t.accent,
                "success": t.success,
                "warning": t.warning,
                "danger": t.danger,
                "neutral": t.muted,
                "faint": t.faint,
            }.get(self._tone, t.muted),
            235,
        ))
        painter.setFont(self._font)
        painter.drawText(
            QRectF(x, rect.top(), rect.width() - x - 6, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )


class IconText(QWidget):
    def __init__(
        self,
        icon: str,
        text: str = "",
        parent: QWidget | None = None,
        *,
        tone: str = "muted",
        font_size: int = 12,
    ) -> None:
        super().__init__(parent)
        self._icon = icon
        self._text = text
        self._tone = tone
        self._font = make_font(font_size, QFont.Weight.Normal)
        self.setFixedHeight(18)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

    def set_text(self, text: str) -> None:
        self._text = text
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(QFontMetrics(self._font).horizontalAdvance(self._text) + 22, 18)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        color = qcolor(
            {
                "muted": t.muted,
                "faint": t.faint,
                "accent": t.accent,
                "danger": t.danger,
                "warning": t.warning,
                "success": t.success,
            }.get(self._tone, t.muted)
        )
        draw_icon(painter, self._icon, QRectF(0, 2, 14, 14), color, 1.55)
        painter.setFont(self._font)
        painter.setPen(color)
        painter.drawText(
            QRectF(19, 0, max(1, self.width() - 19), self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            _elide(self._text, self._font, max(1, self.width() - 19)),
        )


class DayChip(QAbstractButton):
    LABELS = ("一", "二", "三", "四", "五", "六", "日")
    TOOLTIPS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

    def __init__(self, index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.index = index
        self.setCheckable(True)
        self.setFixedSize(38, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.TOOLTIPS[index])
        self.setAccessibleName(self.TOOLTIPS[index])
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._hover = False

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        checked = self.isChecked()
        if checked:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0, qcolor(t.accent, 195))
            gradient.setColorAt(1, qcolor(t.accent_2, 175))
            painter.setBrush(gradient)
            painter.setPen(QPen(qcolor(t.accent_2, 130), 1.0))
        else:
            painter.setBrush(qcolor(t.field, 22 if t.is_dark else 95 if self._hover else 55))
            painter.setPen(QPen(qcolor(t.text, 30 if t.is_dark else 38), 1.0))
        painter.drawRoundedRect(rect, 9.0, 9.0)
        font = make_font(12, QFont.Weight.DemiBold if checked else QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(t.on_accent) if checked else qcolor(t.muted if not self._hover else t.text))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.LABELS[self.index])
        if self.hasFocus():
            paint_focus_ring(painter, rect, 9.0, qcolor(t.accent, 190))


class WeekdayPicker(QWidget):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._chips: list[DayChip] = []
        for index in range(7):
            chip = DayChip(index, self)
            chip.toggled.connect(lambda _checked: self.changed.emit())
            layout.addWidget(chip)
            self._chips.append(chip)
        layout.addStretch(1)
        self.set_selected_days({0, 1, 2, 3, 4})

    def selected_days(self) -> set[int]:
        return {chip.index for chip in self._chips if chip.isChecked()}

    def set_selected_days(self, days: set[int] | list[int]) -> None:
        selected = set(days)
        for chip in self._chips:
            chip.blockSignals(True)
            chip.setChecked(chip.index in selected)
            chip.blockSignals(False)
        self.update()

    def set_workdays(self) -> None:
        self.set_selected_days({0, 1, 2, 3, 4})
        self.changed.emit()


class SegmentItem(QAbstractButton):
    def __init__(self, key: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        if self._hover and not self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(t.field, 16 if t.is_dark else 80))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 3, -2, -3), 7.0, 7.0)
        color = qcolor(t.text if self.isChecked() else t.muted)
        if not self.isEnabled():
            color.setAlpha(105)
        painter.setPen(color)
        font = make_font(12, QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Medium)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class SegmentedControl(QWidget):
    currentChanged = Signal(str)

    def __init__(self, items: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items = items
        self._buttons: list[SegmentItem] = []
        self._current = items[0][0] if items else ""
        self._indicator = QRectF()
        self._indicator_anim = QVariantAnimation(self)
        self._indicator_anim.setDuration(_duration(180))
        self._indicator_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._indicator_anim.valueChanged.connect(self._on_indicator)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        for key, label in items:
            button = SegmentItem(key, label, self)
            button.clicked.connect(lambda _checked=False, k=key: self.set_current(k))
            layout.addWidget(button, 1)
            self._buttons.append(button)
        self.setFixedHeight(38)
        self._buttons[0].setChecked(True) if self._buttons else None
        self._indicator_x = 0.0
        QTimer.singleShot(0, self._sync_indicator_immediate)

    def current_key(self) -> str:
        return self._current

    def set_current(self, key: str, *, emit: bool = True) -> None:
        if key == self._current and any(button.isChecked() for button in self._buttons):
            return
        self._current = key
        for button in self._buttons:
            button.setChecked(button.key == key)
            button.update()
        self._animate_indicator()
        if emit:
            self.currentChanged.emit(key)

    def set_item_enabled(self, key: str, enabled: bool) -> None:
        for button in self._buttons:
            if button.key == key:
                button.setEnabled(enabled)
                button.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ForbiddenCursor)

    def _target_rect(self) -> QRectF:
        for button in self._buttons:
            if button.key == self._current:
                return QRectF(button.geometry()).adjusted(0.0, 0.0, 0.0, 0.0)
        return QRectF()

    def _sync_indicator_immediate(self) -> None:
        target = self._target_rect()
        self._indicator = target
        self._indicator_x = target.x()
        self.update()

    def _animate_indicator(self) -> None:
        target = self._target_rect()
        if target.isNull():
            return
        if performance_mode():
            self._indicator = target
            self.update()
            return
        self._indicator_anim.stop()
        self._indicator_anim.setStartValue(self._indicator if not self._indicator.isNull() else target)
        self._indicator_anim.setEndValue(target)
        self._indicator_anim.start()

    def _on_indicator(self, value: Any) -> None:
        if isinstance(value, QRectF):
            self._indicator = value
            self.update()

    def resizeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_indicator_immediate()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        outer = QRectF(self.rect()).adjusted(0.5, 1.0, -0.5, -1.0)
        painter.setPen(QPen(qcolor(t.text, 22 if t.is_dark else 34), 1.0))
        painter.setBrush(qcolor(t.field, 12 if t.is_dark else 82))
        painter.drawRoundedRect(outer, 10.0, 10.0)
        if not self._indicator.isNull():
            gradient = QLinearGradient(self._indicator.topLeft(), self._indicator.bottomRight())
            gradient.setColorAt(0, qcolor(t.field, 42 if t.is_dark else 235))
            gradient.setColorAt(1, qcolor(t.field, 24 if t.is_dark else 190))
            painter.setPen(QPen(qcolor(t.text, 34 if t.is_dark else 55), 1.0))
            painter.setBrush(gradient)
            painter.drawRoundedRect(self._indicator.adjusted(2, 2, -2, -2), 8.0, 8.0)


class CountdownRing(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(174, 174)
        self._remaining = 12 * 60 + 36
        self._total = 12 * 60 + 36
        self._caption = "下一次触发"
        self._task = ""
        self._paused = False
        self._phase = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(50)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self._pulse_timer.start()

    def set_values(self, remaining: int, total: int, task: str = "", paused: bool = False) -> None:
        self._remaining = max(0, int(remaining))
        self._total = max(1, int(total))
        self._task = task
        self._paused = paused
        self.update()

    def set_caption(self, caption: str) -> None:
        self._caption = caption
        self.update()

    def _tick_pulse(self) -> None:
        if performance_mode() or not self.isVisible():
            return
        self._phase = (self._phase + 0.007) % 1.0
        self.update()

    def _time_text(self) -> str:
        seconds = self._remaining
        hours, rem = divmod(seconds, 3600)
        minutes, secs = divmod(rem, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        center = rect.center()
        radius = rect.width() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(t.field, 14 if t.is_dark else 80))
        painter.drawEllipse(rect)

        ring_rect = rect.adjusted(8, 8, -8, -8)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(qcolor(t.text, 22 if t.is_dark else 38), 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(ring_rect)

        progress = 0.0 if self._paused else max(0.0, min(1.0, self._remaining / self._total))
        if not self._paused:
            pulse = 0.5 + 0.5 * math.sin(self._phase * 2.0 * math.pi)
            glow_pen = QPen(qcolor(t.accent, 25 + int(20 * pulse)), 13.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(glow_pen)
            painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * progress))
            arc_pen = QPen()
            grad = QLinearGradient(ring_rect.topLeft(), ring_rect.bottomRight())
            grad.setColorAt(0, qcolor(t.accent_2, 235))
            grad.setColorAt(0.6, qcolor(t.accent, 245))
            grad.setColorAt(1, qcolor(t.accent_2, 235))
            arc_pen = QPen(grad, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * progress))

            angle = math.radians(90 - 360 * progress)
            dot_center = QPoint(
                int(center.x() + math.cos(angle) * ring_rect.width() / 2.0),
                int(center.y() - math.sin(angle) * ring_rect.height() / 2.0),
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(t.accent_2, 230))
            painter.drawEllipse(dot_center, 4.0, 4.0)

        # Center lock-up: the number is the emotional anchor of the card.
        caption_font = make_font(10, QFont.Weight.Medium)
        time_font = make_font(31, QFont.Weight.DemiBold, display=True)
        sub_font = make_font(10, QFont.Weight.Normal)
        painter.setFont(caption_font)
        painter.setPen(qcolor(t.faint))
        painter.drawText(QRectF(rect.left(), center.y() - 54, rect.width(), 20), Qt.AlignmentFlag.AlignCenter, self._caption)
        painter.setFont(time_font)
        painter.setPen(qcolor(t.text if not self._paused else t.muted))
        painter.drawText(QRectF(rect.left(), center.y() - 28, rect.width(), 54), Qt.AlignmentFlag.AlignCenter, self._time_text())
        painter.setFont(sub_font)
        painter.setPen(qcolor(t.muted))
        status = "已暂停" if self._paused else "倒计时"
        painter.drawText(QRectF(rect.left(), center.y() + 30, rect.width(), 20), Qt.AlignmentFlag.AlignCenter, status)


class FileDropZone(QWidget):
    pathChanged = Signal(str)
    pathsChanged = Signal(list)

    SUPPORTED = "PPT · PPTX · MP4 · MKV · AVI · MP3 · WAV · 任意关联文件"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._paths: list[str] = []
        self._drag = False
        self._hover = False
        self.setAcceptDrops(True)
        self.setMinimumHeight(116)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击选择一个或多个文件，或把文件拖到这里")
        self._font_title = make_font(13, QFont.Weight.DemiBold)
        self._font_sub = make_font(11)
        self._font_path = make_font(12, QFont.Weight.Medium)

    def path(self) -> str:
        return self._paths[0] if self._paths else ""

    def paths(self) -> list[str]:
        return list(self._paths)

    def set_path(self, path: str) -> None:
        self.set_paths([path] if path else [])

    def set_paths(self, paths: list[str]) -> None:
        clean: list[str] = []
        seen: set[str] = set()
        for path in paths:
            text = str(path).strip()
            if not text or text.casefold() in seen:
                continue
            seen.add(text.casefold())
            clean.append(text)
        self._paths = clean
        self.update()
        self.pathChanged.emit(self.path())
        self.pathsChanged.emit(list(self._paths))

    def clear(self) -> None:
        self.set_paths([])

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hover = False
        self._drag = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._browse()
        super().mousePressEvent(event)

    def _browse(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "选择要定时播放的文件（可多选，按选择顺序播放）",
            "",
            "媒体与演示文稿 (*.ppt *.pptx *.mp4 *.mkv *.avi *.mov *.webm *.mp3 *.wav *.flac);;所有文件 (*.*)",
        )
        if paths:
            self.set_paths([str(Path(path)) for path in paths])

    def dragEnterEvent(self, event: QEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime is not None and mime.hasUrls() and any(url.isLocalFile() for url in mime.urls()):
            self._drag = True
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._drag = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QEvent) -> None:  # noqa: N802
        self._drag = False
        mime = event.mimeData()
        if mime is not None:
            paths = [str(Path(url.toLocalFile())) for url in mime.urls() if url.isLocalFile()]
            if paths:
                self.set_paths(paths)
                event.acceptProposedAction()
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        border = qcolor(t.accent if (self._drag or self._hover) else t.text, 180 if self._drag else (82 if self._hover else 40))
        painter.setPen(QPen(border, 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(qcolor(t.accent, 22) if self._drag else qcolor(t.field, 10 if t.is_dark else 65))
        painter.drawRoundedRect(rect, 11.0, 11.0)
        icon_rect = QRectF(18, 20, 32, 32)
        painter.setPen(QPen(qcolor(t.accent if self._hover or self._drag else t.muted, 160), 1.0))
        painter.setBrush(qcolor(t.accent, 22 if self._drag else 12))
        painter.drawEllipse(icon_rect)
        draw_icon(
            painter,
            "folder",
            QRectF(icon_rect.left() + 8, icon_rect.top() + 8, 16, 16),
            qcolor(t.accent if self._hover or self._drag else t.muted, 230),
            1.6,
        )
        x = 62
        first = self._paths[0] if self._paths else ""
        if first:
            label = Path(first).name
            if len(self._paths) > 1:
                label += f"  +{len(self._paths) - 1} 个文件"
            painter.setFont(self._font_title)
            painter.setPen(qcolor(t.text))
            painter.drawText(
                QRectF(x, 18, rect.width() - x - 18, 22),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                _elide(label, self._font_title, int(rect.width() - x - 18)),
            )
            painter.setFont(self._font_path)
            painter.setPen(qcolor(t.muted))
            painter.drawText(
                QRectF(x, 42, rect.width() - x - 18, 20),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                _elide(first, self._font_path, int(rect.width() - x - 18)),
            )
            painter.setFont(self._font_sub)
            painter.setPen(qcolor(t.accent if self._hover else t.faint))
            painter.drawText(
                QRectF(x, 72, rect.width() - x - 18, 18),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                f"播放列表 {len(self._paths)} 个文件 · 点击更换",
            )
        else:
            painter.setFont(self._font_title)
            painter.setPen(qcolor(t.text))
            painter.drawText(
                QRectF(x, 18, rect.width() - x - 18, 22),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "拖入一个或多个文件，或点击选择",
            )
            painter.setFont(self._font_sub)
            painter.setPen(qcolor(t.faint))
            painter.drawText(
                QRectF(x, 43, rect.width() - x - 18, 20),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.SUPPORTED,
            )
            painter.setPen(qcolor(t.accent if self._hover else t.muted))
            painter.drawText(
                QRectF(x, 70, rect.width() - x - 18, 18),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "选择顺序就是播放顺序",
            )


class GlassToast(QWidget):
    def __init__(self, parent: QWidget, *, width: int = 380) -> None:
        super().__init__(parent)
        self._width = width
        self.setFixedHeight(60)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._title = ""
        self._message = ""
        self._tone = "accent"
        self._target_pos = QPoint(16, 16)
        self._fade_out = False
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)
        self._fade = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._on_fade_finished)
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(220)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_animated)
        self.hide()

    def show_message(self, title: str, message: str = "", tone: str = "accent", *, duration: int = 2800) -> None:
        self._title = title
        self._message = message
        self._tone = tone
        self.setFixedWidth(min(self._width, max(260, self.parentWidget().width() - 64) if self.parentWidget() else self._width))
        self.adjustSize()
        self.setFixedHeight(60)
        parent = self.parentWidget()
        if parent is not None:
            self._target_pos = QPoint(
                max(16, (parent.width() - self.width()) // 2),
                max(16, parent.height() - self.height() - 24),
            )
            self.move(self._target_pos.x(), self._target_pos.y() + 12)
        self.show()
        self.raise_()
        self._hide_timer.stop()
        self._fade.stop()
        self._slide.stop()
        self._fade_out = False
        if performance_mode():
            self._opacity.setOpacity(1.0)
            if parent is not None:
                self.move(self._target_pos)
        else:
            self._opacity.setOpacity(0.0)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
            if parent is not None:
                start = self._target_pos + QPoint(0, 12)
                self.move(start)
                self._slide.setStartValue(start)
                self._slide.setEndValue(self._target_pos)
                self._slide.start()
        self._hide_timer.start(max(800, duration))
        self.update()

    def _on_fade_finished(self) -> None:
        if self._fade_out:
            self._fade_out = False
            self.hide()

    def hide_animated(self) -> None:
        self._hide_timer.stop()
        if performance_mode() or self._opacity.opacity() <= 0.01:
            self.hide()
            return
        self._fade.stop()
        self._slide.stop()
        self._fade_out = True
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(0.0)
        self._fade.setDuration(160)
        self._fade.start()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = theme()
        rect = QRectF(self.rect()).adjusted(4, 4, -4, -5)
        paint_surface(
            painter,
            rect,
            12.0,
            t,
            fill_alpha=238 if t.is_dark else 242,
            border_alpha=55 if t.is_dark else 65,
            shadow=True,
            base_color=t.window_top if t.is_dark else "#FFFFFF",
        )
        tone_color = qcolor(
            {"accent": t.accent, "success": t.success, "warning": t.warning, "danger": t.danger}.get(
                self._tone, t.accent
            )
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone_color)
        painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 14, 3, rect.height() - 28), 1.5, 1.5)
        icon_bg = QColor(tone_color)
        icon_bg.setAlpha(35)
        painter.setBrush(icon_bg)
        painter.setPen(QPen(qcolor(self._tone, 90), 1.0))
        painter.drawEllipse(QRectF(rect.left() + 16, rect.center().y() - 14, 28, 28))
        draw_icon(
            painter,
            "check" if self._tone == "success" else ("close" if self._tone == "danger" else "sparkles"),
            QRectF(rect.left() + 23, rect.center().y() - 7, 14, 14),
            tone_color,
            1.7,
        )
        painter.setFont(make_font(12, QFont.Weight.DemiBold))
        painter.setPen(qcolor(t.text))
        painter.drawText(
            QRectF(rect.left() + 56, rect.top() + 10, rect.width() - 72, 19),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            _elide(self._title, make_font(12, QFont.Weight.DemiBold), int(rect.width() - 74)),
        )
        if self._message:
            painter.setFont(make_font(11))
            painter.setPen(qcolor(t.muted))
            painter.drawText(
                QRectF(rect.left() + 56, rect.top() + 29, rect.width() - 72, 18),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                _elide(self._message, make_font(11), int(rect.width() - 74)),
            )


class GlassWindowBody(QWidget):
    """Window content root: translucent base + slow aurora + noise."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._phase = 0.17
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        if performance_mode() or not self.isVisible():
            return
        self._phase = (self._phase + 0.0009) % 1.0
        self.update()

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_window_body(
            painter,
            QRectF(self.rect()).adjusted(0, 0, -1, -1),
            theme(),
            self._phase,
            window_alpha=255 if performance_mode() else None,
        )


class ModalBackdrop(QWidget):
    """Optional dim layer for the editor dialog."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event: QEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(3, 6, 12, 90 if theme().is_dark else 35))


def field_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    return label


class ElidedLabel(QLabel):
    """A QLabel that keeps its full tooltip but elides to the available width."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(24)
        self.setText(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text
        self.setToolTip(text)
        self._apply_elide()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        metrics = QFontMetrics(self.font())
        self.setText(metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(1, self.width() - 2)))


def muted_label(text: str, *, caption: bool = False) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Caption" if caption else "Muted")
    label.setWordWrap(True)
    return label


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SectionTitle")
    return label


def make_line_edit(placeholder: str = "") -> QLineEdit:
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.setFixedHeight(42)
    return edit


def hline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet("background: rgba(255,255,255,0.06); border: none; max-height: 1px;")
    return line


def apply_theme_recursive(widget: QWidget) -> None:
    for child in widget.findChildren(QWidget):
        child.update()
    widget.update()
