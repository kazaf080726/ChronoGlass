"""Design tokens and global stylesheet for the ChronoGlass prototype.

The visual language is "inhale, don't shout": a deep, quiet glass surface with a
single cool accent, soft light and a few deliberate animations.  All colours
live here so a theme switch is one function call, not a hunt through widgets.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QFontDatabase

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Theme:
    mode: str
    window_top: str
    window_bottom: str
    sidebar_tint: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_2: str
    on_accent: str
    success: str
    warning: str
    danger: str
    field: str
    card_alpha: int
    card_hover_alpha: int
    border_alpha: int
    strong_border_alpha: int
    shadow_alpha: int
    window_alpha: int
    noise_alpha: int

    @property
    def is_dark(self) -> bool:
        return self.mode == "dark"


DARK = Theme(
    mode="dark",
    window_top="#0C111A",
    window_bottom="#070A10",
    sidebar_tint="#FFFFFF",
    text="#F5F8FE",
    muted="#9CAABD",
    faint="#68778C",
    accent="#7B9BFF",
    accent_2="#61E3D0",
    on_accent="#07101E",
    success="#61E2B4",
    warning="#F1C66B",
    danger="#FF8095",
    field="#FFFFFF",
    card_alpha=16,
    card_hover_alpha=42,
    border_alpha=28,
    strong_border_alpha=84,
    shadow_alpha=125,
    window_alpha=222,
    noise_alpha=15,
)

LIGHT = Theme(
    mode="light",
    window_top="#F5F8FC",
    window_bottom="#E8EEF6",
    sidebar_tint="#FFFFFF",
    text="#172033",
    muted="#5E6B80",
    faint="#8B97A9",
    accent="#4C78FF",
    accent_2="#0DAE9E",
    on_accent="#FFFFFF",
    success="#0D9870",
    warning="#AD7413",
    danger="#D53D5D",
    field="#FFFFFF",
    card_alpha=140,
    card_hover_alpha=216,
    border_alpha=38,
    strong_border_alpha=100,
    shadow_alpha=44,
    window_alpha=232,
    noise_alpha=10,
)

_THEMES = {"dark": DARK, "light": LIGHT}
_current_mode = "dark"
_performance_mode = False
_font_family = "Segoe UI Variable Text"
_display_family = "Segoe UI Variable Display"


def set_mode(mode: str) -> Theme:
    global _current_mode
    _current_mode = "light" if mode == "light" else "dark"
    return theme()


def mode() -> str:
    return _current_mode


def is_dark() -> bool:
    return _current_mode == "dark"


def theme() -> Theme:
    return _THEMES[_current_mode]


def performance_mode() -> bool:
    return _performance_mode


def set_performance_mode(enabled: bool) -> None:
    global _performance_mode
    _performance_mode = bool(enabled)


def rgba(hex_color: str, alpha: int) -> str:
    color = QColor(hex_color)
    return (
        f"rgba({color.red()}, {color.green()}, {color.blue()}, "
        f"{max(0, min(255, alpha))})"
    )


def qcolor(hex_color: str, alpha: int = 255) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(max(0, min(255, alpha)))
    return color


def blend_hex(first: str, second: str, amount: float) -> QColor:
    a = QColor(first)
    b = QColor(second)
    t = max(0.0, min(1.0, amount))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------


def _pick_font_family() -> None:
    global _font_family, _display_family
    try:
        families = set(QFontDatabase.families())
    except Exception:
        families = set()
    for candidate in ("Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"):
        if candidate in families:
            _font_family = candidate
            break
    for candidate in ("Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI"):
        if candidate in families:
            _display_family = candidate
            break


def make_font(size: int, weight: QFont.Weight = QFont.Weight.Normal, display: bool = False) -> QFont:
    font = QFont()
    try:
        font.setFamilies([_display_family if display else _font_family, "Segoe UI", "Microsoft YaHei UI"])
    except Exception:
        font.setFamily(_display_family if display else _font_family)
    font.setPixelSize(int(size))
    font.setWeight(weight)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


def app_font() -> QFont:
    _pick_font_family()
    return make_font(13)


def font_family() -> str:
    return _font_family


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------


def build_stylesheet() -> str:
    t = theme()
    text = t.text
    muted = t.muted
    faint = t.faint
    accent = t.accent
    accent2 = t.accent_2
    danger = t.danger
    field = rgba(t.field, 18 if t.is_dark else 160)
    field_border = rgba(t.text, 26 if t.is_dark else 48)
    focus = rgba(t.accent, 180)
    selection = rgba(t.accent, 85)
    card = rgba(t.field, t.card_alpha)
    menu_bg = t.window_bottom if t.is_dark else "#FBFDFF"
    scroll = rgba(t.text, 28 if t.is_dark else 38)
    scroll_hover = rgba(t.text, 52 if t.is_dark else 65)

    return f"""
    * {{
        outline: none;
    }}
    QWidget {{
        color: {text};
        background: transparent;
        selection-background-color: {selection};
        selection-color: {text};
    }}
    QLabel {{
        background: transparent;
        color: {text};
    }}
    QLabel#Muted {{
        color: {muted};
    }}
    QLabel#Caption {{
        color: {faint};
        font-size: 11px;
    }}
    QLabel#PageTitle {{
        color: {text};
        font-size: 30px;
        font-weight: 600;
    }}
    QLabel#PageSubtitle {{
        color: {muted};
        font-size: 13px;
    }}
    QLabel#SectionTitle {{
        color: {text};
        font-size: 15px;
        font-weight: 600;
    }}
    QLabel#FieldLabel {{
        color: {muted};
        font-size: 12px;
        font-weight: 500;
    }}
    QLabel#CardTitle {{
        color: {text};
        font-size: 16px;
        font-weight: 600;
    }}
    QLabel#ErrorText {{
        color: {danger};
        font-size: 12px;
    }}
    QLineEdit, QComboBox, QTimeEdit, QDateEdit, QSpinBox {{
        background: {field};
        color: {text};
        border: 1px solid {field_border};
        border-radius: 8px;
        padding: 0 12px;
        min-height: 40px;
        font-size: 13px;
    }}
    QLineEdit:hover, QComboBox:hover, QTimeEdit:hover, QDateEdit:hover, QSpinBox:hover {{
        border: 1px solid {rgba(t.text, 52 if t.is_dark else 68)};
    }}
    QLineEdit:focus, QComboBox:focus, QTimeEdit:focus, QDateEdit:focus, QSpinBox:focus {{
        border: 1px solid {focus};
        background: {rgba(t.field, 25 if t.is_dark else 210)};
    }}
    QLineEdit::placeholder {{
        color: {faint};
    }}
    QLineEdit:disabled, QComboBox:disabled, QTimeEdit:disabled, QDateEdit:disabled, QSpinBox:disabled {{
        color: {faint};
        background: {rgba(t.field, 8 if t.is_dark else 90)};
    }}
    QComboBox {{
        padding-right: 30px;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 30px;
        subcontrol-origin: padding;
        subcontrol-position: top right;
    }}
    QComboBox::down-arrow {{
        width: 0px;
        height: 0px;
        image: none;
    }}
    QComboBox QAbstractItemView {{
        background: {menu_bg};
        color: {text};
        border: 1px solid {rgba(t.text, 30 if t.is_dark else 45)};
        border-radius: 8px;
        padding: 6px;
        selection-background-color: {rgba(t.accent, 55)};
        selection-color: {text};
        outline: none;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 32px;
        padding: 2px 10px;
        border-radius: 6px;
    }}
    QTimeEdit::up-button, QTimeEdit::down-button,
    QDateEdit::up-button, QDateEdit::down-button,
    QSpinBox::up-button, QSpinBox::down-button {{
        width: 0px;
        border: none;
    }}
    QDateEdit::drop-down {{
        border: none;
        width: 28px;
    }}
    QCalendarWidget QWidget {{
        background: {menu_bg};
        color: {text};
    }}
    QCalendarWidget QAbstractItemView {{
        background: {menu_bg};
        color: {text};
        selection-background-color: {selection};
        selection-color: {text};
        outline: none;
    }}
    QCalendarWidget QToolButton {{
        color: {text};
        background: transparent;
        border: none;
        padding: 4px 8px;
        border-radius: 6px;
    }}
    QCalendarWidget QToolButton:hover {{
        background: {rgba(t.text, 18)};
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 9px;
        margin: 2px 0 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {scroll};
        min-height: 36px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {scroll_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        border: none;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 9px;
    }}
    QScrollBar::handle:horizontal {{
        background: {scroll};
        min-width: 36px;
        border-radius: 4px;
    }}
    QToolTip {{
        color: {text};
        background: {menu_bg};
        border: 1px solid {rgba(t.text, 28 if t.is_dark else 46)};
        border-radius: 6px;
        padding: 6px 9px;
        font-size: 12px;
    }}
    QDialog {{
        background: transparent;
    }}
    QFrame[frameShape="4"], QFrame[frameShape="5"] {{
        color: {rgba(t.text, 22)};
    }}
    """
