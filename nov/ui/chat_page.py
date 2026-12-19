"""口语练习页：与 AI 用英语对话，支持打字/语音输入、先纠错再回答、语音播报与模型选择。"""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QPainter, QPalette, QPen, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from ..async_utils import AsyncRunner
from ..config import (
    chat_profile,
    delete_profile_patch,
    display_model_name,
    ensure_agent_instructions,
    ensure_profile,
    find_profile,
    profile_display_label,
)
from ..i18n import t
from ..icons import icon as make_icon, icon_pixmap, model_brand
from ..languages import canonical_lang, detect_language
from ..services import tutor
from ..services.usage import TokenUsage
from . import theme
from .theme import make_font
from .widgets import IconWidget, LoadingDots, PillButton, RoundIconButton, SelectBox, ToggleSwitch, enable_text_selection

# 口语练习对话气泡内的界面文案：跟随用户提问语言（而非界面语言），保证整条回答只用一种语言
_CHAT_UI: dict[str, dict[str, str]] = {
    "zh-CN": {
        "correction": "纠错",
        "reply": "回答",
        "speak": "朗读",
        "copy": "复制",
        "copied": "已复制回答",
        "tokens": "Token：输入 {prompt} · 输出 {completion} · 合计 {total}",
        "no_usage": "接口未返回 Token 用量",
        "thinking": "AI 正在思考…",
        "model_by_prefix": "由",
        "model_by_suffix": " 回答",
    },
    "zh-TW": {
        "correction": "糾錯",
        "reply": "回答",
        "speak": "朗讀",
        "copy": "複製",
        "copied": "已複製回答",
        "tokens": "Token：輸入 {prompt} · 輸出 {completion} · 合計 {total}",
        "no_usage": "介面未回傳 Token 用量",
        "thinking": "AI 正在思考…",
        "model_by_prefix": "由",
        "model_by_suffix": " 回答",
    },
    "en": {
        "correction": "Correction",
        "reply": "Reply",
        "speak": "Read aloud",
        "copy": "Copy",
        "copied": "Reply copied",
        "tokens": "Tokens: input {prompt} · output {completion} · total {total}",
        "no_usage": "No token usage returned",
        "thinking": "AI is thinking…",
        "model_by_prefix": "Answered by",
        "model_by_suffix": "",
    },
    "ja": {
        "correction": "添削",
        "reply": "回答",
        "speak": "読み上げ",
        "copy": "コピー",
        "copied": "回答をコピーしました",
        "tokens": "トークン：入力 {prompt} · 出力 {completion} · 合計 {total}",
        "no_usage": "トークン使用量が返されませんでした",
        "thinking": "AI が考えています…",
        "model_by_prefix": "",
        "model_by_suffix": " が回答",
    },
    "ko": {
        "correction": "교정",
        "reply": "답변",
        "speak": "읽기",
        "copy": "복사",
        "copied": "답변을 복사했습니다",
        "tokens": "토큰: 입력 {prompt} · 출력 {completion} · 합계 {total}",
        "no_usage": "토큰 사용량이 반환되지 않았습니다",
        "thinking": "AI가 생각 중…",
        "model_by_prefix": "",
        "model_by_suffix": "의 답변",
    },
    "de": {
        "correction": "Korrektur",
        "reply": "Antwort",
        "speak": "Vorlesen",
        "copy": "Kopieren",
        "copied": "Antwort kopiert",
        "tokens": "Token: Eingabe {prompt} · Ausgabe {completion} · Gesamt {total}",
        "no_usage": "Keine Token-Nutzung zurückgegeben",
        "thinking": "KI denkt nach…",
        "model_by_prefix": "Antwort von",
        "model_by_suffix": "",
    },
    "ru": {
        "correction": "Исправление",
        "reply": "Ответ",
        "speak": "Озвучить",
        "copy": "Копировать",
        "copied": "Ответ скопирован",
        "tokens": "Токены: ввод {prompt} · вывод {completion} · всего {total}",
        "no_usage": "Данные о токенах не возвращены",
        "thinking": "ИИ думает…",
        "model_by_prefix": "Ответ модели",
        "model_by_suffix": "",
    },
    "fr": {
        "correction": "Correction",
        "reply": "Réponse",
        "speak": "Lire à voix haute",
        "copy": "Copier",
        "copied": "Réponse copiée",
        "tokens": "Jetons : entrée {prompt} · sortie {completion} · total {total}",
        "no_usage": "Aucune utilisation de jetons renvoyée",
        "thinking": "L'IA réfléchit…",
        "model_by_prefix": "Réponse de",
        "model_by_suffix": "",
    },
    "es": {
        "correction": "Corrección",
        "reply": "Respuesta",
        "speak": "Leer en voz alta",
        "copy": "Copiar",
        "copied": "Respuesta copiada",
        "tokens": "Tokens: entrada {prompt} · salida {completion} · total {total}",
        "no_usage": "No se devolvió el uso de tokens",
        "thinking": "La IA está pensando…",
        "model_by_prefix": "Respondido por",
        "model_by_suffix": "",
    },
    "pt": {
        "correction": "Correção",
        "reply": "Resposta",
        "speak": "Ler em voz alta",
        "copy": "Copiar",
        "copied": "Resposta copiada",
        "tokens": "Tokens: entrada {prompt} · saída {completion} · total {total}",
        "no_usage": "O uso de tokens não foi retornado",
        "thinking": "A IA está pensando…",
        "model_by_prefix": "Respondido por",
        "model_by_suffix": "",
    },
    "it": {
        "correction": "Correzione",
        "reply": "Risposta",
        "speak": "Leggi ad alta voce",
        "copy": "Copia",
        "copied": "Risposta copiata",
        "tokens": "Token: input {prompt} · output {completion} · totale {total}",
        "no_usage": "L'utilizzo dei token non è stato restituito",
        "thinking": "L'IA sta pensando…",
        "model_by_prefix": "Risposta di",
        "model_by_suffix": "",
    },
    "ar": {
        "correction": "التصحيح",
        "reply": "الرد",
        "speak": "قراءة بصوت عالٍ",
        "copy": "نسخ",
        "copied": "تم نسخ الرد",
        "tokens": "الرموز: الإدخال {prompt} · الإخراج {completion} · الإجمالي {total}",
        "no_usage": "لم يتم إرجاع استخدام الرموز",
        "thinking": "الذكاء الاصطناعي يفكر…",
        "model_by_prefix": "تمت الإجابة بواسطة",
        "model_by_suffix": "",
    },
    "th": {
        "correction": "การแก้ไข",
        "reply": "คำตอบ",
        "speak": "อ่านออกเสียง",
        "copy": "คัดลอก",
        "copied": "คัดลอกคำตอบแล้ว",
        "tokens": "โทเค็น: อินพุต {prompt} · เอาต์พุต {completion} · รวม {total}",
        "no_usage": "ไม่มีการส่งคืนการใช้โทเค็น",
        "thinking": "เอไอกำลังคิด…",
        "model_by_prefix": "ตอบโดย",
        "model_by_suffix": "",
    },
    "vi": {
        "correction": "Sửa lỗi",
        "reply": "Trả lời",
        "speak": "Đọc to",
        "copy": "Sao chép",
        "copied": "Đã sao chép câu trả lời",
        "tokens": "Token: đầu vào {prompt} · đầu ra {completion} · tổng {total}",
        "no_usage": "Không có dữ liệu sử dụng token được trả về",
        "thinking": "AI đang suy nghĩ…",
        "model_by_prefix": "Trả lời bởi",
        "model_by_suffix": "",
    },
}


def _chat_ui(lang: str, key: str) -> str:
    code = canonical_lang(lang) or "en"
    table = _CHAT_UI.get(code) or _CHAT_UI["en"]
    return table.get(key, _CHAT_UI["en"].get(key, key))


def _chat_usage_text(usage, lang: str) -> str:
    if isinstance(usage, TokenUsage):
        data = usage.as_dict()
    elif isinstance(usage, dict):
        data = usage
    else:
        data = None
    parsed = TokenUsage.from_dict(data) if isinstance(data, dict) else None
    if parsed is None:
        return _chat_ui(lang, "no_usage")
    return _chat_ui(lang, "tokens").format(
        prompt=parsed.prompt_tokens,
        completion=parsed.completion_tokens,
        total=parsed.total_tokens,
    )


def _fit_wrapped_label(label: QLabel, text: str, max_width: int, min_width: int) -> None:
    """按文本内容计算换行标签的合适宽度，避免自动换行标签被压得过窄。"""
    fm = QFontMetrics(label.font())
    bounds = fm.boundingRect(0, 0, max_width, 10000, int(Qt.TextFlag.TextWordWrap), text or " ")
    label.setFixedWidth(max(min_width, min(max_width, bounds.width() + 6)))


