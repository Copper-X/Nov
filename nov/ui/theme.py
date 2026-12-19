"""视觉主题：三套配色（light 浅色 / night 深色 / warm 暖色）、配套字体、全局样式与运行时主题切换。"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

FONT_FAMILY = "Noto Serif SC"
LATIN_FONT = "Georgia"

DEFAULT_THEME = "night"
THEME_CODES: tuple[str, ...] = ("light", "night", "warm")
# 兼容旧版本保存的主题代码
_THEME_ALIASES: dict[str, str] = {"mist": "light", "paper": "warm"}


def normalize_theme(code: object) -> str:
    """把主题代码规范为 light / night / warm，未知值回退默认主题。"""
    raw = str(code or "").strip().lower()
    raw = _THEME_ALIASES.get(raw, raw)
    return raw if raw in THEME_CODES else DEFAULT_THEME

# 每套主题的完整色板（键与模块级变量同名，切换主题时刷新全局变量）
_PALETTES: dict[str, dict[str, object]] = {
    "light": {
        "FONT_FAMILY": "Noto Serif SC",
        "LATIN_FONT": "Georgia",
        "PRIMARY": "#4F6BFF",
        "PRIMARY_DEEP": "#3B55E6",
        "PRIMARY_SOFT": "#EEF2FF",
        "PRIMARY_SOFT_2": "#E3E9FF",
        "PRIMARY_PRESSED": "#3149CC",
        "PRIMARY_PRESSED_SOFT": "#D7E0FF",
        "ON_PRIMARY": "#FFFFFF",
        "ACCENT": "#7B5CFF",
        "ACCENT_SOFT": "#F2EEFF",
        "INK": "#1B2030",
        "STRONG_TEXT": "#2B3448",
        "TEXT": "#333A4D",
        "MUTED": "#7B8397",
        "SUBTLE": "#9CA3B5",
        "BORDER": "#E7EAF3",
        "BORDER_STRONG": "#D9DEEC",
        "DIVIDER": "#EEF0F6",
        "SURFACE": "#FFFFFF",
        "SURFACE_ALT": "#F7F8FC",
        "SURFACE_HOVER": "#F5F7FC",
        "SURFACE_2": "#F1F4FB",
        "BG": "#F6F7FB",
        "BG_SOFT": "#F2F4FA",
        "BG_HOVER": "#F3F5FB",
        "SHELL_BG": "#F8F9FC",
        "SHELL_BORDER": "#E1E6F1",
        "SIDEBAR_BG": "#F1F3FA",
        "SIDEBAR_BORDER": "#E8EBF4",
        "NAV_ACTIVE_BG": "#FFFFFF",
        "NAV_ACTIVE_BORDER": "#E6E9F4",
        "NAV_HOVER_BG": "#EBEEF7",
        "NAV_ICON": "#667089",
        "NAV_ICON_HOVER": "#394157",
        "NAV_TEXT": "#4B5469",
        "NAV_TEXT_HOVER": "#2E3649",
        "TITLE_ICON": "#7E879C",
        "TITLE_HOVER_BG": "#EDF1FA",
        "STATUS_CARD_BG": "#FFFFFF",
        "STATUS_CARD_BORDER": "#E8EBF4",
        "VERSION_TEXT": "#A6ACBC",
        "DOT_OFF": "#B7BECE",
        "INPUT_BG": "#FFFFFF",
        "INPUT_BG_ALT": "#F9FAFD",
        "INPUT_BORDER": "#E0E5F0",
        "INPUT_BORDER_FOCUS": "#93A5FF",
        "INPUT_DISABLED_BG": "#F5F6FA",
        "INPUT_DISABLED_TEXT": "#A5ACBC",
        "PLACEHOLDER": "#A0A7B8",
        "SELECT_BG": "#FFFFFF",
        "SELECT_HOVER_BG": "#FBFCFE",
        "SELECT_BORDER_HOVER": "#B9C4E8",
        "SELECT_CHEVRON": "#7A8398",
        "SCROLL_HANDLE": "#D3D8E6",
        "SCROLL_HOVER": "#B9C0D4",
        "TOOLTIP_BG": "#222838",
        "TOOLTIP_TEXT": "#FFFFFF",
        "TOAST_BG": "rgba(27, 32, 48, 238)",
        "TOAST_TEXT": "#FFFFFF",
        "MENU_BG": "#FFFFFF",
        "MENU_BORDER": "#E7EAF3",
        "MENU_TEXT": "#333A4D",
        "MENU_SELECTED_BG": "#EEF2FF",
        "MENU_SELECTED_TEXT": "#3B55E6",
        "MENU_DISABLED": "#9CA3B5",
        "MENU_SEPARATOR": "#E7EAF3",
        "POPUP_BG": "#FFFFFF",
        "POPUP_BORDER": "#E5E8F2",
        "POPUP_DIVIDER": "#EEF0F6",
        "POPUP_BRAND_DIVIDER": "#ECEEF5",
        "POPUP_TOOL_HOVER": "#F3F5FA",
        "POPUP_TOOL_PRESSED": "#EEF1F8",
        "POPUP_TOOL_ICON_HOVER": "#5E6880",
        "LANG_PILL_BG": "#EEF2FF",
        "LANG_PILL_TEXT": "#4058D6",
        "SOURCE_BOX_BG": "#F7F8FC",
        "SOURCE_BOX_BORDER": "#EEF0F6",
        "SOURCE_TEXT": "#616A82",
        "EXAMPLE_CARD_BG": "#F7F8FC",
        "EXAMPLE_CARD_BORDER": "#EEF0F6",
        "EXAMPLE_SRC": "#394157",
        "WEB_TEXT": "#4F5870",
        "AMBER": "#F59E0B",
        "AMBER_DEEP": "#D97706",
        "AMBER_SOFT": "#FFF6E5",
        "AMBER_TEXT": "#B45309",
        "GREEN": "#12B76A",
        "GREEN_SOFT": "#E8F8F0",
        "GREEN_TEXT": "#0B8A55",
        "RED": "#E5484D",
        "RED_SOFT": "#FDECEC",
        "ACTION_LOOKUP_BG": "#E8F8F0",
        "ACTION_LOOKUP_FG": "#0B8A55",
        "ACTION_READ_BG": "#F1EEFF",
        "ACTION_READ_FG": "#6B4EE6",
        "ACTION_COPY_BG": "#EEF2F8",
        "ACTION_COPY_FG": "#5E6880",
        "ACTION_SEARCH_BG": "#E8F4FF",
        "ACTION_SEARCH_FG": "#1F78C8",
        "STAT_BLUE": "#2F80ED",
        "STAT_BLUE_BG": "#EAF4FF",
        "HERO_START": "#4A6BFF",
        "HERO_MID": "#5B61FF",
        "HERO_END": "#825CFF",
        "SHADOW_RGB": (22, 32, 76),
        "THEME_SWATCH_BG": "#F6F7FB",
        "THEME_SWATCH_CARD": "#FFFFFF",
        "THEME_SWATCH_ACCENT": "#4F6BFF",
        "THEME_SWATCH_TEXT": "#2B3448",
    },
    "night": {
        # 纯黑 / 中性灰的深色界面，接近 ChatGPT、Trae 的深色风格
        "FONT_FAMILY": "Noto Serif SC",
        "LATIN_FONT": "Georgia",
        "PRIMARY": "#6B84FF",
        "PRIMARY_DEEP": "#B4C2FF",
        "PRIMARY_SOFT": "#2B3247",
        "PRIMARY_SOFT_2": "#333D5C",
        "PRIMARY_PRESSED": "#586FE8",
        "PRIMARY_PRESSED_SOFT": "#3A4670",
        "ON_PRIMARY": "#0E1322",
        "ACCENT": "#A78BFF",
        "ACCENT_SOFT": "#2E2A45",
        "INK": "#F2F2F2",
        "STRONG_TEXT": "#E8E8E8",
        "TEXT": "#D4D4D4",
        "MUTED": "#9A9A9A",
        "SUBTLE": "#7A7A7A",
        "BORDER": "#353535",
        "BORDER_STRONG": "#454545",
        "DIVIDER": "#303030",
        "SURFACE": "#252525",
        "SURFACE_ALT": "#2A2A2A",
        "SURFACE_HOVER": "#2F2F2F",
        "SURFACE_2": "#303030",
        "BG": "#1E1E1E",
        "BG_SOFT": "#262626",
        "BG_HOVER": "#2C2C2C",
        "SHELL_BG": "#1E1E1E",
        "SHELL_BORDER": "#303030",
        "SIDEBAR_BG": "#171717",
        "SIDEBAR_BORDER": "#2A2A2A",
        "NAV_ACTIVE_BG": "#2F2F2F",
        "NAV_ACTIVE_BORDER": "#3F3F3F",
        "NAV_HOVER_BG": "#242424",
        "NAV_ICON": "#A0A0A0",
        "NAV_ICON_HOVER": "#ECECEC",
        "NAV_TEXT": "#C0C0C0",
        "NAV_TEXT_HOVER": "#F5F5F5",
        "TITLE_ICON": "#A0A0A0",
        "TITLE_HOVER_BG": "#2C2C2C",
        "STATUS_CARD_BG": "#252525",
        "STATUS_CARD_BORDER": "#353535",
        "VERSION_TEXT": "#6E6E6E",
        "DOT_OFF": "#4A4A4A",
        "INPUT_BG": "#2A2A2A",
        "INPUT_BG_ALT": "#262626",
        "INPUT_BORDER": "#3D3D3D",
        "INPUT_BORDER_FOCUS": "#7C92FF",
        "INPUT_DISABLED_BG": "#222222",
        "INPUT_DISABLED_TEXT": "#666666",
        "PLACEHOLDER": "#7A7A7A",
        "SELECT_BG": "#262626",
        "SELECT_HOVER_BG": "#2E2E2E",
        "SELECT_BORDER_HOVER": "#666666",
        "SELECT_CHEVRON": "#A0A0A0",
        "SCROLL_HANDLE": "#3D3D3D",
        "SCROLL_HOVER": "#555555",
        "TOOLTIP_BG": "#0A0A0A",
        "TOOLTIP_TEXT": "#F2F2F2",
        "TOAST_BG": "rgba(236, 236, 236, 242)",
        "TOAST_TEXT": "#171717",
        "MENU_BG": "#262626",
        "MENU_BORDER": "#3A3A3A",
        "MENU_TEXT": "#E0E0E0",
        "MENU_SELECTED_BG": "#333333",
        "MENU_SELECTED_TEXT": "#FFFFFF",
        "MENU_DISABLED": "#707070",
        "MENU_SEPARATOR": "#3A3A3A",
        "POPUP_BG": "#212121",
        "POPUP_BORDER": "#383838",
        "POPUP_DIVIDER": "#303030",
        "POPUP_BRAND_DIVIDER": "#303030",
        "POPUP_TOOL_HOVER": "#2F2F2F",
        "POPUP_TOOL_PRESSED": "#383838",
        "POPUP_TOOL_ICON_HOVER": "#ECECEC",
        "LANG_PILL_BG": "#2B3247",
        "LANG_PILL_TEXT": "#B4C2FF",
        "SOURCE_BOX_BG": "#2A2A2A",
        "SOURCE_BOX_BORDER": "#383838",
        "SOURCE_TEXT": "#C4C4C4",
        "EXAMPLE_CARD_BG": "#282828",
        "EXAMPLE_CARD_BORDER": "#383838",
        "EXAMPLE_SRC": "#DDDDDD",
        "WEB_TEXT": "#C0C0C0",
        "AMBER": "#FBBF24",
        "AMBER_DEEP": "#FCD34D",
        "AMBER_SOFT": "#3B2F16",
        "AMBER_TEXT": "#FCD34D",
        "GREEN": "#34D399",
        "GREEN_SOFT": "#123326",
        "GREEN_TEXT": "#6EE7B7",
        "RED": "#F87171",
        "RED_SOFT": "#3A1C20",
        "ACTION_LOOKUP_BG": "#163327",
        "ACTION_LOOKUP_FG": "#6EE7B7",
        "ACTION_READ_BG": "#2B2450",
        "ACTION_READ_FG": "#C4B5FD",
        "ACTION_COPY_BG": "#2E2E2E",
        "ACTION_COPY_FG": "#C0C0C0",
        "ACTION_SEARCH_BG": "#1C2E42",
        "ACTION_SEARCH_FG": "#8CC8FF",
        "STAT_BLUE": "#66B3FF",
        "STAT_BLUE_BG": "#1E2D3F",
        "HERO_START": "#2B3040",
        "HERO_MID": "#343148",
        "HERO_END": "#413343",
        "SHADOW_RGB": (0, 0, 0),
        "THEME_SWATCH_BG": "#1E1E1E",
        "THEME_SWATCH_CARD": "#2A2A2A",
        "THEME_SWATCH_ACCENT": "#6B84FF",
        "THEME_SWATCH_TEXT": "#ECECEC",
    },
    "warm": {
        "FONT_FAMILY": "Noto Serif SC",
        "LATIN_FONT": "Georgia",
        "PRIMARY": "#3E5C86",
        "PRIMARY_DEEP": "#2C4569",
        "PRIMARY_SOFT": "#E9EEF5",
        "PRIMARY_SOFT_2": "#DCE5F0",
        "PRIMARY_PRESSED": "#2A4164",
        "PRIMARY_PRESSED_SOFT": "#CBD9EA",
        "ON_PRIMARY": "#FFFFFF",
        "ACCENT": "#9A6B4F",
        "ACCENT_SOFT": "#F1E6DA",
        "INK": "#2B251B",
        "STRONG_TEXT": "#3A3226",
        "TEXT": "#4B4133",
        "MUTED": "#857763",
        "SUBTLE": "#A3957F",
        "BORDER": "#E2D7C2",
        "BORDER_STRONG": "#D5C7AE",
        "DIVIDER": "#E8DECC",
        "SURFACE": "#FFFCF5",
        "SURFACE_ALT": "#F7F0E3",
        "SURFACE_HOVER": "#F3EADB",
        "SURFACE_2": "#EFE5D3",
        "BG": "#F4EDE0",
        "BG_SOFT": "#EDE4D3",
        "BG_HOVER": "#EFE5D4",
        "SHELL_BG": "#F8F2E7",
        "SHELL_BORDER": "#DCCFB8",
        "SIDEBAR_BG": "#EFE6D6",
        "SIDEBAR_BORDER": "#DDD0B9",
        "NAV_ACTIVE_BG": "#FFFBF2",
        "NAV_ACTIVE_BORDER": "#E0D2BA",
        "NAV_HOVER_BG": "#E8DCC8",
        "NAV_ICON": "#8A7B64",
        "NAV_ICON_HOVER": "#4A3F2E",
        "NAV_TEXT": "#6B5D49",
        "NAV_TEXT_HOVER": "#3A3126",
        "TITLE_ICON": "#8A7B64",
        "TITLE_HOVER_BG": "#EBE0CD",
        "STATUS_CARD_BG": "#FFFBF2",
        "STATUS_CARD_BORDER": "#E0D3BC",
        "VERSION_TEXT": "#A6967F",
        "DOT_OFF": "#C4B7A2",
        "INPUT_BG": "#FFFDF8",
        "INPUT_BG_ALT": "#FAF4E9",
        "INPUT_BORDER": "#D9CBB4",
        "INPUT_BORDER_FOCUS": "#7E97B9",
        "INPUT_DISABLED_BG": "#F1E8D9",
        "INPUT_DISABLED_TEXT": "#A99B85",
        "PLACEHOLDER": "#A99B85",
        "SELECT_BG": "#FFFDF8",
        "SELECT_HOVER_BG": "#FBF5EA",
        "SELECT_BORDER_HOVER": "#B7A486",
        "SELECT_CHEVRON": "#8C7D67",
        "SCROLL_HANDLE": "#C9BBA5",
        "SCROLL_HOVER": "#B5A48A",
        "TOOLTIP_BG": "#3A3023",
        "TOOLTIP_TEXT": "#FFF9EC",
        "TOAST_BG": "rgba(58, 48, 35, 240)",
        "TOAST_TEXT": "#FFF9EC",
        "MENU_BG": "#FFFBF2",
        "MENU_BORDER": "#DCCFB8",
        "MENU_TEXT": "#4B4133",
        "MENU_SELECTED_BG": "#E9EEF5",
        "MENU_SELECTED_TEXT": "#2C4569",
        "MENU_DISABLED": "#A3957F",
        "MENU_SEPARATOR": "#E2D7C2",
        "POPUP_BG": "#FFFCF5",
        "POPUP_BORDER": "#E1D4BD",
        "POPUP_DIVIDER": "#E8DECC",
        "POPUP_BRAND_DIVIDER": "#E5D9C4",
        "POPUP_TOOL_HOVER": "#F3EADB",
        "POPUP_TOOL_PRESSED": "#EADDC8",
        "POPUP_TOOL_ICON_HOVER": "#5E5240",
        "LANG_PILL_BG": "#E9EEF5",
        "LANG_PILL_TEXT": "#2C4569",
        "SOURCE_BOX_BG": "#F7F0E3",
        "SOURCE_BOX_BORDER": "#E7DAC3",
        "SOURCE_TEXT": "#62563F",
        "EXAMPLE_CARD_BG": "#F7F0E3",
        "EXAMPLE_CARD_BORDER": "#E7DAC3",
        "EXAMPLE_SRC": "#4A3F2E",
        "WEB_TEXT": "#5C503D",
        "AMBER": "#B7791F",
        "AMBER_DEEP": "#8A5A12",
        "AMBER_SOFT": "#F6E9CE",
        "AMBER_TEXT": "#8A5A12",
        "GREEN": "#3F8F63",
        "GREEN_SOFT": "#E4F0E5",
        "GREEN_TEXT": "#2F6B4B",
        "RED": "#C0473F",
        "RED_SOFT": "#F7E3DC",
        "ACTION_LOOKUP_BG": "#E4F0E5",
        "ACTION_LOOKUP_FG": "#2F6B4B",
        "ACTION_READ_BG": "#EFE8F3",
        "ACTION_READ_FG": "#6B4E7D",
        "ACTION_COPY_BG": "#EEE7DA",
        "ACTION_COPY_FG": "#6B5E4A",
        "ACTION_SEARCH_BG": "#E5EDF5",
        "ACTION_SEARCH_FG": "#355C85",
        "STAT_BLUE": "#3D6E9E",
        "STAT_BLUE_BG": "#E5EDF5",
        "HERO_START": "#3D5C8A",
        "HERO_MID": "#5B628E",
        "HERO_END": "#8C6B52",
        "SHADOW_RGB": (60, 45, 28),
        "THEME_SWATCH_BG": "#F4EDE0",
        "THEME_SWATCH_CARD": "#FFFCF5",
        "THEME_SWATCH_ACCENT": "#3E5C86",
        "THEME_SWATCH_TEXT": "#3A3226",
    },
}

_current_theme = DEFAULT_THEME
GLOBAL_QSS = ""


def _load_palette(code: str) -> None:
    """把指定主题色板与配套字体写入模块全局变量。"""
    global _current_theme, GLOBAL_QSS
    code = normalize_theme(code)
    _current_theme = code
    for key, value in _PALETTES[code].items():
        globals()[key] = value
    GLOBAL_QSS = _build_qss()


def current_theme() -> str:
    return _current_theme


def theme_palette(code: str) -> dict[str, object]:
    """返回指定主题的色板副本（用于设置页预览其他主题）。"""
    return dict(_PALETTES[normalize_theme(code)])


def set_theme(code: str) -> str:
    """切换当前主题（light / night / warm），刷新模块全局色值与字体配置。"""
    code = normalize_theme(code)
    if code != _current_theme or not GLOBAL_QSS:
        _load_palette(code)
    return _current_theme


def shadow_color(alpha: int = 72) -> QColor:
    r, g, b = _PALETTES[_current_theme]["SHADOW_RGB"]  # type: ignore[misc]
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


def apply_theme(app: QApplication) -> None:
    """应用当前主题的全局样式与字体（切换主题后需重新调用）。"""
    app.setFont(make_font(13))
    app.setStyleSheet(GLOBAL_QSS)


# 初始化默认主题全局变量
_load_palette(DEFAULT_THEME)
