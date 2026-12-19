"""Nov · 划词助手 —— 程序入口。"""

from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import time
import traceback

SERVER_NAME = "Nov_SelectionAssistant_v1"
MUTEX_NAME = "Local\\Nov_SelectionAssistant_SingleInstance_v1"


def _instance_names() -> tuple[str, str]:
    """默认使用全局单实例标识；若通过 NOV_DATA_DIR 指定独立数据目录，则使用独立标识。"""
    override = os.environ.get("NOV_DATA_DIR")
    if not override:
        return SERVER_NAME, MUTEX_NAME
    digest = hashlib.md5(os.path.abspath(override).encode("utf-8")).hexdigest()[:8]
    return f"{SERVER_NAME}_{digest}", f"{MUTEX_NAME}_{digest}"


def _acquire_single_instance(mutex_name: str) -> tuple[int, bool]:
    """创建单实例互斥体；返回 (句柄, 是否已有实例在运行)。"""
    if os.name != "nt":
        return 0, False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, mutex_name)
    error = ctypes.get_last_error()
    return int(handle or 0), error == 183  # ERROR_ALREADY_EXISTS


def _configure_logging(data_path: Path) -> None:
    log_dir = data_path / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=[logging.FileHandler(log_dir / "app.log", encoding="utf-8")],
        )
    except Exception:
        logging.basicConfig(level=logging.INFO)


def _install_excepthook(data_path: Path) -> None:
    def hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.getLogger("nov").error("Unhandled exception:\n%s", text)
        try:
            path = data_path / "logs" / "error.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def _wait_for_process_exit(pid: int, timeout_ms: int = 30000) -> None:
    """等待指定进程退出（用于「刷新界面」重启：旧实例释放后再启动新实例）。"""
    if os.name != "nt" or pid <= 0:
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if handle:
        try:
            kernel32.WaitForSingleObject(handle, timeout_ms)
        finally:
            kernel32.CloseHandle(handle)
    else:
        # 旧进程已经退出
        time.sleep(0.4)


def _notify_existing_instance(server_name: str) -> bool:
    from PySide6.QtNetwork import QLocalSocket

    for _ in range(14):
        probe = QLocalSocket()
        probe.connectToServer(server_name)
        if probe.waitForConnected(160):
            probe.write(b"show\n")
            probe.flush()
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
            return True
        time.sleep(0.1)
    return False


def main() -> int:
    options: dict[str, str] = {}
    for arg in sys.argv[1:]:
        if arg.startswith("--") and "=" in arg:
            key, value = arg[2:].split("=", 1)
            options[key] = value

    wait_pid_raw = options.get("wait-pid")
    if wait_pid_raw:
        try:
            _wait_for_process_exit(int(wait_pid_raw))
        except ValueError:
            pass

    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Nov.SelectionAssistant.1")
        except Exception:
            pass

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMessageBox

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setApplicationName("Nov")
    app.setOrganizationName("Nov")
    app.setApplicationDisplayName("Nov")
    app.setQuitOnLastWindowClosed(False)

    server_name, mutex_name = _instance_names()
    mutex_handle, already_running = _acquire_single_instance(mutex_name)
    if already_running:
        # 通知已经运行的实例把主窗口带到前台，然后安静退出
        if not _notify_existing_instance(server_name):
            QMessageBox.information(None, "Nov", "Nov 已经在运行中，请在系统托盘（右下角）找到它。")
        return 0
    _ = mutex_handle  # 生命周期内保持互斥体句柄有效

    from nov import __version__
    from nov.config import data_dir
    from nov.icons import brand_icon
    from nov.ui import theme as ui_theme
    from nov.ui.splash import StartupSplash

    data_path = data_dir()
    _configure_logging(data_path)
    _install_excepthook(data_path)

    minimized = any(flag in sys.argv for flag in ("--autostart", "--minimized"))
    saved_theme = ui_theme.DEFAULT_THEME
    try:
        raw_settings = json.loads((data_path / "settings.json").read_text(encoding="utf-8"))
        if isinstance(raw_settings, dict):
            saved_theme = ui_theme.normalize_theme(raw_settings.get("theme", saved_theme))
    except Exception:  # noqa: BLE001
        pass
    ui_theme.set_theme(saved_theme)
    ui_theme.apply_theme(app)
    app.setWindowIcon(brand_icon())

    position: tuple[int, int] | None = None
    pos_raw = options.get("pos")
    if pos_raw and "," in pos_raw:
        try:
            x_text, y_text = pos_raw.split(",", 1)
            position = (int(x_text), int(y_text))
        except ValueError:
            position = None

    splash: StartupSplash | None = None
    if not minimized:
        splash = StartupSplash(saved_theme, __version__)
        splash.show_centered(position)

    from nov.app import AppController

    try:
        controller = AppController(app)
    except Exception as exc:  # noqa: BLE001
        if splash is not None:
            splash.close_now()
        logging.getLogger("nov").exception("Failed to initialize app")
        QMessageBox.critical(None, "Nov 启动失败", f"启动过程中出现错误：\n{exc}")
        return 1

    server = QLocalServer()
    QLocalServer.removeServer(server_name)
    server.listen(server_name)

    def handle_socket(sock: QLocalSocket) -> None:
        try:
            data = bytes(sock.readAll())
            if b"show" in data:
                controller.show_main()
        finally:
            try:
                sock.disconnectFromServer()
            except Exception:
                pass

    def on_new_connection() -> None:
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            if sock is None:
                continue
            if sock.bytesAvailable() > 0:
                handle_socket(sock)
            else:
                sock.readyRead.connect(lambda s=sock: handle_socket(s))

    server.newConnection.connect(on_new_connection)

    # 「刷新界面」重启后恢复上次所在页面与窗口位置
    page_raw = options.get("page")
    if page_raw is not None:
        try:
            page_count = len(controller.main_window._pages)
            controller.main_window.switch_page(max(0, min(page_count - 1, int(page_raw))))
        except ValueError:
            pass
    if position is not None:
        controller.main_window.move(position[0], position[1])
        controller.main_window._placed = True

    controller.start(minimized=minimized)
    if splash is not None:
        splash.finish()
    try:
        exit_code = app.exec()
    finally:
        if splash is not None:
            splash.close_now()
        controller.cleanup()
        server.close()
    return int(exit_code)


if __name__ == "__main__":
    sys.exit(main())