class MicButton(QWidget):
    """语音输入按钮：聆听时显示红色激活状态。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._active = False
        self._hover = False
        self._pressed = False
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(t("语音输入（中文 / 英文）"))

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._active:
            return
        self._active = active
        self.setToolTip(t("停止语音输入") if active else t("语音输入（中文 / 英文）"))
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
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        if self._active:
            bg = QColor(theme.RED)
            border = QColor(theme.RED)
            icon_color = "#FFFFFF"
            p.setPen(QPen(QColor(theme.RED), 1.0))
            p.setBrush(QColor(0, 0, 0, 0))
            p.drawEllipse(rect.adjusted(-1, -1, 1, 1))
        elif self._hover or self._pressed:
            bg = QColor(theme.PRIMARY_SOFT)
            border = QColor(theme.PRIMARY)
            icon_color = theme.PRIMARY_DEEP
        else:
            bg = QColor(theme.SURFACE_2)
            border = QColor(theme.BORDER_STRONG)
            icon_color = theme.TEXT
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawEllipse(rect)
        size = 18
        pix = icon_pixmap("mic", icon_color, size, 2.0)
        p.drawPixmap(QPointF((self.width() - size) / 2.0, (self.height() - size) / 2.0), pix)
        p.end()


class TtsButton(QWidget):
    """AI 语音播报开关：扬声器图标切换正常与静音。"""

    toggled = Signal(bool)

    def __init__(self, enabled: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._enabled = bool(enabled)
        self._hover = False
        self._pressed = False
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._update_tooltip()

    def is_enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool, *, emit: bool = False) -> None:
        enabled = bool(enabled)
        if enabled == self._enabled:
            self._update_tooltip()
            return
        self._enabled = enabled
        self._update_tooltip()
        self.update()
        if emit:
            self.toggled.emit(self._enabled)

    def _update_tooltip(self) -> None:
        self.setToolTip(t("语音播报已开启，点击静音") if self._enabled else t("已静音，点击开启语音播报"))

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
            self.set_enabled(not self._enabled, emit=True)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(theme.SURFACE_HOVER) if (self._hover or self._pressed) else QColor(theme.SURFACE)
        border = QColor(theme.PRIMARY) if self._enabled and (self._hover or self._pressed) else QColor(theme.BORDER_STRONG)
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10.0, 10.0)
        icon_name = "volume" if self._enabled else "volume_x"
        icon_color = theme.PRIMARY if self._enabled else theme.MUTED
        size = 18
        pix = icon_pixmap(icon_name, icon_color, size, 2.0)
        p.drawPixmap(QPointF((self.width() - size) / 2.0, (self.height() - size) / 2.0), pix)
        p.end()


class SpeechPauseButton(QWidget):
    """口语练习朗读控制：朗读中显示暂停，暂停后显示继续。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = "stopped"
        self._hover = False
        self._pressed = False
        self.setFixedSize(34, 34)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._update_tooltip()

    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        state = str(state or "stopped")
        if state not in ("stopped", "loading", "playing", "paused", "error"):
            state = "stopped"
        self._state = state
        self._update_tooltip()
        if state in ("loading", "playing", "paused"):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._pressed = False
        self.update()

    def _update_tooltip(self) -> None:
        if self._state == "paused":
            tip = t("继续朗读")
        elif self._state == "playing":
            tip = t("暂停朗读")
        elif self._state == "loading":
            tip = t("停止朗读")
        else:
            tip = t("朗读时可暂停")
        self.setToolTip(tip)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._state in ("loading", "playing", "paused"):
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_pressed = self._pressed
        self._pressed = False
        self.update()
        if (
            was_pressed
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
            and self._state in ("loading", "playing", "paused")
        ):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._state in ("loading", "playing", "paused")
        paused = self._state == "paused"
        if active and (self._hover or self._pressed):
            bg = QColor(theme.SURFACE_HOVER)
            border = QColor(theme.PRIMARY)
            icon_color = theme.PRIMARY_DEEP
        elif paused:
            bg = QColor(theme.PRIMARY_SOFT)
            border = QColor(theme.PRIMARY)
            icon_color = theme.PRIMARY_DEEP
        elif active:
            bg = QColor(theme.SURFACE)
            border = QColor(theme.PRIMARY)
            icon_color = theme.PRIMARY
        else:
            bg = QColor(theme.SURFACE)
            border = QColor(theme.BORDER_STRONG)
            icon_color = theme.SUBTLE
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10.0, 10.0)
        icon_name = "play" if paused else "pause"
        size = 17
        pix = icon_pixmap(icon_name, icon_color, size, 2.0)
        p.drawPixmap(QPointF((self.width() - size) / 2.0, (self.height() - size) / 2.0), pix)
        p.end()


