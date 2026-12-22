"""生词本页：收藏列表、搜索、导出，以及右侧的朗读 / 查词详情。"""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path

from PySide6.QtCore import QRectF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..async_utils import AsyncRunner
from ..i18n import localized_language_label, t
from ..icons import icon, icon_pixmap
from ..languages import canonical_lang, detect_language
from ..services.dictionary import DictionaryEntry, is_sentence_like, lookup_word
from .popup import PronChip
from . import theme
from .theme import make_font
from .widgets import LoadingDots, PillButton, enable_text_selection


def _elide(text: str, pixel_width: int, font: QFont) -> str:
    fm = QFontMetrics(font)
    return fm.elidedText(" ".join(str(text or "").split()), Qt.TextElideMode.ElideRight, pixel_width)


def _wrapped_height(text: str, width: int, font: QFont) -> int:
    """计算自动换行文本在指定宽度下的实际高度（用于动态行高，完整展示长句）。"""
    fm = QFontMetrics(font)
    flags = int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft)
    return max(fm.height(), fm.boundingRect(QRect(0, 0, max(1, width), 100000), flags, text).height())


class VocabRow(QFrame):
    clicked = Signal(str)

    TEXT_COL_W = 212

    def __init__(self, item: dict, selected: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._selected = selected
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        h = QHBoxLayout(self)
        h.setContentsMargins(15, 8, 10, 8)
        h.setSpacing(8)

        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(2)
        word_font = make_font(14, QFont.Weight.DemiBold)
        word_text = str(item["text"] or "")
        self._word = QLabel(word_text)
        self._word.setFont(word_font)
        self._word.setWordWrap(True)
        self._word.setTextFormat(Qt.TextFormat.PlainText)
        self._word.setStyleSheet(f"color: {theme.INK}; background: transparent;")
        self._word.setFixedWidth(self.TEXT_COL_W)
        self._word.setToolTip(word_text)
        word_h = _wrapped_height(word_text, self.TEXT_COL_W, word_font)
        self._word.setFixedHeight(word_h)
        left_col.addWidget(self._word)

        translation = item.get("translation") or ""
        preview_font = make_font(11.5)
        preview_text = translation if translation else t("暂无译文 · 点击查词")
        self._preview = QLabel(preview_text)
        self._preview.setFont(preview_font)
        self._preview.setWordWrap(bool(translation))
        self._preview.setTextFormat(Qt.TextFormat.PlainText)
        self._preview.setStyleSheet(f"color: {theme.MUTED if translation else theme.SUBTLE}; background: transparent;")
        self._preview.setFixedWidth(self.TEXT_COL_W)
        preview_h = _wrapped_height(translation, self.TEXT_COL_W, preview_font) if translation else QFontMetrics(preview_font).height()
        self._preview.setFixedHeight(preview_h)
        self._preview.setToolTip(translation)
        left_col.addWidget(self._preview)
        content_h = word_h + 2 + preview_h
        self.setFixedHeight(max(62, content_h + 16))
        h.addLayout(left_col)
        h.addStretch(1)

        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(4)
        right_col.addStretch(1)
        lang_code = canonical_lang(item.get("lang"))
        chip = QLabel(localized_language_label(lang_code) if lang_code else t("未识别"))
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setStyleSheet(
            f"background-color: {theme.PRIMARY_SOFT}; color: {theme.PRIMARY_DEEP}; border-radius: 7px; "
            "padding: 2px 7px; font-size: 10px; font-weight: 600;"
        )
        right_col.addWidget(chip, 0, Qt.AlignmentFlag.AlignRight)
        created = datetime.fromtimestamp(item.get("created_at", 0)).strftime("%m-%d")
        date_label = QLabel(created)
        date_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        date_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 10.5px; background: transparent;")
        right_col.addWidget(date_label, 0, Qt.AlignmentFlag.AlignRight)
        right_col.addStretch(1)
        h.addLayout(right_col)

        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        if selected != self._selected:
            self._selected = selected
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.item["id"])

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PRIMARY_SOFT))
            p.drawRoundedRect(rect, 12, 12)
            p.setBrush(QColor(theme.PRIMARY))
            p.drawRoundedRect(QRectF(4, self.height() / 2 - 13, 3, 26), 1.5, 1.5)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_HOVER))
            p.drawRoundedRect(rect, 12, 12)
        p.end()


