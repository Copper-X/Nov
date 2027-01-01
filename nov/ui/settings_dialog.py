"""设置窗口：从系统托盘打开的独立设置面板（应用无常驻主界面）。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import t
from ..icons import brand_icon, brand_pixmap
from . import theme
from .settings_page import SettingsPage
from .widgets import RoundIconButton, ToastLabel

SHADOW = 16
OUTER_W = 654
TITLEBAR_H = 46
SHELL_BORDER = 2
MIN_H = 300
SCREEN_MARGIN = 48


class _SettingsTitleBar(QWidget):
    def __init__(self, dialog: "SettingsDialog") -> None:
        super().__init__(dialog)
        self._dialog = dialog
        self._drag_offset: QPoint | None = None
        self.setFixedHeight(46)
        self.setStyleSheet("background: transparent;")

        h = QHBoxLayout(self)
        h.setContentsMargins(22, 8, 10, 0)
        h.setSpacing(8)
        logo = QLabel()
        logo.setFixedSize(24, 24)
        logo.setPixmap(brand_pixmap(24, 2.0))
        logo.setStyleSheet("background: transparent; border: none;")
        h.addWidget(logo)
        name = QLabel("Nov")
        name.setStyleSheet(f"color: {theme.INK}; font-size: 14px; font-weight: 700; background: transparent;")
        h.addWidget(name)
        version = QLabel(f"v{__version__}")
        version.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")
        h.addWidget(version)
        h.addStretch(1)
        self._close_btn = RoundIconButton(
            "x", t("关闭"), size=30, icon_size=15, radius=9, color=theme.TITLE_ICON, danger=True
        )
        self._close_btn.clicked.connect(dialog.close)
        h.addWidget(self._close_btn)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._dialog.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._dialog.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class SettingsDialog(QWidget):
    """独立设置窗口：由左键点击托盘图标或右键菜单打开，关闭后仅隐藏到托盘。"""

    def __init__(self, controller) -> None:
        super().__init__(None)
        self._controller = controller
        self._settings = controller.settings
        self._placed = False

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(t("Nov 设置"))
        self.setWindowIcon(brand_icon())
        self.setFixedWidth(OUTER_W)
        self.resize(OUTER_W, MIN_H)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        outer.setSpacing(0)

        self._shell = QFrame()
        self._shell.setObjectName("settingsShell")
        self._shell.setStyleSheet(
            f"QFrame#settingsShell {{ background-color: {theme.SHELL_BG}; border: 1px solid {theme.SHELL_BORDER}; border-radius: 20px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self._shell)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 8)
        shadow.setColor(theme.shadow_color(72))
        self._shell.setGraphicsEffect(shadow)
        outer.addWidget(self._shell)

        root = QVBoxLayout(self._shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(_SettingsTitleBar(self))
        self.page = SettingsPage(controller, self)
        self.page.content_height_changed.connect(self._schedule_fit_height)
        root.addWidget(self.page, 1)

        self._toast = ToastLabel(self._shell)
        self._refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        self._refresh_shortcut.activated.connect(self._controller.refresh_ui)
        self._fit_height()

    def _schedule_fit_height(self) -> None:
        QTimer.singleShot(0, self._fit_height)

    def _fit_height(self) -> None:
        """让窗口高度紧贴当前设置内容，超出屏幕时封顶并在内部滚动。"""
        self.layout().activate()
        self.page._sync_column_width()
        target_h = 2 * SHADOW + TITLEBAR_H + SHELL_BORDER + self.page.preferred_height()
        target_h = max(MIN_H, target_h)
        if self._placed:
            screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        else:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None:
            target_h = min(target_h, max(MIN_H, avail.height() - SCREEN_MARGIN))
        if self.height() != target_h:
            self.setFixedHeight(target_h)
        if avail is not None and self.isVisible():
            geo = self.geometry()
            if geo.bottom() > avail.bottom() - 8:
                self.move(geo.x(), max(avail.top() + 8, avail.bottom() - 8 - self.height()))

    def show_dialog(self) -> None:
        self.page.on_show()
        self._fit_height()
        if not self._placed:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                self.move(screen.availableGeometry().center() - self.rect().center())
            self._placed = True
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def toast(self, text: str, duration: int = 1800) -> None:
        self._toast.pop(text, duration, bottom_margin=20)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._controller.is_quitting:
            event.accept()
            return
        event.ignore()
        self.hide()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)
