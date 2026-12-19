"""主窗口：无边框圆角外壳 + 侧边导航（概览 / 生词本 / 口语练习 / 设置）与右键菜单。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import t
from ..icons import brand_icon, brand_pixmap
from .chat_page import ChatPage
from .home_page import HomePage
from .settings_page import SettingsPage
from . import theme
from .theme import make_font
from .vocab_page import VocabPage
from .widgets import NavButton, RoundIconButton, ToastLabel, enable_text_selection

SHADOW = 18
OUTER_W = 1040
OUTER_H = 704


class TitleBar(QWidget):
    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self._window = window
        self._drag_offset: QPoint | None = None
        self.setFixedHeight(40)
        self.setStyleSheet("background: transparent;")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 4, 0)
        h.setSpacing(4)
        h.addStretch(1)
        self._min_btn = RoundIconButton(
            "minus",
            t("最小化"),
            size=30,
            icon_size=15,
            radius=9,
            color=theme.TITLE_ICON,
            hover_color=theme.PRIMARY_DEEP,
            hover_bg=theme.TITLE_HOVER_BG,
        )
        self._min_btn.clicked.connect(window.showMinimized)
        h.addWidget(self._min_btn)
        self._close_btn = RoundIconButton(
            "x", t("关闭"), size=30, icon_size=15, radius=9, color=theme.TITLE_ICON, danger=True
        )
        self._close_btn.clicked.connect(window.close)
        h.addWidget(self._close_btn)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class MainWindow(QWidget):
    def __init__(self, controller) -> None:
        super().__init__(None)
        self._controller = controller
        self._settings = controller.settings
        self._placed = False

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(t("Nov · 划词助手"))
        self.setWindowIcon(brand_icon())
        self.setFixedSize(OUTER_W, OUTER_H)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        outer.setSpacing(0)

        self._shell = QFrame()
        self._shell.setObjectName("shell")
        self._shell.setStyleSheet(
            f"QFrame#shell {{ background-color: {theme.SHELL_BG}; border: 1px solid {theme.SHELL_BORDER}; border-radius: 20px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self._shell)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 10)
        shadow.setColor(theme.shadow_color(72))
        self._shell.setGraphicsEffect(shadow)
        outer.addWidget(self._shell)

        root = QHBoxLayout(self._shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        right = QWidget()
        right.setStyleSheet("background: transparent;")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(TitleBar(self))
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self._home_page = HomePage(controller, self)
        self._vocab_page = VocabPage(controller, self)
        self._chat_page = ChatPage(controller, self)
        self._settings_page = SettingsPage(controller, self)
        self._pages = [self._home_page, self._vocab_page, self._chat_page, self._settings_page]
        for page in self._pages:
            self._stack.addWidget(page)
        right_layout.addWidget(self._stack, 1)
        root.addWidget(right, 1)

        self._toast = ToastLabel(self._shell)

        # F5 刷新界面（重启加载最新代码）
        self._refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        self._refresh_shortcut.activated.connect(self._controller.refresh_ui)

    # ------------------------------------------------------------------ sidebar
    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(204)
        sidebar.setStyleSheet(
            f"QFrame#sidebar {{ background-color: {theme.SIDEBAR_BG}; border-top-left-radius: 20px; border-bottom-left-radius: 20px; "
            f"border-right: 1px solid {theme.SIDEBAR_BORDER}; }}"
        )
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 16)
        layout.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 0, 0, 0)
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(42, 42)
        logo.setPixmap(brand_pixmap(42, 2.0))
        logo.setStyleSheet("background: transparent; border: none;")
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        name = QLabel("Nov")
        name.setStyleSheet(f"color: {theme.INK}; font-size: 20px; font-weight: 700; background: transparent;")
        tagline = QLabel(t("十一月"))
        tagline.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 10.5px; background: transparent;")
        brand_text.addWidget(name)
        brand_text.addWidget(tagline)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        layout.addSpacing(22)

        section = QLabel(t("工作台"))
        section.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 10.5px; font-weight: 600; background: transparent; padding-left: 12px;")
        layout.addWidget(section)
        layout.addSpacing(4)

        self._nav_buttons: list[NavButton] = []
        definitions = [("home", t("概览")), ("notebook", t("生词本")), ("message", t("口语练习")), ("settings", t("设置"))]
        for idx, (icon_name, text) in enumerate(definitions):
            button = NavButton(icon_name, text)
            button.clicked.connect(lambda i=idx: self.switch_page(i))
            self._nav_buttons.append(button)
            layout.addWidget(button)
            if idx < len(definitions) - 1:
                layout.addSpacing(4)
        self._nav_buttons[0].set_active(True)
        layout.addStretch(1)

        version = QLabel(f"Nov  v{__version__}")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_font = make_font(11, QFont.Weight.Medium)
        version_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
        version.setFont(version_font)
        version.setStyleSheet(f"color: {theme.MUTED}; background: transparent; padding-bottom: 2px;")
        layout.addWidget(version)
        return sidebar

    # ------------------------------------------------------------------ context menu
    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)

        act_refresh = menu.addAction(t("刷新界面"))
        act_refresh.setShortcut(QKeySequence("F5"))
        act_refresh.triggered.connect(self._controller.refresh_ui)

        act_reload = menu.addAction(t("重新加载数据"))
        act_reload.triggered.connect(self._controller.reload_data)

        menu.addSeparator()

        theme_menu = menu.addMenu(t("主题"))
        current = theme.current_theme()
        for code, name_key in (("light", "浅色"), ("night", "深色"), ("warm", "暖色")):
            act = theme_menu.addAction(t(name_key))
            act.setCheckable(True)
            act.setChecked(code == current)
            act.triggered.connect(lambda checked=False, c=code: self._controller.set_theme(c))

        act_toggle = menu.addAction(t("开启划词弹窗"))
        act_toggle.setCheckable(True)
        act_toggle.setChecked(bool(self._settings.get("enabled", True)))
        act_toggle.triggered.connect(self._controller.set_enabled)

        menu.addSeparator()

        page_menu = menu.addMenu(t("切换页面"))
        page_labels = (t("概览"), t("生词本"), t("口语练习"), t("设置"))
        current_page = self._stack.currentIndex()
        for idx, label in enumerate(page_labels):
            act = page_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(idx == current_page)
            act.triggered.connect(lambda checked=False, i=idx: self.switch_page(i))

        act_min = menu.addAction(t("最小化到托盘"))
        act_min.triggered.connect(self._minimize_to_tray)

        menu.addSeparator()

        act_quit = menu.addAction(t("退出 Nov"))
        act_quit.triggered.connect(self._controller.quit)
        return menu

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = self._build_context_menu()
        menu.exec(event.globalPos())
        event.accept()

    def _minimize_to_tray(self) -> None:
        self.hide()
        self._controller.on_main_window_hidden()

    # ------------------------------------------------------------------ navigation / window
    def switch_page(self, index: int) -> None:
        if index < 0 or index >= len(self._pages):
            return
        self._stack.setCurrentIndex(index)
        for i, button in enumerate(self._nav_buttons):
            button.set_active(i == index)
        page = self._pages[index]
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()
        enable_text_selection(page)

    def show_window(self) -> None:
        if not self._placed:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                self.move(area.center() - self.rect().center())
            self._placed = True
        self.showNormal()
        self.raise_()
        self.activateWindow()
        page = self._pages[self._stack.currentIndex()]
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()

    def toast(self, text: str, duration: int = 1800) -> None:
        self._toast.pop(text, duration, bottom_margin=20)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._controller.is_quitting:
            event.accept()
            return
        if self._settings.get("close_to_tray", True):
            event.ignore()
            self.hide()
            self._controller.on_main_window_hidden()
        else:
            event.ignore()
            self._controller.quit()
