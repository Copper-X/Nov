"""视觉主题：固定浅色配色、配套字体与全局样式（仅此一套主题，不支持切换）。"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

DEFAULT_THEME = "light"

FONT_FAMILY = "Noto Serif SC"
LATIN_FONT = "Georgia"

PRIMARY = "#4F6BFF"
PRIMARY_DEEP = "#3B55E6"
PRIMARY_SOFT = "#EEF2FF"
PRIMARY_SOFT_2 = "#E3E9FF"
PRIMARY_PRESSED = "#3149CC"
PRIMARY_PRESSED_SOFT = "#D7E0FF"
ON_PRIMARY = "#FFFFFF"
ACCENT = "#7B5CFF"
ACCENT_SOFT = "#F2EEFF"
INK = "#1B2030"
STRONG_TEXT = "#2B3448"
TEXT = "#333A4D"
MUTED = "#7B8397"
SUBTLE = "#9CA3B5"
BORDER = "#E7EAF3"
BORDER_STRONG = "#D9DEEC"
DIVIDER = "#EEF0F6"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#F7F8FC"
SURFACE_HOVER = "#F5F7FC"
SURFACE_2 = "#F1F4FB"
BG = "#F6F7FB"
BG_SOFT = "#F2F4FA"
BG_HOVER = "#F3F5FB"
SHELL_BG = "#F8F9FC"
SHELL_BORDER = "#E1E6F1"
SIDEBAR_BG = "#F1F3FA"
SIDEBAR_BORDER = "#E8EBF4"
NAV_ACTIVE_BG = "#FFFFFF"
NAV_ACTIVE_BORDER = "#E6E9F4"
NAV_HOVER_BG = "#EBEEF7"
NAV_ICON = "#667089"
NAV_ICON_HOVER = "#394157"
NAV_TEXT = "#4B5469"
NAV_TEXT_HOVER = "#2E3649"
TITLE_ICON = "#7E879C"
TITLE_HOVER_BG = "#EDF1FA"
STATUS_CARD_BG = "#FFFFFF"
STATUS_CARD_BORDER = "#E8EBF4"
VERSION_TEXT = "#A6ACBC"
DOT_OFF = "#B7BECE"
INPUT_BG = "#FFFFFF"
INPUT_BG_ALT = "#F9FAFD"
INPUT_BORDER = "#E0E5F0"
INPUT_BORDER_FOCUS = "#93A5FF"
INPUT_DISABLED_BG = "#F5F6FA"
INPUT_DISABLED_TEXT = "#A5ACBC"
PLACEHOLDER = "#A0A7B8"
SELECT_BG = "#FFFFFF"
SELECT_HOVER_BG = "#FBFCFE"
SELECT_BORDER_HOVER = "#B9C4E8"
SELECT_CHEVRON = "#7A8398"
SCROLL_HANDLE = "#D3D8E6"
SCROLL_HOVER = "#B9C0D4"
TOOLTIP_BG = "#222838"
TOOLTIP_TEXT = "#FFFFFF"
TOAST_BG = "rgba(27, 32, 48, 238)"
TOAST_TEXT = "#FFFFFF"
MENU_BG = "#FFFFFF"
MENU_BORDER = "#E7EAF3"
MENU_TEXT = "#333A4D"
MENU_SELECTED_BG = "#EEF2FF"
MENU_SELECTED_TEXT = "#3B55E6"
MENU_DISABLED = "#9CA3B5"
MENU_SEPARATOR = "#E7EAF3"
POPUP_BG = "#FFFFFF"
POPUP_BORDER = "#E5E8F2"
POPUP_DIVIDER = "#EEF0F6"
POPUP_BRAND_DIVIDER = "#ECEEF5"
POPUP_TOOL_HOVER = "#F3F5FA"
POPUP_TOOL_PRESSED = "#EEF1F8"
POPUP_TOOL_ICON_HOVER = "#5E6880"
LANG_PILL_BG = "#EEF2FF"
LANG_PILL_TEXT = "#4058D6"
SOURCE_BOX_BG = "#F7F8FC"
SOURCE_BOX_BORDER = "#EEF0F6"
SOURCE_TEXT = "#616A82"
EXAMPLE_CARD_BG = "#F7F8FC"
EXAMPLE_CARD_BORDER = "#EEF0F6"
EXAMPLE_SRC = "#394157"
WEB_TEXT = "#4F5870"
AMBER = "#F59E0B"
AMBER_DEEP = "#D97706"
AMBER_SOFT = "#FFF6E5"
AMBER_TEXT = "#B45309"
GREEN = "#12B76A"
GREEN_SOFT = "#E8F8F0"
GREEN_TEXT = "#0B8A55"
RED = "#E5484D"
RED_SOFT = "#FDECEC"
ACTION_LOOKUP_BG = "#E8F8F0"
ACTION_LOOKUP_FG = "#0B8A55"
ACTION_READ_BG = "#F1EEFF"
ACTION_READ_FG = "#6B4EE6"
ACTION_COPY_BG = "#EEF2F8"
ACTION_COPY_FG = "#5E6880"
ACTION_SEARCH_BG = "#E8F4FF"
ACTION_SEARCH_FG = "#1F78C8"
STAT_BLUE = "#2F80ED"
STAT_BLUE_BG = "#EAF4FF"
HERO_START = "#4A6BFF"
HERO_MID = "#5B61FF"
HERO_END = "#825CFF"
SHADOW_RGB = (22, 32, 76)
THEME_SWATCH_BG = "#F6F7FB"
THEME_SWATCH_CARD = "#FFFFFF"
THEME_SWATCH_ACCENT = "#4F6BFF"
THEME_SWATCH_TEXT = "#2B3448"


def normalize_theme(code: object) -> str:
    """仅保留浅色主题，任何旧主题代码都回退到 light。"""
    return DEFAULT_THEME


def current_theme() -> str:
    return DEFAULT_THEME


def set_theme(code: object = DEFAULT_THEME) -> str:
    """兼容旧调用：始终使用唯一的浅色主题。"""
    return DEFAULT_THEME


def shadow_color(alpha: int = 72) -> QColor:
    r, g, b = SHADOW_RGB
    return QColor(int(r), int(g), int(b), int(alpha))


def make_font(size_px: float, weight: QFont.Weight = QFont.Weight.Normal, family: str | None = None) -> QFont:
    """按当前主题的拉丁字体与中文字体创建字体；family 可显式指定首选字体。"""
    primary = family or LATIN_FONT
    font = QFont(primary)
    families = [primary, LATIN_FONT, FONT_FAMILY, "Segoe UI", "Microsoft YaHei UI", "PingFang SC", "sans-serif"]
    deduped: list[str] = []
    for name in families:
        if name and name not in deduped:
            deduped.append(name)
    font.setFamilies(deduped)
    font.setPixelSize(max(1, int(round(size_px))))
    font.setWeight(weight)
    return font


def qcolor(hex_color: str, alpha: float = 1.0) -> QColor:
    color = QColor(hex_color)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def menu_qss() -> str:
    """弹出菜单样式；需显式设置到 QMenu 上，避免被父控件的透明背景样式覆盖。"""
    return f"""
