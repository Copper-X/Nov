"""内置矢量图标与应用品牌标识（全部用 QPainter / SVG 离线绘制，无外部素材依赖）。"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer

_ICON_BODIES: dict[str, str] = {
    "translate": (
        '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/>'
        '<path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>'
    ),
    "book": (
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'
    ),
    "volume": (
        '<path d="M11 5 6 9H2v6h4l5 4z"/>'
        '<path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>'
    ),
    "volume_x": (
        '<path d="M11 5 6 9H2v6h4l5 4z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "star": (
        '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 '
        '5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>'
    ),
    "star_filled": (
        '<polygon fill="{color}" stroke="{color}" points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 '
        '12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>'
    ),
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "globe": (
        '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/>'
        '<path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>'
    ),
    "home": (
        '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
        '<path d="M9 22V12h6v10"/>'
    ),
    "notebook": (
        '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>'
        '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'
        '<path d="M9 7h6"/><path d="M9 11h4"/>'
    ),
    "settings": (
        '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/>'
        '<path d="M20 21v-5"/><path d="M20 12V3"/><path d="M1 14h6"/><path d="M9 8h6"/><path d="M17 16h6"/>'
    ),
    "sparkles": (
        '<path d="M12 3l1.9 5.6L20 10l-6.1 1.4L12 17l-1.9-5.6L4 10l6.1-1.4z"/>'
        '<path d="M19 3v3"/><path d="M17.5 4.5h3"/><path d="M5 17v3"/><path d="M3.5 18.5h3"/>'
    ),
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "minus": '<path d="M5 12h14"/>',
    "trash": (
        '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>'
        '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/>'
    ),
    "download": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>'
    ),
    "refresh": (
        '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
        '<path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/>'
        '<path d="M8 16H3v5"/>'
    ),
    "external": (
        '<path d="M15 3h6v6"/><path d="M10 14 21 3"/>'
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "cloud_off": (
        '<path d="m2 2 20 20"/>'
        '<path d="M5.782 5.782A7 7 0 0 0 9 19h8.5a4.5 4.5 0 0 0 1.307-.193"/>'
        '<path d="M21.532 16.5A4.5 4.5 0 0 0 17.5 10h-1.79A7.008 7.008 0 0 0 10 5.07"/>'
    ),
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "chevron_down": '<path d="m6 9 6 6 6-6"/>',
    "chevron_up": '<path d="m18 15-6-6-6 6"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "arrow_right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "arrow_left": '<path d="M19 12H5"/><path d="m11 18-6-6 6-6"/>',
    "file_text": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h6"/>'
    ),
    "edit": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "play": '<polygon fill="{color}" stroke="{color}" points="6 3 20 12 6 21 6 3"/>',
    "pause": '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
    "type": '<path d="M4 7V4h16v3"/><path d="M9 20h6"/><path d="M12 4v16"/>',
    "mouse_pointer": '<path d="m4 4 7.07 17 2.51-7.39L21 11.07z"/>',
    "layers": (
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>'
    ),
    "speaker": (
        '<path d="M11 5 6 9H2v6h4l5 4z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>'
    ),
    "cloud": (
        '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>'
    ),
    "message": (
        '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'
    ),
    "mail": (
        '<rect x="2" y="4" width="20" height="16" rx="2"/>'
        '<path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>'
    ),
    "mic": (
        '<rect x="9" y="2" width="6" height="12" rx="3"/>'
        '<path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v4"/><path d="M8 22h8"/>'
    ),
    "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
    # 模型厂商标识（用于口语练习回答末尾标注回答模型）
    "whale": (
        '<path fill="{color}" stroke="none" d="M2.8 14.1c0-3 2.8-5.5 6.6-5.5 2.9 0 5.2 1.4 6.3 3.5.9-.4 1.8-1.2 2.5-2.3.9 1.5.8 3.3-.1 4.6.7.3 1.5.2 2.3-.3-.2 2.2-1.6 3.9-3.6 4.5-1.1 2.1-3.4 3.4-6.1 3.4C6 22 2.8 19.2 2.8 16z"/>'
        '<circle cx="7.2" cy="12.4" r="1" fill="#FFFFFF" stroke="none"/>'
    ),
    "model_openai": (
        '<path fill="{color}" stroke="none" d="M12 2.4a9.6 9.6 0 1 0 9.6 9.6h-4A5.6 5.6 0 1 1 12 6.4z"/>'
        '<circle cx="12" cy="12" r="2.1" fill="{color}" stroke="none"/>'
    ),
    "model_claude": '<path d="M12 3.2v17.6"/><path d="m4.5 7.5 15 9"/><path d="m4.5 16.5 15-9"/>',
    "model_gemini": (
        '<path fill="{color}" stroke="none" d="M12 2c.7 5.6 4.4 9.3 10 10-5.6.7-9.3 4.4-10 10-.7-5.6-4.4-9.3-10-10 5.6-.7 9.3-4.4 10-10z"/>'
    ),
    "model_glm": '<path fill="{color}" stroke="none" d="M4.5 5h15v2.4L9.2 16.6h10.3V19h-15v-2.4l10.3-9.2H4.5z"/>',
    "model_minimax": (
        '<path d="M3.5 10v4"/><path d="M7.75 6.5v11"/><path d="M12 3.5v17"/>'
        '<path d="M16.25 6v12"/><path d="M20.5 9v6"/>'
    ),
    "model_qwen": '<path d="M12 2.8 20 7.4v9.2L12 21.2 4 16.6V7.4z"/><path d="M12 7.2 16.4 9.7v4.6L12 16.8 7.6 14.3V9.7z"/>',
    "model_kimi": '<path fill="{color}" stroke="none" d="M20.5 14.2A8.7 8.7 0 1 1 9.8 3.5a7 7 0 0 0 10.7 10.7z"/>',
}


def svg_icon(name: str, color: str = "#2B3142", stroke_width: float = 1.8) -> str:
    body = _ICON_BODIES.get(name, _ICON_BODIES["info"]).replace("{color}", color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


# 模型厂商官方图标（取自各官网 favicon / 品牌图标，离线打包在 assets/models）
_MODEL_ICON_ASSETS: dict[str, str] = {
    "whale": "deepseek.png",
    "model_glm": "glm.png",
    "model_minimax": "minimax.png",
    "model_qwen": "qwen.png",
    "model_kimi": "kimi.png",
    "model_claude": "claude.png",
    "model_gemini": "gemini.svg",
    "model_openai": "openai.png",
}


def _model_asset_pixmap(name: str, size: int, dpr: float) -> QPixmap | None:
    filename = _MODEL_ICON_ASSETS.get(name)
    if not filename:
        return None
    try:
        from .config import project_root

        path = Path(project_root()) / "assets" / "models" / filename
        if not path.exists():
            return None
    except Exception:
        return None
    physical = max(1, int(round(size * dpr)))
    if path.suffix.lower() == ".svg":
        renderer = QSvgRenderer(str(path))
        if not renderer.isValid():
            return None
        pixmap = QPixmap(physical, physical)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(painter, QRectF(0, 0, physical, physical))
        painter.end()
        pixmap.setDevicePixelRatio(dpr)
        return pixmap
    source = QPixmap(str(path))
    if source.isNull():
        return None
    scaled = source.scaled(
        physical,
        physical,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    pixmap = QPixmap(physical, physical)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.drawPixmap((physical - scaled.width()) // 2, (physical - scaled.height()) // 2, scaled)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


@lru_cache(maxsize=512)
def icon_pixmap(name: str, color: str, size: int = 20, dpr: float = 2.0, stroke_width: float = 1.8) -> QPixmap:
    """渲染高清矢量图标；逻辑尺寸为 size，物理像素按 dpr 放大保证 HiDPI 清晰。"""
    asset = _model_asset_pixmap(name, size, dpr)
    if asset is not None:
        return asset
    physical = max(1, int(round(size * dpr)))
    pixmap = QPixmap(physical, physical)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg_icon(name, color, stroke_width).encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, physical, physical))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def icon(name: str, color: str = "#2B3142", size: int = 20) -> QIcon:
    result = QIcon()
    for scale in (1.0, 1.5, 2.0, 3.0):
        result.addPixmap(icon_pixmap(name, color, size, scale))
    return result


def model_brand(model: str = "", base_url: str = "") -> tuple[str, str | None]:
    """根据模型 ID 或接口地址识别厂商标识，返回 (图标名, 品牌色)；颜色为 None 时跟随主题。"""
    text = f"{model or ''} {base_url or ''}".lower()
    if "deepseek" in text:
        return "whale", "#4D6BFE"
    if "glm" in text or "zhipu" in text or "bigmodel" in text:
        return "model_glm", "#3859FF"
    if "minimax" in text or "abab" in text:
        return "model_minimax", "#E84C5B"
    if "qwen" in text or "dashscope" in text or "tongyi" in text or "aliyun" in text:
        return "model_qwen", "#615CED"
    if "kimi" in text or "moonshot" in text:
        return "model_kimi", "#6C5CE7"
    if "claude" in text or "anthropic" in text:
        return "model_claude", "#D97757"
    if "gemini" in text or "generativelanguage" in text or "googleapis" in text:
        return "model_gemini", "#4285F4"
    if "gpt" in text or "openai" in text or "azure" in text:
        return "model_openai", "#10A37F"
    return "sparkles", None


def _smooth_curve(points: list[tuple[float, float]]) -> QPainterPath:
    """用 Catmull-Rom 样条把路径点连成光滑曲线。"""
    path = QPainterPath()
    path.moveTo(*points[0])
    count = len(points)
    for i in range(count - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(count - 1, i + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        path.cubicTo(QPointF(*c1), QPointF(*c2), QPointF(*p2))
    return path


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge0 == edge1:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _ribbon_polygon(center: QPainterPath, width_fn, samples: int = 320) -> QPainterPath:
    """沿光滑中心线按宽度函数生成粗细变化的丝带轮廓（书法式粗细节奏）。"""
    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    eps = 0.0015
    for i in range(samples + 1):
        t = i / samples
        pt = center.pointAtPercent(t)
        p0 = center.pointAtPercent(max(0.0, t - eps))
        p1 = center.pointAtPercent(min(1.0, t + eps))
        dx, dy = p1.x() - p0.x(), p1.y() - p0.y()
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        w = max(0.01, width_fn(t))
        left.append((pt.x() + nx * w / 2.0, pt.y() + ny * w / 2.0))
        right.append((pt.x() - nx * w / 2.0, pt.y() - ny * w / 2.0))
    pts = left + right[::-1]
    poly = QPainterPath()
    poly.setFillRule(Qt.FillRule.WindingFill)
    poly.moveTo(*pts[0])
    for x, y in pts[1:]:
        poly.lineTo(x, y)
    poly.closeSubpath()
    return poly


@lru_cache(maxsize=64)
def brand_pixmap(size: int = 64, dpr: float = 2.0) -> QPixmap:
    """Nov 品牌标识（1.14.0 黑白版）：白色圆角背景 + 黑色毛笔一笔 N / 11，去掉右上角星芒。"""
    physical = max(1, int(round(size * dpr)))
    pixmap = QPixmap(physical, physical)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.scale(physical / 100.0, physical / 100.0)

    # 纯白圆角背景 + 细灰描边（让白色图标在白底界面与托盘上仍有清晰轮廓）
    p.setPen(QPen(QColor("#D9D9D9"), 1.2))
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(QRectF(3, 3, 94, 94), 28, 28)

    # 毛笔一笔 N：起笔轻顿 → 提按上行 → 拱顶重顿 → 收细成游丝斜落 → 右下顿笔 → 回旋上行 → 出锋收笔
    points = [
        (25.8, 87.0), (21.0, 85.4), (18.8, 71.0), (23.0, 49.0), (30.8, 30.0),
        (39.6, 20.2), (48.6, 21.8), (50.4, 30.8),
        (49.2, 44.0), (54.0, 62.0), (64.2, 78.6),
        (72.2, 82.6), (79.6, 73.2), (79.0, 55.0), (74.0, 39.0), (74.2, 27.0), (81.0, 18.6),
    ]
    center = _smooth_curve(points)
    brush_keys = [
        (0.0, 0.35), (0.018, 8.8), (0.048, 11.2), (0.12, 9.2), (0.21, 11.6),
        (0.295, 15.8), (0.345, 12.6), (0.40, 5.0), (0.45, 1.25), (0.535, 1.15),
        (0.60, 1.9), (0.65, 6.2), (0.695, 14.0), (0.75, 12.2), (0.825, 13.4),
        (0.895, 10.0), (0.95, 5.2), (0.985, 1.4), (1.0, 0.22),
    ]

    def _width(t: float) -> float:
        if t <= brush_keys[0][0]:
            return brush_keys[0][1]
        if t >= brush_keys[-1][0]:
            return brush_keys[-1][1]
        for i in range(len(brush_keys) - 1):
            t0, w0 = brush_keys[i]
            t1, w1 = brush_keys[i + 1]
            if t0 <= t <= t1:
                k = _smoothstep(t0, t1, t)
                return w0 + (w1 - w0) * k
        return brush_keys[-1][1]

    ribbon = _ribbon_polygon(center, _width, 420)
    # 极淡的灰影，保留毛笔笔墨的层次感
    p.save()
    p.translate(1.2, 1.8)
    p.fillPath(ribbon, QColor(0, 0, 0, 26))
    p.restore()
    ink_fill = QLinearGradient(20, 84, 82, 16)
    ink_fill.setColorAt(0.0, QColor("#080808"))
    ink_fill.setColorAt(0.45, QColor("#1B1B1B"))
    ink_fill.setColorAt(1.0, QColor("#050505"))
    p.fillPath(ribbon, ink_fill)

    p.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def brand_icon() -> QIcon:
    result = QIcon()
    for sz in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        dpr = 1.0 if sz >= 48 else 2.0
        result.addPixmap(brand_pixmap(sz, dpr))
    return result


def draw_pixmap_centered(painter: QPainter, pixmap: QPixmap, center_x: float, top_y: float, logical_size: float) -> None:
    """在指定位置绘制带设备像素比的 QPixmap。"""
    painter.drawPixmap(QPointF(center_x - logical_size / 2.0, top_y), pixmap)
