"""通用自绘控件：图标按钮、胶囊按钮、开关、导航项、加载动画与轻提示。"""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..i18n import t
from ..icons import icon_pixmap
from . import theme
from .theme import make_font


class MessageDialog(QDialog):
    """应用内主题消息对话框；不触发系统提示音，配色随当前主题。"""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        *,
        icon: str = "warning",
        confirm_text: str = "",
        cancel_text: str = "",
        danger: bool = False,
        default_confirm: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(380)

        hover = QColor(theme.RED).darker(112).name()
        self.setStyleSheet(
            f"""
QDialog {{
    background-color: {theme.SURFACE};
    color: {theme.TEXT};
}}
QLabel#dialogMessage {{
    color: {theme.TEXT};
    background: transparent;
    font-size: 13px;
}}
QPushButton {{
    background-color: {theme.SURFACE};
    color: {theme.STRONG_TEXT};
    border: 1px solid {theme.BORDER_STRONG};
    border-radius: 8px;
    padding: 6px 18px;
    min-width: 76px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {theme.SURFACE_HOVER};
}}
QPushButton:pressed {{
    background-color: {theme.SURFACE_2};
}}
QPushButton#dialogConfirmDanger {{
    background-color: {theme.RED};
    border: 1px solid {theme.RED};
    color: #FFFFFF;
}}
QPushButton#dialogConfirmDanger:hover {{
    background-color: {hover};
    border-color: {hover};
}}
QPushButton#dialogConfirm {{
    background-color: {theme.PRIMARY};
    border: 1px solid {theme.PRIMARY};
    color: {theme.ON_PRIMARY};
}}
QPushButton#dialogConfirm:hover {{
    background-color: {theme.PRIMARY_DEEP};
    border-color: {theme.PRIMARY_DEEP};
}}
"""
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        row = QHBoxLayout()
        row.setSpacing(14)
        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        pixmap_name = (
            QStyle.StandardPixmap.SP_MessageBoxWarning
            if icon == "warning"
            else QStyle.StandardPixmap.SP_MessageBoxInformation
        )
        icon_label.setPixmap(self.style().standardIcon(pixmap_name).pixmap(28, 28))
        icon_label.setStyleSheet("background: transparent; border: none;")
        row.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)

        message_label = QLabel(message)
        message_label.setObjectName("dialogMessage")
        message_label.setWordWrap(True)
        message_label.setTextFormat(Qt.TextFormat.PlainText)
        message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        message_label.setMinimumWidth(300)
        message_label.setMaximumWidth(460)
        row.addWidget(message_label, 1)
        layout.addLayout(row)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        cancel_btn = QPushButton(cancel_text or t("取消"))
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setAutoDefault(False)
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(cancel_btn)

        confirm_btn = QPushButton(confirm_text or t("确认删除"))
        confirm_btn.setObjectName("dialogConfirmDanger" if danger else "dialogConfirm")
        confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm_btn.setAutoDefault(False)
        confirm_btn.clicked.connect(self.accept)
        buttons.addWidget(confirm_btn)
        layout.addLayout(buttons)

        default_btn = confirm_btn if default_confirm else cancel_btn
        default_btn.setDefault(True)
        default_btn.setFocus()
        self.resize(self.sizeHint())


def show_message_dialog(
    parent: QWidget | None,
    title: str,
    message: str,
    *,
    icon: str = "warning",
    confirm_text: str = "",
    cancel_text: str = "",
    danger: bool = False,
    default_confirm: bool = False,
) -> bool:
    dlg = MessageDialog(
        parent,
        title,
        message,
        icon=icon,
        confirm_text=confirm_text,
        cancel_text=cancel_text,
        danger=danger,
        default_confirm=default_confirm,
    )
    return dlg.exec() == QDialog.DialogCode.Accepted


def confirm_delete(parent: QWidget | None, title: str, message: str, confirm_text: str | None = None) -> bool:
    """危险操作前的二次确认对话框；只有点击确认按钮才返回 True。"""
    return show_message_dialog(
        parent,
        title,
        message,
        icon="warning",
        confirm_text=confirm_text or t("确认删除"),
        cancel_text=t("取消"),
        danger=True,
        default_confirm=False,
    )


def enable_text_selection(root: QWidget) -> None:
    """让 root 下所有非透明静态文字标签支持鼠标拖选复制，并显示 I 形文本光标。"""
    for label in root.findChildren(QLabel):
        if label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
            continue
        flags = label.textInteractionFlags()
        if not (flags & Qt.TextInteractionFlag.TextSelectableByMouse):
            pixmap = label.pixmap()
            if not label.text() and pixmap is not None and not pixmap.isNull():
                continue
            label.setTextInteractionFlags(flags | Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setCursor(Qt.CursorShape.IBeamCursor)


def _mix(c1: str | QColor, c2: str | QColor, t: float) -> QColor:
    a = QColor(c1)
    b = QColor(c2)
    t = max(0.0, min(1.0, t))
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * t)),
        int(round(a.green() + (b.green() - a.green()) * t)),
        int(round(a.blue() + (b.blue() - a.blue()) * t)),
        int(round(a.alpha() + (b.alpha() - a.alpha()) * t)),
    )


