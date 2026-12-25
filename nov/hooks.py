"""全局鼠标 / 键盘低级钩子：感知拖选结束、外部点击与 Esc 键。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import threading

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207
WM_MOUSEWHEEL = 0x020A
WM_XBUTTONDOWN = 0x020B
WM_QUIT = 0x0012

VK_ESCAPE = 0x1B
GA_ROOT = 2
DRAG_THRESHOLD = 6

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


def _window_pid(hwnd: int) -> int:
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


class GlobalHookThread(QThread):
    """独立线程运行低级钩子（带消息循环，保证回调及时响应）。

    信号坐标均为物理屏幕像素。
    """

    mouse_down = Signal(int, int, bool)  # x, y, 是否点在弹窗内
    drag_selected = Signal(int, int, int)  # 松开位置 x, y, 当时的前台窗口句柄
    escape_pressed = Signal()
    outside_activity = Signal()
    hook_failed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._popup_root = 0
        self._lock = threading.Lock()
        self._thread_id = 0
        self._own_pid = os.getpid()
        self._down: tuple[int, int, int, bool] | None = None  # x, y, pid, in_popup
        self._dragging = False
        self._mouse_hook = None
        self._kbd_hook = None
        self._mouse_proc_ref = None
        self._kbd_proc_ref = None

    # ------------------------------------------------------------------ setup
    def set_popup_hwnd(self, hwnd: int) -> None:
        root = 0
        if hwnd:
            root = int(user32.GetAncestor(int(hwnd), GA_ROOT) or hwnd)
        with self._lock:
            self._popup_root = root

    def _is_popup_root(self, root: int) -> bool:
        with self._lock:
            popup = self._popup_root
        return bool(popup) and root == popup

    def _root_window_at(self, x: int, y: int) -> int:
        hwnd = int(user32.WindowFromPoint(wintypes.POINT(x, y)) or 0)
        if not hwnd:
            return 0
        return int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)

    # ------------------------------------------------------------------ message loop
    def run(self) -> None:  # noqa: C901 - 钩子回调需要集中处理消息
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._mouse_proc_ref = HOOKPROC(self._mouse_proc)
        self._kbd_proc_ref = HOOKPROC(self._kbd_proc)
        hmod = kernel32.GetModuleHandleW(None)
        self._mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc_ref, hmod, 0)
        if not self._mouse_hook:
            err = ctypes.get_last_error()
            log.error("SetWindowsHookEx(WH_MOUSE_LL) failed: %s", err)
            self.hook_failed.emit(f"鼠标钩子安装失败（错误码 {err}）")
            self._thread_id = 0
            return
        self._kbd_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kbd_proc_ref, hmod, 0)
        if not self._kbd_hook:
            log.warning("SetWindowsHookEx(WH_KEYBOARD_LL) failed: %s", ctypes.get_last_error())

        msg = wintypes.MSG()
        try:
            while True:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret == 0 or ret == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._mouse_hook:
                user32.UnhookWindowsHookEx(self._mouse_hook)
                self._mouse_hook = None
            if self._kbd_hook:
                user32.UnhookWindowsHookEx(self._kbd_hook)
                self._kbd_hook = None
            self._thread_id = 0

    def stop_hook(self) -> None:
        with self._lock:
            tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)

    # ------------------------------------------------------------------ callbacks
    def _mouse_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code == 0:
            try:
                info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                x, y = int(info.pt.x), int(info.pt.y)
                msg = int(w_param)
                if msg == WM_LBUTTONDOWN:
                    self._handle_left_down(x, y)
                elif msg == WM_MOUSEMOVE:
                    self._handle_move(x, y)
                elif msg == WM_LBUTTONUP:
                    self._handle_left_up(x, y)
                elif msg in (WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN):
                    root = self._root_window_at(x, y)
                    self.mouse_down.emit(x, y, self._is_popup_root(root))
                elif msg == WM_MOUSEWHEEL:
                    root = self._root_window_at(x, y)
                    if not self._is_popup_root(root):
                        self.outside_activity.emit()
            except Exception:
                log.exception("mouse hook callback error")
        return int(user32.CallNextHookEx(None, n_code, w_param, l_param))

    def _kbd_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code == 0:
            try:
                info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if int(w_param) in (WM_KEYDOWN, WM_SYSKEYDOWN) and int(info.vkCode) == VK_ESCAPE:
                    self.escape_pressed.emit()
            except Exception:
                log.exception("keyboard hook callback error")
        return int(user32.CallNextHookEx(None, n_code, w_param, l_param))

    def _handle_left_down(self, x: int, y: int) -> None:
        root = self._root_window_at(x, y)
        in_popup = self._is_popup_root(root)
        pid = _window_pid(root)
        self._down = (x, y, pid, in_popup)
        self._dragging = False
        self.mouse_down.emit(x, y, in_popup)

    def _handle_move(self, x: int, y: int) -> None:
        down = self._down
        if down is None or self._dragging:
            return
        if abs(x - down[0]) >= DRAG_THRESHOLD or abs(y - down[1]) >= DRAG_THRESHOLD:
            self._dragging = True

    def _handle_left_up(self, x: int, y: int) -> None:
        down = self._down
        dragging = self._dragging
        self._down = None
        self._dragging = False
        if down is None:
            return
        down_x, down_y, _down_pid, in_popup = down
        moved_far = abs(x - down_x) >= DRAG_THRESHOLD or abs(y - down_y) >= DRAG_THRESHOLD
        if not (dragging or moved_far):
            return
        if in_popup:
            return
        fg = int(user32.GetForegroundWindow() or 0)
        if not fg:
            return
        # 在 Nov 自身窗口（设置窗口 / 划词弹窗）内框选文字时触发捕获；划词弹窗内部的框选由弹窗自身处理
        self.drag_selected.emit(x, y, fg)
