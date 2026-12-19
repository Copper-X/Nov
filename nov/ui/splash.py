"""启动加载动画：与主窗口同尺寸、同位置的全窗口卡片，中心 N 图标沿书写路径从左下到右上逐渐填充。"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QVBoxLayout,
    QWidget,
)

from ..icons import brand_loader_pixmap
from . import theme as ui_theme
from .metrics import WINDOW_H, WINDOW_RADIUS, WINDOW_SHADOW, WINDOW_W

ICON_SIZE = 72
INITIAL_STROKE_OFFSET = 0.46  # 首帧预先进度，初始化阻塞期间也能看到部分笔画
FILL_TIME = 1.05  # 单次填充耗时（秒）
HOLD_TIME = 0.24  # 填满后停留
FADE_TIME = 0.22  # 淡出后重新开始
CYCLE = FILL_TIME + HOLD_TIME + FADE_TIME
MIN_VISIBLE_SECONDS = 0.85


def _stroke_state(elapsed: float) -> tuple[float, float]:
    """返回 (填充进度 0~1, 墨迹不透明度 0~1)，按周期循环。"""
    t = elapsed % CYCLE
    if t < FILL_TIME:
        x = t / FILL_TIME
        return x * x * (3.0 - 2.0 * x), 1.0
    if t < FILL_TIME + HOLD_TIME:
        return 1.0, 1.0
    fade = (t - FILL_TIME - HOLD_TIME) / FADE_TIME
    return 1.0, max(0.0, 1.0 - min(1.0, fade))


class _SplashCanvas(QWidget):
    """卡片内部的自绘加载动画：中心 N 图标随书写路径逐渐填充，外圈柔和光晕呼吸。"""

    def __init__(self, palette: dict[str, object], version: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._version = version
        self._elapsed = INITIAL_STROKE_OFFSET
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_elapsed(self, elapsed: float) -> None:
        self._elapsed = elapsed
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        palette = self._palette
        width = float(self.width())
        height = float(self.height())
        cx = width / 2.0
        cy = height * 0.43
        accent = QColor(str(palette["PRIMARY"]))
        pulse = 0.5 + 0.5 * math.sin(self._elapsed * 2.0 * math.pi / 2.4)

        self._paint_glow(painter, cx, cy, accent, pulse)
        self._paint_loader_icon(painter, cx, cy, pulse)
        self._paint_texts(painter, cx, cy, width, height, palette, accent)

    def _paint_glow(self, painter: QPainter, cx: float, cy: float, accent: QColor, pulse: float) -> None:
        radius = 96.0
        glow = QRadialGradient(QPointF(cx, cy), radius)
        glow.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(34 + 20 * pulse)))
        glow.setColorAt(0.55, QColor(accent.red(), accent.green(), accent.blue(), int(10 + 7 * pulse)))
        glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

    def _paint_loader_icon(self, painter: QPainter, cx: float, cy: float, pulse: float) -> None:
        progress, ink_alpha = _stroke_state(self._elapsed)
        scale = 1.0 + 0.012 * math.sin(pulse * math.pi)
        pixmap = brand_loader_pixmap(ICON_SIZE, progress, 2.0, ink_alpha)
        painter.save()
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.drawPixmap(QPointF(-ICON_SIZE / 2.0, -ICON_SIZE / 2.0), pixmap)
        painter.restore()

    def _paint_texts(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        width: float,
        height: float,
        palette: dict[str, object],
        accent: QColor,
    ) -> None:
        latin = str(palette.get("LATIN_FONT", "Georgia"))

        title_font = QFont(latin)
        title_font.setFamilies([latin, "Georgia", "Times New Roman", "Segoe UI", "Microsoft YaHei UI", "sans-serif"])
        title_font.setPixelSize(30)
        title_font.setWeight(QFont.Weight.DemiBold)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        painter.setFont(title_font)
        painter.setPen(QColor(str(palette["STRONG_TEXT"])))
        title_top = cy + ICON_SIZE / 2.0 + 28.0
        title_rect = QRectF(0.0, title_top, width, 46.0)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, "Nov")

        dots_y = title_top + 46.0 + 22.0
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(3):
            wave = 0.5 + 0.5 * math.sin(self._elapsed * 4.2 - index * 0.9)
            dot = QColor(accent)
            dot.setAlpha(int(65 + 150 * wave))
            painter.setBrush(dot)
            painter.drawEllipse(QPointF(cx + (index - 1) * 15.0, dots_y), 2.8, 2.8)

        if self._version:
            version_font = QFont(latin)
            version_font.setFamilies([latin, "Georgia", "Segoe UI", "Microsoft YaHei UI", "sans-serif"])
            version_font.setPixelSize(12)
            painter.setFont(version_font)
            painter.setPen(QColor(str(palette["VERSION_TEXT"])))
            version_rect = QRectF(0.0, height - 54.0, width, 18.0)
            painter.drawText(
                version_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                f"v{self._version}",
            )


class StartupSplash(QWidget):
    """与主窗口同尺寸、同位置的启动卡片，主窗口在下方就绪后淡出。"""

    def __init__(self, theme_code: str | None = None, version: str = "") -> None:
        super().__init__(None)
        code = ui_theme.normalize_theme(theme_code or ui_theme.current_theme())
        self._palette = ui_theme.theme_palette(code)
        self._version = str(version or "")
        self._closing = False
        self._anim_elapsed = 0.0
        self._last_tick: float | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("Nov")
        self.setFixedSize(WINDOW_W, WINDOW_H)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(WINDOW_SHADOW, WINDOW_SHADOW, WINDOW_SHADOW, WINDOW_SHADOW)
        outer.setSpacing(0)

        self._shell = QFrame()
        self._shell.setObjectName("splashShell")
        self._shell.setStyleSheet(
            f"QFrame#splashShell {{ background-color: {self._palette['SHELL_BG']}; "
            f"border: 1px solid {self._palette['SHELL_BORDER']}; border-radius: {WINDOW_RADIUS}px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self._shell)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 10)
        rgb = self._palette.get("SHADOW_RGB", (0, 0, 0))
        sr, sg, sb = (int(v) for v in rgb)  # type: ignore[misc]
        shadow.setColor(QColor(sr, sg, sb, 72))
        self._shell.setGraphicsEffect(shadow)
        outer.addWidget(self._shell)

        shell_layout = QVBoxLayout(self._shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self._canvas = _SplashCanvas(self._palette, self._version, self._shell)
        shell_layout.addWidget(self._canvas)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        self._fade_out = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_out.setDuration(240)
        self._fade_out.setStartValue(1.0)
        self._fade_out.setEndValue(0.0)
        self._fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self._fade_out.finished.connect(self._on_faded)

        self._finish_timer = QTimer(self)
        self._finish_timer.setSingleShot(True)
        self._finish_timer.timeout.connect(self._begin_close)

    def show_centered(self, position: tuple[int, int] | None = None) -> None:
        """显示启动画面；position 为空时与主窗口默认位置一致（主屏可用区域居中）。"""
        if position is not None:
            self.move(int(position[0]), int(position[1]))
        else:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                self.move(area.center() - self.rect().center())
        self._anim_elapsed = 0.0
        self._last_tick = None
        self._canvas.set_elapsed(INITIAL_STROKE_OFFSET)
        self.show()
        self.raise_()
        self._timer.start()
        QApplication.processEvents()

    def finish(self, min_visible: float = MIN_VISIBLE_SECONDS) -> None:
        """主窗口就绪后调用：事件循环开始后继续播放至少 min_visible 秒，再淡出关闭。"""
        if self._closing:
            return
        self.raise_()
        self._finish_timer.start(max(0, int(float(min_visible) * 1000)))

    def close_now(self) -> None:
        self._closing = True
        self._finish_timer.stop()
        self._timer.stop()
        self._fade_out.stop()
        self.close()

    def _tick(self) -> None:
        now = time.monotonic()
        if self._last_tick is None:
            self._last_tick = now
        delta = min(0.05, max(0.0, now - self._last_tick))
        self._last_tick = now
        self._anim_elapsed += delta
        self._canvas.set_elapsed(INITIAL_STROKE_OFFSET + self._anim_elapsed)

    def _begin_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.raise_()
        self._fade_out.setStartValue(self.windowOpacity())
        self._fade_out.start()

    def _on_faded(self) -> None:
        self._timer.stop()
        self.close()
