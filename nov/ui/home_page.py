"""概览页：品牌主视觉、划词开关、统计卡片、最近划词与使用小贴士。"""

from __future__ import annotations

from datetime import datetime
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import t
from ..icons import icon_pixmap
from ..storage import normalize_action
from . import theme
from .theme import make_font
from .widgets import PillButton, ToggleSwitch, confirm_delete, enable_text_selection

TEST_SENTENCE = "The quick brown fox jumps over the lazy dog. Artificial intelligence is transforming the way we work and learn."

def _action_styles() -> dict[str, tuple[str, str]]:
    return {
        "translate": (theme.PRIMARY_SOFT, theme.PRIMARY_DEEP),
        "lookup": (theme.ACTION_LOOKUP_BG, theme.ACTION_LOOKUP_FG),
        "read": (theme.ACTION_READ_BG, theme.ACTION_READ_FG),
        "copy": (theme.ACTION_COPY_BG, theme.ACTION_COPY_FG),
        "save": (theme.AMBER_SOFT, theme.AMBER_TEXT),
        "search": (theme.ACTION_SEARCH_BG, theme.ACTION_SEARCH_FG),
        "copy_translation": (theme.ACTION_COPY_BG, theme.ACTION_COPY_FG),
        "selection": (theme.BG_SOFT, theme.MUTED),
    }

_ACTION_LABEL_KEYS: dict[str, str] = {
    "translate": "翻译",
    "lookup": "查阅",
    "read": "朗读",
    "copy": "复制",
    "save": "收藏",
    "search": "搜索",
    "copy_translation": "复制译文",
    "selection": "划词",
}


