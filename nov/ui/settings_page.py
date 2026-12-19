"""设置页：界面主题、语言偏好、划词开关、朗读与 AI 增强翻译配置（修改自动保存）。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import canonical_model_name, delete_profile_patch, ensure_profile, profile_display_label
from ..i18n import localized_language_label, t
from ..languages import (
    EDGE_VOICE_CHOICES,
    EDGE_VOICE_STYLES,
    fallback_second_language,
    language_label,
    mainstream_languages,
    normalize_edge_voice,
)
from . import theme
from .widgets import IconWidget, PillButton, RoundIconButton, SelectBox, ToggleSwitch, enable_text_selection

# 界面语言、第一语言、第二语言共用同一组主流语言
_LANG_OPTIONS = [(lang.code, lang.label) for lang in mainstream_languages()]
_UI_LANG_OPTIONS = list(_LANG_OPTIONS)

_THEME_OPTIONS: tuple[tuple[str, str], ...] = (
    ("light", "浅色"),
    ("night", "深色"),
    ("warm", "暖色"),
)


def _rate_text(value: int) -> str:
    text = f"{value / 100.0:.2f}".rstrip("0")
    if text.endswith("."):
        text += "0"
    return text + "×"


class _SectionHeader(QWidget):
    """可折叠设置分区的标题行：点击整行展开/收起。"""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        title: str,
        badge: str = "",
        icon_color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent; border: none;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(IconWidget(icon_name, icon_color or theme.PRIMARY, 18))
        label = QLabel(title)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        label.setStyleSheet(f"color: {theme.INK}; font-size: 14px; font-weight: 600; background: transparent;")
        h.addWidget(label)
        if badge:
            badge_label = QLabel(badge)
            badge_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            badge_label.setStyleSheet(
                f"background-color: {theme.AMBER_SOFT}; color: {theme.AMBER_TEXT}; border-radius: 7px; "
                "padding: 1px 7px; font-size: 10px; font-weight: 600;"
            )
            h.addWidget(badge_label)
        h.addStretch(1)
        self._chevron = IconWidget("chevron_down", theme.MUTED, 18)
        h.addWidget(self._chevron, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_expanded(self, expanded: bool) -> None:
        self._chevron.set_icon("chevron_up" if expanded else "chevron_down", theme.MUTED)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class SettingsPage(QWidget):
    def __init__(self, controller, main_window, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._main = main_window
        self._settings = controller.settings
        self._loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 2, 24, 0)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(2, 0, 0, 0)
        title_col.setSpacing(2)
        title = QLabel(t("设置"))
        title.setStyleSheet(f"color: {theme.INK}; font-size: 23px; font-weight: 700;")
        subtitle = QLabel(t("自定义 Nov 的偏好设置。"))
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch(1)
        autosave = QLabel(f"<span style='color:{theme.GREEN}'>●</span> {t('修改自动保存')}")
        autosave.setTextFormat(Qt.TextFormat.RichText)
        autosave.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; padding-bottom: 4px;")
        header.addWidget(autosave, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setStyleSheet("background: transparent;")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        content_row = QHBoxLayout(content)
        content_row.setContentsMargins(2, 2, 14, 20)
        content_row.setSpacing(0)
        column = QWidget()
        column.setStyleSheet("background: transparent;")
        column.setFixedWidth(760)
        content_layout = QVBoxLayout(column)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(10)
        content_row.addWidget(column, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._settings_column = column
        self._scroll = scroll
        scroll.viewport().installEventFilter(self)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        self._sections: dict[str, tuple[_SectionHeader, QWidget]] = {}
        content_layout.addWidget(self._build_theme_card())
        content_layout.addWidget(self._build_language_card())
        content_layout.addWidget(self._build_general_card())
        content_layout.addWidget(self._build_speech_card())
        content_layout.addWidget(self._build_ai_card())
        content_layout.addWidget(self._build_update_card())
        content_layout.addStretch(1)

        self._rate_timer = QTimer(self)
        self._rate_timer.setSingleShot(True)
        self._rate_timer.setInterval(260)
        self._rate_timer.timeout.connect(self._push_rate)

        self._settings.changed.connect(self._on_settings_changed)
        self._load_values(self._settings.snapshot())

    # ------------------------------------------------------------------ building blocks
    def _make_card(
        self,
        key: str,
        icon_name: str,
        title: str,
        badge: str = "",
        icon_color: str | None = None,
    ) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("settingsCard")
        card.setStyleSheet(
            f"QFrame#settingsCard {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        outer = QVBoxLayout(card)
        outer.setContentsMargins(20, 8, 20, 8)
        outer.setSpacing(0)
        header = _SectionHeader(icon_name, title, badge, icon_color)
        outer.addWidget(header)
        body = QWidget()
        body.setStyleSheet("background: transparent; border: none;")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 4, 0, 10)
        body_layout.setSpacing(10)
        body.setVisible(False)
        outer.addWidget(body)
        header.clicked.connect(lambda k=key: self._toggle_section(k))
        self._sections[key] = (header, body)
        return card, body_layout

    def _toggle_section(self, key: str) -> None:
        section = self._sections.get(key)
        if section is None:
            return
        header, body = section
        expanded = not body.isVisible()
        body.setVisible(expanded)
        header.set_expanded(expanded)
        self.updateGeometry()

    def _sync_column_width(self) -> None:
        scroll = getattr(self, "_scroll", None)
        column = getattr(self, "_settings_column", None)
        if scroll is None or column is None:
            return
        avail = scroll.viewport().width() - 16
        target = min(760, max(280, avail))
        if column.width() != target:
            column.setFixedWidth(target)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_column_width()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if (
            getattr(self, "_scroll", None) is not None
            and obj is self._scroll.viewport()
            and event.type() == QEvent.Type.Resize
        ):
            self._sync_column_width()
        return super().eventFilter(obj, event)

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {theme.DIVIDER}; border: none;")
        return line

    @staticmethod
    def _setting_row(title: str, desc: str, control: QWidget) -> QWidget:
        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(12)
        left = QWidget()
        left.setStyleSheet("background: transparent; border: none;")
        left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(2)
        title_label = QLabel(title)
        title_label.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 13px; font-weight: 600; background: transparent;")
        desc_label = QLabel(desc)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        lv.addWidget(title_label)
        lv.addWidget(desc_label)
        h.addWidget(left, 1)
        h.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    # ------------------------------------------------------------------ cards
    def _build_theme_card(self) -> QFrame:
        card, layout = self._make_card("theme", "layers", t("主题"))
        self._theme_select = SelectBox(
            [(code, t(name_key)) for code, name_key in _THEME_OPTIONS],
            theme.DEFAULT_THEME,
            width=190,
            height=36,
        )
        self._theme_select.setToolTip(t("同时应用于主窗口与划词弹窗。"))
        self._theme_select.changed.connect(self._on_theme_changed)

        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        rh = QHBoxLayout(row)
        rh.setContentsMargins(0, 2, 0, 2)
        rh.setSpacing(12)
        desc = QLabel(t("同时应用于主窗口与划词弹窗。"))
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        rh.addWidget(desc, 1)
        rh.addWidget(self._theme_select, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(row)
        return card

    def _build_language_card(self) -> QFrame:
        card, layout = self._make_card("language", "translate", t("语言"))

        self._ui_language = SelectBox(_UI_LANG_OPTIONS, "zh-CN", width=190, height=36)
        self._ui_language.changed.connect(self._on_ui_language)
        layout.addWidget(self._setting_row(t("界面语言"), t("修改后立即生效。"), self._ui_language))
        layout.addWidget(self._divider())

        self._first = SelectBox(_LANG_OPTIONS, "zh-CN", width=190, height=36)
        self._first.changed.connect(self._on_first_language)
        layout.addWidget(self._setting_row(t("第一语言（母语）"), t("其他语言的默认翻译目标。"), self._first))
        layout.addWidget(self._divider())

        self._second = SelectBox(_LANG_OPTIONS, "en", width=190, height=36)
        self._second.changed.connect(self._on_second_language)
        layout.addWidget(
            self._setting_row(
                t("第二语言（学习语言）"),
                t("选中内容已是第一语言时，自动译为第二语言。"),
                self._second,
            )
        )

        example_box = QFrame()
        example_box.setStyleSheet(f"QFrame {{ background-color: {theme.SURFACE_HOVER}; border: none; border-radius: 10px; }}")
        eh = QHBoxLayout(example_box)
        eh.setContentsMargins(12, 8, 12, 8)
        eh.setSpacing(8)
        eh.addWidget(IconWidget("info", theme.MUTED, 15))
        self._lang_example = QLabel("")
        self._lang_example.setStyleSheet(f"color: {theme.SOURCE_TEXT}; font-size: 12px; background: transparent;")
        eh.addWidget(self._lang_example, 1)
        layout.addWidget(example_box)
        return card

    def _build_general_card(self) -> QFrame:
        card, layout = self._make_card("general", "mouse_pointer", t("通用"))

        self._sw_enabled = ToggleSwitch(True)
        self._sw_enabled.toggled.connect(self._on_enabled_toggled)
        layout.addWidget(self._setting_row(t("划词弹窗"), t("拖选文字后自动弹出工具条。"), self._sw_enabled))
        layout.addWidget(self._divider())

        self._sw_tray = ToggleSwitch(True)
        self._sw_tray.toggled.connect(self._on_tray_toggled)
        layout.addWidget(
            self._setting_row(
                t("最小化到托盘"),
                t("关闭窗口后继续在后台运行；关闭则直接退出。"),
                self._sw_tray,
            )
        )
        layout.addWidget(self._divider())

        self._sw_autostart = ToggleSwitch(False)
        self._sw_autostart.toggled.connect(self._on_autostart_toggled)
        layout.addWidget(self._setting_row(t("开机自启"), t("登录 Windows 后自动启动。"), self._sw_autostart))

        hints = QFrame()
        hints.setStyleSheet(f"QFrame {{ background-color: {theme.SURFACE_ALT}; border: none; border-radius: 10px; }}")
        hh = QHBoxLayout(hints)
        hh.setContentsMargins(12, 8, 12, 8)
        hh.setSpacing(16)
        for icon_name, text in (
            ("info", t("Esc 关闭弹窗")),
            ("mouse_pointer", t("不抢焦点，选中不丢失")),
            ("layers", t("原剪贴板无损还原")),
        ):
            item = QWidget()
            item.setStyleSheet("background: transparent;")
            ih = QHBoxLayout(item)
            ih.setContentsMargins(0, 0, 0, 0)
            ih.setSpacing(6)
            ih.addWidget(IconWidget(icon_name, theme.MUTED, 14))
            lab = QLabel(text)
            lab.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
            ih.addWidget(lab)
            hh.addWidget(item)
        hh.addStretch(1)
        layout.addWidget(hints)
        return card

    def _build_update_card(self) -> QFrame:
        card, layout = self._make_card("update", "refresh", t("软件更新"))
        self._update_btn = PillButton(t("检查更新"), None, kind="outline", height=32, font_size=12, padding=16)
        self._update_btn.clicked.connect(self._on_check_update)

        row = QWidget()
        row.setStyleSheet("background: transparent; border: none;")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(12)
        left = QWidget()
        left.setStyleSheet("background: transparent; border: none;")
        left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(2)
        title_label = QLabel(t("软件更新"))
        title_label.setStyleSheet(
            f"color: {theme.STRONG_TEXT}; font-size: 13px; font-weight: 600; background: transparent;"
        )
        desc = t("当前版本 v{version}。启动时会自动检查更新，并在后台下载新版本。").format(version=__version__)
        desc_label = QLabel(desc)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        self._update_status = QLabel("")
        self._update_status.setWordWrap(True)
        self._update_status.setMinimumHeight(18)
        self._update_status.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        self._update_bar = QProgressBar()
        self._update_bar.setRange(0, 100)
        self._update_bar.setValue(0)
        self._update_bar.setTextVisible(False)
        self._update_bar.setFixedHeight(6)
        self._update_bar.setVisible(False)
        self._update_bar.setStyleSheet(
            f"QProgressBar {{ background-color: {theme.SURFACE_2}; border: 1px solid {theme.BORDER}; "
            f"border-radius: 3px; }}\n"
            f"QProgressBar::chunk {{ background-color: {theme.PRIMARY}; border-radius: 3px; }}"
        )
        lv.addWidget(title_label)
        lv.addWidget(desc_label)
        lv.addWidget(self._update_status)
        lv.addWidget(self._update_bar)
        h.addWidget(left, 1)
        h.addWidget(self._update_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(row)

        signal = getattr(self._controller, "update_status_changed", None)
        if signal is not None:
            try:
                signal.connect(self._on_update_status)
            except Exception:  # noqa: BLE001
                pass
        snapshot = getattr(self._controller, "update_status_snapshot", None)
        if callable(snapshot):
            try:
                state = snapshot()
                if len(state) >= 3:
                    kind, text, progress = state[0], state[1], state[2]
                else:
                    kind, text = state
                    progress = None
                self._apply_update_status(kind, text, progress)
            except Exception:  # noqa: BLE001
                pass
        return card

    def _on_update_status(self, kind: str, text: str, progress=None) -> None:
        self._apply_update_status(kind, text, progress)

    def _apply_update_status(self, kind: str, text: str, progress=None) -> None:
        colors = {
            "checking": theme.PRIMARY,
            "downloading": theme.PRIMARY,
            "installing": theme.PRIMARY,
            "latest": theme.GREEN_TEXT,
            "ready": theme.AMBER_TEXT,
            "error": theme.RED,
        }
        color = colors.get(kind, theme.MUTED)
        message = str(text or "").strip()
        self._update_status.setText(f"● {message}" if message else "")
        self._update_status.setStyleSheet(
            f"color: {color}; font-size: 11.5px; font-weight: 500; background: transparent;"
        )
        busy = kind in ("checking", "downloading", "installing")
        self._update_btn.setEnabled(not busy)
        self._update_btn.setText(t("立即更新") if kind == "ready" else t("检查更新"))
        if kind == "downloading":
            self._update_bar.setVisible(True)
            if isinstance(progress, (int, float)) and progress >= 0:
                self._update_bar.setRange(0, 100)
                self._update_bar.setValue(max(0, min(100, int(round(float(progress) * 100)))))
            else:
                self._update_bar.setRange(0, 0)
        else:
            self._update_bar.setVisible(False)
            self._update_bar.setRange(0, 100)
            self._update_bar.setValue(0)

    def _on_check_update(self) -> None:
        checker = getattr(self._controller, "check_for_updates", None)
        if callable(checker):
            checker(manual=True)

    def _build_speech_card(self) -> QFrame:
        card, layout = self._make_card("speech", "volume", t("语音"))

        self._sw_online = ToggleSwitch(True)
        self._sw_online.toggled.connect(self._on_online_toggled)
        layout.addWidget(
            self._setting_row(
                t("自然语音"),
                t("使用 Microsoft Edge 在线语音；关闭后使用 Windows 离线语音。"),
                self._sw_online,
            )
        )
        layout.addWidget(self._divider())

        voice_options = [("", t("跟随语言（默认）"))]
        for voice_id, name, voice_lang, gender in EDGE_VOICE_CHOICES:
            gender_text = t("女声") if gender == "F" else t("男声")
            style_key = EDGE_VOICE_STYLES.get(voice_id, "")
            style_text = t(style_key) if style_key else ""
            parts = [name]
            if style_text:
                parts.append(style_text)
            parts.extend([gender_text, language_label(voice_lang)])
            voice_options.append((voice_id, " · ".join(parts)))
        self._voice_select = SelectBox(voice_options, "", width=300, height=36)
        self._voice_select.changed.connect(self._on_voice_changed)
        layout.addWidget(
            self._setting_row(
                t("音色"),
                t("朗读时使用的音色偏好；朗读不同语言时会自动匹配相近风格的音色（需开启自然语音）。"),
                self._voice_select,
            )
        )
        layout.addWidget(self._divider())

        rate_control = QWidget()
        rate_control.setStyleSheet("background: transparent;")
        rh = QHBoxLayout(rate_control)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(10)
        self._rate_slider = QSlider(Qt.Orientation.Horizontal)
        self._rate_slider.setRange(75, 150)
        self._rate_slider.setSingleStep(5)
        self._rate_slider.setPageStep(10)
        self._rate_slider.setFixedWidth(180)
        self._rate_slider.setStyleSheet(
            "QSlider { background: transparent; }"
            f"QSlider::groove:horizontal {{ height: 4px; background: {theme.SURFACE_2}; border-radius: 2px; }}"
            f"QSlider::sub-page:horizontal {{ background: {theme.PRIMARY}; border-radius: 2px; }}"
            "QSlider::handle:horizontal { width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; "
            f"background: {theme.SURFACE}; border: 2px solid {theme.PRIMARY}; }}"
            f"QSlider::handle:horizontal:hover {{ background: {theme.PRIMARY_SOFT}; }}"
        )
        self._rate_slider.valueChanged.connect(self._on_rate_changed)
        self._rate_slider.sliderReleased.connect(self._push_rate)
        rh.addWidget(self._rate_slider)
        self._rate_value = QLabel("1.0×")
        self._rate_value.setFixedWidth(46)
        self._rate_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._rate_value.setStyleSheet(f"color: {theme.PRIMARY_DEEP}; font-size: 13px; font-weight: 600; background: transparent;")
        rh.addWidget(self._rate_value)
        layout.addWidget(self._setting_row(t("语速"), t("朗读选中文字与译文时的语速（0.75× – 1.50×）。"), rate_control))
        return card

    def _build_ai_card(self) -> QFrame:
        card, layout = self._make_card("ai", "sparkles", t("AI 翻译"), t("可选"), theme.ACCENT)

        self._sw_ai = ToggleSwitch(False)
        self._sw_ai.toggled.connect(self._on_ai_toggled)
        layout.addWidget(
            self._setting_row(
                t("启用 AI 翻译"),
                t("支持 OpenAI 兼容接口，配置后优先使用 AI 翻译。"),
                self._sw_ai,
            )
        )
        layout.addWidget(self._divider())

        saved_row = QWidget()
        saved_row.setStyleSheet("background: transparent;")
        sh = QHBoxLayout(saved_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(10)
        saved_label = QLabel(t("正在使用的模型"))
        saved_label.setFixedWidth(96)
        saved_label.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 12.5px; font-weight: 600; background: transparent;")
        sh.addWidget(saved_label)
        self._ai_profile_select = SelectBox([], "", width=260, height=34)
        self._ai_profile_select.changed.connect(self._on_ai_profile_selected)
        sh.addWidget(self._ai_profile_select)
        self._ai_profile_delete_btn = RoundIconButton(
            "x",
            t("删除模型"),
            color=theme.RED,
            hover_color=theme.RED,
            hover_bg=theme.RED_SOFT,
            size=34,
            icon_size=16,
            radius=10,
            danger=True,
        )
        self._ai_profile_delete_btn.clicked.connect(self._on_delete_ai_profile)
        sh.addWidget(self._ai_profile_delete_btn)
        sh.addStretch(1)
        layout.addWidget(saved_row)
        saved_hint = QLabel(t("切换或编辑模型；修改接口地址或模型名称会自动保存为新模型。"))
        saved_hint.setWordWrap(True)
        saved_hint.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; background: transparent;")
        layout.addWidget(saved_hint)

        toggle_row = QWidget()
        toggle_row.setStyleSheet("background: transparent;")
        th_toggle = QHBoxLayout(toggle_row)
        th_toggle.setContentsMargins(0, 2, 0, 2)
        th_toggle.setSpacing(8)
        self._ai_form_toggle = PillButton(
            t("展开 API 配置"),
            "chevron_down",
            kind="outline",
            height=32,
            font_size=12,
            icon_size=14,
            padding=12,
        )
        self._ai_form_toggle.clicked.connect(self._toggle_ai_form)
        th_toggle.addWidget(self._ai_form_toggle)
        self._custom_model_toggle = PillButton(
            t("自定义配置模型"),
            "plus",
            kind="soft",
            height=32,
            font_size=12,
            icon_size=14,
            padding=12,
        )
        self._custom_model_toggle.clicked.connect(self._toggle_custom_model_form)
        th_toggle.addWidget(self._custom_model_toggle)
        th_toggle.addStretch(1)
        layout.addWidget(toggle_row)

        def _add_field_row(target_layout: QVBoxLayout, label_text: str, edit: QLineEdit) -> None:
            row = QWidget()
            row.setStyleSheet("background: transparent;")
            rh = QHBoxLayout(row)
            rh.setContentsMargins(0, 0, 0, 0)
            rh.setSpacing(10)
            label = QLabel(label_text)
            label.setFixedWidth(66)
            label.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 12.5px; font-weight: 600; background: transparent;")
            rh.addWidget(label)
            rh.addWidget(edit, 1)
            target_layout.addWidget(row)

        self._ai_base = self._make_line_edit("https://api.deepseek.com/v1")
        self._ai_key = self._make_line_edit(t("sk-…（本地模型可留空）"), password=True)
        self._ai_model = self._make_line_edit(t("deepseek-chat（或 qwen-plus 等）"))
        self._ai_form_error = QLabel("")
        self._ai_form_error.setWordWrap(True)
        self._ai_form_error.setStyleSheet(f"color: {theme.RED}; font-size: 11.5px; background: transparent;")
        self._ai_form_error.hide()

        self._ai_form = QWidget()
        self._ai_form.setStyleSheet("background: transparent;")
        form = QVBoxLayout(self._ai_form)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        for label_text, edit in ((t("接口地址"), self._ai_base), ("API Key", self._ai_key), (t("模型名称"), self._ai_model)):
            _add_field_row(form, label_text, edit)
        form.addWidget(self._ai_form_error)

        save_note = QLabel(t("修改后需点击「保存」才会生效；未保存直接退出不会记录。"))
        save_note.setWordWrap(True)
        save_note.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; background: transparent;")
        form.addWidget(save_note)

        ai_actions = QWidget()
        ai_actions.setStyleSheet("background: transparent;")
        aah = QHBoxLayout(ai_actions)
        aah.setContentsMargins(0, 2, 0, 0)
        aah.setSpacing(8)
        self._ai_save_btn = PillButton(t("保存"), None, kind="primary", height=32, font_size=12, padding=16)
        self._ai_save_btn.clicked.connect(self._on_ai_save)
        self._ai_cancel_btn = PillButton(t("取消"), None, kind="outline", height=32, font_size=12, padding=14)
        self._ai_cancel_btn.clicked.connect(lambda: self._set_ai_form_expanded(False))
        aah.addWidget(self._ai_save_btn)
        aah.addWidget(self._ai_cancel_btn)
        aah.addStretch(1)
        form.addWidget(ai_actions)
        for edit in (self._ai_base, self._ai_key, self._ai_model):
            edit.returnPressed.connect(self._on_ai_save)
            edit.textChanged.connect(self._clear_ai_form_error)

        hint = QLabel(t("提示：接口地址与模型名称都填写后才会启用；配置不完整或调用失败时，自动使用内置免费翻译。"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; background: transparent;")
        form.addWidget(hint)

        self._ai_form_expanded = False
        self._ai_form.setVisible(False)
        layout.addWidget(self._ai_form)

        # 配置新模型界面：默认隐藏，点击「自定义配置模型」展开
        self._new_base = self._make_line_edit("https://api.deepseek.com/v1")
        self._new_key = self._make_line_edit(t("sk-…（本地模型可留空）"), password=True)
        self._new_model = self._make_line_edit(t("deepseek-chat（或 qwen-plus 等）"))
        for edit in (self._new_base, self._new_key, self._new_model):
            edit.returnPressed.connect(self._on_add_custom_model)
        self._new_model_error = QLabel("")
        self._new_model_error.setWordWrap(True)
        self._new_model_error.setStyleSheet(f"color: {theme.RED}; font-size: 11.5px; background: transparent;")
        self._new_model_error.hide()

        self._new_model_form = QWidget()
        self._new_model_form.setStyleSheet("background: transparent;")
        new_form = QVBoxLayout(self._new_model_form)
        new_form.setContentsMargins(0, 0, 0, 0)
        new_form.setSpacing(8)
        for label_text, edit in (
            (t("接口地址"), self._new_base),
            ("API Key", self._new_key),
            (t("模型名称"), self._new_model),
        ):
            _add_field_row(new_form, label_text, edit)
        new_form.addWidget(self._new_model_error)
        actions = QWidget()
        actions.setStyleSheet("background: transparent;")
        ah = QHBoxLayout(actions)
        ah.setContentsMargins(0, 2, 0, 0)
        ah.setSpacing(8)
        self._new_add_btn = PillButton(
            t("添加模型"),
            None,
            kind="primary",
            height=32,
            font_size=12,
            padding=14,
        )
        self._new_add_btn.clicked.connect(self._on_add_custom_model)
        self._new_cancel_btn = PillButton(
            t("取消"),
            None,
            kind="outline",
            height=32,
            font_size=12,
            padding=14,
        )
        self._new_cancel_btn.clicked.connect(lambda: self._set_custom_model_expanded(False))
        ah.addWidget(self._new_add_btn)
        ah.addWidget(self._new_cancel_btn)
        ah.addStretch(1)
        new_form.addWidget(actions)

        self._custom_model_expanded = False
        self._new_model_form.setVisible(False)
        layout.addWidget(self._new_model_form)
        return card

    @staticmethod
    def _make_line_edit(placeholder: str, password: bool = False) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setFixedHeight(36)
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet(
            f"QLineEdit {{ background-color: {theme.INPUT_BG_ALT}; border: 1px solid {theme.INPUT_BORDER}; border-radius: 10px; "
            f"padding: 0 11px; font-size: 12.5px; color: {theme.STRONG_TEXT}; selection-background-color: {theme.PRIMARY_SOFT_2}; }}"
            f"QLineEdit:focus {{ background-color: {theme.INPUT_BG}; border: 1px solid {theme.INPUT_BORDER_FOCUS}; }}"
            f"QLineEdit:disabled {{ background-color: {theme.INPUT_DISABLED_BG}; color: {theme.INPUT_DISABLED_TEXT}; border-color: {theme.BORDER}; }}"
        )
        pal = edit.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.PLACEHOLDER))
        edit.setPalette(pal)
        return edit

    # ------------------------------------------------------------------ handlers
    def _push(self, patch: dict) -> None:
        if self._loading:
            return
        self._controller.update_settings(patch)

    def _on_theme_changed(self, code: str) -> None:
        if self._loading:
            return
        self._controller.set_theme(code)

    def _on_ui_language(self, code: str) -> None:
        self._push({"ui_language": code})

    def _on_first_language(self, code: str) -> None:
        second = self._second.value()
        patch = {"first_language": code}
        if second == code:
            patch["second_language"] = fallback_second_language(code)
        self._push(patch)

    def _on_second_language(self, code: str) -> None:
        first = self._first.value()
        if code == first:
            old_second = self._settings.get("second_language", "en")
            self._push({"first_language": old_second, "second_language": code})
        else:
            self._push({"second_language": code})

    def _on_enabled_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._controller.set_enabled(checked)

    def _on_tray_toggled(self, checked: bool) -> None:
        self._push({"close_to_tray": checked})

    def _on_autostart_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        ok, error = self._controller.set_autostart(checked)
        if not ok:
            self._main.toast(t("设置开机自启失败：{error}").format(error=str(error)[:48]))
            self._load_values(self._settings.snapshot())
        else:
            self._main.toast(t("已开启开机自动启动") if checked else t("已关闭开机自动启动"))

    def _on_online_toggled(self, checked: bool) -> None:
        self._push({"tts_online": checked})

    def _on_voice_changed(self, voice: str) -> None:
        if self._loading:
            return
        self._push({"tts_voice": normalize_edge_voice(voice)})

    def _on_rate_changed(self, value: int) -> None:
        self._rate_value.setText(_rate_text(value))
        if self._loading:
            return
        self._rate_timer.start()

    def _push_rate(self) -> None:
        self._rate_timer.stop()
        if self._loading:
            return
        rate = round(self._rate_slider.value() / 100.0, 2)
        if abs(rate - float(self._settings.get("tts_rate", 1.0))) > 1e-6:
            self._controller.update_settings({"tts_rate": rate})

    def _on_ai_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._push({"ai_enabled": checked})
        self._load_values(self._settings.snapshot())

    def _toggle_ai_form(self) -> None:
        self._set_ai_form_expanded(not self._ai_form_expanded)

    def _set_ai_form_expanded(self, expanded: bool) -> None:
        self._ai_form_expanded = bool(expanded)
        if self._ai_form_expanded and self._custom_model_expanded:
            self._custom_model_expanded = False
            self._new_model_form.setVisible(False)
            self._custom_model_toggle.set_icon("plus")
            self._new_model_error.hide()
        # 展开时读取已保存值；收起时丢弃未保存的草稿
        self._reset_ai_fields()
        self._ai_form.setVisible(self._ai_form_expanded)
        self._ai_form_toggle.setText(t("收起 API 配置") if self._ai_form_expanded else t("展开 API 配置"))
        self._ai_form_toggle.set_icon("chevron_up" if self._ai_form_expanded else "chevron_down")
        self.updateGeometry()

    def _reset_ai_fields(self) -> None:
        cfg = self._settings.snapshot()
        for edit, key in ((self._ai_base, "ai_base_url"), (self._ai_key, "ai_api_key"), (self._ai_model, "ai_model")):
            edit.blockSignals(True)
            value = str(cfg.get(key) or "")
            if edit.text() != value:
                edit.setText(value)
            edit.blockSignals(False)
        self._clear_ai_form_error()

    def _clear_ai_form_error(self) -> None:
        if self._ai_form_error.isVisible():
            self._ai_form_error.hide()
            self.updateGeometry()

    def _toggle_custom_model_form(self) -> None:
        self._set_custom_model_expanded(not self._custom_model_expanded)

    def _set_custom_model_expanded(self, expanded: bool) -> None:
        self._custom_model_expanded = bool(expanded)
        if self._custom_model_expanded and self._ai_form_expanded:
            self._ai_form_expanded = False
            self._reset_ai_fields()
            self._ai_form.setVisible(False)
            self._ai_form_toggle.setText(t("展开 API 配置"))
            self._ai_form_toggle.set_icon("chevron_down")
        self._new_model_form.setVisible(self._custom_model_expanded)
        self._custom_model_toggle.set_icon("chevron_up" if self._custom_model_expanded else "plus")
        if not self._custom_model_expanded:
            self._new_model_error.hide()
        self.updateGeometry()

    def _on_add_custom_model(self) -> None:
        if self._loading:
            return
        base = self._new_base.text().strip().rstrip("/")
        key = self._new_key.text().strip()
        model = canonical_model_name(self._new_model.text().strip())
        if not base or not model:
            self._new_model_error.setText(t("请填写接口地址和模型名称"))
            self._new_model_error.show()
            self.updateGeometry()
            return
        cfg = self._settings.snapshot()
        profiles, pid = ensure_profile(list(cfg.get("saved_models") or []), base, key, model)
        profile = next((p for p in profiles if isinstance(p, dict) and p.get("id") == pid), None)
        if profile is None:
            return
        patch = {
            "saved_models": profiles,
            "ai_profile_id": pid,
            "ai_base_url": profile["base_url"],
            "ai_api_key": profile["api_key"],
            "ai_model": profile["model"],
        }
        self._push(patch)
        label = profile_display_label(profile, profiles)
        self._new_base.clear()
        self._new_key.clear()
        self._new_model.clear()
        self._new_model_error.hide()
        self._set_custom_model_expanded(False)
        if hasattr(self._main, "toast"):
            self._main.toast(t("已添加模型：{model}").format(model=label), 2000)

    def _on_ai_profile_selected(self, profile_id: str) -> None:
        if self._loading or not profile_id:
            return
        cfg = self._settings.snapshot()
        if not any(isinstance(p, dict) and p.get("id") == profile_id for p in cfg.get("saved_models") or []):
            return
        if str(cfg.get("ai_profile_id") or "") == profile_id:
            return
        self._push({"ai_profile_id": profile_id})
        self._load_values(self._settings.snapshot())

    def _on_delete_ai_profile(self) -> None:
        if self._loading:
            return
        cfg = self._settings.snapshot()
        profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
        target_id = str(cfg.get("ai_profile_id") or "") or str(self._ai_profile_select.value() or "")
        patch, target = delete_profile_patch(cfg, target_id)
        if target is None:
            return
        label = profile_display_label(target, profiles)
        self._push(patch)
        self._load_values(self._settings.snapshot())
        if hasattr(self._main, "toast"):
            self._main.toast(t("已删除模型：{model}").format(model=label), 2000)

    def _on_ai_save(self) -> None:
        if self._loading:
            return
        cfg = self._settings.snapshot()
        base = self._ai_base.text().strip()
        key = self._ai_key.text().strip()
        model = canonical_model_name(self._ai_model.text().strip())
        if not base or not model:
            self._ai_form_error.setText(t("请填写接口地址和模型名称"))
            self._ai_form_error.show()
            self.updateGeometry()
            return
        profiles, pid = ensure_profile(list(cfg.get("saved_models") or []), base, key, model)
        profile = next((p for p in profiles if p.get("id") == pid), None)
        if profile is None:
            return
        patch = {
            "saved_models": profiles,
            "ai_profile_id": pid,
            "ai_base_url": profile["base_url"],
            "ai_api_key": profile["api_key"],
            "ai_model": profile["model"],
        }
        changed = (
            str(cfg.get("ai_profile_id") or "") != pid
            or str(cfg.get("ai_base_url") or "") != profile["base_url"]
            or str(cfg.get("ai_api_key") or "") != profile["api_key"]
            or str(cfg.get("ai_model") or "") != profile["model"]
            or cfg.get("saved_models") != profiles
        )
        if changed:
            self._push(patch)
        self._set_ai_form_expanded(False)
        if hasattr(self._main, "toast"):
            self._main.toast(t("API 配置已保存"), 1800)

    def _on_settings_changed(self, cfg: dict) -> None:
        self._load_values(cfg)

    def _load_values(self, cfg: dict) -> None:
        self._loading = True
        try:
            theme_code = theme.normalize_theme(str(cfg.get("theme", theme.DEFAULT_THEME)))
            self._theme_select.set_value(theme_code, emit=False)
            self._ui_language.set_value(cfg.get("ui_language", "zh-CN"), emit=False)
            self._first.set_value(cfg.get("first_language", "zh-CN"), emit=False)
            self._second.set_value(cfg.get("second_language", "en"), emit=False)
            self._sw_enabled.setChecked(bool(cfg.get("enabled", True)), emit=False)
            self._sw_tray.setChecked(bool(cfg.get("close_to_tray", True)), emit=False)
            self._sw_autostart.setChecked(bool(cfg.get("autostart", False)), emit=False)
            self._sw_online.setChecked(bool(cfg.get("tts_online", True)), emit=False)
            self._voice_select.set_value(normalize_edge_voice(cfg.get("tts_voice")), emit=False)
            self._sw_ai.setChecked(bool(cfg.get("ai_enabled", False)), emit=False)

            rate_int = int(round(float(cfg.get("tts_rate", 1.0)) * 100))
            self._rate_slider.blockSignals(True)
            self._rate_slider.setValue(rate_int)
            self._rate_slider.blockSignals(False)
            self._rate_value.setText(_rate_text(rate_int))

            profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
            if profiles:
                options = [(str(p.get("id") or ""), profile_display_label(p, profiles)) for p in profiles]
                active_id = str(cfg.get("ai_profile_id") or "")
                if active_id not in {key for key, _label in options}:
                    options.insert(0, ("", t("未选择模型")))
                self._ai_profile_select.set_options(options, active_id)
                self._ai_profile_select.setEnabled(True)
            else:
                self._ai_profile_select.set_options([("", t("尚未保存模型"))], "")
                self._ai_profile_select.setEnabled(False)
            self._ai_profile_delete_btn.setEnabled(bool(profiles))

            # API 配置供「AI 翻译」使用，因此始终允许编辑
            for edit, key in ((self._ai_base, "ai_base_url"), (self._ai_key, "ai_api_key"), (self._ai_model, "ai_model")):
                edit.blockSignals(True)
                value = str(cfg.get(key) or "")
                if edit.text() != value:
                    edit.setText(value)
                edit.blockSignals(False)

            first_label = localized_language_label(cfg.get("first_language"))
            second_label = localized_language_label(cfg.get("second_language"))
            self._lang_example.setText(
                t("当前规则：默认译为 {first}；若框选内容已是 {first}，则译为 {second}").format(
                    first=first_label, second=second_label
                )
            )
        finally:
            self._loading = False

    def on_show(self) -> None:
        self._load_values(self._settings.snapshot())
        enable_text_selection(self)
