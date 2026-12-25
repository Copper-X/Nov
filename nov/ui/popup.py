"""选中文字后弹出的悬浮工具条与结果面板。

特点：
- 不抢占焦点（WS_EX_NOACTIVATE + Tool 窗口），因此原应用的选中文本始终保留；
- 工具栏常驻精简，点击功能后向下（或向上）展开结果；
- 翻译、词典查询在后台线程执行，不阻塞界面。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import html
import os
import urllib.parse

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..async_utils import AsyncRunner
from ..config import display_model_name
from ..i18n import current_language, localized_language_label, t
from ..icons import brand_pixmap, icon_pixmap
from ..languages import (
    canonical_lang,
    detect_language,
    mainstream_languages,
    resolve_target,
)
from ..services.dictionary import DictionaryEntry, DictionaryError, is_sentence_like, lookup_word
from ..services.translate import TranslationError, TranslationResult
from ..services.usage import format_token_usage
from . import theme
from .theme import make_font
from .widgets import LoadingDots, PillButton, ToastLabel, enable_text_selection

SHADOW_MARGIN = 28
CARD_W = 424
INNER_W = 388
TOOLBAR_H = 64
SCROLL_MAX_H = 330
TRANSLATION_RESULT_MAX_H = 340


def _tool_button_width(label: str) -> int:
    """按当前主题字体与界面语言计算工具条按钮宽度（中文 2 字保持 56px 下限）。"""
    font = make_font(10.5, QFont.Weight.DemiBold)
    font.setPixelSize(11)
    return max(56, QFontMetrics(font).horizontalAdvance(label) + 18)


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        else:
            child = item.layout()
            if child is not None:
                _clear_layout(child)


def _single_line(text: str, limit: int) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) > limit:
        return compact[:limit].rstrip() + "…"
    return compact


def _wrapped_height(text: str, width: int, font: QFont) -> int:
    """计算自动换行文本在指定宽度下的实际高度。"""
    fm = QFontMetrics(font)
    flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft)
    return max(fm.height(), fm.boundingRect(QRect(0, 0, max(1, width), 100000), flags, text).height())


def _section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(f"color:{theme.SUBTLE}; font-size:11px; font-weight:600; letter-spacing:0.5px; padding-top:2px;")
    return label


# ---------------------------------------------------------------------------
# 工具条按钮
# ---------------------------------------------------------------------------


class PopupActionButton(QWidget):
    clicked = Signal()

    def __init__(self, label: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._icon_name = icon_name
        self._active = False
        self._active_icon = icon_name
        self._active_color = theme.PRIMARY_DEEP
        self._active_bg = theme.PRIMARY_SOFT
        self._hover = False
        self._pressed = False
        self.setFixedSize(_tool_button_width(label), 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_state(
        self,
        label: str | None = None,
        icon_name: str | None = None,
        *,
        active: bool = False,
        active_icon: str | None = None,
        active_color: str = theme.PRIMARY_DEEP,
        active_bg: str = theme.PRIMARY_SOFT,
    ) -> None:
        if label is not None:
            self._label = label
            self.setFixedWidth(_tool_button_width(label))
        if icon_name is not None:
            self._icon_name = icon_name
        self._active = active
        self._active_icon = active_icon or self._icon_name
        self._active_color = active_color
        self._active_bg = active_bg
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if was_pressed and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self._active_bg))
            p.drawRoundedRect(rect, 11, 11)
            icon_color = self._active_color
            text_color = QColor(self._active_color)
            icon_name = self._active_icon
        elif self._hover or self._pressed:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.POPUP_TOOL_PRESSED if self._pressed else theme.POPUP_TOOL_HOVER))
            p.drawRoundedRect(rect, 11, 11)
            icon_color = theme.PRIMARY_DEEP
            text_color = QColor(theme.STRONG_TEXT)
            icon_name = self._icon_name
        else:
            icon_color = theme.POPUP_TOOL_ICON_HOVER
            text_color = QColor(theme.MUTED)
            icon_name = self._icon_name

        pix = icon_pixmap(icon_name, icon_color, 19, 2.0)
        p.drawPixmap(int((self.width() - 19) / 2), 6, pix)
        font = make_font(10.5, QFont.Weight.DemiBold if self._active else QFont.Weight.Medium)
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(text_color)
        p.drawText(QRectF(0, 27, self.width(), 17), int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), self._label)
        p.end()


class PronChip(QWidget):
    """词典音标发音按钮，如「英 /həˈləʊ/ 🔊」。"""

    clicked = Signal(str)

    def __init__(self, label: str, accent: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._accent = accent
        self._hover = False
        self._pressed = False
        font = make_font(12, QFont.Weight.Medium)
        fm = QFontMetrics(font)
        width = 10 + 13 + 5 + fm.horizontalAdvance(label) + 11
        self.setFixedSize(max(48, width), 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was = self._pressed
        self._pressed = False
        self.update()
        if was and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._accent)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(theme.PRIMARY_SOFT) if (self._hover or self._pressed) else QColor(theme.POPUP_TOOL_HOVER)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 14, 14)
        icon_color = theme.PRIMARY_DEEP if (self._hover or self._pressed) else theme.POPUP_TOOL_ICON_HOVER
        pix = icon_pixmap("speaker", icon_color, 13, 2.0)
        p.drawPixmap(10, (self.height() - 13) // 2, pix)
        font = make_font(12, QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(theme.PRIMARY_DEEP if (self._hover or self._pressed) else theme.MUTED))
        p.drawText(QRectF(28, 0, self.width() - 34, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self._label)
        p.end()


# ---------------------------------------------------------------------------
# 译文视图
# ---------------------------------------------------------------------------


class _TargetLangButton(QWidget):
    """语言胶囊中的目标语言按钮：点击可切换翻译目标语言。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""
        self._hover = False
        self._pressed = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(22)
        self.setToolTip(t("点击切换目标语言"))

    def set_text(self, text: str) -> None:
        self._text = text
        font = make_font(12, QFont.Weight.DemiBold)
        width = QFontMetrics(font).horizontalAdvance(text) + 15 + 4 + 11
        self.setFixedWidth(max(44, width))
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if was_pressed and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        active = self._hover or self._pressed
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PRIMARY_SOFT_2 if self._hover else theme.PRIMARY_SOFT))
            p.drawRoundedRect(rect, 8, 8)
        color = theme.PRIMARY_DEEP if active else theme.LANG_PILL_TEXT
        font = make_font(12, QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(
            QRectF(4, 0, self.width() - 30, self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self._text,
        )
        pix = icon_pixmap("chevron_down", color, 14, 2.0)
        p.drawPixmap(self.width() - 16, (self.height() - 14) // 2, pix)
        p.end()


class TranslationView(QWidget):
    copy_clicked = Signal()
    retry_clicked = Signal()
    target_changed = Signal(str)
    layout_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(INNER_W)
        self._result_text = ""
        self._target_lang = ""
        self._target_buttons: dict[str, PillButton] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.lang_pill = QFrame()
        self.lang_pill.setObjectName("langPill")
        self.lang_pill.setStyleSheet(
            f"QFrame#langPill {{ background-color: {theme.LANG_PILL_BG}; border-radius: 11px; }}"
        )
        pill = QHBoxLayout(self.lang_pill)
        pill.setContentsMargins(11, 3, 3, 3)
        pill.setSpacing(5)
        self._source_label = QLabel(t("自动识别"))
        self._source_label.setStyleSheet(
            f"color: {theme.LANG_PILL_TEXT}; font-size: 12px; font-weight: 600; background: transparent;"
        )
        pill.addWidget(self._source_label)
        self._arrow_label = QLabel("→")
        self._arrow_label.setStyleSheet(
            f"color: {theme.LANG_PILL_TEXT}; font-size: 12px; font-weight: 600; background: transparent;"
        )
        pill.addWidget(self._arrow_label)
        self._target_btn = _TargetLangButton()
        self._target_btn.clicked.connect(self._toggle_picker)
        pill.addWidget(self._target_btn)
        header.addWidget(self.lang_pill)
        header.addStretch(1)
        root.addLayout(header)

        # 目标语言选择面板：点击目标语言后展开，选中即按新目标重新翻译
        self._picker = QFrame()
        self._picker.setObjectName("langPicker")
        self._picker.setStyleSheet(
            f"QFrame#langPicker {{ background-color: {theme.SOURCE_BOX_BG}; border: 1px solid {theme.SOURCE_BOX_BORDER}; border-radius: 12px; }}"
        )
        picker_layout = QVBoxLayout(self._picker)
        picker_layout.setContentsMargins(10, 8, 10, 9)
        picker_layout.setSpacing(7)
        picker_title = QLabel(t("选择目标语言"))
        picker_title.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; font-weight: 600; background: transparent;")
        picker_layout.addWidget(picker_title)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        cell_w = max(66, (INNER_W - 20 - 18) // 4)
        for index, lang in enumerate(mainstream_languages()):
            btn = PillButton(
                localized_language_label(lang.code),
                None,
                kind="outline",
                height=28,
                font_size=12,
                padding=6,
                min_width=cell_w,
            )
            btn.clicked.connect(lambda code=lang.code: self._choose_target(code))
            grid.addWidget(btn, index // 4, index % 4)
            self._target_buttons[lang.code] = btn
        picker_layout.addLayout(grid)
        self._picker.setVisible(False)
        root.addWidget(self._picker)

        self.source_box = QFrame()
        self.source_box.setObjectName("sourceBox")
        self.source_box.setStyleSheet(
            f"QFrame#sourceBox {{ background-color: {theme.SOURCE_BOX_BG}; border: 1px solid {theme.SOURCE_BOX_BORDER}; border-radius: 11px; }}"
        )
        source_layout = QVBoxLayout(self.source_box)
        source_layout.setContentsMargins(12, 9, 12, 9)
        source_layout.setSpacing(0)
        self.source_label = QLabel("")
        self.source_label.setFixedWidth(362)
        self.source_label.setWordWrap(True)
        self.source_label.setStyleSheet(f"color: {theme.SOURCE_TEXT}; font-size: 13px; background: transparent; border: none;")
        source_layout.addWidget(self.source_label)
        root.addWidget(self.source_box)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        root.addWidget(self.body)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer_left = QVBoxLayout()
        footer_left.setContentsMargins(0, 0, 0, 0)
        footer_left.setSpacing(2)
        self.provider_label = QLabel("")
        self.provider_label.setWordWrap(True)
        self.provider_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")
        footer_left.addWidget(self.provider_label)
        self.detect_label = QLabel("")
        self.detect_label.setWordWrap(True)
        self.detect_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")
        self.detect_label.hide()
        footer_left.addWidget(self.detect_label)
        self.usage_label = QLabel("")
        self.usage_label.setWordWrap(True)
        self.usage_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 10.5px; background: transparent;")
        self.usage_label.hide()
        footer_left.addWidget(self.usage_label)
        footer.addLayout(footer_left, 1)
        self.copy_btn = PillButton(t("复制译文"), "copy", kind="link", height=28, font_size=12, icon_size=14, padding=8)
        self.copy_btn.clicked.connect(self.copy_clicked.emit)
        footer.addWidget(self.copy_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(footer)

    def set_source(self, text: str) -> None:
        shown = _single_line(text, 140)
        self.source_label.setText(shown)
        self.source_label.setToolTip(text if len(text) > 140 else "")

    def _set_body(self, widget: QWidget) -> None:
        _clear_layout(self.body_layout)
        self.body_layout.addWidget(widget)

    def _loading_widget(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(34)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(LoadingDots(theme.PRIMARY))
        label = QLabel(t("正在翻译，请稍候…"))
        label.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        h.addWidget(label)
        h.addStretch(1)
        return w

    def _set_languages(self, source_label: str, target_lang: str) -> None:
        canonical = canonical_lang(target_lang) or target_lang
        self._target_lang = canonical
        self._source_label.setText(source_label or t("自动识别"))
        self._target_btn.set_text(localized_language_label(canonical) if canonical else t("自动识别"))
        for code, btn in self._target_buttons.items():
            btn.set_kind("soft" if code == canonical else "outline")

    def _toggle_picker(self) -> None:
        self._picker.setVisible(not self._picker.isVisible())
        self.layout_changed.emit()

    def _choose_target(self, code: str) -> None:
        self._picker.setVisible(False)
        if code == self._target_lang:
            self.layout_changed.emit()
            return
        self.target_changed.emit(code)

    def set_loading(self, source_label: str, target_lang: str) -> None:
        self._set_languages(source_label, target_lang)
        self.provider_label.setText("")
        self.detect_label.setText("")
        self.detect_label.hide()
        self.usage_label.setText("")
        self.usage_label.hide()
        self.copy_btn.setEnabled(False)
        self._result_text = ""
        self._set_body(self._loading_widget())

    def _build_knowledge_card(self, result: TranslationResult, width: int) -> tuple[QWidget, int]:
        """构建「关键知识点」卡片：固定短语、固定搭配、固定句型与语法结构。"""
        card = QFrame()
        card.setObjectName("knowledgeCard")
        card.setStyleSheet(
            f"QFrame#knowledgeCard {{ background-color: {theme.SOURCE_BOX_BG}; "
            f"border: 1px solid {theme.SOURCE_BOX_BORDER}; border-radius: 11px; }}"
        )
        card.setFixedWidth(width)
        margin_lr = 12
        content_w = width - margin_lr * 2
        layout = QVBoxLayout(card)
        layout.setContentsMargins(margin_lr, 9, margin_lr, 10)
        layout.setSpacing(7)

        title_font = make_font(11, QFont.Weight.DemiBold)
        header = QWidget()
        header.setStyleSheet("background: transparent; border: none;")
        header.setFixedHeight(16)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        title = QLabel(t("关键知识点"))
        title.setFont(title_font)
        title.setStyleSheet(f"color: {theme.SUBTLE}; background: transparent; border: none;")
        hl.addWidget(title)
        if result.knowledge_from_translation:
            hint = QLabel(t("来自译文"))
            hint.setFont(make_font(10.5))
            hint.setStyleSheet(f"color: {theme.SUBTLE}; background: transparent; border: none;")
            hl.addWidget(hint)
        hl.addStretch(1)
        layout.addWidget(header)

        chip_font = make_font(10, QFont.Weight.DemiBold)
        phrase_font = make_font(12.5, QFont.Weight.DemiBold)
        note_font = make_font(11.5)
        for point in result.knowledge:
            item = QWidget()
            item.setStyleSheet("background: transparent; border: none;")
            il = QVBoxLayout(item)
            il.setContentsMargins(0, 0, 0, 0)
            il.setSpacing(2)

            top_row = QWidget()
            top_row.setStyleSheet("background: transparent; border: none;")
            tr = QHBoxLayout(top_row)
            tr.setContentsMargins(0, 0, 0, 0)
            tr.setSpacing(6)
            chip_text = t(point.category)
            chip = QLabel(chip_text)
            chip.setFont(chip_font)
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chip_w = QFontMetrics(chip_font).horizontalAdvance(chip_text) + 14
            chip.setFixedSize(chip_w, 18)
            chip.setStyleSheet(
                f"background-color: {theme.PRIMARY_SOFT}; color: {theme.PRIMARY_DEEP}; "
                "border-radius: 5px; border: none;"
            )
            tr.addWidget(chip, 0, Qt.AlignmentFlag.AlignTop)
            phrase_w = max(60, content_w - chip_w - 6)
            phrase = QLabel(point.text)
            phrase.setFont(phrase_font)
            phrase.setWordWrap(True)
            phrase.setTextFormat(Qt.TextFormat.PlainText)
            phrase.setFixedWidth(phrase_w)
            phrase.setStyleSheet(f"color: {theme.INK}; background: transparent; border: none;")
            phrase_h = max(18, _wrapped_height(point.text, phrase_w, phrase_font))
            phrase.setFixedHeight(phrase_h)
            tr.addWidget(phrase, 0, Qt.AlignmentFlag.AlignTop)
            tr.addStretch(1)
            top_row.setFixedHeight(max(18, phrase_h))
            il.addWidget(top_row)

            note = QLabel(point.note)
            note.setFont(note_font)
            note.setWordWrap(True)
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setFixedWidth(content_w)
            note.setFixedHeight(_wrapped_height(point.note, content_w, note_font))
            note.setStyleSheet(f"color: {theme.TEXT}; background: transparent; border: none;")
            il.addWidget(note)
            layout.addWidget(item)

        layout.activate()
        card_h = card.sizeHint().height()
        card.setFixedHeight(card_h)
        return card, card_h

    def _build_result_content(self, result: TranslationResult, width: int) -> tuple[QWidget, int]:
        container = QWidget()
        container.setStyleSheet("background: transparent; border: none;")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        result_font = make_font(16, QFont.Weight.Medium)
        result_font.setPixelSize(16)
        label = QLabel(result.text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setCursor(Qt.CursorShape.IBeamCursor)
        label.setFont(result_font)
        label.setStyleSheet(f"color: {theme.INK}; background: transparent; border: none;")
        label.setFixedWidth(width)
        text_h = _wrapped_height(result.text, width, result_font)
        label.setFixedHeight(text_h)
        layout.addWidget(label)
        total_h = text_h

        if result.knowledge:
            card, card_h = self._build_knowledge_card(result, width)
            layout.addWidget(card)
            total_h += 10 + card_h

        container.setFixedWidth(width)
        container.setFixedHeight(total_h)
        return container, total_h

    def set_result(self, result: TranslationResult, source_label: str, target_lang: str) -> None:
        resolved_source = source_label or (
            localized_language_label(result.source_lang) if canonical_lang(result.source_lang) else t("自动识别")
        )
        self._set_languages(resolved_source, canonical_lang(result.target_lang) or target_lang or self._target_lang)
        self._result_text = result.text
        content, content_h = self._build_result_content(result, INNER_W)
        if content_h > TRANSLATION_RESULT_MAX_H:
            # 内容较长（长译文或知识点较多）时放进滚动区，避免弹窗高度超过屏幕
            content, content_h = self._build_result_content(result, INNER_W - 12)
            scroll = QScrollArea()
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(False)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
            scroll.viewport().setStyleSheet("background: transparent;")
            scroll.setWidget(content)
            scroll.setFixedWidth(INNER_W)
            scroll.setFixedHeight(min(content_h, TRANSLATION_RESULT_MAX_H))
            self._set_body(scroll)
        else:
            self._set_body(content)
        provider_name = t(result.provider)
        if result.provider == "AI 增强翻译" and current_language() != "zh-CN":
            provider_name = "AI"
        model_name = display_model_name(str(getattr(result, "model", "") or "").strip())
        if result.provider == "AI 增强翻译" and model_name:
            provider_line = t("由 {provider} 提供 · 模型 {model}").format(
                provider=provider_name, model=model_name
            )
        else:
            provider_line = t("由 {provider} 提供").format(provider=provider_name)
        self.provider_label.setText(provider_line)
        if result.source_lang:
            # 「自动识别为 X」单独占一行，避免与来源说明挤在一起被折断
            self.detect_label.setText(
                t("自动识别为 {lang}").format(lang=localized_language_label(result.source_lang))
            )
            self.detect_label.show()
        else:
            self.detect_label.setText("")
            self.detect_label.hide()
        if result.provider == "AI 增强翻译":
            if result.from_cache:
                usage_text = t("缓存结果，未消耗 Token")
            else:
                usage_text = format_token_usage(result.usage)
            self.usage_label.setText(usage_text)
            self.usage_label.show()
        else:
            self.usage_label.setText("")
            self.usage_label.hide()
        self.copy_btn.setEnabled(True)

    def set_error(self, detail: str = "") -> None:
        self.provider_label.setText(t("翻译服务暂时不可用"))
        self.detect_label.setText("")
        self.detect_label.hide()
        self.usage_label.setText("")
        self.usage_label.hide()
        self.copy_btn.setEnabled(False)
        self._result_text = ""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 2, 0, 2)
        v.setSpacing(10)
        label = QLabel(t("翻译失败，请检查网络连接后重试"))
        label.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        if detail:
            label.setToolTip(detail)
        v.addWidget(label)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        btn = PillButton(t("重试"), "refresh", kind="soft", height=30, font_size=12, icon_size=14)
        btn.clicked.connect(self.retry_clicked.emit)
        row.addWidget(btn)
        row.addStretch(1)
        v.addLayout(row)
        self._set_body(w)


# ---------------------------------------------------------------------------
# 词典视图
# ---------------------------------------------------------------------------


class DictionaryView(QWidget):
    retry_clicked = Signal()
    go_translate_clicked = Signal()
    pronounce_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(INNER_W)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self.word_label = QLabel("")
        self.word_label.setFixedWidth(INNER_W)
        self.word_label.setWordWrap(True)
        self.word_label.setTextFormat(Qt.TextFormat.PlainText)
        self.word_label.setFont(make_font(24, QFont.Weight.Bold))
        self.word_label.setStyleSheet(f"color: {theme.INK}; background: transparent;")
        root.addWidget(self.word_label)

        self.pron_row = QWidget()
        self.pron_layout = QHBoxLayout(self.pron_row)
        self.pron_layout.setContentsMargins(0, 0, 0, 0)
        self.pron_layout.setSpacing(6)
        self.pron_row.setVisible(False)
        root.addWidget(self.pron_row)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)
        root.addWidget(self.body)

    # ------------------------------------------------------------------ helpers
    def _set_body(self, widget: QWidget) -> None:
        _clear_layout(self.body_layout)
        self.body_layout.addWidget(widget)

    def _set_word(self, word: str) -> None:
        shown = _single_line(word, 56) or t("查询")
        self.word_label.setText(shown)
        size = 24 if len(shown) <= 22 else (21 if len(shown) <= 34 else 18)
        self.word_label.setFont(make_font(size, QFont.Weight.Bold))

    def _set_pron_chips(self, chips: list[tuple[str, str]]) -> None:
        _clear_layout(self.pron_layout)
        if not chips:
            self.pron_row.setVisible(False)
            return
        for text, accent in chips:
            chip = PronChip(text, accent)
            chip.clicked.connect(self.pronounce_clicked.emit)
            self.pron_layout.addWidget(chip)
        self.pron_layout.addStretch(1)
        self.pron_row.setFixedHeight(28)
        self.pron_row.setVisible(True)

    def _loading_widget(self, word: str) -> QWidget:
        w = QWidget()
        w.setFixedHeight(34)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(LoadingDots(theme.PRIMARY))
        label = QLabel(t("正在词典中查询「{word}」…").format(word=_single_line(word, 14)))
        label.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        h.addWidget(label)
        h.addStretch(1)
        return w

    # ------------------------------------------------------------------ states
    def set_loading(self, query: str) -> None:
        self._set_word(query)
        self._set_pron_chips([])
        self._set_body(self._loading_widget(query))

    def set_error(self, query: str, detail: str = "") -> None:
        self._set_word(query)
        self._set_pron_chips([])
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 2, 0, 2)
        v.setSpacing(10)
        label = QLabel(t("查词失败，请检查网络连接后重试"))
        label.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        if detail:
            label.setToolTip(detail)
        v.addWidget(label)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        btn = PillButton(t("重试"), "refresh", kind="soft", height=30, font_size=12, icon_size=14)
        btn.clicked.connect(self.retry_clicked.emit)
        row.addWidget(btn)
        row.addStretch(1)
        v.addLayout(row)
        self._set_body(w)

    def set_empty(self, query: str, sentence_like: bool = False) -> None:
        self._set_word(query)
        self._set_pron_chips([])
        w = QWidget()
        w.setFixedWidth(INNER_W)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 6)
        v.setSpacing(8)
        icon = QLabel()
        icon.setFixedSize(48, 48)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background-color: {theme.SURFACE_2}; border-radius: 24px;")
        icon.setPixmap(icon_pixmap("book", theme.MUTED, 22, 2.0))
        v.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        title = QLabel(t("这句话更适合直接翻译") if sentence_like else t("词典里暂时没有收录"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {theme.INK}; font-size: 14px; font-weight: 600;")
        v.addWidget(title)
        if sentence_like:
            desc_text = t("选中的内容更像是一句话或较长的表达，用「翻译」可以查看完整含义；词典更适合查询单词与固定短语。")
        else:
            desc_text = t("没有找到这个表达的标准词条。可以换一个单词或短语试试，或者直接用翻译查看它的含义。")
        desc = QLabel(desc_text)
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFixedWidth(320)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px; line-height: 150%;")
        v.addWidget(desc, 0, Qt.AlignmentFlag.AlignHCenter)
        btn = PillButton(t("去翻译"), "translate", kind="soft", height=32, font_size=12.5, icon_size=15)
        btn.clicked.connect(self.go_translate_clicked.emit)
        v.addSpacing(2)
        v.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
        self._set_body(w)

    def set_entry(self, entry: DictionaryEntry) -> None:
        self._set_word(entry.word or entry.query)
        chips: list[tuple[str, str]] = []
        if entry.pinyin:
            chips.append((entry.pinyin, ""))
        elif entry.phonetic_uk or entry.phonetic_us:
            if entry.phonetic_uk:
                chips.append((t("英 /{ipa}/").format(ipa=entry.phonetic_uk), "uk"))
            if entry.phonetic_us:
                chips.append((t("美 /{ipa}/").format(ipa=entry.phonetic_us), "us"))
        elif entry.phonetic:
            chips.append((f"/{entry.phonetic}/", ""))
        self._set_pron_chips(chips)

        inner = QWidget()
        inner.setFixedWidth(378)
        v = QVBoxLayout(inner)
        v.setContentsMargins(2, 2, 10, 4)
        v.setSpacing(8)
        content_w = 366

        if not entry.senses:
            hint = QLabel(t("词典未收录标准释义，以下为网络释义与例句，仅供参考。"))
            hint.setWordWrap(True)
            hint.setFixedWidth(content_w)
            hint.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
            v.addWidget(hint)

        if entry.senses:
            v.addWidget(_section_label(t("释义")))
            for sense in entry.senses:
                row = QWidget()
                h = QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(8)
                h.setAlignment(Qt.AlignmentFlag.AlignTop)
                if sense.pos:
                    pos_label = QLabel(sense.pos)
                    pos_label.setFixedWidth(44)
                    pos_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                    pos_label.setStyleSheet(f"color: {theme.PRIMARY_DEEP}; font-size: 12px; font-weight: 700; padding-top: 1px;")
                    h.addWidget(pos_label, 0, Qt.AlignmentFlag.AlignTop)
                    meaning_w = content_w - 44 - 8
                else:
                    meaning_w = content_w
                meaning = QLabel(sense.text)
                meaning.setWordWrap(True)
                meaning.setFixedWidth(meaning_w)
                meaning.setTextFormat(Qt.TextFormat.PlainText)
                meaning.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 13px;")
                h.addWidget(meaning, 0, Qt.AlignmentFlag.AlignTop)
                v.addWidget(row)

        if entry.examples:
            v.addSpacing(2)
            v.addWidget(_section_label(t("例句")))
            for example in entry.examples[:2]:
                card = QFrame()
                card.setObjectName("exampleCard")
                card.setStyleSheet(
                    f"QFrame#exampleCard {{ background-color: {theme.EXAMPLE_CARD_BG}; border: 1px solid {theme.EXAMPLE_CARD_BORDER}; border-radius: 10px; }}"
                )
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(11, 9, 11, 9)
                card_layout.setSpacing(4)
                src = QLabel(example.source)
                src.setWordWrap(True)
                src.setFixedWidth(342)
                src.setTextFormat(Qt.TextFormat.PlainText)
                src.setStyleSheet(f"color: {theme.EXAMPLE_SRC}; font-size: 12.5px; background: transparent; border: none;")
                card_layout.addWidget(src)
                dst = QLabel(example.translation)
                dst.setWordWrap(True)
                dst.setFixedWidth(342)
                dst.setTextFormat(Qt.TextFormat.PlainText)
                dst.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px; background: transparent; border: none;")
                card_layout.addWidget(dst)
                v.addWidget(card)

        if entry.web_meanings:
            v.addSpacing(2)
            v.addWidget(_section_label(t("网络释义")))
            web = QLabel(" · ".join(entry.web_meanings))
            web.setWordWrap(True)
            web.setFixedWidth(content_w)
            web.setTextFormat(Qt.TextFormat.PlainText)
            web.setStyleSheet(f"color: {theme.WEB_TEXT}; font-size: 13px;")
            v.addWidget(web)

        v.addStretch(0)
        inner.adjustSize()
        content_h = max(inner.sizeHint().height(), inner.height())
        scroll = QScrollArea()
        scroll.setFixedWidth(INNER_W)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if content_h > SCROLL_MAX_H else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        scroll.setWidgetResizable(False)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setWidget(inner)
        scroll.setFixedHeight(min(content_h + 4, SCROLL_MAX_H))
        self._set_body(scroll)


# ---------------------------------------------------------------------------
# 悬浮弹窗主体
# ---------------------------------------------------------------------------


class SelectionPopup(QWidget):
    activity = Signal(str, str)  # 动作, 预览
    language_detected = Signal(str)
    text_reselected = Signal(str, QPoint)  # 弹窗内框选的文字, 全局松开位置

    def __init__(self, settings, translator, speech, vocab, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._translator = translator
        self._speech = speech
        self._vocab = vocab
        self._runner = AsyncRunner(self)

        self._text = ""
        self._history_id = ""
        self._anchor = QPoint(0, 0)
        self._placement = "below"
        self._manual_pos: QPoint | None = None
        self._dragging = False
        self._drag_offset = QPoint(0, 0)
        self._card_h = TOOLBAR_H
        self._expanded = False
        self._visible_flag = False
        self._current_action: str | None = None
        self._view: QWidget | None = None
        self._content_token = 0
        self._translation: TranslationResult | None = None
        self._dictionary: DictionaryEntry | None = None
        self._detected_lang = "auto"
        self._translate_target: str | None = None
        self._speech_owner: str | None = None
        self._selection_serial = 0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setWindowTitle(t("Nov 划词弹窗"))
        self._build_ui()
        self._hooks_ready = False
        self._hooks_hwnd = 0
        _ = self.winId()
        self._apply_no_activate()
        self._refresh_tooltips()
        self._speech.state_changed.connect(self._on_speech_state)
        self._settings.changed.connect(self._on_settings_changed)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        global CARD_W, INNER_W
        # 按当前语言与主题字体自适应弹窗宽度，保证俄语 / 德语等较长按钮文字完整显示
        toolbar_labels = [t("翻译"), t("查阅"), t("朗读"), t("复制"), t("收藏"), t("搜索")]
        toolbar_widths = [_tool_button_width(label) for label in toolbar_labels]
        toolbar_widths[4] = max(toolbar_widths[4], _tool_button_width(t("已收藏")))
        CARD_W = max(424, 63 + sum(toolbar_widths) + 2 * (len(toolbar_widths) - 1) + 15)
        INNER_W = CARD_W - 36

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)
        outer.setSpacing(0)

        self._card = QFrame()
        self._card.setObjectName("popupCard")
        self._card.setFixedWidth(CARD_W)
        self._card.setStyleSheet(
            f"QFrame#popupCard {{ background-color: {theme.POPUP_BG}; border: 1px solid {theme.POPUP_BORDER}; border-radius: 18px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(theme.shadow_color(58))
        self._card.setGraphicsEffect(shadow)
        outer.addWidget(self._card)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # 工具栏（空白处按住可拖动整个弹窗）
        self._toolbar = QWidget()
        self._toolbar.setFixedHeight(TOOLBAR_H)
        self._toolbar.setCursor(Qt.CursorShape.OpenHandCursor)
        self._toolbar.setToolTip(t("拖动可移动弹窗"))
        tb = QHBoxLayout(self._toolbar)
        tb.setContentsMargins(14, 8, 12, 8)
        tb.setSpacing(2)
        self._brand = QLabel()
        self._brand.setFixedSize(30, 30)
        self._brand.setPixmap(brand_pixmap(30, 2.0))
        self._brand.setStyleSheet("background: transparent; border: none;")
        self._brand.setCursor(Qt.CursorShape.OpenHandCursor)
        tb.addWidget(self._brand)
        tb.addSpacing(2)
        brand_divider = QFrame()
        brand_divider.setFixedSize(1, 22)
        brand_divider.setStyleSheet(f"background-color: {theme.POPUP_BRAND_DIVIDER}; border: none;")
        brand_divider.setCursor(Qt.CursorShape.OpenHandCursor)
        tb.addWidget(brand_divider)
        tb.addSpacing(4)

        self._buttons: dict[str, PopupActionButton] = {}
        definitions = [
            ("translate", t("翻译"), "translate"),
            ("lookup", t("查阅"), "book"),
            ("read", t("朗读"), "volume"),
            ("copy", t("复制"), "copy"),
            ("save", t("收藏"), "star"),
            ("search", t("搜索"), "search"),
        ]
        for key, label, icon_name in definitions:
            btn = PopupActionButton(label, icon_name)
            btn.clicked.connect(lambda k=key: self._on_action(k))
            self._buttons[key] = btn
            tb.addWidget(btn)
        tb.addStretch(1)
        card_layout.addWidget(self._toolbar)

        self._divider = QFrame()
        self._divider.setFixedHeight(1)
        self._divider.setStyleSheet(f"background-color: {theme.POPUP_DIVIDER}; border: none;")
        self._divider.setVisible(False)
        card_layout.addWidget(self._divider)

        self._content_host = QWidget()
        self._content_host.setFixedWidth(CARD_W)
        self._content_layout = QVBoxLayout(self._content_host)
        self._content_layout.setContentsMargins(18, 14, 18, 16)
        self._content_layout.setSpacing(0)
        self._content_host.setVisible(False)
        card_layout.addWidget(self._content_host)

        self._toast = ToastLabel(self)
        self._toast.setVisible(False)

    # ------------------------------------------------------------------ window helpers
    def _apply_no_activate(self) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            hwnd = int(self.winId())
            gwl_exstyle = -20
            ws_ex_noactivate = 0x08000000
            ws_ex_toolwindow = 0x00000080
            if ctypes.sizeof(ctypes.c_void_p) == 8:
                get_long = user32.GetWindowLongPtrW
                set_long = user32.SetWindowLongPtrW
                get_long.restype = ctypes.c_ssize_t
                set_long.restype = ctypes.c_ssize_t
            else:
                get_long = user32.GetWindowLongW
                set_long = user32.SetWindowLongW
                get_long.restype = ctypes.c_long
                set_long.restype = ctypes.c_long
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            ex_style = int(get_long(hwnd, gwl_exstyle))
            set_long(hwnd, gwl_exstyle, ex_style | ws_ex_noactivate | ws_ex_toolwindow)
        except Exception:
            pass

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_no_activate()

    # ------------------------------------------------------------------ inner text selection
    def _watch_selection(self, root: QWidget) -> None:
        """让 root 下的文字标签支持鼠标框选，并在框选松开后再次弹出弹窗。"""
        enable_text_selection(root)
        for label in root.findChildren(QLabel):
            if label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
                continue
            label.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.MouseButtonRelease and isinstance(watched, QLabel):
            try:
                if event.button() == Qt.MouseButton.LeftButton:
                    text = str(watched.selectedText() or "").replace("\u2029", "\n").strip()
                    if text:
                        pos = event.globalPosition().toPoint()
                        # 延后到本次鼠标事件处理完成后再重置弹窗内容
                        QTimer.singleShot(0, lambda t=text, p=pos: self.text_reselected.emit(t, p))
            except Exception:  # noqa: BLE001
                pass
        return super().eventFilter(watched, event)

    def native_hwnd(self) -> int:
        return int(self.winId())

    @property
    def detected_lang(self) -> str:
        return self._detected_lang

    @property
    def text(self) -> str:
        return self._text

    def set_history_id(self, entry_id: str) -> None:
        self._history_id = entry_id

    @property
    def history_id(self) -> str:
        return self._history_id

    def is_showing(self) -> bool:
        return self._visible_flag and self.isVisible()

    # ------------------------------------------------------------------ layout
    def _screen_area(self):
        screen = QGuiApplication.screenAt(self._anchor) or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _card_screen_area(self, card_pos: QPoint):
        """卡片所在屏幕的可用区域（以卡片顶部为参考，避免跨屏拖动时取错屏幕）。"""
        probe = QPoint(card_pos.x() + CARD_W // 2, card_pos.y() + 16)
        screen = (
            QGuiApplication.screenAt(probe)
            or QGuiApplication.screenAt(card_pos)
            or QGuiApplication.primaryScreen()
        )
        return screen.availableGeometry()

    def _clamp_card_pos(self, card_x: int, card_y: int, card_h: int, area) -> tuple[int, int]:
        if CARD_W <= area.width() - 16:
            card_x = max(area.left() + 8, min(card_x, area.right() - 8 - CARD_W))
        if card_h > area.height() - 16:
            card_y = area.top() + 8
        else:
            card_y = max(area.top() + 8, min(card_y, area.bottom() - 8 - card_h))
        return card_x, card_y

    # ------------------------------------------------------------------ drag to move
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            target = event.globalPosition().toPoint() - self._drag_offset
            if target != self.pos():
                self.move(target)
                # 拖动过程中同步记录手动位置，避免异步结果刷新布局时弹窗跳回锚点
                self._manual_pos = self.pos() + QPoint(SHADOW_MARGIN, SHADOW_MARGIN)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _apply_layout(self, initial: bool = False, deferred: bool = False) -> None:
        if self._expanded and self._view is not None:
            self._content_host.setVisible(True)
            self._divider.setVisible(True)
            try:
                self._view.layout().activate()
            except Exception:
                pass
            try:
                self._content_host.layout().activate()
            except Exception:
                pass
        else:
            self._content_host.setVisible(False)
            self._divider.setVisible(False)
        self._card.layout().activate()
        card_h = max(TOOLBAR_H, int(self._card.sizeHint().height()))
        self._card_h = card_h

        if self._manual_pos is not None:
            # 用户已拖动弹窗：保持手动放置的位置，仅在超出屏幕时收回可见范围
            area = self._card_screen_area(self._manual_pos)
            card_x, card_y = self._clamp_card_pos(self._manual_pos.x(), self._manual_pos.y(), card_h, area)
            self._manual_pos = QPoint(int(card_x), int(card_y))
        else:
            area = self._screen_area()
            gap = 14
            space_below = area.bottom() - 8 - (self._anchor.y() + gap)
            space_above = (self._anchor.y() - gap) - (area.top() + 8)
            if initial:
                self._placement = "below" if (card_h <= space_below or space_below >= space_above) else "above"
            else:
                if self._placement == "below" and card_h > space_below:
                    if card_h <= space_above or space_above > space_below:
                        self._placement = "above"
                elif self._placement == "above" and card_h > space_above:
                    if card_h <= space_below or space_below > space_above:
                        self._placement = "below"

            if self._placement == "above":
                card_y = self._anchor.y() - gap - card_h
            else:
                card_y = self._anchor.y() + gap
            card_x = self._anchor.x() + 12
            if card_x + CARD_W > area.right() - 8:
                card_x = area.right() - CARD_W - 8
            if card_x < area.left() + 8:
                card_x = area.left() + 8
            if card_h > area.height() - 16:
                card_y = area.top() + 8
            else:
                card_y = max(area.top() + 8, min(card_y, area.bottom() - 8 - card_h))

        outer_w = CARD_W + 2 * SHADOW_MARGIN
        outer_h = card_h + 2 * SHADOW_MARGIN
        self.setFixedSize(outer_w, outer_h)
        self.move(int(card_x - SHADOW_MARGIN), int(card_y - SHADOW_MARGIN))
        if self._toast.isVisible():
            self._position_toast()
        if not deferred:
            # 自动换行的 QLabel 在首次布局时高度可能尚未稳定，下一轮事件循环再校准一次
            QTimer.singleShot(0, self._deferred_relayout)

    def _deferred_relayout(self) -> None:
        if self._visible_flag and self.isVisible():
            self._apply_layout(deferred=True)

    def _position_toast(self) -> None:
        h = self._toast.height()
        x = (self.width() - self._toast.width()) // 2
        y = int(SHADOW_MARGIN + self._card_h - h / 2)
        y = max(6, min(y, self.height() - h - 6))
        self._toast.move(x, y)

    def _toast_popup(self, message: str, duration: int = 1600) -> None:
        self._toast.pop_at(message, 0, 0, duration)
        self._position_toast()

    # ------------------------------------------------------------------ content management
    def _set_content(self, view: QWidget | None, action: str | None) -> None:
        _clear_layout(self._content_layout)
        self._view = view
        self._current_action = action
        if view is not None:
            self._content_layout.addWidget(view)
            self._expanded = True
        else:
            self._expanded = False
        self._set_active_action(action)

    def _set_active_action(self, action: str | None) -> None:
        for key in ("translate", "lookup"):
            self._buttons[key].set_state(active=(key == action))

    def _set_read_button(self, active: bool, loading: bool = False) -> None:
        btn = self._buttons["read"]
        if active and loading:
            btn.set_state(
                label=t("准备中"),
                icon_name="volume",
                active=True,
                active_icon="volume",
                active_color=theme.PRIMARY_DEEP,
                active_bg=theme.PRIMARY_SOFT,
            )
            btn.setToolTip(t("正在准备语音…"))
            return
        btn.set_state(
            label=t("停止") if active else t("朗读"),
            icon_name="volume_x" if active else "volume",
            active=active,
            active_icon="volume_x",
            active_color=theme.PRIMARY_DEEP,
            active_bg=theme.PRIMARY_SOFT,
        )
        btn.setToolTip(t("停止朗读") if active else t("朗读选中文字"))

    def _set_save_button_state(self) -> None:
        exists = bool(self._text) and self._vocab.find_by_text(self._text) is not None
        btn = self._buttons["save"]
        btn.set_state(
            label=t("已收藏") if exists else t("收藏"),
            icon_name="star_filled" if exists else "star",
            active=exists,
            active_icon="star_filled",
            active_color=theme.AMBER_TEXT,
            active_bg=theme.AMBER_SOFT,
        )
        btn.setToolTip(t("已加入生词本，点击可移出") if exists else t("加入生词本"))

    def _refresh_tooltips(self) -> None:
        first = self._settings.get("first_language", "zh-CN")
        second = self._settings.get("second_language", "en")
        target, _src, _reason = resolve_target(self._text or "text", first, second)
        self._buttons["translate"].setToolTip(t("翻译为 {lang}").format(lang=localized_language_label(target)))
        self._buttons["lookup"].setToolTip(t("查阅词典：音标、释义与例句"))
        self._buttons["read"].setToolTip(t("朗读选中文字"))
        self._buttons["copy"].setToolTip(t("复制选中文字"))
        self._set_save_button_state()
        self._buttons["search"].setToolTip(t("在浏览器中搜索选中文字"))

    # ------------------------------------------------------------------ lifecycle
    def show_for_selection(self, text: str, anchor: QPoint) -> None:
        clean = (text or "").strip()
        if not clean or not self._settings.get("enabled", True):
            return
        if self._speech_owner in ("popup", "popup_pron"):
            self._speech_owner = None
            self._speech.stop()
        elif self._speech.is_active:
            self._speech.stop()

        self._text = clean
        self._selection_serial += 1
        self._history_id = ""
        self._content_token += 1
        self._translation = None
        self._dictionary = None
        self._detected_lang = detect_language(clean)
        self._translate_target = None
        self._anchor = QPoint(int(anchor.x()), int(anchor.y()))
        # 提前在后台合成语音，用户点击「朗读」时即可立即播放
        try:
            self._speech.prepare(clean, canonical_lang(self._detected_lang) or "en")
        except Exception:  # noqa: BLE001
            pass
        self._placement = "below"
        self._manual_pos = None
        self._dragging = False
        self._toast.hide()
        self._set_content(None, None)
        self._set_read_button(False)
        self._refresh_tooltips()
        self._apply_layout(initial=True)
        self._visible_flag = True
        self.show()
        self.raise_()
        self._apply_no_activate()

    def dismiss(self) -> None:
        if self._speech_owner in ("popup", "popup_pron"):
            self._speech_owner = None
            if self._speech.is_active or self._speech.state != "stopped":
                self._speech.stop()
        self._content_token += 1
        self._visible_flag = False
        self._expanded = False
        self._manual_pos = None
        self._dragging = False
        self._toast.hide()
        self.hide()

    def _on_settings_changed(self, cfg: dict) -> None:
        if not cfg.get("enabled", True) and self.is_showing():
            self.dismiss()
            return
        self._refresh_tooltips()

    # ------------------------------------------------------------------ action dispatch
    def _on_action(self, name: str) -> None:
        if not self._text:
            return
        if name == "translate":
            self._start_translate()
        elif name == "lookup":
            self._start_lookup()
        elif name == "read":
            self._toggle_read()
        elif name == "copy":
            self._copy_selection()
        elif name == "save":
            self._toggle_save()
        elif name == "search":
            self._search_web()

    # ------------------------------------------------------------------ translate
    def _start_translate(self, target_code: str | None = None) -> None:
        if not self._text:
            return
        first = self._settings.get("first_language", "zh-CN")
        second = self._settings.get("second_language", "en")
        default_target, local_src, _reason = resolve_target(self._text, first, second)
        if canonical_lang(local_src):
            self._detected_lang = canonical_lang(local_src) or self._detected_lang
        # 本次选区手动切换的目标语言优先；未切换时沿用自动判断结果
        override = canonical_lang(target_code)
        target = override or self._translate_target or default_target
        self._translate_target = target
        if override and override != canonical_lang(first) and override != canonical_lang(second):
            # 记住用户手动选择的目标语言：下次框选目标语言本身的内容时默认译成它
            self._settings.update({"second_language": override})
        self._buttons["translate"].setToolTip(t("翻译为 {lang}").format(lang=localized_language_label(target)))
        self._content_token += 1
        token = self._content_token
        self._translation = None

        source_label = localized_language_label(local_src) if canonical_lang(local_src) else t("自动识别")
        view = TranslationView()
        view.set_source(self._text)
        view.set_loading(source_label, target)
        view.copy_clicked.connect(self._copy_translation)
        view.retry_clicked.connect(self._start_translate)
        view.target_changed.connect(self._start_translate)
        view.layout_changed.connect(self._apply_layout)
        self._watch_selection(view.source_box)
        self._watch_selection(view.body)
        self._set_content(view, "translate")
        self._apply_layout()

        text = self._text
        self._runner.submit(
            lambda: self._translator.translate(text, target),
            lambda result: self._on_translated(token, result),
            lambda err: self._on_translate_failed(token, err),
        )

    def _on_translated(self, token: int, result: TranslationResult) -> None:
        if token != self._content_token or not self.is_showing() or self._current_action != "translate":
            return
        self._translation = result
        if canonical_lang(result.source_lang):
            canonical = canonical_lang(result.source_lang) or ""
            if canonical != self._detected_lang:
                self._detected_lang = canonical
                self.language_detected.emit(canonical)
            source_label = localized_language_label(result.source_lang)
        else:
            source_label = t("自动识别")
        target = canonical_lang(result.target_lang) or self._translate_target or ""
        view = self._view
        if isinstance(view, TranslationView):
            view.set_result(result, source_label, target)
            self._watch_selection(view.body)
            self._apply_layout()
        # 若用户在译文返回前就点了收藏，这里把译文补写进生词本
        existing = self._vocab.find_by_text(self._text)
        if existing is not None and not existing.get("translation") and result.text:
            self._vocab.add(self._text, result.text, canonical_lang(self._detected_lang) or "", source="selection")
        self.activity.emit("translate", result.text)

    def _on_translate_failed(self, token: int, error: str) -> None:
        if token != self._content_token or not self.is_showing() or self._current_action != "translate":
            return
        view = self._view
        if isinstance(view, TranslationView):
            view.set_error(str(error))
            self._watch_selection(view.body)
            self._apply_layout()

    def _copy_translation(self) -> None:
        if not self._translation:
            return
        QApplication.clipboard().setText(self._translation.text)
        self._toast_popup(t("已复制译文"))
        self.activity.emit("copy_translation", "")

    # ------------------------------------------------------------------ lookup
    def _start_lookup(self) -> None:
        if not self._text:
            return
        self._content_token += 1
        token = self._content_token
        self._dictionary = None

        view = DictionaryView()
        view.retry_clicked.connect(self._start_lookup)
        view.go_translate_clicked.connect(self._start_translate)
        view.pronounce_clicked.connect(self._on_pronounce)
        self._set_content(view, "lookup")

        text = self._text
        if is_sentence_like(text):
            view.set_empty(text, sentence_like=True)
            self._watch_selection(view)
            self._apply_layout()
            return
        view.set_loading(text)
        self._watch_selection(view)
        self._apply_layout()
        self._runner.submit(
            lambda: lookup_word(text),
            lambda entry: self._on_lookup_ok(token, entry),
            lambda err: self._on_lookup_failed(token, err),
        )

    def _on_lookup_ok(self, token: int, entry: DictionaryEntry) -> None:
        if token != self._content_token or not self.is_showing() or self._current_action != "lookup":
            return
        self._dictionary = entry
        view = self._view
        if isinstance(view, DictionaryView):
            view.set_entry(entry)
            self._watch_selection(view)
            self._apply_layout()
        preview = entry.primary_meaning if entry.has_content else ""
        self.activity.emit("lookup", preview)

    def _on_lookup_failed(self, token: int, error: str) -> None:
        if token != self._content_token or not self.is_showing() or self._current_action != "lookup":
            return
        view = self._view
        if isinstance(view, DictionaryView):
            view.set_error(self._text, str(error))
            self._watch_selection(view)
            self._apply_layout()

    def _on_pronounce(self, accent: str) -> None:
        entry = self._dictionary
        word = (entry.word if entry and entry.word else self._text).strip()
        if not word:
            return
        lang = canonical_lang(self._detected_lang)
        if not lang:
            lang = canonical_lang(detect_language(word)) or "en"
        self._speech_owner = "popup_pron"
        self._set_read_button(False)
        self._speech.speak(word, lang, accent=accent or None)

    # ------------------------------------------------------------------ read aloud
    def _toggle_read(self) -> None:
        if not self._text:
            return
        lang = canonical_lang(self._detected_lang)
        if not lang:
            self._detected_lang = detect_language(self._text)
            lang = canonical_lang(self._detected_lang)
        if self._speech_owner == "popup":
            state = self._speech.state
            if state == "playing":
                self._speech.stop()
                return
            if state == "loading":
                # 正在准备语音：不打断当前任务，准备好后会自动开始播放
                return
        self._speech_owner = "popup"
        self._set_read_button(True, loading=True)
        self._speech.speak(self._text, lang or "en")
        self.activity.emit("read", "")

    def _on_speech_state(self, state: str) -> None:
        owner = self._speech_owner
        if owner == "popup":
            if state == "loading":
                self._set_read_button(True, loading=True)
            elif state == "playing":
                self._set_read_button(True, loading=False)
            elif state in ("stopped", "error"):
                self._set_read_button(False)
                self._speech_owner = None
                if state == "error":
                    self._toast_popup(t("朗读失败，请检查音频设备或网络"))
        elif owner == "popup_pron":
            if state in ("stopped", "error"):
                self._speech_owner = None

    # ------------------------------------------------------------------ copy / save / search
    def _copy_selection(self) -> None:
        QApplication.clipboard().setText(self._text)
        self._toast_popup(t("已复制选中文字"))
        preview = ""
        if self._translation is not None:
            preview = self._translation.text
        self.activity.emit("copy", preview)

    def _toggle_save(self) -> None:
        existing = self._vocab.find_by_text(self._text)
        if existing is not None:
            # 已收藏时再点一次直接取消收藏，不再二次确认
            self._vocab.remove(existing["id"])
            self._set_save_button_state()
            self._toast_popup(t("已移出生词本"))
            return
        translation = self._translation.text if self._translation is not None else ""
        if not translation and self._dictionary is not None and self._dictionary.has_content:
            translation = self._dictionary.primary_meaning
        lang = canonical_lang(self._detected_lang) or (self._detected_lang if self._detected_lang != "auto" else "")
        _item, added = self._vocab.add(self._text, translation, lang or "", source="selection")
        self._set_save_button_state()
        self._toast_popup(t("已加入生词本") if added else t("已在生词本中"))
        self.activity.emit("save", translation)

    def _search_web(self) -> None:
        if not self._text:
            return
        query = self._text[:400]
        url = QUrl("https://cn.bing.com/search?q=" + urllib.parse.quote(query))
        QDesktopServices.openUrl(url)
        self._toast_popup(t("已在浏览器中搜索"))
        self.activity.emit("search", "")
        serial = self._selection_serial
        QTimer.singleShot(450, lambda: self._dismiss_after_search(serial))

    def _dismiss_after_search(self, serial: int) -> None:
        # 仅当没有产生新的选区时才自动收起，避免误关新弹窗
        if serial == self._selection_serial and self.is_showing():
            self.dismiss()