def _relative_time(ts: float) -> str:
    delta = max(0, int(time.time() - ts))
    if delta < 60:
        return t("刚刚")
    if delta < 3600:
        return t("{n} 分钟前").format(n=delta // 60)
    if delta < 86400:
        return t("{n} 小时前").format(n=delta // 3600)
    return datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")


def _elide(text: str, pixel_width: int, font: QFont) -> str:
    fm = QFontMetrics(font)
    return fm.elidedText(" ".join(str(text or "").split()), Qt.TextElideMode.ElideRight, pixel_width)


class HeroArt(QWidget):
    """主视觉右侧的划词示意插画（纯 QPainter 绘制）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(280, 122)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 背景装饰
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawEllipse(QRectF(186, -34, 130, 130))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawEllipse(QRectF(-34, 72, 96, 96))

        # 被选中的文本卡片
        p.setBrush(QColor(20, 30, 80, 36))
        p.drawRoundedRect(QRectF(18, 16, 246, 68), 14, 14)
        p.setPen(QPen(QColor(255, 255, 255, 130), 1))
        p.setBrush(QColor(255, 255, 255, 242))
        card = QRectF(14, 10, 246, 68)
        p.drawRoundedRect(card, 14, 14)

        text = "Hello, world!"
        prefix = "Hello, "
        font = make_font(16, QFont.Weight.DemiBold)
        p.setFont(font)
        fm = QFontMetrics(font)
        x = 30
        base_rect = QRectF(x, 10, 214, 68)
        p.setPen(QColor("#262D42"))
        p.drawText(base_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)
        prefix_w = fm.horizontalAdvance(prefix)
        world_w = fm.horizontalAdvance("world!")
        sel = QRectF(x + prefix_w - 2, 34, world_w + 5, 25)
        # 选中高亮画在文字下方会遮挡文字，因此先重绘背景再做叠加
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        selection = QColor(79, 107, 255, 62)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(selection)
        # 用半透明覆盖模拟高亮：在文字上方再叠一层蓝色透明色
        p.drawRoundedRect(sel, 5, 5)
        p.setPen(QColor(29, 35, 58))
        p.drawText(base_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)

        # 悬浮工具条
        p.setBrush(QColor(20, 30, 80, 44))
        p.drawRoundedRect(QRectF(84, 71, 190, 42), 12, 12)
        p.setPen(QPen(QColor("#E5E8F2"), 1))
        p.setBrush(QColor(255, 255, 255, 252))
        toolbar = QRectF(80, 65, 190, 42)
        p.drawRoundedRect(toolbar, 12, 12)

        # 激活的「翻译」按钮
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#EEF2FF"))
        p.drawRoundedRect(QRectF(88, 71, 30, 30), 9, 9)
        icons = [
            ("translate", theme.PRIMARY_DEEP),
            ("book", "#55607A"),
            ("volume", "#55607A"),
            ("star", "#55607A"),
            ("search", "#55607A"),
        ]
        for i, (name, color) in enumerate(icons):
            pix = icon_pixmap(name, color, 16, 2.0)
            p.drawPixmap(QPointF(95 + i * 34, 78), pix)

        # 星光点缀
        for cx, cy, r, alpha in ((252, 18, 6, 220), (34, 86, 4, 160), (268, 58, 4, 150)):
            star = QColor(255, 255, 255, alpha)
            p.setBrush(star)
            p.setPen(Qt.PenStyle.NoPen)
            path = _star_path(cx, cy, r)
            p.drawPath(path)
        p.end()


def _star_path(cx: float, cy: float, r: float):
    from PySide6.QtGui import QPainterPath

    path = QPainterPath()
    inner = r * 0.36
    path.moveTo(cx, cy - r)
    path.quadTo(cx + inner * 0.5, cy - inner * 0.5, cx + r, cy)
    path.quadTo(cx + inner * 0.5, cy + inner * 0.5, cx, cy + r)
    path.quadTo(cx - inner * 0.5, cy + inner * 0.5, cx - r, cy)
    path.quadTo(cx - inner * 0.5, cy - inner * 0.5, cx, cy - r)
    path.closeSubpath()
    return path


class StatCard(QFrame):
    def __init__(self, icon_name: str, icon_color: str, icon_bg: str, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setFixedHeight(80)
        self.setStyleSheet(
            f"QFrame#statCard {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 14px; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 14, 12)
        layout.setSpacing(12)
        icon_holder = QLabel()
        icon_holder.setFixedSize(38, 38)
        icon_holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_holder.setStyleSheet(f"background-color: {icon_bg}; border-radius: 12px; border: none;")
        icon_holder.setPixmap(icon_pixmap(icon_name, icon_color, 19, 2.0))
        layout.addWidget(icon_holder)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        self._value = QLabel("0")
        self._value.setStyleSheet(f"color: {theme.INK}; font-size: 22px; font-weight: 700; background: transparent; border: none;")
        self._caption = QLabel(caption)
        self._caption.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent; border: none;")
        text_col.addWidget(self._value)
        text_col.addWidget(self._caption)
        layout.addLayout(text_col)
        layout.addStretch(1)

    def set_value(self, value: str) -> None:
        self._value.setText(value)


class HomePage(QWidget):
    def __init__(self, controller, main_window, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._main = main_window
        self._settings = controller.settings
        self._history = controller.history
        self._vocab = controller.vocab

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 2, 24, 20)
        root.setSpacing(12)

        # 标题
        header = QVBoxLayout()
        header.setContentsMargins(2, 0, 0, 0)
        header.setSpacing(2)
        title = QLabel(t("概览"))
        title.setStyleSheet(f"color: {theme.INK}; font-size: 23px; font-weight: 700;")
        subtitle = QLabel(t("选中文字，翻译与查词一步到位。"))
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        # 主视觉
        hero = QFrame()
        hero.setObjectName("hero")
        hero.setFixedHeight(160)
        hero.setStyleSheet(
            "QFrame#hero { border-radius: 18px; border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 {theme.HERO_START}, stop:0.55 {theme.HERO_MID}, stop:1 {theme.HERO_END}); }}"
        )
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(26, 18, 18, 18)
        hero_layout.setSpacing(8)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(4)
        eyebrow = QLabel(t("NOV  ·  十一月"))
        eyebrow.setStyleSheet("color: rgba(255,255,255,0.74); font-size: 10.5px; font-weight: 700; letter-spacing: 1.5px;")
        title2 = QLabel(t("选中即得，翻译与查词就在指尖"))
        title2.setStyleSheet("color: #FFFFFF; font-size: 22px; font-weight: 700;")
        desc = QLabel(t("在任意应用中拖选文字，Nov 会安静地出现在你身旁。"))
        desc.setStyleSheet("color: rgba(255,255,255,0.82); font-size: 12.5px;")
        left.addWidget(eyebrow)
        left.addWidget(title2)
        left.addWidget(desc)
        left.addStretch(1)

        switch_row = QHBoxLayout()
        switch_row.setContentsMargins(0, 0, 0, 0)
        switch_row.setSpacing(9)
        self._switch = ToggleSwitch(
            True,
            on_color="#FFFFFF",
            off_color="rgba(255,255,255,0.32)",
            knob_color="#FFFFFF",
            knob_on_color=theme.PRIMARY_DEEP,
        )
        self._switch.setToolTip(t("开启 / 关闭划词弹窗"))
        self._switch.toggled.connect(self._on_switch_toggled)
        switch_row.addWidget(self._switch)
        self._switch_label = QLabel(t("划词弹窗已开启"))
        self._switch_label.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 600;")
        switch_row.addWidget(self._switch_label)
        self._switch_hint = QLabel(t("按 Esc 可随时关闭弹窗"))
        self._switch_hint.setStyleSheet("color: rgba(255,255,255,0.70); font-size: 11.5px;")
        switch_row.addSpacing(4)
        switch_row.addWidget(self._switch_hint)
        switch_row.addStretch(1)
        left.addLayout(switch_row)
        hero_layout.addLayout(left, 1)
        hero_layout.addWidget(HeroArt(), 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(hero)

        # 统计卡片
        stats_row = QHBoxLayout()
        stats_row.setContentsMargins(0, 0, 0, 0)
        stats_row.setSpacing(12)
        self._stat_today = StatCard("zap", theme.PRIMARY, theme.PRIMARY_SOFT, t("今日划词"))
        self._stat_total = StatCard("layers", theme.STAT_BLUE, theme.STAT_BLUE_BG, t("累计划词"))
        self._stat_vocab = StatCard("star", theme.AMBER_DEEP, theme.AMBER_SOFT, t("生词本收藏"))
        for card in (self._stat_today, self._stat_total, self._stat_vocab):
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            stats_row.addWidget(card)
        root.addLayout(stats_row)

        # 最近划词 + 小贴士
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(12)

        recent_card = QFrame()
        recent_card.setObjectName("panel")
        recent_card.setStyleSheet(
            f"QFrame#panel {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(18, 13, 18, 12)
        recent_layout.setSpacing(6)
        recent_header = QHBoxLayout()
        recent_header.setContentsMargins(0, 0, 0, 0)
        recent_header.setSpacing(6)
        recent_title = QLabel(t("最近划词"))
        recent_title.setStyleSheet(f"color: {theme.INK}; font-size: 14px; font-weight: 600;")
        recent_header.addWidget(recent_title)
        recent_header.addStretch(1)
        self._clear_btn = PillButton(t("清空记录"), kind="link", height=26, font_size=11.5, padding=6)
        self._clear_btn.setToolTip(t("清空最近划词记录（不影响统计数据）"))
        self._clear_btn.clicked.connect(self._on_clear_confirm)
        recent_header.addWidget(self._clear_btn)
        recent_layout.addLayout(recent_header)
        self._recent_body = QWidget()
        self._recent_body_layout = QVBoxLayout(self._recent_body)
        self._recent_body_layout.setContentsMargins(0, 0, 0, 0)
        self._recent_body_layout.setSpacing(0)
        recent_layout.addWidget(self._recent_body, 1)
        bottom.addWidget(recent_card, 1)

        tips_card = QFrame()
        tips_card.setObjectName("panel")
        tips_card.setFixedWidth(250)
        tips_card.setStyleSheet(
            f"QFrame#panel {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        tips_layout = QVBoxLayout(tips_card)
        tips_layout.setContentsMargins(16, 13, 14, 10)
        tips_layout.setSpacing(8)
        tips_title = QLabel(t("使用小贴士"))
        tips_title.setStyleSheet(f"color: {theme.INK}; font-size: 14px; font-weight: 600;")
        tips_layout.addWidget(tips_title)
        tips = [
            t("拖选文字即可自动弹出工具条，不会打断当前应用。"),
            t("翻译默认译成目标语言，随时可在「设置」中更换。"),
            t("词典支持英美音标发音、双语例句与网络释义。"),
            t("点击「收藏」把生词收进生词本，随时回顾复习。"),
        ]
        for idx, text in enumerate(tips, start=1):
            tips_layout.addWidget(self._make_tip(idx, text))
        tips_layout.addStretch(1)
        bottom.addWidget(tips_card, 0)
        root.addLayout(bottom, 1)

        self._history.changed.connect(self.refresh)
        self._vocab.changed.connect(self.refresh)
        self._settings.changed.connect(self._on_settings_changed)
        self.refresh()

    @staticmethod
    def _make_tip(number: int, text: str) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        badge = QLabel(str(number))
        badge.setFixedSize(20, 20)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background-color: {theme.PRIMARY_SOFT}; color: {theme.PRIMARY_DEEP}; border-radius: 10px; font-size: 11px; font-weight: 700;"
        )
        h.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setFixedWidth(194)
        label.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; line-height: 145%;")
        h.addWidget(label, 1)
        return row

    def _on_switch_toggled(self, checked: bool) -> None:
        self._controller.set_enabled(checked)

    def _on_settings_changed(self, _cfg: dict) -> None:
        self.refresh()

    def _on_clear_confirm(self) -> None:
        if not self._history.entries():
            return
        if not confirm_delete(
            self,
            t("确认清空记录"),
            t("确定要清空最近划词记录吗？此操作无法撤销（统计数据不受影响）。"),
            t("确认清空"),
        ):
            return
        self._history.clear_entries()

    def _clear_recent(self) -> None:
        while self._recent_body_layout.count():
            item = self._recent_body_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                # 先隐藏再脱离父窗口，避免可见控件短暂变成独立顶层窗口闪一下
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _build_recent_row(self, entry: dict) -> QWidget:
        row = QWidget()
        row.setFixedHeight(41)
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        text_font = make_font(12.5, QFont.Weight.Medium)
        text_label = QLabel(_elide(entry["text"], 148, text_font))
        text_label.setFont(text_font)
        text_label.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        text_label.setFixedWidth(152)
        text_label.setToolTip(entry["text"])
        h.addWidget(text_label)

        preview = entry.get("preview") or "—"
        preview_font = make_font(12)
        preview_label = QLabel(_elide(preview, 152, preview_font))
        preview_label.setFont(preview_font)
        preview_label.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        preview_label.setToolTip(preview)
        h.addWidget(preview_label, 1)

        action = normalize_action(entry.get("action") or "selection")
        styles = _action_styles()
        bg, fg = styles.get(action, styles["selection"])
        chip = QLabel(t(_ACTION_LABEL_KEYS.get(action, "划词")))
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 7px; padding: 2px 7px; font-size: 10.5px; font-weight: 600;"
        )
        h.addWidget(chip)
        time_label = QLabel(_relative_time(entry.get("ts", time.time())))
        time_label.setFixedWidth(56)
        time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        time_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 10.5px; background: transparent;")
        h.addWidget(time_label)
        return row

    def _build_recent_empty(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 4)
        v.setSpacing(4)
        icon = QLabel()
        icon.setFixedSize(40, 40)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setStyleSheet(f"background-color: {theme.SURFACE_2}; border-radius: 20px;")
        icon.setPixmap(icon_pixmap("clock", theme.MUTED, 19, 2.0))
        v.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        title = QLabel(t("还没有划词记录"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px; font-weight: 600;")
        v.addWidget(title)
        desc = QLabel(t("在任意窗口拖选一段文字，Nov 就会出现在你身旁。"))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px;")
        v.addWidget(desc)
        btn = PillButton(t("复制测试句试试"), "copy", kind="soft", height=30, font_size=12, icon_size=14)
        btn.clicked.connect(self._copy_test_sentence)
        v.addSpacing(2)
        v.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
        return w

    def _copy_test_sentence(self) -> None:
        QApplication.clipboard().setText(TEST_SENTENCE)
        self._main.toast(t("已复制测试句，粘贴到任意输入框后拖选试试"))

    def refresh(self) -> None:
        cfg = self._settings.snapshot()
        enabled = bool(cfg.get("enabled", True))
        self._switch.setChecked(enabled, emit=False)
        self._switch_label.setText(t("划词弹窗已开启") if enabled else t("划词弹窗已关闭"))
        self._switch_hint.setText(t("按 Esc 可随时关闭弹窗") if enabled else t("打开开关即可继续使用"))

        stats = self._history.stats()
        self._stat_today.set_value(str(stats.get("today", 0)))
        self._stat_total.set_value(str(stats.get("total", 0)))
        self._stat_vocab.set_value(str(len(self._vocab)))

        entries = self._history.recent(4)
        self._clear_btn.setVisible(bool(entries))
        self._clear_recent()
        if entries:
            for entry in entries:
                self._recent_body_layout.addWidget(self._build_recent_row(entry))
            self._recent_body_layout.addStretch(1)
        else:
            self._recent_body_layout.addStretch(1)
            self._recent_body_layout.addWidget(self._build_recent_empty())
            self._recent_body_layout.addStretch(1)
        enable_text_selection(self)

    def on_show(self) -> None:
        self.refresh()