class VocabPage(QWidget):
    def __init__(self, controller, main_window, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._main = main_window
        self._vocab = controller.vocab
        self._speech = controller.speech
        self._runner = AsyncRunner(self)
        self._rows: dict[str, VocabRow] = {}
        self._selected_id: str | None = None
        self._current_item: dict | None = None
        self._dict_cache: dict[str, DictionaryEntry] = {}
        self._detail_token = 0
        self._detail_loading = False
        self._detail_error = ""
        self._detail_entry: DictionaryEntry | None = None
        self._detail_sentence = False
        self._speaking_text = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 2, 24, 20)
        root.setSpacing(12)

        # 顶栏
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(2, 0, 0, 0)
        title_col.setSpacing(2)
        title = QLabel(t("生词本"))
        title.setStyleSheet(f"color: {theme.INK}; font-size: 23px; font-weight: 700;")
        subtitle = QLabel(t("收藏值得记住的单词与表达，随时回顾复习。"))
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch(1)

        self._search = QLineEdit()
        self._search.setPlaceholderText(t("搜索生词…"))
        self._search.setFixedSize(200, 36)
        self._search.setClearButtonEnabled(True)
        self._search.addAction(icon("search", theme.SUBTLE, 16), QLineEdit.ActionPosition.LeadingPosition)
        self._search.setStyleSheet(
            f"QLineEdit {{ background-color: {theme.INPUT_BG}; border: 1px solid {theme.INPUT_BORDER}; border-radius: 10px; "
            f"padding: 0 9px; font-size: 12.5px; color: {theme.STRONG_TEXT}; selection-background-color: {theme.PRIMARY_SOFT_2}; }}"
            f"QLineEdit:focus {{ border: 1px solid {theme.INPUT_BORDER_FOCUS}; }}"
        )
        pal = self._search.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.PLACEHOLDER))
        self._search.setPalette(pal)
        self._search.textChanged.connect(self._on_search_changed)
        header.addWidget(self._search, 0, Qt.AlignmentFlag.AlignBottom)

        self._export_btn = PillButton(t("导出"), "download", kind="outline", height=36, font_size=12.5, icon_size=15)
        self._export_btn.clicked.connect(self._export)
        header.addWidget(self._export_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(header)

        # 主体卡片
        card = QFrame()
        card.setObjectName("vocabCard")
        card.setStyleSheet(
            f"QFrame#vocabCard {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        body = QHBoxLayout(card)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # 左侧列表
        left = QWidget()
        left.setFixedWidth(356)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 10)
        left_layout.setSpacing(8)
        self._count_label = QLabel(t("全部 {n} 条").format(n=0))
        self._count_label.setFixedHeight(18)
        self._count_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; font-weight: 600; padding-left: 4px;")
        left_layout.addWidget(self._count_label)

        self._list_scroll = QScrollArea()
        self._list_scroll.setWidgetResizable(True)
        self._list_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._list_scroll.viewport().setStyleSheet("background: transparent;")
        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 2, 0)
        self._list_layout.setSpacing(4)
        self._list_scroll.setWidget(self._list_host)
        left_layout.addWidget(self._list_scroll, 1)
        body.addWidget(left)

        line = QFrame()
        line.setFixedWidth(1)
        line.setStyleSheet(f"background-color: {theme.DIVIDER}; border: none;")
        body.addWidget(line)

        # 右侧详情
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(18, 14, 18, 14)
        right_layout.setSpacing(0)

        self._detail_stack = QStackedWidget()
        self._detail_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")

        # 未选择状态（顶部 14px 让内容中心与左侧列表空状态中心对齐）
        empty_page = QWidget()
        ev = QVBoxLayout(empty_page)
        ev.setContentsMargins(0, 14, 0, 0)
        ev.setSpacing(8)
        ev.addStretch(1)
        empty_icon = QLabel()
        empty_icon.setFixedSize(60, 60)
        empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_icon.setStyleSheet(f"background-color: {theme.SURFACE_2}; border-radius: 30px;")
        empty_icon.setPixmap(icon_pixmap("star", theme.MUTED, 26, 2.0))
        ev.addWidget(empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_title = QLabel(t("选择一条生词查看详情"))
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title.setStyleSheet(f"color: {theme.INK}; font-size: 14.5px; font-weight: 600;")
        ev.addWidget(empty_title)
        empty_desc = QLabel(t("支持朗读发音、词典释义与双语例句"))
        empty_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_desc.setWordWrap(True)
        empty_desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; padding: 0 16px;")
        ev.addWidget(empty_desc)
        ev.addStretch(1)
        self._detail_stack.addWidget(empty_page)

        # 详情状态
        detail_page = QWidget()
        dv = QVBoxLayout(detail_page)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(6)
        self._word_label = QLabel("")
        self._word_label.setWordWrap(True)
        self._word_label.setFixedWidth(359)
        self._word_label.setTextFormat(Qt.TextFormat.PlainText)
        self._word_label.setStyleSheet(f"color: {theme.INK}; background: transparent;")
        dv.addWidget(self._word_label)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(8)
        self._meta_chip = QLabel("")
        self._meta_chip.setStyleSheet(
            f"background-color: {theme.PRIMARY_SOFT}; color: {theme.PRIMARY_DEEP}; border-radius: 7px; padding: 2px 8px; "
            "font-size: 10.5px; font-weight: 600;"
        )
        meta_row.addWidget(self._meta_chip)
        self._meta_date = QLabel("")
        self._meta_date.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px;")
        meta_row.addWidget(self._meta_date)
        meta_row.addStretch(1)
        dv.addLayout(meta_row)
        dv.addSpacing(4)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        self._read_btn = PillButton(t("朗读"), "volume", kind="soft", height=32, font_size=12.5, icon_size=15)
        self._read_btn.clicked.connect(self._speak_current)
        self._lookup_btn = PillButton(t("查词"), "book", kind="soft", height=32, font_size=12.5, icon_size=15)
        self._lookup_btn.clicked.connect(self._lookup_current)
        actions.addWidget(self._read_btn)
        actions.addWidget(self._lookup_btn)
        actions.addStretch(1)
        self._delete_btn = PillButton(t("删除"), "trash", kind="danger", height=32, font_size=12.5, icon_size=15)
        self._delete_btn.clicked.connect(self._delete_current)
        actions.addWidget(self._delete_btn)
        dv.addLayout(actions)
        dv.addSpacing(6)

        self._detail_scroll = QScrollArea()
        self._detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._detail_scroll.setWidgetResizable(False)
        self._detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._detail_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._detail_scroll.viewport().setStyleSheet("background: transparent;")
        self._detail_inner = QWidget()
        self._detail_inner.setFixedWidth(348)
        self._detail_layout = QVBoxLayout(self._detail_inner)
        self._detail_layout.setContentsMargins(0, 0, 10, 8)
        self._detail_layout.setSpacing(8)
        self._detail_scroll.setWidget(self._detail_inner)
        dv.addWidget(self._detail_scroll, 1)
        self._detail_stack.addWidget(detail_page)

        right_layout.addWidget(self._detail_stack, 1)
        body.addWidget(right, 1)
        root.addWidget(card, 1)

        self._vocab.changed.connect(self._on_vocab_changed)
        self._speech.state_changed.connect(self._on_speech_state)
        self._refresh_list()

    # ------------------------------------------------------------------ list
    def _all_filtered(self) -> tuple[list[dict], int]:
        items = self._vocab.all()
        keyword = self._search.text().strip().casefold()
        if keyword:
            items = [
                item
                for item in items
                if keyword in item["text"].casefold() or keyword in (item.get("translation") or "").casefold()
            ]
        return items, len(self._vocab)

    def _clear_list_layout(self) -> None:
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._rows = {}

    def _refresh_list(self) -> None:
        items, total = self._all_filtered()
        keyword = self._search.text().strip()
        if keyword:
            self._count_label.setText(t("找到 {m} 条 · 共 {n} 条").format(m=len(items), n=total))
        else:
            self._count_label.setText(t("全部 {n} 条").format(n=total))
        self._export_btn.setEnabled(total > 0)

        self._clear_list_layout()
        if not items:
            self._list_layout.addWidget(self._build_list_empty(total == 0), 1)
            self._selected_id = None
            self._show_no_selection()
            enable_text_selection(self)
            return

        valid_ids = {item["id"] for item in items}
        if self._selected_id not in valid_ids:
            self._selected_id = items[0]["id"]
            for item in items:
                row = VocabRow(item, selected=(item["id"] == self._selected_id))
                row.clicked.connect(self._on_row_clicked)
                self._rows[item["id"]] = row
                self._list_layout.addWidget(row)
            self._list_layout.addStretch(1)
            self._load_detail(items[0])
        else:
            for item in items:
                row = VocabRow(item, selected=(item["id"] == self._selected_id))
                row.clicked.connect(self._on_row_clicked)
                self._rows[item["id"]] = row
                self._list_layout.addWidget(row)
            self._list_layout.addStretch(1)
            # 当前选中的条目可能被补充了译文，刷新详情中的收藏译文
            selected_item = next((i for i in items if i["id"] == self._selected_id), None)
            if selected_item is not None:
                self._current_item = selected_item
                self._refresh_current_item_header(selected_item)
                self._render_detail_content()
        enable_text_selection(self)

    def _build_list_empty(self, is_empty_all: bool) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(12, 0, 12, 0)
        v.setSpacing(8)
        v.addStretch(1)
        icon = QLabel()
        icon.setFixedSize(60, 60)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background-color: {theme.SURFACE_2}; border-radius: 30px;")
        icon.setPixmap(icon_pixmap("notebook" if is_empty_all else "search", theme.MUTED, 26, 2.0))
        v.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        title = QLabel(t("生词本还是空的") if is_empty_all else t("没有找到匹配的生词"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {theme.INK}; font-size: 14.5px; font-weight: 600;")
        v.addWidget(title)
        desc = QLabel(
            t("框选文字后点击弹窗里的「收藏」，\n就能把想记住的单词收进来。")
            if is_empty_all
            else t("换一个关键词试试吧。")
        )
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        v.addWidget(desc)
        v.addStretch(1)
        return w

    def _on_search_changed(self, _text: str) -> None:
        self._selected_id = None
        self._refresh_list()

    def _on_row_clicked(self, item_id: str) -> None:
        if item_id == self._selected_id:
            return
        self._selected_id = item_id
        for rid, row in self._rows.items():
            row.set_selected(rid == item_id)
        items, _total = self._all_filtered()
        item = next((i for i in items if i["id"] == item_id), None)
        if item is not None:
            self._load_detail(item)

    def _on_vocab_changed(self) -> None:
        self._refresh_list()

    # ------------------------------------------------------------------ detail
    def _show_no_selection(self) -> None:
        self._detail_token += 1
        self._current_item = None
        self._detail_stack.setCurrentIndex(0)

    def _refresh_current_item_header(self, item: dict) -> None:
        text = item["text"]
        self._word_label.setText(text)
        size = 22 if len(text) <= 24 else (19 if len(text) <= 40 else 16)
        self._word_label.setFont(make_font(size, QFont.Weight.Bold))
        lang_code = canonical_lang(item.get("lang"))
        self._meta_chip.setText(localized_language_label(lang_code) if lang_code else t("未识别语言"))
        created = datetime.fromtimestamp(item.get("created_at", 0)).strftime("%Y-%m-%d %H:%M")
        self._meta_date.setText(t("收藏于 {time}").format(time=created))

    def _load_detail(self, item: dict, force: bool = False) -> None:
        self._detail_token += 1
        token = self._detail_token
        self._current_item = item
        self._refresh_current_item_header(item)
        self._detail_stack.setCurrentIndex(1)

        text = item["text"]
        # 选中条目后提前合成语音，点击「朗读」时立即播放
        try:
            speak_lang = canonical_lang(item.get("lang")) or canonical_lang(detect_language(text)) or "en"
            self._speech.prepare(text, speak_lang)
        except Exception:  # noqa: BLE001
            pass
        if not force and text in self._dict_cache:
            self._detail_entry = self._dict_cache[text]
            self._detail_loading = False
            self._detail_error = ""
            self._detail_sentence = False
            self._render_detail_content()
            self._detail_scroll.verticalScrollBar().setValue(0)
            return
        if is_sentence_like(text):
            self._detail_entry = None
            self._detail_loading = False
            self._detail_error = ""
            self._detail_sentence = True
            self._render_detail_content()
            return

        self._detail_entry = None
        self._detail_loading = True
        self._detail_error = ""
        self._detail_sentence = False
        self._render_detail_content()
        self._detail_scroll.verticalScrollBar().setValue(0)

        def work():
            return lookup_word(text)

        def on_ok(entry: DictionaryEntry) -> None:
            if token != self._detail_token or self._selected_id != item["id"]:
                return
            self._dict_cache[text] = entry
            self._detail_entry = entry
            self._detail_loading = False
            self._detail_error = ""
            self._render_detail_content()
            if not (item.get("translation") or "").strip() and entry.primary_meaning:
                self._vocab.add(text, entry.primary_meaning, item.get("lang") or entry_lang(entry), source="dictionary")

        def on_err(message: str) -> None:
            if token != self._detail_token or self._selected_id != item["id"]:
                return
            self._detail_loading = False
            self._detail_entry = None
            self._detail_error = str(message)
            self._render_detail_content()

        self._runner.submit(work, on_ok, on_err)

    def _clear_detail_content(self) -> None:
        while self._detail_layout.count():
            it = self._detail_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            else:
                lay = it.layout()
                if lay is not None:
                    while lay.count():
                        sub = lay.takeAt(0)
                        sw = sub.widget()
                        if sw is not None:
                            sw.setParent(None)
                            sw.deleteLater()

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; font-weight: 600; padding-top: 2px;")
        return label

    def _render_detail_content(self) -> None:
        self._clear_detail_content()
        item = self._current_item
        if item is None:
            return
        inner_w = 338

        # 收藏译文
        translation = (item.get("translation") or "").strip()
        if translation:
            self._detail_layout.addWidget(self._section(t("收藏译文")))
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 10px; }}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(11, 9, 11, 9)
            label = QLabel(translation)
            label.setWordWrap(True)
            label.setFixedWidth(inner_w - 24)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setStyleSheet(f"color: {theme.TEXT}; font-size: 13.5px; background: transparent; border: none;")
            bl.addWidget(label)
            self._detail_layout.addWidget(box)
        else:
            hint = QLabel(t("收藏时还没有译文，下方会通过词典自动补充；也可以点击「查词」重新获取。"))
            hint.setWordWrap(True)
            hint.setFixedWidth(inner_w)
            hint.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background-color: {theme.SURFACE_ALT}; border-radius: 9px; padding: 8px 10px;")
            self._detail_layout.addWidget(hint)

        # 词典部分
        if self._detail_loading:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 8, 0, 0)
            rl.setSpacing(8)
            rl.addWidget(LoadingDots(theme.PRIMARY))
            lab = QLabel(t("正在查询词典…"))
            lab.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
            rl.addWidget(lab)
            rl.addStretch(1)
            self._detail_layout.addWidget(row)
        elif self._detail_error:
            self._detail_layout.addWidget(self._section(t("词典释义")))
            msg = QLabel(t("词典查询失败，请点击上方「查词」重试。"))
            msg.setWordWrap(True)
            msg.setFixedWidth(inner_w)
            msg.setToolTip(self._detail_error)
            msg.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
            self._detail_layout.addWidget(msg)
        elif self._detail_sentence:
            self._detail_layout.addWidget(self._section(t("词典释义")))
            msg = QLabel(t("收藏的内容较长，更适合用翻译查看整句含义；词典更适合单词与固定短语。"))
            msg.setWordWrap(True)
            msg.setFixedWidth(inner_w)
            msg.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
            self._detail_layout.addWidget(msg)
        elif self._detail_entry is not None:
            self._render_entry(self._detail_entry, inner_w)
        self._detail_layout.addStretch(1)
        enable_text_selection(self._detail_inner)
        self._sync_detail_size()
        QTimer.singleShot(0, self._sync_detail_size)

    def _sync_detail_size(self) -> None:
        """按内容实际高度调整滚动区内部控件；Qt 布局在下一轮事件循环后才稳定，因此需要显式同步。"""
        try:
            self._detail_layout.activate()
            height = max(self._detail_inner.sizeHint().height(), self._detail_layout.sizeHint().height())
            if self._detail_inner.width() != 348 or self._detail_inner.height() != height:
                self._detail_inner.resize(348, max(height, 1))
                self._detail_inner.updateGeometry()
        except Exception:
            pass

    def _render_entry(self, entry: DictionaryEntry, inner_w: int) -> None:
        # 音标发音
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
        if chips:
            row = QWidget()
            hl = QHBoxLayout(row)
            hl.setContentsMargins(0, 0, 0, 2)
            hl.setSpacing(6)
            for text, accent in chips:
                chip = PronChip(text, accent)
                chip.clicked.connect(self._on_pronounce_clicked)
                hl.addWidget(chip)
            hl.addStretch(1)
            self._detail_layout.addWidget(row)

        if not entry.has_content:
            self._detail_layout.addWidget(self._section(t("词典释义")))
            msg = QLabel(t("词典暂未收录该词条。"))
            msg.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
            self._detail_layout.addWidget(msg)
            return

        if entry.senses:
            self._detail_layout.addWidget(self._section(t("释义")))
            for sense in entry.senses:
                row = QWidget()
                h = QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(8)
                h.setAlignment(Qt.AlignmentFlag.AlignTop)
                if sense.pos:
                    pos_label = QLabel(sense.pos)
                    pos_label.setFixedWidth(42)
                    pos_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                    pos_label.setStyleSheet(f"color: {theme.PRIMARY_DEEP}; font-size: 11.5px; font-weight: 700; padding-top: 1px;")
                    h.addWidget(pos_label, 0, Qt.AlignmentFlag.AlignTop)
                    meaning_w = inner_w - 42 - 8
                else:
                    meaning_w = inner_w
                meaning = QLabel(sense.text)
                meaning.setWordWrap(True)
                meaning.setFixedWidth(meaning_w)
                meaning.setTextFormat(Qt.TextFormat.PlainText)
                meaning.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 12.5px;")
                h.addWidget(meaning, 0, Qt.AlignmentFlag.AlignTop)
                self._detail_layout.addWidget(row)

        if entry.examples:
            self._detail_layout.addSpacing(2)
            self._detail_layout.addWidget(self._section(t("例句")))
            for ex in entry.examples[:2]:
                card = QFrame()
                card.setStyleSheet(f"QFrame {{ background-color: {theme.EXAMPLE_CARD_BG}; border: none; border-radius: 10px; }}")
                cl = QVBoxLayout(card)
                cl.setContentsMargins(10, 8, 10, 8)
                cl.setSpacing(3)
                src = QLabel(ex.source)
                src.setWordWrap(True)
                src.setFixedWidth(inner_w - 20)
                src.setTextFormat(Qt.TextFormat.PlainText)
                src.setStyleSheet(f"color: {theme.EXAMPLE_SRC}; font-size: 12px; background: transparent; border: none;")
                cl.addWidget(src)
                dst = QLabel(ex.translation)
                dst.setWordWrap(True)
                dst.setFixedWidth(inner_w - 20)
                dst.setTextFormat(Qt.TextFormat.PlainText)
                dst.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent; border: none;")
                cl.addWidget(dst)
                self._detail_layout.addWidget(card)

        if entry.web_meanings:
            self._detail_layout.addSpacing(2)
            self._detail_layout.addWidget(self._section(t("网络释义")))
            web = QLabel(" · ".join(entry.web_meanings))
            web.setWordWrap(True)
            web.setFixedWidth(inner_w)
            web.setTextFormat(Qt.TextFormat.PlainText)
            web.setStyleSheet(f"color: {theme.WEB_TEXT}; font-size: 12.5px;")
            self._detail_layout.addWidget(web)

    # ------------------------------------------------------------------ actions
    def _speak_current(self) -> None:
        item = self._current_item
        if item is None:
            return
        text = item["text"]
        if self._speaking_text == text and self._speech.is_active:
            if self._speech.state == "loading":
                # 正在准备语音：不打断，准备完成后会自动开始播放
                return
            self._speech.stop()
            self._speaking_text = ""
            return
        lang = canonical_lang(item.get("lang")) or canonical_lang(detect_language(text)) or "en"
        self._speaking_text = text
        self._speech.speak(text, lang)

    def _on_pronounce_clicked(self, accent: str) -> None:
        entry = self._detail_entry
        if entry is None:
            return
        word = entry.word or entry.query
        lang = canonical_lang(detect_language(word)) or canonical_lang(self._current_item.get("lang") if self._current_item else "") or "en"
        self._speaking_text = ""
        self._speech.speak(word, lang, accent=accent or None)

    def _lookup_current(self) -> None:
        item = self._current_item
        if item is None:
            return
        self._dict_cache.pop(item["text"], None)
        self._load_detail(item, force=True)

    def _delete_current(self) -> None:
        item = self._current_item
        if item is None:
            return
        text = item["text"]
        self._vocab.remove(item["id"])
        self._main.toast(t("已删除「{word}」").format(word=_elide(text, 260, make_font(12.5))))

    def _export(self) -> None:
        if len(self._vocab) == 0:
            return
        html_filter = t("网页文件 (*.html)")
        csv_filter = t("CSV 表格 (*.csv)")
        default_path = os.path.join(os.path.expanduser("~"), t("Nov生词本.html"))
        path, selected = QFileDialog.getSaveFileName(
            self,
            t("导出生词本"),
            default_path,
            f"{html_filter};;{csv_filter}",
        )
        if not path:
            return
        lower = path.lower()
        as_csv = lower.endswith(".csv") or (not lower.endswith((".html", ".htm")) and selected == csv_filter)
        if as_csv:
            if not lower.endswith(".csv"):
                path += ".csv"
        else:
            if not lower.endswith((".html", ".htm")):
                path += ".html"
        try:
            count = self._vocab.export_csv(Path(path)) if as_csv else self._vocab.export_html(Path(path))
            self._main.toast(t("已导出 {n} 条生词到 {name}").format(n=count, name=Path(path).name))
        except Exception as exc:  # noqa: BLE001
            self._main.toast(t("导出失败：{error}").format(error=exc))

    def _on_speech_state(self, state: str) -> None:
        if state in ("stopped", "error"):
            self._speaking_text = ""

    def on_show(self) -> None:
        self._refresh_list()
        enable_text_selection(self)


def entry_lang(entry: DictionaryEntry) -> str:
    """根据词条文本粗略推断语言，用于词典补充译文后的语言标签。"""
    code = canonical_lang(detect_language(entry.word or entry.query))
    return code or ""