class ModelPickerButton(QWidget):
    """输入框右侧的模型选择按钮（点击展开模型列表与配置菜单）。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = ""
        self._configured = False
        self._brand_icon = "sparkles"
        self._brand_color: str | None = None
        self._elided = t("选择模型")
        self._hover = False
        self._pressed = False
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.set_model("", False)

    def model(self) -> str:
        return self._model

    def set_model(self, model: str, configured: bool, model_id: str = "", base_url: str = "") -> None:
        self._model = str(model or "").strip()
        self._configured = bool(configured and self._model)
        self._brand_icon, self._brand_color = model_brand(model_id or self._model, base_url)
        font = make_font(12.5, QFont.Weight.Medium)
        fm = QFontMetrics(font)
        self._elided = fm.elidedText(self._model or t("选择模型"), Qt.TextElideMode.ElideRight, 195)
        width = 11 + 15 + 6 + fm.horizontalAdvance(self._elided) + 6 + 14 + 11
        self.setFixedWidth(max(118, min(285, width)))
        self.setToolTip(self._model or t("选择模型"))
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
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._hover or self._pressed:
            border = QColor(theme.SELECT_BORDER_HOVER)
            bg = QColor(theme.SURFACE_HOVER)
        else:
            border = QColor(theme.BORDER_STRONG)
            bg = QColor(theme.SURFACE)
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(rect, 10, 10)
        icon_color = (self._brand_color or theme.ACCENT) if self._configured else theme.MUTED
        pix = icon_pixmap(self._brand_icon, icon_color, 15, 2.0)
        p.drawPixmap(QPointF(11, (self.height() - 15) / 2.0), pix)
        font = make_font(12.5, QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(theme.STRONG_TEXT if self._configured else theme.MUTED))
        text_left = 11 + 15 + 6
        text_width = self.width() - text_left - 26
        p.drawText(
            QRectF(text_left, 0, text_width, self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self._elided,
        )
        chev = icon_pixmap("chevron_down", theme.SELECT_CHEVRON, 14, 2.0)
        p.drawPixmap(QPointF(self.width() - 11 - 14, (self.height() - 14) / 2.0), chev)
        p.end()


class _ModelMenuRow(QWidget):
    """口语练习模型菜单行：点击选择模型。"""

    selected = Signal()

    def __init__(
        self,
        label: str,
        *,
        icon_name: str,
        icon_color: str | None = None,
        active: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._hover = False
        self._pressed = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(284, 34)

        h = QHBoxLayout(self)
        h.setContentsMargins(8, 2, 12, 2)
        h.setSpacing(6)
        self._check = QLabel()
        self._check.setFixedSize(16, 16)
        self._check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if active:
            self._check.setPixmap(icon_pixmap("check", theme.PRIMARY_DEEP, 15, 2.2))
        h.addWidget(self._check)
        self._brand = QLabel()
        self._brand.setFixedSize(16, 16)
        self._brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._brand.setPixmap(icon_pixmap(icon_name, icon_color or theme.MUTED, 16, 2.0))
        h.addWidget(self._brand)
        fm = QFontMetrics(make_font(13))
        self._label = QLabel(fm.elidedText(label, Qt.TextElideMode.ElideRight, 214))
        self._label.setFixedWidth(214)
        self._label.setToolTip(label)
        self._label.setStyleSheet(
            f"color: {theme.MENU_SELECTED_TEXT if active else theme.MENU_TEXT}; font-size: 13px; background: transparent;"
        )
        h.addWidget(self._label)
        for widget in (self._check, self._brand, self._label):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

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
            self.selected.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._hover or self._pressed:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.MENU_SELECTED_BG))
            p.drawRoundedRect(QRectF(self.rect()), 6, 6)
            p.end()


class ChatInput(QTextEdit):
    """聊天输入框：Enter 发送，Shift+Enter 换行。"""

    submitted = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ime_composing = False
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setPlaceholderText(t("输入消息，或点击麦克风语音输入…"))
        self.setStyleSheet(
            f"QTextEdit {{ background: transparent; border: none; padding: 0px; color: {theme.STRONG_TEXT}; font-size: 13.5px; "
            f"selection-background-color: {theme.PRIMARY_SOFT_2}; }}"
        )
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.PLACEHOLDER))
        self.setPalette(pal)

    def inputMethodEvent(self, event) -> None:  # noqa: N802
        # 输入法正在拼写（预编辑）时，Enter 用于确认候选词，不能当作发送。
        self._ime_composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier)
        ):
            if self._ime_composing or QGuiApplication.inputMethod().isVisible():
                event.ignore()
                return
            event.accept()
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class ApiConfigPanel(QWidget):
    """口语练习内嵌的 API 配置面板（接口地址 / API Key / 模型名称）。"""

    saved = Signal(str, str, str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        base_url: str = "",
        api_key: str = "",
        model: str = "",
        focus_model: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._focus_model = focus_model
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        desc = QLabel(t("口语练习使用 OpenAI 兼容接口，请填写你自己的 API 信息；本地模型可留空 API Key。"))
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
        layout.addWidget(desc)

        self._base = self._make_edit(base_url, "https://api.openai.com/v1")
        self._key = self._make_edit(api_key, t("sk-…（本地模型可留空）"), password=True)
        self._model = self._make_edit(model, t("deepseek-chat（或 qwen-plus 等）"))

        form = QVBoxLayout()
        form.setContentsMargins(0, 4, 0, 0)
        form.setSpacing(8)
        for label_text, edit in ((t("接口地址"), self._base), ("API Key", self._key), (t("模型名称"), self._model)):
            row = QWidget()
            row.setStyleSheet("background: transparent;")
            rh = QHBoxLayout(row)
            rh.setContentsMargins(0, 0, 0, 0)
            rh.setSpacing(10)
            label = QLabel(label_text)
            label.setFixedWidth(72)
            label.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 12.5px; font-weight: 600; background: transparent;")
            rh.addWidget(label)
            rh.addWidget(edit, 1)
            form.addWidget(row)
        layout.addLayout(form)

        self._error = QLabel("")
        self._error.setStyleSheet(f"color: {theme.RED}; font-size: 11.5px; background: transparent;")
        self._error.hide()
        layout.addWidget(self._error)
        for edit in (self._base, self._key, self._model):
            edit.textChanged.connect(self._error.hide)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = PillButton(t("取消"), kind="outline", height=34, font_size=12.5, padding=16)
        cancel.clicked.connect(self.cancelled.emit)
        save = PillButton(t("保存"), kind="primary", height=34, font_size=12.5, padding=16)
        save.clicked.connect(self._on_save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        layout.addStretch(1)

        if focus_model:
            QTimer.singleShot(0, self._focus_model_edit)

    @staticmethod
    def _make_edit(text: str, placeholder: str, password: bool = False) -> QLineEdit:
        edit = QLineEdit(str(text or ""))
        edit.setPlaceholderText(placeholder)
        edit.setFixedHeight(36)
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet(
            f"QLineEdit {{ background-color: {theme.INPUT_BG_ALT}; border: 1px solid {theme.INPUT_BORDER}; border-radius: 9px; "
            f"padding: 0 10px; font-size: 12.5px; color: {theme.STRONG_TEXT}; selection-background-color: {theme.PRIMARY_SOFT_2}; }}"
            f"QLineEdit:focus {{ background-color: {theme.INPUT_BG}; border: 1px solid {theme.INPUT_BORDER_FOCUS}; }}"
        )
        pal = edit.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.PLACEHOLDER))
        edit.setPalette(pal)
        return edit

    def _focus_model_edit(self) -> None:
        self._model.setFocus()
        self._model.selectAll()

    def _show_error(self, text: str) -> None:
        self._error.setText(text)
        self._error.show()

    def _on_save(self) -> None:
        if not self._base.text().strip():
            self._show_error(t("接口地址不能为空"))
            self._base.setFocus()
            return
        if not self._model.text().strip():
            self._show_error(t("请输入模型名称"))
            self._model.setFocus()
            return
        self.saved.emit(*self.values())

    def values(self) -> tuple[str, str, str]:
        return self._base.text().strip(), self._key.text().strip(), self._model.text().strip()


class AgentSettingsPanel(QWidget):
    """口语练习内嵌的 Agent 个性化设置面板：个性化指令直接在 AGENT.md 文件里编辑。"""

    saved = Signal(str, bool)
    cancelled = Signal()

    _COLUMN_MAX = 660

    def __init__(
        self,
        *,
        reply_length: str = "short",
        followup: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._file_path = ensure_agent_instructions()
        self.setStyleSheet("background: transparent;")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 窄列设置区：所有设置按行纵向排列，避免在宽面板里被拉得很散
        self._column = QWidget()
        self._column.setStyleSheet("background: transparent;")
        self._column.setFixedWidth(self._COLUMN_MAX)
        self._column.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        outer.addWidget(self._column)
        outer.addStretch(1)

        layout = QVBoxLayout(self._column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        desc = QLabel(t("口语练习 Agent 的个性化设置。自定义指令请直接在 AGENT.md 文件中编辑，回答长度与追问在这里调整。"))
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
        layout.addWidget(desc)

        card = QFrame()
        card.setObjectName("agentSettingsCard")
        card.setStyleSheet(
            f"QFrame#agentSettingsCard {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}"
            f"QFrame#agentSettingsCard QLabel {{ background: transparent; border: none; }}"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 4, 16, 4)
        card_layout.setSpacing(0)

        def _divider() -> QFrame:
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background-color: {theme.DIVIDER}; border: none;")
            return line

        def _setting_row(title_text: str, desc_text: str, control: QWidget, extra: QWidget | None = None) -> QWidget:
            row = QWidget()
            row.setStyleSheet("background: transparent; border: none;")
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 10, 0, 10)
            h.setSpacing(16)
            left = QVBoxLayout()
            left.setContentsMargins(0, 0, 0, 0)
            left.setSpacing(3)
            title_label = QLabel(title_text)
            title_label.setStyleSheet(
                f"color: {theme.STRONG_TEXT}; font-size: 13px; font-weight: 600; background: transparent;"
            )
            left.addWidget(title_label)
            desc_label = QLabel(desc_text)
            desc_label.setWordWrap(True)
            desc_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
            left.addWidget(desc_label)
            if extra is not None:
                left.addWidget(extra)
            h.addLayout(left, 1)
            h.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            return row

        self._path_label = QLabel(str(self._file_path))
        self._path_label.setWordWrap(True)
        self._path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._path_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")

        file_actions = QWidget()
        file_actions.setStyleSheet("background: transparent;")
        fa = QHBoxLayout(file_actions)
        fa.setContentsMargins(0, 0, 0, 0)
        fa.setSpacing(8)
        open_file = PillButton(
            t("打开 AGENT.md"),
            "external",
            kind="primary",
            height=32,
            font_size=12,
            icon_size=14,
            padding=11,
        )
        open_file.clicked.connect(self._open_file)
        fa.addWidget(open_file)
        open_folder = PillButton(
            t("打开所在文件夹"),
            "folder",
            kind="outline",
            height=32,
            font_size=12,
            icon_size=14,
            padding=11,
        )
        open_folder.clicked.connect(self._open_folder)
        fa.addWidget(open_folder)

        card_layout.addWidget(
            _setting_row(
                t("Agent 指令文件（AGENT.md）"),
                t("在 AGENT.md 文件中写入你的个性化要求，支持 Markdown；保存后下一条回答立即生效。"),
                file_actions,
                extra=self._path_label,
            )
        )
        card_layout.addWidget(_divider())

        self._length = SelectBox(
            [("short", t("简短")), ("medium", t("适中")), ("detailed", t("详细"))],
            str(reply_length or "short"),
            width=150,
            height=34,
        )
        card_layout.addWidget(_setting_row(t("回答长度"), t("控制每次回答的篇幅与详细程度。"), self._length))
        card_layout.addWidget(_divider())

        self._followup = ToggleSwitch(bool(followup))
        card_layout.addWidget(_setting_row(t("回答后追问"), t("每次回答后追加一个追问，引导你继续说下去。"), self._followup))
        layout.addWidget(card)

        note = QLabel(t("自定义指令会作用于语气、用词、话题和教学风格，但不会改变全语言回复、先纠错后回答及输出格式。"))
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; background: transparent;")
        layout.addWidget(note)
        layout.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.setSpacing(8)
        reset = PillButton(t("恢复默认"), kind="outline", height=34, font_size=12.5, padding=14)
        reset.clicked.connect(self._restore_defaults)
        buttons.addWidget(reset)
        buttons.addStretch(1)
        cancel = PillButton(t("取消"), kind="outline", height=34, font_size=12.5, padding=16)
        cancel.clicked.connect(self.cancelled.emit)
        buttons.addWidget(cancel)
        save = PillButton(t("保存"), kind="primary", height=34, font_size=12.5, padding=16)
        save.clicked.connect(self._emit_saved)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        avail = self.width()
        target = min(self._COLUMN_MAX, avail) if avail > 0 else self._COLUMN_MAX
        if self._column.width() != target:
            self._column.setFixedWidth(target)

    @staticmethod
    def _open_target(path: Path) -> bool:
        try:
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                return True
        except Exception:
            pass
        try:
            starter = getattr(os, "startfile", None)
            if starter is not None:
                starter(str(path))
                return True
        except Exception:
            pass
        return False

    def _open_file(self) -> None:
        if not self._file_path.exists():
            ensure_agent_instructions()
        if not self._open_target(self._file_path):
            self._open_target(self._file_path.parent)

    def _open_folder(self) -> None:
        self._open_target(self._file_path.parent)

    def _restore_defaults(self) -> None:
        self._length.set_value("short", emit=False)
        self._followup.setChecked(True, emit=False)

    def values(self) -> tuple[str, bool]:
        return self._length.value(), bool(self._followup.isChecked())

    def _emit_saved(self) -> None:
        length, followup = self.values()
        self.saved.emit(length, followup)


class DeleteModelPanel(QWidget):
    """口语练习内嵌的「删除模型」面板：列出已保存模型，点击对应红色叉号删除。"""

    delete_requested = Signal(str)

    def __init__(self, profiles: list[dict], active_id: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        desc = QLabel(t("选择要删除的模型；删除后会自动切换到剩余模型。"))
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
        layout.addWidget(desc)

        self._empty = QLabel(t("尚未保存模型"))
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setStyleSheet(
            f"color: {theme.SUBTLE}; font-size: 12.5px; background: transparent; padding: 24px 0;"
        )
        layout.addWidget(self._empty)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 2, 6, 2)
        self._list_layout.setSpacing(8)
        self._scroll.setWidget(self._list_host)
        layout.addWidget(self._scroll, 1)
        self.set_profiles(profiles, active_id)

    def set_profiles(self, profiles: list[dict], active_id: str = "") -> None:
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        items = [p for p in profiles or [] if isinstance(p, dict)]
        self._empty.setVisible(not items)
        self._scroll.setVisible(bool(items))
        if not items:
            self._list_layout.addStretch(1)
            return
        for profile in items:
            self._list_layout.addWidget(self._build_row(profile, items, active_id))
        self._list_layout.addStretch(1)

    def _build_row(self, profile: dict, profiles: list[dict], active_id: str) -> QWidget:
        pid = str(profile.get("id") or "")
        card = QFrame()
        card.setObjectName("deleteModelCard")
        card.setStyleSheet(
            f"QFrame#deleteModelCard {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}"
        )
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 8, 8, 8)
        row.setSpacing(10)
        icon_holder = QLabel()
        icon_holder.setFixedSize(30, 30)
        icon_holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_holder.setStyleSheet(f"background-color: {theme.SURFACE}; border-radius: 8px;")
        brand_icon, brand_color = model_brand(
            str(profile.get("model") or profile.get("label") or ""),
            str(profile.get("base_url") or ""),
        )
        icon_holder.setPixmap(icon_pixmap(brand_icon, brand_color or theme.MUTED, 18, 2.0))
        row.addWidget(icon_holder, 0, Qt.AlignmentFlag.AlignVCenter)
        full = profile_display_label(profile, profiles)
        text = QFontMetrics(make_font(13, QFont.Weight.Medium)).elidedText(full, Qt.TextElideMode.ElideRight, 420)
        name = QLabel(text)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setToolTip(full)
        name.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 13px; font-weight: 500; background: transparent;")
        row.addWidget(name, 0, Qt.AlignmentFlag.AlignVCenter)
        if pid and pid == active_id:
            badge = QLabel(t("当前"))
            badge.setStyleSheet(
                f"color: {theme.PRIMARY_DEEP}; background-color: {theme.PRIMARY_SOFT}; "
                "font-size: 10.5px; font-weight: 700; border-radius: 7px; padding: 2px 7px;"
            )
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        delete_btn = RoundIconButton(
            "x",
            t("删除模型"),
            color=theme.RED,
            hover_color=theme.RED,
            hover_bg=theme.RED_SOFT,
            size=30,
            icon_size=15,
            radius=15,
            danger=True,
            parent=card,
        )
        delete_btn.clicked.connect(lambda profile_id=pid: self.delete_requested.emit(profile_id))
        row.addWidget(delete_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return card


class ChatHistoryPanel(QWidget):
    """口语练习内嵌的对话记录面板：查看、打开或删除历史会话。"""

    session_selected = Signal(str)

    def __init__(self, *, store, active_id: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._active_id = str(active_id or "")
        self._selected_id = ""
        self.setStyleSheet("background: transparent;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        desc = QLabel(t("每次口语练习都会自动保存，可随时打开继续或删除。"))
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
        layout.addWidget(desc)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 2, 6, 2)
        self._list_layout.setSpacing(8)
        self._scroll.setWidget(self._list_host)
        layout.addWidget(self._scroll, 1)

        self._refresh()

    def _clear_list(self) -> None:
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _refresh(self) -> None:
        self._clear_list()
        sessions = self._store.list_sessions() if self._store is not None else []
        if not sessions:
            self._list_layout.addStretch(1)
            empty = QWidget()
            empty.setStyleSheet("background: transparent;")
            ev = QVBoxLayout(empty)
            ev.setContentsMargins(12, 8, 12, 8)
            ev.setSpacing(8)
            icon_holder = QLabel()
            icon_holder.setFixedSize(52, 52)
            icon_holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_holder.setStyleSheet(f"background-color: {theme.PRIMARY_SOFT}; border-radius: 16px;")
            icon_holder.setPixmap(icon_pixmap("clock", theme.PRIMARY_DEEP, 24, 2.0))
            ev.addWidget(icon_holder, 0, Qt.AlignmentFlag.AlignHCenter)
            empty_title = QLabel(t("暂无对话记录"))
            empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_title.setStyleSheet(f"color: {theme.INK}; font-size: 14.5px; font-weight: 700; background: transparent;")
            ev.addWidget(empty_title)
            empty_desc = QLabel(t("开始口语练习后，对话会自动保存在这里。"))
            empty_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_desc.setWordWrap(True)
            empty_desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px; background: transparent;")
            ev.addWidget(empty_desc)
            self._list_layout.addWidget(empty)
            self._list_layout.addStretch(1)
            enable_text_selection(self)
            return
        for session in sessions:
            self._list_layout.addWidget(self._build_session_row(session))
        self._list_layout.addStretch(1)
        enable_text_selection(self)

    def _build_session_row(self, session: dict) -> QWidget:
        sid = str(session.get("id") or "")
        is_active = bool(session.get("active")) or (bool(sid) and sid == self._active_id)
        card = QFrame()
        card.setObjectName("historyCard")
        card.setStyleSheet(
            f"QFrame#historyCard {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}"
        )
        row = QHBoxLayout(card)
        row.setContentsMargins(13, 10, 10, 10)
        row.setSpacing(10)

        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)
        full_title = str(session.get("title") or "").strip() or t("新对话")
        title_text = QFontMetrics(make_font(13, QFont.Weight.Bold)).elidedText(
            full_title, Qt.TextElideMode.ElideRight, 330
        )
        title_label = QLabel(title_text)
        title_label.setTextFormat(Qt.TextFormat.PlainText)
        title_label.setStyleSheet(f"color: {theme.STRONG_TEXT}; font-size: 13px; font-weight: 700; background: transparent;")
        title_label.setToolTip(full_title)
        title_row.addWidget(title_label, 0)
        if is_active:
            current_badge = QLabel(t("当前"))
            current_badge.setStyleSheet(
                f"color: {theme.PRIMARY_DEEP}; background-color: {theme.PRIMARY_SOFT}; "
                "font-size: 10.5px; font-weight: 700; border-radius: 7px; padding: 2px 7px;"
            )
            title_row.addWidget(current_badge, 0)
        title_row.addStretch(1)
        info.addLayout(title_row)

        updated = float(session.get("updated_at") or 0.0)
        try:
            when = datetime.fromtimestamp(updated).strftime("%Y-%m-%d %H:%M")
        except Exception:
            when = ""
        count = int(session.get("count") or 0)
        meta_parts = [part for part in (when, t("{n} 条消息").format(n=count)) if part]
        meta = QLabel(" · ".join(meta_parts))
        meta.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        info.addWidget(meta)

        full_preview = str(session.get("preview") or "").strip()
        if full_preview:
            preview_text = QFontMetrics(make_font(11.5)).elidedText(
                full_preview, Qt.TextElideMode.ElideRight, 380
            )
            preview = QLabel(preview_text)
            preview.setTextFormat(Qt.TextFormat.PlainText)
            preview.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11.5px; background: transparent;")
            preview.setToolTip(full_preview)
            info.addWidget(preview)
        row.addLayout(info, 1)

        open_btn = PillButton(t("打开"), kind="outline", height=30, font_size=12, padding=12)
        open_btn.clicked.connect(lambda session_id=sid: self._choose(session_id))
        row.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        delete_btn = RoundIconButton("trash", t("删除"), danger=True, size=30, icon_size=15)
        delete_btn.clicked.connect(lambda session_id=sid: self._delete(session_id))
        row.addWidget(delete_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return card

    def _choose(self, session_id: str) -> None:
        if not session_id:
            return
        self._selected_id = session_id
        self.session_selected.emit(session_id)

    def _delete(self, session_id: str) -> None:
        if not session_id or self._store is None:
            return
        if self._store.delete(session_id):
            if self._active_id == session_id:
                self._active_id = ""
            self._refresh()


class _InlineEditBox(QTextEdit):
    """用户消息的内联编辑输入框：Enter 保存发送，Shift+Enter 换行，Esc 取消。"""

    submit_requested = Signal()
    cancel_requested = Signal()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                event.accept()
                self.submit_requested.emit()
            return
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self.cancel_requested.emit()
            return
        super().keyPressEvent(event)


class UserMessageRow(QWidget):
    """用户消息行：悬停显示复制/编辑/撤回按钮，右键弹出同样的菜单。"""

    copy_requested = Signal()
    withdraw_requested = Signal()
    edit_submitted = Signal(str)
    edit_started = Signal()
    edit_finished = Signal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = str(text or "")
        self._editing = False
        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addStretch(1)

        self._bubble = QFrame()
        self._bubble.setObjectName("userBubble")
        self._bubble.setMaximumWidth(540)
        self._apply_bubble_style(False)
        self._bl = QVBoxLayout(self._bubble)
        self._bl.setContentsMargins(13, 9, 13, 9)
        self._bl.setSpacing(6)

        self._label = QLabel(self._text)
        self._label.setWordWrap(True)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._label.setFont(make_font(13.5))
        _fit_wrapped_label(self._label, self._text, 500, 44)
        self._label.setStyleSheet(f"color: {theme.ON_PRIMARY}; background: transparent;")
        self._bl.addWidget(self._label)

        self._edit_wrap = QWidget()
        self._edit_wrap.setStyleSheet("background: transparent;")
        ew = QVBoxLayout(self._edit_wrap)
        ew.setContentsMargins(0, 0, 0, 0)
        ew.setSpacing(6)
        self._editor = _InlineEditBox()
        self._editor.setFixedHeight(76)
        self._editor.setFixedWidth(460)
        self._editor.setStyleSheet(
            f"QTextEdit {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER_STRONG}; border-radius: 10px; "
            f"padding: 6px 8px; font-size: 13px; color: {theme.STRONG_TEXT}; "
            f"selection-background-color: {theme.PRIMARY_SOFT_2}; }}"
            f"QTextEdit:focus {{ border: 1px solid {theme.PRIMARY}; }}"
        )
        self._editor.setFont(make_font(13.5))
        self._editor.submit_requested.connect(self._submit_edit)
        self._editor.cancel_requested.connect(self._cancel_edit)
        ew.addWidget(self._editor)
        edit_actions = QHBoxLayout()
        edit_actions.setContentsMargins(0, 0, 0, 0)
        edit_actions.setSpacing(6)
        edit_actions.addStretch(1)
        cancel_btn = PillButton(t("取消"), None, kind="outline", height=28, font_size=11.5, padding=10)
        cancel_btn.clicked.connect(self._cancel_edit)
        edit_actions.addWidget(cancel_btn)
        save_btn = PillButton(
            t("发送"), "send", kind="primary", height=28, font_size=11.5, icon_size=13, padding=10
        )
        save_btn.clicked.connect(self._submit_edit)
        edit_actions.addWidget(save_btn)
        ew.addLayout(edit_actions)
        self._edit_wrap.hide()
        self._bl.addWidget(self._edit_wrap)

        h.addWidget(self._bubble, 0, Qt.AlignmentFlag.AlignRight)

        self._actions = QFrame(self)
        self._actions.setObjectName("msgActions")
        self._actions.setStyleSheet(
            f"QFrame#msgActions {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        al = QHBoxLayout(self._actions)
        al.setContentsMargins(3, 3, 3, 3)
        al.setSpacing(1)
        copy_btn = RoundIconButton("copy", t("复制"), size=26, icon_size=14, radius=13, parent=self._actions)
        copy_btn.clicked.connect(lambda: self.copy_requested.emit())
        al.addWidget(copy_btn)
        edit_btn = RoundIconButton("edit", t("编辑"), size=26, icon_size=14, radius=13, parent=self._actions)
        edit_btn.clicked.connect(self._start_edit)
        al.addWidget(edit_btn)
        withdraw_btn = RoundIconButton(
            "undo", t("撤回（删除这条消息及之后的对话）"), size=26, icon_size=14, radius=13, parent=self._actions
        )
        withdraw_btn.clicked.connect(lambda: self.withdraw_requested.emit())
        al.addWidget(withdraw_btn)
        self._actions.adjustSize()
        self._actions.hide()

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(180)
        self._hide_timer.timeout.connect(self._maybe_hide_actions)

        for widget in (self, self._bubble, self._label, self._actions, copy_btn, edit_btn, withdraw_btn):
            widget.installEventFilter(self)

    def _apply_bubble_style(self, editing: bool) -> None:
        if editing:
            self._bubble.setStyleSheet(
                f"QFrame#userBubble {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER_STRONG}; border-radius: 14px; }}"
            )
        else:
            self._bubble.setStyleSheet(
                f"QFrame#userBubble {{ background-color: {theme.PRIMARY}; border: none; border-radius: 14px; }}"
            )

    def _show_actions(self) -> None:
        if self._editing:
            return
        self._place_actions()
        self._actions.show()
        self._actions.raise_()

    def _place_actions(self) -> None:
        if self._actions is None:
            return
        self._actions.adjustSize()
        bar_w = self._actions.width()
        bar_h = self._actions.height()
        bubble_geo = self._bubble.geometry()
        x = bubble_geo.left() - bar_w - 8
        if x < 4:
            x = max(4, self.width() - bar_w - 4)
        if bubble_geo.height() <= 54:
            y = bubble_geo.top() + max(0, (bubble_geo.height() - bar_h) // 2)
        else:
            y = bubble_geo.top() + 2
        y = max(0, min(max(0, self.height() - bar_h), y))
        self._actions.move(x, y)

    def _maybe_hide_actions(self) -> None:
        if self._editing:
            return
        pos = QCursor.pos()
        if self.rect().contains(self.mapFromGlobal(pos)):
            return
        self._actions.hide()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.Enter:
            if not self._editing:
                self._hide_timer.stop()
                self._show_actions()
        elif et == QEvent.Type.Leave:
            if not self._editing:
                self._hide_timer.start()
        elif et == QEvent.Type.ContextMenu:
            # 用户消息仅保留悬停时的复制/编辑/撤回按钮，右键不弹出任何菜单
            if not self._editing:
                return True
        elif obj is self._bubble and et in (QEvent.Type.Resize, QEvent.Type.Move):
            if self._actions.isVisible():
                self._place_actions()
        return super().eventFilter(obj, event)

    def _start_edit(self) -> None:
        if self._editing:
            return
        self._editing = True
        self._hide_timer.stop()
        self._actions.hide()
        self._apply_bubble_style(True)
        self._label.hide()
        avail = max(240, min(460, self.width() - 48))
        self._editor.setFixedWidth(avail)
        self._editor.setPlainText(self._text)
        self._edit_wrap.show()
        self._editor.setFocus()
        cursor = self._editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._editor.setTextCursor(cursor)
        self.edit_started.emit()

    def _cancel_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        self._edit_wrap.hide()
        self._label.show()
        self._apply_bubble_style(False)
        self._actions.hide()
        self.edit_finished.emit()

    def _submit_edit(self) -> None:
        clean = self._editor.toPlainText().strip()
        self.edit_submitted.emit(clean)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._editing:
            avail = max(240, min(460, self.width() - 48))
            self._editor.setFixedWidth(avail)
        if self._actions.isVisible():
            self._place_actions()


class ChatPage(QWidget):
    def __init__(self, controller, main_window, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._main = main_window
        self._settings = controller.settings
        self._speech = controller.speech
        self._voice = getattr(controller, "voice_input", None)
        self._runner = AsyncRunner(self)
        self._loading = False
        self._pending = False
        self._pending_lang = "en"
        self._request_token = 0
        self._editing_row: UserMessageRow | None = None
        if not hasattr(controller, "chat_messages") or controller.chat_messages is None:
            controller.chat_messages = []
        self._messages: list[dict] = controller.chat_messages
        self._history_store = getattr(controller, "chat_history", None)
        if self._history_store is None:
            try:
                from ..storage import ChatHistoryStore

                self._history_store = ChatHistoryStore(self._settings.path.parent / "chat_history.json", controller)
                controller.chat_history = self._history_store
            except Exception:
                self._history_store = None
        self._session_id = str(getattr(controller, "chat_session_id", "") or "")
        if not hasattr(controller, "chat_session_id"):
            controller.chat_session_id = self._session_id

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 2, 24, 20)
        root.setSpacing(12)

        # 顶部标题与工具
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(2, 0, 0, 0)
        title_col.setSpacing(2)
        title = QLabel(t("口语练习"))
        title.setStyleSheet(f"color: {theme.INK}; font-size: 23px; font-weight: 700;")
        subtitle = QLabel(t("和 AI 用英语对话，先纠正表达，再自然回应。"))
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px;")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col, 1)

        self._tts_btn = TtsButton(bool(self._settings.get("chat_tts", True)))
        self._tts_btn.toggled.connect(self._on_tts_toggled)
        header.addWidget(self._tts_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._pause_btn = SpeechPauseButton()
        self._pause_btn.clicked.connect(self._on_pause_clicked)
        self._pause_btn.set_state(str(getattr(self._speech, "state", "stopped") or "stopped"))
        header.addWidget(self._pause_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        history_btn = PillButton(
            t("对话记录"),
            "clock",
            kind="outline",
            height=34,
            font_size=12,
            icon_size=14,
            padding=10,
        )
        history_btn.clicked.connect(self._open_chat_history)
        header.addWidget(history_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        agent_btn = PillButton(
            t("Agent 设置"),
            "settings",
            kind="outline",
            height=34,
            font_size=12,
            icon_size=14,
            padding=10,
        )
        agent_btn.clicked.connect(self._open_agent_settings)
        header.addWidget(agent_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        new_btn = PillButton(
            t("新对话"),
            "plus",
            kind="outline",
            height=34,
            font_size=12,
            icon_size=14,
            padding=10,
        )
        new_btn.setToolTip(t("开始新对话，旧对话会保存在对话记录中"))
        new_btn.clicked.connect(self._start_new_conversation)
        header.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        self._chat_view = QWidget()
        self._chat_view.setStyleSheet("background: transparent;")
        chat_view_layout = QVBoxLayout(self._chat_view)
        chat_view_layout.setContentsMargins(0, 0, 0, 0)
        chat_view_layout.setSpacing(12)

        # 对话卡片
        card = QFrame()
        card.setObjectName("chatCard")
        card.setStyleSheet(
            f"QFrame#chatCard {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(8)

        # 未配置 API 提示条
        self._config_banner = QFrame()
        self._config_banner.setObjectName("configBanner")
        self._config_banner.setStyleSheet(
            f"QFrame#configBanner {{ background-color: {theme.AMBER_SOFT}; border: none; border-radius: 12px; }}"
        )
        bl = QHBoxLayout(self._config_banner)
        bl.setContentsMargins(12, 8, 10, 8)
        bl.setSpacing(10)
        bl.addWidget(IconWidget("info", theme.AMBER_TEXT, 17), 0, Qt.AlignmentFlag.AlignVCenter)
        banner_text = QVBoxLayout()
        banner_text.setContentsMargins(0, 0, 0, 0)
        banner_text.setSpacing(1)
        banner_title = QLabel(t("尚未配置 API"))
        banner_title.setStyleSheet(f"color: {theme.AMBER_TEXT}; font-size: 12.5px; font-weight: 600; background: transparent;")
        banner_desc = QLabel(t("请先配置 API 接口地址和 API Key，Nov 不提供免费模型。"))
        banner_desc.setWordWrap(True)
        banner_desc.setStyleSheet(f"color: {theme.AMBER_TEXT}; font-size: 11.5px; background: transparent;")
        banner_text.addWidget(banner_title)
        banner_text.addWidget(banner_desc)
        bl.addLayout(banner_text, 1)
        banner_btn = PillButton(t("自定义模型"), kind="amber", height=30, font_size=12, padding=11)
        banner_btn.clicked.connect(lambda: self._open_api_dialog(focus_model=True, title_text=t("自定义模型")))
        bl.addWidget(banner_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        card_layout.addWidget(self._config_banner)

        # 消息滚动区
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setStyleSheet("background: transparent;")
        self._chat_content = QWidget()
        self._chat_content.setStyleSheet("background: transparent;")
        self._chat_layout = QVBoxLayout(self._chat_content)
        self._chat_layout.setContentsMargins(4, 4, 6, 4)
        self._chat_layout.setSpacing(10)
        self._scroll.setWidget(self._chat_content)
        card_layout.addWidget(self._scroll, 1)
        chat_view_layout.addWidget(card, 1)

        # 输入区
        composer = QFrame()
        composer.setObjectName("chatComposer")
        composer.setStyleSheet(
            f"QFrame#chatComposer {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER_STRONG}; border-radius: 18px; }}"
        )
        comp = QVBoxLayout(composer)
        comp.setContentsMargins(14, 10, 10, 8)
        comp.setSpacing(4)

        self._input = ChatInput()
        self._input.submitted.connect(self._on_send)
        comp.addWidget(self._input)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(8)
        self._mic_btn = MicButton()
        self._mic_btn.clicked.connect(self._toggle_listening)
        toolbar.addWidget(self._mic_btn)
        self._voice_status = QLabel(t("点击麦克风语音输入"))
        self._voice_status.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; background: transparent;")
        toolbar.addWidget(self._voice_status)
        toolbar.addStretch(1)

        self._model_btn = ModelPickerButton()
        self._model_btn.clicked.connect(self._show_model_menu)
        toolbar.addWidget(self._model_btn)

        self._send_btn = PillButton(
            t("发送"),
            "send",
            kind="primary",
            height=36,
            font_size=12.5,
            icon_size=15,
            padding=13,
        )
        self._send_btn.clicked.connect(self._on_send)
        toolbar.addWidget(self._send_btn)
        comp.addLayout(toolbar)
        chat_view_layout.addWidget(composer)

        # 主视图与内嵌面板切换（对话记录 / Agent 设置 / 自定义模型）
        self._view_stack = QStackedWidget()
        self._view_stack.setStyleSheet("background: transparent;")
        self._view_stack.addWidget(self._chat_view)

        self._panel_card = QFrame()
        self._panel_card.setObjectName("chatPanelCard")
        self._panel_card.setStyleSheet(
            f"QFrame#chatPanelCard {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 16px; }}"
        )
        panel_outer = QVBoxLayout(self._panel_card)
        panel_outer.setContentsMargins(18, 14, 18, 14)
        panel_outer.setSpacing(10)
        panel_bar = QHBoxLayout()
        panel_bar.setContentsMargins(0, 0, 0, 0)
        panel_bar.setSpacing(10)
        self._panel_back = PillButton(
            t("返回对话"), "arrow_left", kind="outline", height=32, font_size=12, icon_size=14, padding=10
        )
        self._panel_back.clicked.connect(self._close_inline_panel)
        panel_bar.addWidget(self._panel_back)
        self._panel_title = QLabel("")
        self._panel_title.setStyleSheet(
            f"color: {theme.INK}; font-size: 15px; font-weight: 700; background: transparent;"
        )
        panel_bar.addWidget(self._panel_title)
        panel_bar.addStretch(1)
        panel_outer.addLayout(panel_bar)
        self._panel_host = QWidget()
        self._panel_host.setStyleSheet("background: transparent;")
        self._panel_host_layout = QVBoxLayout(self._panel_host)
        self._panel_host_layout.setContentsMargins(0, 0, 0, 0)
        self._panel_host_layout.setSpacing(0)
        panel_outer.addWidget(self._panel_host, 1)
        self._view_stack.addWidget(self._panel_card)

        root.addWidget(self._view_stack, 1)
        self._inline_panel_kind = ""

        self._settings.changed.connect(self._on_settings_changed)
        speech_state_signal = getattr(self._speech, "state_changed", None)
        if speech_state_signal is not None and hasattr(speech_state_signal, "connect"):
            speech_state_signal.connect(self._on_speech_state)
        if self._voice is not None:
            self._voice.recognized.connect(self._on_voice_recognized)
            self._voice.listening_changed.connect(self._on_voice_listening_changed)
            self._voice.failed.connect(self._on_voice_failed)
            if hasattr(self._voice, "status_changed"):
                self._voice.status_changed.connect(self._on_voice_status_changed)

        self._refresh_composer_state()
        self._render_chat()

    # ------------------------------------------------------------------ state / rendering
    def _configured(self, cfg: dict | None = None) -> bool:
        cfg = cfg or self._settings.snapshot()
        profile = chat_profile(cfg)
        return bool(str(profile.get("base_url") or "").strip()) and bool(str(profile.get("model") or "").strip())

    def _refresh_composer_state(self, cfg: dict | None = None) -> None:
        cfg = cfg or self._settings.snapshot()
        profile = chat_profile(cfg)
        model = str(profile.get("model") or "").strip()
        self._model_btn.set_model(
            display_model_name(model),
            bool(model),
            model,
            str(profile.get("base_url") or ""),
        )
        configured = self._configured(cfg)
        self._config_banner.setVisible(not configured)
        self._send_btn.setEnabled(not self._pending)

    def _on_settings_changed(self, cfg: dict) -> None:
        self._loading = True
        try:
            self._tts_btn.set_enabled(bool(cfg.get("chat_tts", True)))
        finally:
            self._loading = False
        self._refresh_composer_state(cfg)

    def _clear_layout(self) -> None:
        while self._chat_layout.count():
            item = self._chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _render_chat(self) -> None:
        self._editing_row = None
        self._clear_layout()
        if not self._messages and not self._pending:
            self._chat_layout.addStretch(1)
            self._chat_layout.addWidget(self._build_empty_state(), 0, Qt.AlignmentFlag.AlignHCenter)
            self._chat_layout.addStretch(1)
        else:
            current_lang = "en"
            for index, entry in enumerate(self._messages):
                if entry.get("role") == "user":
                    stored = canonical_lang(str(entry.get("lang") or "").strip()) or ""
                    detected = canonical_lang(detect_language(str(entry.get("text") or ""))) or ""
                    current_lang = stored or detected or "en"
                    lang = current_lang
                else:
                    lang = canonical_lang(str(entry.get("lang") or "").strip()) or current_lang
                widget = self._build_message_widget(entry, lang, index)
                if widget is not None:
                    self._chat_layout.addWidget(widget)
            if self._pending:
                self._chat_layout.addWidget(self._build_assistant_row(loading=True, lang=self._pending_lang))
            self._chat_layout.addStretch(1)
        enable_text_selection(self)
        self._refresh_composer_state()
        for delay in (0, 40, 120):
            QTimer.singleShot(delay, self._scroll_to_bottom)

    def _scroll_to_bottom(self) -> None:
        try:
            bar = self._scroll.verticalScrollBar()
            bar.setValue(bar.maximum())
        except RuntimeError:
            pass

    def _build_empty_state(self) -> QWidget:
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        box.setFixedWidth(470)
        v = QVBoxLayout(box)
        v.setContentsMargins(12, 8, 12, 8)
        v.setSpacing(8)
        icon_holder = QLabel()
        icon_holder.setFixedSize(58, 58)
        icon_holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_holder.setStyleSheet(f"background-color: {theme.PRIMARY_SOFT}; border-radius: 18px;")
        icon_holder.setPixmap(icon_pixmap("message", theme.PRIMARY_DEEP, 26, 2.0))
        v.addWidget(icon_holder, 0, Qt.AlignmentFlag.AlignHCenter)
        title = QLabel(t("开始练习英语口语"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {theme.INK}; font-size: 16px; font-weight: 700; background: transparent;")
        v.addWidget(title)
        desc = QLabel(t("输入英文句子练习口语，也可以用中文或其他语言提问；AI 会先纠正错误，再给出回答。"))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px; background: transparent;")
        v.addWidget(desc)
        return box

    def _build_message_widget(self, entry: dict, lang: str = "en", index: int = -1) -> QWidget | None:
        role = entry.get("role")
        if role == "user":
            return self._build_user_row(str(entry.get("text") or ""), index)
        if role == "assistant":
            return self._build_assistant_row(
                correction=str(entry.get("correction") or ""),
                reply=str(entry.get("reply") or ""),
                usage=entry.get("usage"),
                lang=lang,
                model=str(entry.get("model") or ""),
                model_display=str(entry.get("model_display") or ""),
                model_base=str(entry.get("model_base") or ""),
            )
        if role == "error":
            return self._build_assistant_row(error=str(entry.get("text") or ""), lang=lang)
        return None

    def _build_user_row(self, text: str, index: int = -1) -> QWidget:
        row = UserMessageRow(text)
        row.copy_requested.connect(lambda txt=text: self._copy_user_message(txt))
        row.edit_started.connect(lambda r=row: self._on_user_edit_started(r))
        row.edit_finished.connect(lambda r=row: self._on_user_edit_finished(r))
        if index >= 0:
            row.edit_submitted.connect(lambda new_text, idx=index: self._apply_edited_message(idx, new_text))
            row.withdraw_requested.connect(lambda idx=index: self._withdraw_user_message(idx))
        return row

    def _on_user_edit_started(self, row: UserMessageRow) -> None:
        previous = self._editing_row
        if previous is not None and previous is not row:
            try:
                previous._cancel_edit()
            except RuntimeError:
                pass
        self._editing_row = row
        # 内联编辑展开后气泡变高，自动滚动让编辑框和「发送 / 取消」完整可见
        for delay in (0, 60):
            QTimer.singleShot(delay, lambda r=row: self._reveal_edit_row(r))

    def _on_user_edit_finished(self, row: UserMessageRow) -> None:
        if self._editing_row is row:
            self._editing_row = None

    def _reveal_edit_row(self, row: UserMessageRow) -> None:
        try:
            if not row._editing or not row.isVisible():
                return
            self._scroll.ensureWidgetVisible(row, 0, 12)
        except RuntimeError:
            pass

    def _active_edit_row(self) -> UserMessageRow | None:
        row = self._editing_row
        if row is None:
            return None
        try:
            if row._editing:
                return row
        except RuntimeError:
            pass
        return None

    def _build_assistant_row(
        self,
        *,
        correction: str = "",
        reply: str = "",
        loading: bool = False,
        error: str = "",
        usage: dict | None = None,
        lang: str = "en",
        model: str = "",
        model_display: str = "",
        model_base: str = "",
    ) -> QWidget:
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(9)
        avatar = QLabel()
        avatar.setFixedSize(30, 30)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet(f"background-color: {theme.PRIMARY_SOFT}; border-radius: 15px;")
        avatar.setPixmap(icon_pixmap("sparkles", theme.PRIMARY_DEEP, 16, 2.0))
        h.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)

        bubble = QFrame()
        bubble.setObjectName("aiBubble")
        bubble.setMaximumWidth(620)
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(13, 10, 13, 10)
        bl.setSpacing(8)

        if loading:
            bubble.setStyleSheet(f"QFrame#aiBubble {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 14px; }}")
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            line.addWidget(LoadingDots(theme.PRIMARY))
            lab = QLabel(_chat_ui(lang, "thinking"))
            lab.setStyleSheet(f"color: {theme.MUTED}; font-size: 12.5px; background: transparent;")
            line.addWidget(lab)
            line.addStretch(1)
            bl.addLayout(line)
        elif error:
            bubble.setStyleSheet(f"QFrame#aiBubble {{ background-color: {theme.RED_SOFT}; border: 1px solid {theme.RED}; border-radius: 14px; }}")
            lab = QLabel(error)
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.TextFormat.PlainText)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lab.setFont(make_font(12.5))
            _fit_wrapped_label(lab, error, 500, 230)
            lab.setStyleSheet(f"color: {theme.RED}; background: transparent;")
            bl.addWidget(lab)
        else:
            bubble.setStyleSheet(f"QFrame#aiBubble {{ background-color: {theme.SURFACE_ALT}; border: 1px solid {theme.BORDER}; border-radius: 14px; }}")
            if correction:
                corr_box = QFrame()
                corr_box.setObjectName("correctionBox")
                corr_box.setStyleSheet(f"QFrame#correctionBox {{ background-color: {theme.AMBER_SOFT}; border: none; border-radius: 10px; }}")
                cl = QVBoxLayout(corr_box)
                cl.setContentsMargins(10, 8, 10, 8)
                cl.setSpacing(4)
                corr_head = QHBoxLayout()
                corr_head.setContentsMargins(0, 0, 0, 0)
                corr_head.setSpacing(5)
                corr_head.addWidget(IconWidget("check", theme.AMBER_TEXT, 13))
                corr_title = QLabel(_chat_ui(lang, "correction"))
                corr_title.setStyleSheet(f"color: {theme.AMBER_TEXT}; font-size: 11.5px; font-weight: 700; background: transparent;")
                corr_head.addWidget(corr_title)
                corr_head.addStretch(1)
                cl.addLayout(corr_head)
                corr_label = QLabel(correction)
                corr_label.setWordWrap(True)
                corr_label.setTextFormat(Qt.TextFormat.PlainText)
                corr_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                corr_label.setFont(make_font(12.5))
                _fit_wrapped_label(corr_label, correction, 480, 230)
                corr_label.setStyleSheet(f"color: {theme.STRONG_TEXT}; background: transparent;")
                cl.addWidget(corr_label)
                bl.addWidget(corr_box)

            reply_head = QLabel(_chat_ui(lang, "reply"))
            reply_head.setStyleSheet(f"color: {theme.MUTED}; font-size: 11.5px; font-weight: 700; background: transparent;")
            bl.addWidget(reply_head)
            reply_label = QLabel(reply)
            reply_label.setWordWrap(True)
            reply_label.setTextFormat(Qt.TextFormat.PlainText)
            reply_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            reply_label.setFont(make_font(13.5))
            _fit_wrapped_label(reply_label, reply, 500, 230)
            reply_label.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
            bl.addWidget(reply_label)

            actions = QHBoxLayout()
            actions.setContentsMargins(0, 0, 0, 0)
            actions.setSpacing(2)
            speak_btn = PillButton(
                _chat_ui(lang, "speak"), "volume", kind="link", height=26, font_size=11.5, icon_size=13, padding=6
            )
            speak_btn.clicked.connect(lambda txt=reply, code=lang: self._speak_reply(txt, code))
            actions.addWidget(speak_btn)
            copy_btn = PillButton(
                _chat_ui(lang, "copy"), "copy", kind="link", height=26, font_size=11.5, icon_size=13, padding=6
            )
            copy_btn.clicked.connect(lambda txt=reply, code=lang: self._copy_reply(txt, code))
            actions.addWidget(copy_btn)
            actions.addStretch(1)
            bl.addLayout(actions)

            usage_label = QLabel(_chat_usage_text(usage, lang))
            usage_label.setWordWrap(True)
            usage_label.setTextFormat(Qt.TextFormat.PlainText)
            usage_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            usage_label.setFont(make_font(11))
            _fit_wrapped_label(usage_label, usage_label.text(), 500, 230)
            usage_label.setStyleSheet(f"color: {theme.SUBTLE}; background: transparent;")
            bl.addWidget(usage_label)

            model_text = str(model_display or display_model_name(model) or "").strip()
            if model_text:
                brand_icon, brand_color = model_brand(model or model_text, model_base)
                prefix = _chat_ui(lang, "model_by_prefix")
                suffix = _chat_ui(lang, "model_by_suffix")
                model_row = QHBoxLayout()
                model_row.setContentsMargins(0, 0, 0, 0)
                model_row.setSpacing(5)
                if prefix:
                    prefix_label = QLabel(prefix)
                    prefix_label.setTextFormat(Qt.TextFormat.PlainText)
                    prefix_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                    prefix_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")
                    model_row.addWidget(prefix_label, 0, Qt.AlignmentFlag.AlignVCenter)
                model_icon = QLabel()
                model_icon.setFixedSize(14, 14)
                model_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
                model_icon.setStyleSheet("background: transparent;")
                model_icon.setPixmap(icon_pixmap(brand_icon, brand_color or theme.PRIMARY, 14, 2.0))
                model_row.addWidget(model_icon, 0, Qt.AlignmentFlag.AlignVCenter)
                model_label = QLabel(f"{model_text}{suffix}")
                model_label.setTextFormat(Qt.TextFormat.PlainText)
                model_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                model_label.setStyleSheet(f"color: {theme.SUBTLE}; font-size: 11px; background: transparent;")
                model_row.addWidget(model_label, 0, Qt.AlignmentFlag.AlignVCenter)
                model_row.addStretch(1)
                bl.addLayout(model_row)

        h.addWidget(bubble, 0, Qt.AlignmentFlag.AlignTop)
        h.addStretch(1)
        return row

    # ------------------------------------------------------------------ actions
    def _speak_reply(self, text: str, lang: str = "en") -> None:
        clean = (text or "").strip()
        if clean:
            self._speech.speak(clean, canonical_lang(lang) or "en")

    def _on_speech_state(self, state: str) -> None:
        try:
            self._pause_btn.set_state(state)
        except RuntimeError:
            pass

    def _on_pause_clicked(self) -> None:
        state = str(getattr(self._speech, "state", "") or "")
        try:
            if state == "paused":
                self._speech.resume()
            elif state == "playing":
                self._speech.pause()
            elif state == "loading":
                self._speech.stop()
        except Exception:
            pass

    def _copy_reply(self, text: str, lang: str = "en") -> None:
        QApplication.clipboard().setText(text or "")
        try:
            self._main.toast(_chat_ui(lang, "copied"), 1400)
        except Exception:
            pass

    def _copy_user_message(self, text: str) -> None:
        QApplication.clipboard().setText(text or "")
        try:
            self._main.toast(t("已复制消息"), 1400)
        except Exception:
            pass

    def _cancel_active_request(self) -> None:
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()
        try:
            self._speech.stop()
        except Exception:
            pass
        self._request_token += 1
        self._pending = False

    def _delete_current_session_record(self) -> None:
        store = self._history_store
        if store is not None and self._session_id:
            try:
                store.delete(self._session_id)
            except Exception:
                pass
        self._session_id = ""
        try:
            self._controller.chat_session_id = ""
        except Exception:
            pass
        if store is not None:
            try:
                store.set_active("")
            except Exception:
                pass

    def _apply_edited_message(self, index: int, new_text: str) -> None:
        if not (0 <= index < len(self._messages)):
            return
        entry = self._messages[index]
        if not isinstance(entry, dict) or entry.get("role") != "user":
            return
        clean = str(new_text or "").strip()
        if not clean:
            try:
                self._main.toast(t("消息不能为空"), 1500)
            except Exception:
                pass
            return
        cfg = self._settings.snapshot()
        if not self._configured(cfg):
            try:
                self._main.toast(t("请先配置 API 和模型"), 2000)
            except Exception:
                pass
            return
        self._cancel_active_request()
        user_lang = canonical_lang(detect_language(clean)) or "en"
        self._messages[index] = {"role": "user", "text": clean, "lang": user_lang}
        del self._messages[index + 1 :]
        self._persist_session()
        self._start_tutor_request(cfg, user_lang)

    def _withdraw_user_message(self, index: int) -> None:
        if not (0 <= index < len(self._messages)):
            return
        entry = self._messages[index]
        if not isinstance(entry, dict) or entry.get("role") != "user":
            return
        self._cancel_active_request()
        del self._messages[index:]
        if self._messages:
            self._persist_session()
        else:
            self._delete_current_session_record()
        self._render_chat()
        try:
            self._main.toast(t("已撤回消息"), 1500)
        except Exception:
            pass

    def _on_tts_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self._controller.update_settings({"chat_tts": bool(checked)})
        if not checked:
            try:
                self._speech.stop()
            except Exception:
                pass

    def _clear_inline_panel(self) -> None:
        while self._panel_host_layout.count():
            item = self._panel_host_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _show_inline_panel(self, kind: str, title: str, widget: QWidget) -> None:
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()
        self._clear_inline_panel()
        self._inline_panel_kind = kind
        self._panel_title.setText(title)
        self._panel_host_layout.addWidget(widget)
        enable_text_selection(widget)
        self._view_stack.setCurrentWidget(self._panel_card)

    def _close_inline_panel(self) -> None:
        kind = self._inline_panel_kind
        self._inline_panel_kind = ""
        self._clear_inline_panel()
        self._view_stack.setCurrentWidget(self._chat_view)
        if kind == "history":
            self._sync_deleted_current_session()

    def _sync_deleted_current_session(self) -> None:
        store = self._history_store
        if store is None or not self._session_id:
            return
        if store.get(self._session_id) is not None:
            return
        self._request_token += 1
        self._pending = False
        self._messages.clear()
        self._session_id = ""
        try:
            self._controller.chat_session_id = ""
        except Exception:
            pass
        self._render_chat()
        try:
            self._main.toast(t("已删除对话记录"), 1500)
        except Exception:
            pass

    def _on_history_session_selected(self, session_id: str) -> None:
        self._close_inline_panel()
        store = self._history_store
        if store is not None and store.get(session_id) is not None and session_id != self._session_id:
            self._load_session(session_id)

    def _open_agent_settings(self) -> None:
        cfg = self._settings.snapshot()
        ensure_agent_instructions(str(cfg.get("chat_agent_prompt") or ""))
        panel = AgentSettingsPanel(
            reply_length=str(cfg.get("chat_agent_length") or "short"),
            followup=bool(cfg.get("chat_agent_followup", True)),
        )
        panel.saved.connect(self._save_agent_panel)
        panel.cancelled.connect(self._close_inline_panel)
        self._show_inline_panel("agent", t("Agent 设置"), panel)

    def _save_agent_panel(self, length: str, followup: bool) -> None:
        self._controller.update_settings(
            {
                "chat_agent_length": length,
                "chat_agent_followup": followup,
            }
        )
        self._close_inline_panel()
        try:
            self._main.toast(t("已保存 Agent 设置"), 1500)
        except Exception:
            pass

    def _persist_session(self) -> None:
        store = self._history_store
        if store is None or not self._messages:
            return
        try:
            session_id = store.save_session(self._session_id, self._messages)
        except Exception:
            return
        if session_id:
            self._session_id = session_id
            try:
                self._controller.chat_session_id = session_id
            except Exception:
                pass

    def _start_new_conversation(self) -> None:
        if self._inline_panel_kind:
            self._close_inline_panel()
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()
        try:
            self._speech.stop()
        except Exception:
            pass
        self._request_token += 1
        self._pending = False
        self._messages.clear()
        self._session_id = ""
        try:
            self._controller.chat_session_id = ""
        except Exception:
            pass
        if self._history_store is not None:
            try:
                self._history_store.set_active("")
            except Exception:
                pass
        self._render_chat()

    def _load_session(self, session_id: str) -> bool:
        store = self._history_store
        if store is None:
            return False
        session = store.get(session_id)
        if not session:
            return False
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()
        try:
            self._speech.stop()
        except Exception:
            pass
        self._request_token += 1
        self._pending = False
        self._messages[:] = list(session.get("messages") or [])
        self._session_id = str(session.get("id") or "")
        try:
            self._controller.chat_session_id = self._session_id
        except Exception:
            pass
        try:
            store.set_active(self._session_id)
        except Exception:
            pass
        self._render_chat()
        try:
            self._main.toast(t("已载入对话记录"), 1500)
        except Exception:
            pass
        return True

    def _open_chat_history(self) -> None:
        store = self._history_store
        if store is None:
            self._main.toast(t("暂无对话记录"), 1500)
            return
        panel = ChatHistoryPanel(store=store, active_id=self._session_id)
        panel.session_selected.connect(self._on_history_session_selected)
        self._show_inline_panel("history", t("对话记录"), panel)

    def _on_send(self) -> None:
        editing_row = self._active_edit_row()
        if editing_row is not None:
            # 正在内联编辑已发消息时，底部发送按钮/回车直接提交编辑框里的内容
            editing_row._submit_edit()
            return
        if self._pending:
            return
        text = self._input.toPlainText().strip()
        if not text:
            self._main.toast(t("请输入内容"), 1600)
            return
        cfg = self._settings.snapshot()
        if not self._configured(cfg):
            self._main.toast(t("请先配置 API 和模型"), 2000)
            return
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()

        self._input.clear()
        user_lang = canonical_lang(detect_language(text)) or "en"
        self._messages.append({"role": "user", "text": text, "lang": user_lang})
        self._persist_session()
        self._start_tutor_request(cfg, user_lang)

    def _start_tutor_request(self, cfg: dict, user_lang: str) -> None:
        self._pending = True
        self._pending_lang = user_lang
        self._request_token += 1
        token = self._request_token
        self._render_chat()

        history = [dict(m) for m in self._messages if m.get("role") in ("user", "assistant")]
        first_language = str(cfg.get("first_language") or "zh-CN")
        profile = chat_profile(cfg)
        profiles = cfg.get("saved_models") or []
        fallback_model = str(profile.get("model") or "").strip()
        fallback_model_display = profile_display_label(profile, profiles)
        fallback_model_base = str(profile.get("base_url") or "").strip()

        def work():
            return tutor.request_tutor_reply(cfg, history, first_language)

        def on_ok(reply) -> None:
            if token != self._request_token:
                return
            self._pending = False
            usage = getattr(reply, "usage", None)
            usage_dict = usage.as_dict() if usage is not None and hasattr(usage, "as_dict") else None
            self._messages.append(
                {
                    "role": "assistant",
                    "correction": str(reply.correction or ""),
                    "reply": str(reply.reply or ""),
                    "raw": str(reply.raw or ""),
                    "usage": usage_dict,
                    "lang": user_lang,
                    "model": str(getattr(reply, "model", "") or fallback_model),
                    "model_display": str(getattr(reply, "model_display", "") or fallback_model_display),
                    "model_base": str(getattr(reply, "model_base", "") or fallback_model_base),
                }
            )
            self._persist_session()
            self._render_chat()
            if bool(self._settings.get("chat_tts", True)) and reply.reply:
                self._speak_reply(reply.reply, user_lang)

        def on_err(payload) -> None:
            if token != self._request_token:
                return
            self._pending = False
            self._messages.append(
                {"role": "error", "text": str(payload) or t("AI 接口请求失败：{error}").format(error=""), "lang": user_lang}
            )
            self._persist_session()
            self._render_chat()

        self._runner.submit(work, on_ok, on_err)

    # ------------------------------------------------------------------ voice input
    def _toggle_listening(self) -> None:
        if self._voice is None:
            self._main.toast(t("无法启动麦克风录音，请检查系统输入设备。"), 2600)
            return
        if self._voice.is_listening():
            self._voice.stop()
        else:
            try:
                self._speech.stop()
            except Exception:
                pass
            self._input.setFocus()
            self._voice.start()

    def _on_voice_listening_changed(self, active: bool) -> None:
        try:
            self._mic_btn.set_active(bool(active))
            self._voice_status.setText(t("正在聆听… 再次点击停止") if active else t("点击麦克风语音输入"))
            color = theme.RED if active else theme.MUTED
            self._voice_status.setStyleSheet(f"color: {color}; font-size: 11.5px; background: transparent;")
        except RuntimeError:
            pass

    def _on_voice_status_changed(self, text: str) -> None:
        try:
            if text:
                self._voice_status.setText(text)
                color = theme.RED if text == t("正在聆听… 再次点击停止") else theme.PRIMARY_DEEP
                self._voice_status.setStyleSheet(f"color: {color}; font-size: 11.5px; background: transparent;")
        except RuntimeError:
            pass

    @staticmethod
    def _join_voice_text(current: str, clean: str) -> str:
        if not current:
            return clean
        if not clean:
            return current
        left = current[-1]
        right = clean[0]
        if "\u4e00" <= left <= "\u9fff" and "\u4e00" <= right <= "\u9fff":
            return current + clean
        if left in "，。！？、；：,.!?;:" or right in "，。！？、；：,.!?;:":
            return current + clean
        return f"{current} {clean}"

    def _on_voice_recognized(self, text: str) -> None:
        clean = " ".join((text or "").split()).strip()
        if not clean:
            return
        try:
            current = self._input.toPlainText().rstrip()
            combined = self._join_voice_text(current, clean)
            self._input.setPlainText(combined)
            cursor = self._input.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self._input.setTextCursor(cursor)
            self._input.setFocus()
        except RuntimeError:
            pass

    def _on_voice_failed(self, error: str) -> None:
        try:
            self._main.toast(str(error)[:140], 3200)
        except Exception:
            pass

    # ------------------------------------------------------------------ model picker / config
    def _select_saved_profile(self, profile_id: str) -> None:
        cfg = self._settings.snapshot()
        profiles = cfg.get("saved_models") or []
        if find_profile(profiles, profile_id) is None:
            return
        if str(cfg.get("chat_profile_id") or "") == profile_id:
            return
        patch: dict = {"chat_profile_id": profile_id}
        if find_profile(profiles, cfg.get("ai_profile_id")) is None:
            patch["ai_profile_id"] = profile_id
        self._controller.update_settings(patch)

    def _build_model_menu(self) -> QMenu:
        cfg = self._settings.snapshot()
        profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
        active = chat_profile(cfg)
        active_id = str(active.get("id") or "")
        menu = QMenu(self._model_btn)
        if profiles:
            for profile in profiles:
                label = profile_display_label(profile, profiles)
                pid = str(profile.get("id") or "")
                brand_icon, brand_color = model_brand(
                    str(profile.get("model") or label),
                    str(profile.get("base_url") or ""),
                )
                row = _ModelMenuRow(
                    label,
                    icon_name=brand_icon,
                    icon_color=brand_color or theme.MUTED,
                    active=pid == active_id,
                    parent=menu,
                )
                row.selected.connect(
                    lambda profile_id=pid, m=menu: self._on_model_menu_selected(m, profile_id)
                )
                action = QWidgetAction(menu)
                action.setDefaultWidget(row)
                menu.addAction(action)
            menu.addSeparator()
            act_delete = menu.addAction(t("删除模型"))
            act_delete.setIcon(make_icon("x", theme.RED, 16))
            act_delete.triggered.connect(lambda checked=False, m=menu: self._on_model_menu_delete(m))
        else:
            hint = menu.addAction(t("尚未配置 API"))
            hint.setEnabled(False)
            act_delete = menu.addAction(t("删除模型"))
            act_delete.setIcon(make_icon("x", theme.MUTED, 16))
            act_delete.setEnabled(False)
        menu.addSeparator()

        act_custom = menu.addAction(t("自定义模型…"))
        act_custom.setIcon(make_icon("plus", theme.MUTED, 16))
        act_custom.triggered.connect(lambda: self._open_api_dialog(focus_model=True, title_text=t("自定义模型")))
        return menu

    def _on_model_menu_selected(self, menu: QMenu, profile_id: str) -> None:
        menu.close()
        self._select_saved_profile(profile_id)

    def _on_model_menu_delete(self, menu: QMenu) -> None:
        menu.close()
        self._open_delete_model_panel()

    def _open_delete_model_panel(self) -> None:
        cfg = self._settings.snapshot()
        profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
        panel = DeleteModelPanel(profiles, str(cfg.get("chat_profile_id") or ""))
        panel.delete_requested.connect(lambda pid, p=panel: self._delete_model_from_panel(p, pid))
        self._show_inline_panel("delete_model", t("删除模型"), panel)

    def _delete_model_from_panel(self, panel: DeleteModelPanel, profile_id: str) -> None:
        if not self._delete_saved_profile(profile_id):
            return
        cfg = self._settings.snapshot()
        profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
        try:
            panel.set_profiles(profiles, str(cfg.get("chat_profile_id") or ""))
        except RuntimeError:
            pass

    def _delete_saved_profile(self, profile_id: str) -> bool:
        cfg = self._settings.snapshot()
        profiles = [p for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
        patch, target = delete_profile_patch(cfg, profile_id)
        if target is None:
            return False
        label = profile_display_label(target, profiles)
        self._controller.update_settings(patch)
        try:
            self._main.toast(t("已删除模型：{model}").format(model=label), 2000)
        except Exception:
            pass
        return True

    def _show_model_menu(self) -> None:
        menu = self._build_model_menu()
        pos = self._model_btn.mapToGlobal(QPoint(0, 0))
        menu.exec(QPoint(pos.x(), pos.y() - menu.sizeHint().height() - 6))

    def _open_api_dialog(self, *, focus_model: bool = False, title_text: str = "") -> None:
        cfg = self._settings.snapshot()
        active = chat_profile(cfg)
        panel = ApiConfigPanel(
            base_url=str(active.get("base_url") or ""),
            api_key=str(active.get("api_key") or ""),
            model=str(active.get("model") or ""),
            focus_model=focus_model,
        )
        panel.saved.connect(self._save_api_panel)
        panel.cancelled.connect(self._close_inline_panel)
        self._show_inline_panel("api", title_text or t("配置 API"), panel)

    def _save_api_panel(self, base_url: str, api_key: str, model: str) -> None:
        cfg = self._settings.snapshot()
        profiles, pid = ensure_profile(list(cfg.get("saved_models") or []), base_url, api_key, model)
        profile = next((p for p in profiles if isinstance(p, dict) and p.get("id") == pid), None)
        if profile is None:
            return
        patch: dict = {
            "saved_models": profiles,
            "chat_profile_id": pid,
            "chat_model": profile["model"],
        }
        if find_profile(profiles, cfg.get("ai_profile_id")) is None:
            patch["ai_profile_id"] = pid
        self._controller.update_settings(patch)
        self._close_inline_panel()
        try:
            self._main.toast(
                t("已添加模型：{model}").format(model=profile_display_label(profile, profiles)),
                1800,
            )
        except Exception:
            pass

    # ------------------------------------------------------------------ lifecycle
    def on_show(self) -> None:
        self._refresh_composer_state()
        QTimer.singleShot(0, self._scroll_to_bottom)
        QTimer.singleShot(60, self._scroll_to_bottom)

    def hideEvent(self, event) -> None:  # noqa: N802
        if self._inline_panel_kind:
            self._close_inline_panel()
        if self._voice is not None and self._voice.is_listening():
            self._voice.stop()
        super().hideEvent(event)