QMenu {{
    background-color: {MENU_BG};
    color: {MENU_TEXT};
    border: 1px solid {MENU_BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    background-color: transparent;
    padding: 8px 26px 8px 14px;
    border-radius: 6px;
    color: {MENU_TEXT};
    font-size: 13px;
}}
QMenu::item:selected {{
    background-color: {MENU_SELECTED_BG};
    color: {MENU_SELECTED_TEXT};
}}
QMenu::item:disabled {{
    color: {MENU_DISABLED};
}}
QMenu::separator {{
    height: 1px;
    background: {MENU_SEPARATOR};
    margin: 5px 8px;
}}
"""


def _build_qss() -> str:
    return f"""
QWidget {{
    color: {TEXT};
    font-family: "{LATIN_FONT}", "{FONT_FAMILY}", "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
}}
QToolTip {{
    background-color: {TOOLTIP_BG};
    color: {TOOLTIP_TEXT};
    border: none;
    padding: 6px 10px;
    font-size: 12px;
}}
{menu_qss()}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 1px 2px 1px;
}}
QScrollBar::handle:vertical {{
    background: {SCROLL_HANDLE};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {SCROLL_HOVER};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    height: 0px;
    background: transparent;
}}
"""


GLOBAL_QSS = _build_qss()


def apply_theme(app: QApplication) -> None:
    """应用全局样式与字体。"""
    app.setFont(make_font(13))
    app.setStyleSheet(GLOBAL_QSS)
