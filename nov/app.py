"""应用控制器：串联全局钩子、划词捕获、悬浮弹窗、设置窗口、系统托盘与各项服务。"""

from __future__ import annotations

import importlib
import logging
from pathlib import Path
import sys
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QPoint, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import __version__ as APP_VERSION
from .async_utils import AsyncRunner
from .capture import capture_selected_text
from .config import DEFAULT_THEME, SettingsStore, apply_autostart, data_dir, project_root
from .hooks import GlobalHookThread
from .i18n import canonical_ui_language, set_language, t
from .icons import brand_icon
from .services import update as update_service
from .services.translate import TranslationService
from .services.tts import SpeechService
from .storage import HistoryStore
from .ui import theme as ui_theme
from .ui.popup import SelectionPopup
from .ui.settings_dialog import SettingsDialog
from .ui.widgets import show_message_dialog

log = logging.getLogger(__name__)

CAPTURE_DELAY_MS = 65

# 「刷新界面」时原地重载的模块（按依赖顺序，从底层到界面层）
_HOT_RELOAD_MODULES: tuple[str, ...] = (
    "nov",
    "nov.languages",
    "nov.i18n",
    "nov.config",
    "nov.icons",
    "nov.storage",
    "nov.services.usage",
    "nov.services.translate",
    "nov.services.tts",
    "nov.services.update",
    "nov.ui.theme",
    "nov.ui.widgets",
    "nov.ui.settings_page",
    "nov.ui.settings_dialog",
    "nov.ui.popup",
)


def _reload_modules_in_place() -> list[str]:
    """重新加载界面相关的 Python 模块，使最新磁盘代码生效；返回出错的模块名列表。"""
    importlib.invalidate_caches()
    failed: list[str] = []
    for name in _HOT_RELOAD_MODULES:
        module = sys.modules.get(name)
        if module is None:
            try:
                importlib.import_module(name)
            except Exception:  # noqa: BLE001
                log.exception("failed to import %s during refresh", name)
                failed.append(name)
            continue
        try:
            importlib.reload(module)
        except Exception:  # noqa: BLE001
            log.exception("failed to reload %s during refresh", name)
            failed.append(name)
    return failed