class IconWidget(QWidget):
    """静态图标展示控件。"""

    def __init__(self, name: str, color: str | None = None, size: int = 18, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = name
        self._color = color or theme.TEXT
        self._size = size
        self._pixmap = icon_pixmap(name, color, size, 2.0)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_icon(self, name: str, color: str | None = None) -> None:
        self._name = name
        if color:
            self._color = color
        self._pixmap = icon_pixmap(self._name, self._color, self._size, 2.0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.drawPixmap(0, 0, self._pixmap)
        p.end()


class RoundIconButton(QWidget):
    """圆形 / 圆角图标按钮（标题栏控制、删除、关闭等）。"""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        *,
        color: str | None = None,
        hover_color: str | None = None,
        hover_bg: str | None = None,
        size: int = 32,
        icon_size: int = 17,
        radius: int | None = None,
        danger: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._color = color or theme.MUTED
        self._hover_color = theme.RED if danger else (hover_color or theme.PRIMARY)
        self._hover_bg = theme.RED_SOFT if danger else (hover_bg or theme.SURFACE_2)
        self._icon_size = icon_size
        self._radius = size / 2 if radius is None else radius
        self._hover = False
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)

    def set_icon(self, icon_name: str) -> None:
        self._icon_name = icon_name
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
            if not self.isEnabled():
                self._hover = False
                self._pressed = False
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        if not self.isEnabled():
            return
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if (
            was_pressed
            and self.isEnabled()
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        enabled = self.isEnabled()
        if enabled and (self._hover or self._pressed):
            bg = QColor(self._hover_bg)
            if self._pressed:
                bg = _mix(bg, "#000000", 0.05)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        if not enabled:
            color = theme.SUBTLE
        else:
            color = self._hover_color if (self._hover or self._pressed) else self._color
        pix = icon_pixmap(self._icon_name, color, self._icon_size, 2.0)
        x = (self.width() - self._icon_size) / 2.0
        y = (self.height() - self._icon_size) / 2.0
        p.drawPixmap(QPointF(x, y), pix)
        p.end()


class PillButton(QWidget):
    """胶囊风格文字按钮，支持图标与多种视觉类型。"""

    clicked = Signal()

    def __init__(
        self,
        text: str,
        icon_name: str | None = None,
        *,
        kind: str = "soft",
        height: int = 34,
        font_size: int = 13,
        icon_size: int = 15,
        padding: int = 14,
        min_width: int = 0,
        weight: QFont.Weight = QFont.Weight.Medium,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._icon_name = icon_name
        self._kind = kind
        self._height = height
        self._font_size = font_size
        self._icon_size = icon_size
        self._padding = 8 if kind == "link" else padding
        self._min_width = min_width
        self._weight = weight
        self._hover = False
        self._pressed = False
        self._hover_t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.valueChanged.connect(self._on_hover_anim)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFont(self._font())

    def _font(self) -> QFont:
        return make_font(self._font_size, self._weight)

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self._font())
        width = fm.horizontalAdvance(self._text) + self._padding * 2
        if self._icon_name:
            width += self._icon_size + 6
        return QSize(max(self._min_width, width), self._height)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.updateGeometry()
        self.update()

    def set_icon(self, icon_name: str | None) -> None:
        self._icon_name = icon_name
        self.updateGeometry()
        self.update()

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        self.update()

    def _on_hover_anim(self, value) -> None:
        self._hover_t = float(value)
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.EnabledChange:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
            if not self.isEnabled():
                self._hover = False
                self._pressed = False
                self._hover_t = 0.0

    def _animate_hover(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self._hover = True
            self._animate_hover(1.0)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self._animate_hover(0.0)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if (
            was_pressed
            and self.isEnabled()
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()

    def _palette(self) -> tuple[QColor, QColor, QColor | None]:
        """返回 (背景色, 前景色, 边框色)。"""
        enabled = self.isEnabled()
        t = self._hover_t if enabled else 0.0
        hover = t > 0.01
        if self._kind == "primary":
            bg = _mix(theme.PRIMARY, theme.PRIMARY_DEEP, t) if hover else QColor(theme.PRIMARY)
            if self._pressed:
                bg = QColor(theme.PRIMARY_PRESSED)
            fg = QColor(theme.ON_PRIMARY)
            border = None
        elif self._kind == "soft":
            bg = _mix(theme.PRIMARY_SOFT, theme.PRIMARY_SOFT_2, t) if hover else QColor(theme.PRIMARY_SOFT)
            if self._pressed:
                bg = QColor(theme.PRIMARY_PRESSED_SOFT)
            fg = QColor(theme.PRIMARY_DEEP)
            border = None
        elif self._kind == "outline":
            bg = _mix(theme.SURFACE, theme.SURFACE_HOVER, t) if hover else QColor(theme.SURFACE)
            fg = QColor(theme.TEXT)
            border = QColor(theme.BORDER_STRONG)
        elif self._kind == "danger":
            bg = QColor(theme.RED_SOFT) if hover else QColor(0, 0, 0, 0)
            fg = QColor(theme.RED)
            border = None
        elif self._kind == "link":
            bg = QColor(0, 0, 0, 0)
            fg = _mix(theme.PRIMARY, theme.PRIMARY_DEEP, t) if hover else QColor(theme.PRIMARY)
            border = None
        elif self._kind == "white":
            bg = _mix(theme.SURFACE, theme.PRIMARY_SOFT, t) if hover else QColor(theme.SURFACE)
            fg = QColor(theme.PRIMARY_DEEP)
            border = None
        elif self._kind == "amber":
            bg = _mix(theme.AMBER_SOFT, _mix(theme.AMBER_SOFT, theme.AMBER, 0.14), t) if hover else QColor(theme.AMBER_SOFT)
            fg = QColor(theme.AMBER_TEXT)
            border = None
        else:  # ghost
            bg = _mix(QColor(0, 0, 0, 0), theme.BG_HOVER, t) if hover else QColor(0, 0, 0, 0)
            fg = QColor(theme.TEXT)
            border = None
        if not enabled:
            if self._kind in ("link", "danger", "ghost"):
                bg = QColor(0, 0, 0, 0)
                border = None
            else:
                bg = QColor(theme.SURFACE_2)
                border = QColor(theme.BORDER)
            fg = QColor(theme.SUBTLE)
        return bg, fg, border

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        bg, fg, border = self._palette()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = self._height / 2.0 if self._kind == "link" else 10.0
        if bg.alpha() > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(rect, radius, radius)
        if border is not None:
            p.setPen(QPen(border, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, radius, radius)
        font = self._font()
        p.setFont(font)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self._text)
        total_w = text_w + (self._icon_size + 6 if self._icon_name else 0)
        start_x = (self.width() - total_w) / 2.0
        if self._icon_name:
            pix = icon_pixmap(self._icon_name, fg.name(), self._icon_size, 2.0)
            p.drawPixmap(QPointF(start_x, (self.height() - self._icon_size) / 2.0), pix)
            start_x += self._icon_size + 6
        p.setPen(fg)
        p.drawText(QRectF(start_x, 0, text_w + 4, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self._text)
        p.end()


class ToggleSwitch(QWidget):
    """轻量动画开关。"""

    toggled = Signal(bool)

    def __init__(
        self,
        checked: bool = False,
        *,
        on_color: str | None = None,
        off_color: str | None = None,
        knob_color: str | None = None,
        knob_on_color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        self._on_color = on_color or theme.PRIMARY
        self._off_color = off_color or theme.BORDER_STRONG
        self._knob_color = knob_color or "#FFFFFF"
        self._knob_on_color = knob_on_color or "#FFFFFF"
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, checked: bool, emit: bool = False) -> None:  # noqa: N802
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()
        if emit:
            self.toggled.emit(checked)

    def _on_anim(self, value) -> None:
        self._pos = float(value)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.setChecked(not self._checked, emit=True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(0, 1, self.width(), self.height() - 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_mix(self._off_color, self._on_color, self._pos))
        p.drawRoundedRect(track, track.height() / 2.0, track.height() / 2.0)
        knob_d = track.height() - 6
        travel = track.width() - knob_d - 6
        kx = 3 + travel * self._pos
        knob = QRectF(kx, 1 + 3, knob_d, knob_d)
        p.setBrush(QColor(0, 0, 0, 26))
        p.drawEllipse(knob.translated(0, 1))
        p.setBrush(_mix(self._knob_color, self._knob_on_color, self._pos))
        p.drawEllipse(knob)
        p.end()


class NavButton(QWidget):
    """侧边栏导航项。"""

    clicked = Signal()

    def __init__(self, icon_name: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._text = text
        self._active = False
        self._hover = False
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._active:
            p.setPen(QPen(QColor(theme.NAV_ACTIVE_BORDER), 1))
            p.setBrush(QColor(theme.NAV_ACTIVE_BG))
            p.drawRoundedRect(rect, 13, 13)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.NAV_HOVER_BG))
            p.drawRoundedRect(rect, 13, 13)
        if self._active:
            icon_color = theme.PRIMARY_DEEP
            text_color = theme.PRIMARY_DEEP
        elif self._hover:
            icon_color = theme.NAV_ICON_HOVER
            text_color = theme.NAV_TEXT_HOVER
        else:
            icon_color = theme.NAV_ICON
            text_color = theme.NAV_TEXT
        pix = icon_pixmap(self._icon_name, icon_color, 19, 2.0)
        p.drawPixmap(QPointF(15, (self.height() - 19) / 2.0), pix)
        font = make_font(14, QFont.Weight.DemiBold if self._active else QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(text_color))
        p.drawText(QRectF(46, 0, self.width() - 54, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self._text)
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.PRIMARY))
            p.drawRoundedRect(QRectF(4, self.height() / 2.0 - 8, 3, 16), 1.5, 1.5)
        p.end()


class SelectBox(QWidget):
    """自绘下拉选择框（点击弹出菜单），外观与整体风格统一。"""

    changed = Signal(str)

    def __init__(
        self,
        options: list[tuple[str, str]],
        value: str = "",
        *,
        width: int = 188,
        height: int = 36,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = list(options)
        self._label_map = {k: v for k, v in self._options}
        self._value = value if value in self._label_map else (self._options[0][0] if self._options else "")
        self._hover = False
        self._open = False
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def value(self) -> str:
        return self._value

    def set_options(self, options: list[tuple[str, str]], value: str | None = None) -> None:
        """替换下拉选项，并尽量保持当前值或使用指定值。"""
        self._options = [(str(k), str(v)) for k, v in options]
        self._label_map = {k: v for k, v in self._options}
        target = self._value if value is None else str(value)
        if target in self._label_map:
            self._value = target
        elif self._options:
            self._value = self._options[0][0]
        else:
            self._value = ""
        self.update()

    def set_value(self, value: str, emit: bool = False) -> None:
        if value not in self._label_map or value == self._value:
            return
        self._value = value
        self.update()
        if emit:
            self.changed.emit(value)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._popup_menu()

    def _popup_menu(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(theme.menu_qss())
        menu.setFixedWidth(self.width())
        chosen = None
        for key, label in self._options:
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(key == self._value)
            action.setData(key)
        self._open = True
        self.update()
        try:
            selected = menu.exec(self.mapToGlobal(QPoint(0, self.height() + 5)))
        finally:
            self._open = False
            self.update()
        if selected is not None:
            chosen = selected.data()
            if chosen in self._label_map:
                self.set_value(str(chosen), emit=True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        border_color = (
            theme.PRIMARY if self._open else (theme.SELECT_BORDER_HOVER if self._hover else theme.BORDER_STRONG)
        )
        p.setPen(QPen(QColor(border_color), 1.0))
        p.setBrush(QColor(theme.SELECT_BG if not self._hover else theme.SELECT_HOVER_BG))
        p.drawRoundedRect(rect, 10, 10)
        p.setFont(make_font(13, QFont.Weight.Medium))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(13, 0, self.width() - 40, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self._label_map.get(self._value, ""))
        pix = icon_pixmap("chevron_down", theme.PRIMARY_DEEP if self._open else theme.SELECT_CHEVRON, 15, 2.0)
        p.drawPixmap(self.width() - 27, (self.height() - 15) // 2, pix)
        p.end()


class LoadingDots(QWidget):
    """三点加载动画。"""

    def __init__(self, color: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = color or theme.PRIMARY
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(34, 16)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.22) % (2 * math.pi)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            level = 0.28 + 0.72 * max(0.0, math.sin(self._phase - i * 0.85))
            color = QColor(self._color)
            color.setAlphaF(level)
            p.setBrush(color)
            p.drawEllipse(QPointF(6 + i * 11, self.height() / 2.0 + (1.0 - level) * 1.2), 3.1, 3.1)
        p.end()


class ToastLabel(QLabel):
    """容器内的轻提示气泡。"""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            f"QLabel {{ background-color: {theme.TOAST_BG}; color: {theme.TOAST_TEXT}; border-radius: 14px; "
            "padding: 7px 16px; font-size: 12px; font-weight: 500; }"
        )
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._bottom_margin = 14
        self.hide()

    def pop(self, text: str, duration: int = 1600, bottom_margin: int = 14) -> None:
        self._bottom_margin = bottom_margin
        self.setText(text)
        self.adjustSize()
        self.setFixedSize(self.sizeHint())
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(duration)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - self._bottom_margin
        self.move(max(8, x), max(8, y))

    def pop_at(self, text: str, x: int, y: int, duration: int = 1600) -> None:
        """在父容器的指定坐标弹出轻提示。"""
        self.setText(text)
        self.adjustSize()
        self.setFixedSize(self.sizeHint())
        self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start(duration)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)