class AppController(QObject):
    _capture_done = Signal(int, object)
    update_status_changed = Signal(str, str, object)
    _update_progress = Signal(object, object)

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.is_quitting = False
        self.hook_error = ""

        base = data_dir()
        self.settings = SettingsStore(base / "settings.json", self)
        self._ui_language = set_language(self.settings.get("ui_language", "zh-CN"))
        self._theme = ui_theme.set_theme(self.settings.get("theme", DEFAULT_THEME))
        ui_theme.apply_theme(app)
        self._ui_rebuild_pending = False
        self.history = HistoryStore(base / "history.json", self)

        self.translator = TranslationService(self.settings)
        self.speech = SpeechService(self.settings, base / "tts_cache", self)

        self.popup = SelectionPopup(self.settings, self.translator, self.speech)
        self._settings_dialog: SettingsDialog | None = None
        self._tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._tray_actions: dict = {}
        self._tray_activated_handler = None

        self.hooks = GlobalHookThread(self)
        self.hooks.set_popup_hwnd(self.popup.native_hwnd())
        self.hooks.drag_selected.connect(self._on_drag_selected)
        self.hooks.mouse_down.connect(self._on_global_mouse_down)
        self.hooks.escape_pressed.connect(self._on_escape_pressed)
        self.hooks.outside_activity.connect(self._on_outside_activity)
        self.hooks.hook_failed.connect(self._on_hook_failed)

        self._capture_done.connect(self._on_capture_done)
        self.popup.activity.connect(self._on_popup_activity)
        self.popup.language_detected.connect(self._on_popup_language)
        self.popup.text_reselected.connect(self._on_popup_reselected)
        self.settings.changed.connect(self._on_settings_changed)

        self._capture_generation = 0
        self._pending_anchor = QPoint(0, 0)
        self._started = False

        # 自动更新状态
        self._update_runner = AsyncRunner(self)
        self._update_checking = False
        self._update_downloading = False
        self._update_manual = False
        self._pending_release = None
        self._ready_release = None
        self._ready_installer: Path | None = None
        self._update_temp_dir: Path | None = None
        self._update_prompt_open = False
        self._update_status_kind = "idle"
        self._update_status_text = ""
        self._update_status_progress: float | None = None
        self._last_download_toast_at = 0.0
        self._update_progress.connect(self._on_update_progress)

    # ------------------------------------------------------------------ lifecycle
    def start(self, minimized: bool = False) -> None:
        if self._started:
            return
        self._started = True
        self._setup_tray()
        self.hooks.start()
        threading.Thread(
            target=update_service.cleanup_old_updates,
            name="nov-update-cleanup",
            daemon=True,
        ).start()
        if update_service.can_self_update() and update_service.is_configured():
            QTimer.singleShot(3000, lambda: self.check_for_updates(manual=False))
        QTimer.singleShot(700, self._notify_background_running)

    def _notify_background_running(self) -> None:
        if self._tray is not None and not self.is_quitting:
            self._tray.showMessage(
                t("Nov 已在右下角托盘运行"),
                t("在任意应用中拖选文字即可呼出翻译弹窗；右键右下角托盘图标可打开设置或退出。"),
                brand_icon(),
                4500,
            )

    def notify_running(self) -> None:
        """再次启动 Nov 时通过托盘气泡提示已在运行，不弹出主界面。"""
        self._notify_background_running()

    def cleanup(self) -> None:
        try:
            if self.hooks.isRunning():
                self.hooks.stop_hook()
                if not self.hooks.wait(1500):
                    self.hooks.terminate()
                    self.hooks.wait(500)
        except Exception:
            pass
        try:
            self.speech.shutdown()
        except Exception:
            pass
        if self._tray is not None:
            try:
                self._tray.hide()
            except Exception:
                pass
        try:
            self.popup.hide()
            if self._settings_dialog is not None:
                self._settings_dialog.hide()
        except Exception:
            pass

    def quit(self) -> None:
        if self.is_quitting:
            return
        self.is_quitting = True
        self._capture_generation += 1
        try:
            self.popup.dismiss()
        except Exception:
            pass
        self.cleanup()
        self.app.quit()

    # ------------------------------------------------------------------ tray
    def _make_tray_menu(self) -> tuple[QMenu, dict]:
        menu = QMenu()
        menu.setStyleSheet(ui_theme.menu_qss())
        cfg = self.settings.snapshot()

        header = menu.addAction(f"Nov v{APP_VERSION}")
        header.setEnabled(False)
        menu.addSeparator()

        toggle_action = menu.addAction(t("划词弹窗"))
        toggle_action.setCheckable(True)
        toggle_action.setChecked(bool(cfg.get("enabled", True)))
        toggle_action.triggered.connect(self.set_enabled)

        ai_action = menu.addAction(t("AI 增强翻译"))
        ai_action.setCheckable(True)
        ai_action.setChecked(bool(cfg.get("ai_enabled", False)))
        ai_action.triggered.connect(self.set_ai_enabled)

        autostart_action = menu.addAction(t("开机自动启动"))
        autostart_action.setCheckable(True)
        autostart_action.setChecked(bool(cfg.get("autostart", False)))
        autostart_action.triggered.connect(self._on_tray_autostart)

        menu.addSeparator()

        theme_menu = menu.addMenu(t("主题"))
        current_theme = ui_theme.normalize_theme(str(cfg.get("theme") or DEFAULT_THEME))
        theme_actions: dict[str, object] = {}
        for code, name_key in (("light", "浅色"), ("night", "深色"), ("warm", "暖色")):
            act = theme_menu.addAction(t(name_key))
            act.setCheckable(True)
            act.setChecked(code == current_theme)
            act.triggered.connect(lambda checked=False, c=code: self.set_theme(c))
            theme_actions[code] = act

        menu.addSeparator()

        act_settings = menu.addAction(t("设置…"))
        act_settings.triggered.connect(self.open_settings)
        act_update = menu.addAction(t("检查更新…"))
        act_update.triggered.connect(lambda: self.check_for_updates(manual=True))

        menu.addSeparator()

        act_quit = menu.addAction(t("退出 Nov"))
        act_quit.triggered.connect(self.quit)

        actions = {
            "enabled": toggle_action,
            "ai_enabled": ai_action,
            "autostart": autostart_action,
            "themes": theme_actions,
        }
        return menu, actions

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(brand_icon(), self)
        tray.setToolTip(t("Nov · 划词助手"))
        menu, actions = self._make_tray_menu()
        tray.setContextMenu(menu)

        self._tray_activated_handler = self._on_tray_activated
        tray.activated.connect(self._tray_activated_handler)
        tray.show()
        self._tray = tray
        self._tray_menu = menu
        self._tray_actions = actions

    def _rebuild_tray_menu(self) -> None:
        if self._tray is None:
            return
        old_menu = self._tray_menu
        menu, actions = self._make_tray_menu()
        self._tray.setToolTip(t("Nov · 划词助手"))
        self._tray.setContextMenu(menu)
        self._tray_menu = menu
        self._tray_actions = actions
        if old_menu is not None:
            old_menu.deleteLater()

    def _sync_tray(self, cfg: dict) -> None:
        actions = self._tray_actions or {}
        toggle_action = actions.get("enabled")
        if toggle_action is not None:
            toggle_action.setChecked(bool(cfg.get("enabled", True)))
        ai_action = actions.get("ai_enabled")
        if ai_action is not None:
            ai_action.setChecked(bool(cfg.get("ai_enabled", False)))
        autostart_action = actions.get("autostart")
        if autostart_action is not None:
            autostart_action.setChecked(bool(cfg.get("autostart", False)))
        theme_actions = actions.get("themes") or {}
        current_theme = ui_theme.normalize_theme(str(cfg.get("theme") or DEFAULT_THEME))
        for code, act in theme_actions.items():
            act.setChecked(code == current_theme)

    def _on_settings_changed(self, cfg: dict) -> None:
        self._sync_tray(cfg)
        changed = False
        language = canonical_ui_language(cfg.get("ui_language"))
        if language != self._ui_language:
            self._ui_language = set_language(language)
            changed = True
        theme_code = str(cfg.get("theme") or DEFAULT_THEME)
        if theme_code != self._theme:
            self._theme = ui_theme.set_theme(theme_code)
            ui_theme.apply_theme(self.app)
            changed = True
        if changed and not self._ui_rebuild_pending:
            self._ui_rebuild_pending = True
            QTimer.singleShot(0, self._rebuild_ui)

    def _rebuild_ui(self, notify: str = "") -> None:
        """界面语言或主题切换后重建弹窗、设置窗口与托盘菜单，保留设置窗口位置。"""
        self._ui_rebuild_pending = False
        if self.is_quitting:
            return
        old_popup = self.popup
        try:
            old_popup.dismiss()
        except Exception:
            pass
        old_popup.hide()

        popup = SelectionPopup(self.settings, self.translator, self.speech)
        popup.activity.connect(self._on_popup_activity)
        popup.language_detected.connect(self._on_popup_language)
        popup.text_reselected.connect(self._on_popup_reselected)
        self.popup = popup
        self.hooks.set_popup_hwnd(popup.native_hwnd())
        old_popup.deleteLater()

        self._rebuild_tray_menu()

        old_dialog = self._settings_dialog
        self._settings_dialog = None
        was_visible = old_dialog is not None and old_dialog.isVisible()
        old_pos = old_dialog.pos() if old_dialog is not None else None
        if old_dialog is not None:
            old_dialog.hide()
            old_dialog.deleteLater()
        if was_visible:
            dialog = self._ensure_settings_dialog()
            if old_pos is not None:
                dialog.move(old_pos)
                dialog._placed = True
            dialog.show_dialog()
            if notify:
                dialog.toast(notify, 2000)
        elif notify:
            self._notify_update(notify, 2200)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_settings()

    def _ensure_settings_dialog(self) -> SettingsDialog:
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self)
        return self._settings_dialog

    def open_settings(self) -> None:
        """打开设置窗口（应用没有常驻主界面，所有设置都从托盘进入）。"""
        if self.is_quitting:
            return
        dialog = self._ensure_settings_dialog()
        dialog.show_dialog()

    # ------------------------------------------------------------------ auto update
    def _notify_update(self, text: str, duration: int = 2500) -> None:
        try:
            if self._settings_dialog is not None and self._settings_dialog.isVisible():
                self._settings_dialog.toast(text, duration)
            elif self._tray is not None:
                self._tray.showMessage("Nov", text, brand_icon(), duration)
        except Exception:  # noqa: BLE001
            pass

    def update_status_snapshot(self) -> tuple[str, str, float | None]:
        return self._update_status_kind, self._update_status_text, self._update_status_progress

    def _set_update_status(self, kind: str, text: str, progress: float | None = None) -> None:
        self._update_status_kind = str(kind or "idle")
        self._update_status_text = str(text or "")
        self._update_status_progress = (
            float(progress) if isinstance(progress, (int, float)) and not isinstance(progress, bool) else None
        )
        try:
            self.update_status_changed.emit(
                self._update_status_kind, self._update_status_text, self._update_status_progress
            )
        except Exception:  # noqa: BLE001
            pass

    def _download_progress_text(self, version: str, progress: float | None) -> str:
        if isinstance(progress, (int, float)) and progress >= 0:
            percent = max(0, min(100, int(round(float(progress) * 100))))
            return t("发现新版本 v{version}，正在下载… {percent}%").format(
                version=version, percent=percent
            )
        return t("发现新版本 v{version}，正在后台下载…").format(version=version)

    def _set_ready_status(self, version: str) -> None:
        self._set_update_status("ready", f"{t('发现新版本')} v{version}")

    def check_for_updates(self, manual: bool = False) -> None:
        """检查 GitHub Releases 最新版本；有新版时自动后台下载，下载完成后提示一键更新。"""
        if self.is_quitting:
            return
        if self._ready_release is not None and self._ready_installer is not None:
            if self._ready_installer.is_file():
                if manual:
                    self._update_manual = True
                    self._set_ready_status(self._ready_release.version)
                    QTimer.singleShot(0, self._prompt_install_update)
                return
            self._ready_release = None
            self._ready_installer = None
        if self._update_downloading:
            if manual:
                self._update_manual = True
                version = getattr(self._pending_release, "version", "")
                if version:
                    progress = self._update_status_progress
                    progress_value = progress if isinstance(progress, (int, float)) else 0.0
                    text = self._download_progress_text(version, progress_value)
                    self._set_update_status("downloading", text, progress_value)
                else:
                    text = t("正在检查更新…")
                    self._set_update_status("checking", text)
                self._notify_update(text, 2200)
            return
        if self._update_checking:
            if manual:
                # 复用正在进行中的检查请求，结果返回时按手动检查提示用户
                self._update_manual = True
                self._set_update_status("checking", t("正在检查更新…"))
                self._notify_update(t("正在检查更新…"), 1500)
            return
        if not update_service.is_configured():
            if manual:
                self._set_update_status("error", t("尚未配置更新地址"))
                self._notify_update(t("尚未配置更新地址"), 2200)
            return
        self._update_checking = True
        self._update_manual = bool(manual)
        self._set_update_status("checking", t("正在检查更新…"))
        if manual:
            self._notify_update(t("正在检查更新…"), 1500)

        def work():
            return update_service.check_latest_release()

        def on_ok(release) -> None:
            self._update_checking = False
            if self.is_quitting:
                return
            if not update_service.is_newer(release.version, str(APP_VERSION)):
                self._set_update_status("latest", t("已是最新版本"))
                if self._update_manual:
                    self._notify_update(t("已是最新版本"), 2200)
                return
            self._pending_release = release
            text = self._download_progress_text(release.version, 0.0)
            self._set_update_status("downloading", text, 0.0)
            self._notify_update(text, 3000)
            self._start_update_download(release, manual=self._update_manual)

        def on_err(error) -> None:
            self._update_checking = False
            log.warning("update check failed: %s", error)
            message = t("检查更新失败：{error}").format(error=str(error)[:80])
            self._set_update_status("error", message)
            if self._update_manual:
                self._notify_update(message, 3200)

        self._update_runner.submit(work, on_ok, on_err)

    def _on_update_progress(self, downloaded, total) -> None:
        if self.is_quitting or not self._update_downloading:
            return
        release = self._pending_release
        version = getattr(release, "version", "")
        downloaded_bytes = max(0, int(downloaded or 0))
        total_bytes = int(total or 0)
        if total_bytes <= 0 and release is not None:
            total_bytes = int(getattr(release, "asset_size", 0) or 0)
        if total_bytes > 0:
            progress = max(0.0, min(1.0, downloaded_bytes / float(total_bytes)))
            text = self._download_progress_text(version, progress)
            text = (
                f"{text} · {downloaded_bytes / (1024 * 1024):.1f} / "
                f"{total_bytes / (1024 * 1024):.1f} MB"
            )
        else:
            progress = -1.0
            text = self._download_progress_text(version, -1.0)
            if downloaded_bytes > 0:
                text = f"{text} · {downloaded_bytes / (1024 * 1024):.1f} MB"
        self._set_update_status("downloading", text, progress)
        now = time.monotonic()
        if now - self._last_download_toast_at >= 0.8:
            self._last_download_toast_at = now
            try:
                if self._settings_dialog is not None and self._settings_dialog.isVisible():
                    self._settings_dialog.toast(text, 2000)
            except Exception:  # noqa: BLE001
                pass

    def _start_update_download(self, release, manual: bool = False) -> None:
        if self._update_downloading:
            return
        self._update_downloading = True
        self._update_manual = bool(manual)
        self._last_download_toast_at = time.monotonic()
        work_dir = Path(tempfile.mkdtemp(prefix="NovUpdate_"))
        self._update_temp_dir = work_dir

        def report_progress(downloaded_bytes: int, total_bytes: int) -> None:
            self._update_progress.emit(int(downloaded_bytes), int(total_bytes))

        def work() -> Path:
            return update_service.download_and_extract(release, work_dir, on_progress=report_progress)

        def on_ok(installer) -> None:
            self._update_downloading = False
            if self.is_quitting:
                return
            self._ready_release = release
            self._ready_installer = Path(installer)
            self._set_ready_status(release.version)
            QTimer.singleShot(0, self._prompt_install_update)

        def on_err(error) -> None:
            self._update_downloading = False
            log.warning("update download failed: %s", error)
            message = t("下载更新失败：{error}").format(error=str(error)[:80])
            self._set_update_status("error", message)
            if self._update_manual:
                self._notify_update(message, 3200)
            update_service.cleanup_old_updates(keep=work_dir)

        self._update_runner.submit(work, on_ok, on_err)

    def _prompt_install_update(self) -> None:
        release = self._ready_release
        installer = self._ready_installer
        if release is None or installer is None or self.is_quitting or self._update_prompt_open:
            return
        if not installer.is_file():
            self._ready_release = None
            self._ready_installer = None
            return
        self._update_prompt_open = True
        try:
            self._set_ready_status(release.version)
            parent = (
                self._settings_dialog
                if self._settings_dialog is not None and self._settings_dialog.isVisible()
                else None
            )
            accepted = show_message_dialog(
                parent,
                t("发现新版本"),
                t("新版本 v{version} 已下载完成，是否立即更新并重启 Nov？").format(version=release.version),
                icon="info",
                confirm_text=t("立即更新"),
                cancel_text=t("稍后"),
                danger=False,
                default_confirm=True,
            )
            if accepted:
                self.apply_pending_update()
            else:
                # 保留已下载的安装包，之后可点击“立即更新”再次选择安装
                self._set_ready_status(release.version)
        finally:
            self._update_prompt_open = False

    def apply_pending_update(self) -> None:
        """调用新版安装程序静默覆盖升级并自动重启 Nov。"""
        release = self._ready_release
        installer = self._ready_installer
        if release is None or installer is None:
            return
        if not update_service.can_self_update():
            try:
                QDesktopServices.openUrl(QUrl(release.page_url))
            except Exception:  # noqa: BLE001
                pass
            message = t("已打开发布页面，请手动下载最新版本。")
            self._set_update_status("ready", message)
            self._notify_update(message, 2600)
            return
        message = t("正在安装更新，Nov 将自动重启…")
        self._set_update_status("installing", message)
        self._notify_update(message, 3000)
        try:
            update_service.launch_installer(installer)
        except Exception as exc:  # noqa: BLE001
            log.exception("failed to launch update installer")
            error_message = t("无法启动更新程序：{error}").format(error=str(exc)[:80])
            self._set_update_status("error", error_message)
            self._notify_update(error_message, 3200)
            return
        QTimer.singleShot(350, self.quit)

    # ------------------------------------------------------------------ settings actions
    def update_settings(self, patch: dict) -> dict:
        return self.settings.update(patch)

    def set_theme(self, code: str) -> None:
        """切换界面主题（light / night / warm），设置窗口与划词弹窗同步生效。"""
        code = str(code or DEFAULT_THEME)
        if code == self._theme and self.settings.get("theme") == code:
            return
        self.settings.update({"theme": code})

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.settings.update({"enabled": enabled})
        if not enabled:
            self._capture_generation += 1
            self.popup.dismiss()

    def set_ai_enabled(self, enabled: bool) -> None:
        """托盘快捷开关：AI 增强翻译；未配置接口时自动打开设置窗口。"""
        enabled = bool(enabled)
        self.settings.update({"ai_enabled": enabled})
        if not enabled:
            return
        cfg = self.settings.snapshot()
        if str(cfg.get("ai_base_url") or "").strip() and str(cfg.get("ai_model") or "").strip():
            return
        if self._tray is not None:
            self._tray.showMessage("Nov", t("请先完成 AI 接口配置"), brand_icon(), 3500)
        self.open_settings()

    def _on_tray_autostart(self, checked: bool) -> None:
        ok, error = self.set_autostart(checked)
        self._sync_tray(self.settings.snapshot())
        if not ok and self._tray is not None:
            self._tray.showMessage(
                "Nov",
                t("设置开机自启失败：{error}").format(error=str(error)[:48]),
                brand_icon(),
                4000,
            )

    def set_autostart(self, enabled: bool) -> tuple[bool, str]:
        ok, error = apply_autostart(bool(enabled))
        if ok:
            self.settings.update({"autostart": bool(enabled)})
        return ok, error

    # ------------------------------------------------------------------ refresh / reload
    def reload_data(self) -> None:
        """从磁盘重新读取设置与历史记录，并按最新配置刷新界面。"""
        self.settings.load()
        self.history.load()
        cfg = self.settings.snapshot()
        self._sync_tray(cfg)

        language = canonical_ui_language(cfg.get("ui_language"))
        if language != self._ui_language:
            self._ui_language = set_language(language)
        theme_code = str(cfg.get("theme") or DEFAULT_THEME)
        if theme_code != self._theme:
            self._theme = ui_theme.set_theme(theme_code)
            ui_theme.apply_theme(self.app)
        if not cfg.get("enabled", True):
            self._capture_generation += 1
            self.popup.dismiss()
        if not self._ui_rebuild_pending:
            self._ui_rebuild_pending = True
            QTimer.singleShot(0, lambda: self._rebuild_ui(t("已重新加载数据")))

    def refresh_ui(self) -> None:
        """刷新界面：原地重载最新代码并重建弹窗、设置窗口与托盘菜单，不重启进程。"""
        if self.is_quitting:
            return
        cfg = self.settings.snapshot()
        ui_language = canonical_ui_language(cfg.get("ui_language"))
        theme_code = str(cfg.get("theme") or DEFAULT_THEME)

        failed = _reload_modules_in_place()

        # 配置模块可能新增设置项：用重载后的 SettingsStore 重新读取磁盘配置，
        # 避免旧校验逻辑丢弃新字段（如已保存模型列表），同时保留用户现有设置。
        config_mod = sys.modules.get("nov.config")
        if config_mod is not None and hasattr(config_mod, "SettingsStore"):
            old_settings = self.settings
            try:
                old_settings.changed.disconnect(self._on_settings_changed)
            except Exception:  # noqa: BLE001
                pass
            try:
                new_settings = config_mod.SettingsStore(old_settings.path, self)
            except Exception:  # noqa: BLE001
                log.exception("failed to recreate settings store during refresh")
                new_settings = old_settings
            if new_settings is not old_settings:
                self.settings = new_settings
                self.settings.changed.connect(self._on_settings_changed)
                old_settings.deleteLater()
            self._sync_tray(self.settings.snapshot())

        # reload 后 app 模块里通过 from ... import 绑定的仍是旧对象，这里重新绑定到新对象
        i18n_mod = sys.modules.get("nov.i18n")
        if i18n_mod is not None:
            globals()["t"] = i18n_mod.t
            globals()["set_language"] = i18n_mod.set_language
            globals()["canonical_ui_language"] = i18n_mod.canonical_ui_language
        icons_mod = sys.modules.get("nov.icons")
        if icons_mod is not None:
            globals()["brand_icon"] = icons_mod.brand_icon
        dialog_mod = sys.modules.get("nov.ui.settings_dialog")
        if dialog_mod is not None:
            globals()["SettingsDialog"] = dialog_mod.SettingsDialog
        popup_mod = sys.modules.get("nov.ui.popup")
        if popup_mod is not None:
            globals()["SelectionPopup"] = popup_mod.SelectionPopup
        update_mod = sys.modules.get("nov.services.update")
        if update_mod is not None:
            globals()["update_service"] = update_mod
        translate_mod = sys.modules.get("nov.services.translate")
        if translate_mod is not None and hasattr(translate_mod, "TranslationService"):
            self.translator = translate_mod.TranslationService(self.settings)
        tts_mod = sys.modules.get("nov.services.tts")
        if tts_mod is not None and hasattr(tts_mod, "SpeechService"):
            old_speech = self.speech
            try:
                old_speech.shutdown()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.speech = tts_mod.SpeechService(self.settings, self.settings.path.parent / "tts_cache", self)
            except Exception:  # noqa: BLE001
                log.exception("failed to recreate speech service during refresh")
                self.speech = old_speech

        # 模块重载会把语言与主题重置为默认值，重新应用当前设置
        self._ui_language = set_language(ui_language)
        self._theme = ui_theme.set_theme(theme_code)
        ui_theme.apply_theme(self.app)
        if self._tray is not None:
            try:
                self._tray.setIcon(brand_icon())
            except Exception:  # noqa: BLE001
                pass

        if failed:
            self._notify_update(t("刷新失败，请查看日志"), 2200)
            return

        self._ui_rebuild_pending = False
        self._rebuild_ui(t("界面已刷新"))

    def restart_app(self) -> None:
        """兼容旧调用名：现在直接原地刷新界面，不再重启进程。"""
        self.refresh_ui()

    # ------------------------------------------------------------------ hooks -> capture -> popup
    def _on_global_mouse_down(self, _x: int, _y: int, in_popup: bool) -> None:
        if in_popup:
            return
        # 任何弹窗外的点击都意味着旧弹窗与进行中的捕获作废
        self._capture_generation += 1
        if self.popup.is_showing():
            self.popup.dismiss()

    def _on_escape_pressed(self) -> None:
        self._capture_generation += 1
        if self.popup.is_showing():
            self.popup.dismiss()

    def _on_outside_activity(self) -> None:
        if self.popup.is_showing():
            self._capture_generation += 1
            self.popup.dismiss()

    def _on_drag_selected(self, _x: int, _y: int, foreground_hwnd: int) -> None:
        self._capture_generation += 1
        generation = self._capture_generation
        if not self.settings.get("enabled", True):
            return
        # 在鼠标松开这一瞬间取 Qt 逻辑坐标作为弹窗锚点
        self._pending_anchor = QPoint(QCursor.pos())
        QTimer.singleShot(CAPTURE_DELAY_MS, lambda: self._launch_capture(generation, foreground_hwnd))

    def _launch_capture(self, generation: int, foreground_hwnd: int) -> None:
        if generation != self._capture_generation or self.is_quitting or not self.settings.get("enabled", True):
            return

        def work() -> None:
            try:
                text = capture_selected_text(expected_hwnd=foreground_hwnd, allow_own_process=True)
            except Exception:  # noqa: BLE001
                log.exception("selection capture failed")
                text = None
            self._capture_done.emit(generation, text)

        threading.Thread(target=work, name="nov-capture", daemon=True).start()

    def _on_capture_done(self, generation: int, text: object) -> None:
        if generation != self._capture_generation or self.is_quitting:
            return
        if not self.settings.get("enabled", True):
            return
        anchor = self._pending_anchor if not self._pending_anchor.isNull() else QPoint(QCursor.pos())
        self._show_popup_for_text(str(text or ""), anchor)

    def _show_popup_for_text(self, text: str, anchor: QPoint) -> None:
        clean = str(text or "").strip()
        if not clean:
            return
        self.popup.show_for_selection(clean, anchor)
        if self.popup.is_showing():
            entry_id = self.history.record_selection(clean, self.popup.detected_lang)
            self.popup.set_history_id(entry_id)

    def _on_popup_reselected(self, text: str, pos: QPoint) -> None:
        """在弹窗内框选文字后，用选中的文字再次弹出弹窗。"""
        if self.is_quitting or not self.settings.get("enabled", True):
            return
        self._capture_generation += 1
        self._pending_anchor = QPoint(pos)
        self._show_popup_for_text(text, self._pending_anchor)

    def _on_popup_activity(self, action: str, preview: str) -> None:
        entry_id = self.popup.history_id
        if entry_id:
            self.history.mark_action(entry_id, action, preview)

    def _on_popup_language(self, lang: str) -> None:
        entry_id = self.popup.history_id
        if entry_id:
            self.history.update_lang(entry_id, lang)

    def _on_hook_failed(self, message: str) -> None:
        self.hook_error = message
        if self._tray is not None:
            self._tray.showMessage(t("Nov：划词服务启动失败"), message, brand_icon(), 6000)
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.toast(t("划词服务启动失败：{message}").format(message=message), 4000)
