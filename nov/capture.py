"""Windows 划词捕获：无损快照剪贴板 → 模拟 Ctrl+C → 读取选中文字 → 还原剪贴板。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
VK_CONTROL = 0x11
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
GA_ROOT = 2

# 无法按 HGLOBAL 直接复制的 GDI 句柄类格式（通常会同时提供 DIB / PNG 等可复制格式）
_GDI_SKIP = {2, 3, 9, 14}

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT

kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.restype = ctypes.c_void_p


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT


class ClipboardError(Exception):
    """无法访问系统剪贴板。"""


def _open_clipboard(retries: int = 60, delay: float = 0.01) -> None:
    for _ in range(max(1, retries)):
        if user32.OpenClipboard(None):
            return
        time.sleep(delay)
    raise ClipboardError("系统剪贴板暂时被其他程序占用")


def _close_clipboard() -> None:
    try:
        user32.CloseClipboard()
    except Exception:
        pass


def _skip_format(fmt: int) -> bool:
    if fmt in _GDI_SKIP:
        return True
    if 0x0080 <= fmt <= 0x008F:  # CF_OWNERDISPLAY / CF_DSP*
        return True
    if 0x0200 <= fmt <= 0x03FF:  # 私有 GDI 句柄格式
        return True
    return False


def snapshot_clipboard() -> list[tuple[int, bytes]]:
    """抓取剪贴板中所有可复制格式的原始字节（最多 64MB）。

    返回空列表表示剪贴板原本为空。读取失败时抛出 ClipboardError。
    """
    _open_clipboard()
    try:
        formats: list[tuple[int, bytes]] = []
        fmt = 0
        total = 0
        while True:
            fmt = int(user32.EnumClipboardFormats(fmt))
            if fmt == 0:
                break
            if _skip_format(fmt):
                continue
            handle = user32.GetClipboardData(fmt)
            if not handle:
                continue
            size = int(kernel32.GlobalSize(handle))
            if size <= 0 or total + size > 64 * 1024 * 1024:
                continue
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                continue
            try:
                data = ctypes.string_at(ptr, size)
            finally:
                kernel32.GlobalUnlock(handle)
            formats.append((fmt, data))
            total += size
        return formats
    finally:
        _close_clipboard()


def _alloc_global(data: bytes) -> int:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        raise MemoryError("GlobalAlloc 失败")
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        raise MemoryError("GlobalLock 失败")
    try:
        if data:
            ctypes.memmove(ptr, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)
    return int(handle)


def restore_clipboard(formats: list[tuple[int, bytes]]) -> None:
    """把 snapshot_clipboard 的结果原样写回剪贴板（自动重试）。"""
    _open_clipboard()
    try:
        user32.EmptyClipboard()
        for fmt, data in formats:
            try:
                handle = _alloc_global(data)
            except Exception:
                continue
            if not user32.SetClipboardData(fmt, handle):
                kernel32.GlobalFree(handle)
    finally:
        _close_clipboard()


def write_clipboard_text(text: str) -> None:
    """写入纯文本到剪贴板（测试 / 内部辅助用）。"""
    formats = [(CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))]
    restore_clipboard(formats)


def read_clipboard_text() -> str | None:
    """读取剪贴板中的 Unicode 文本；剪贴板没有文本时返回 None。"""
    try:
        _open_clipboard(retries=25, delay=0.008)
    except ClipboardError:
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        _close_clipboard()


def _key_input(vk: int, key_up: bool) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki.wVk = vk
    inp.u.ki.wScan = int(user32.MapVirtualKeyW(vk, 0))
    inp.u.ki.dwFlags = KEYEVENTF_KEYUP if key_up else 0
    inp.u.ki.time = 0
    inp.u.ki.dwExtraInfo = 0
    return inp


def send_ctrl_c() -> None:
    """通过 SendInput 向前台窗口发送 Ctrl+C。"""
    inputs = (INPUT * 4)(
        _key_input(VK_CONTROL, False),
        _key_input(VK_C, False),
        _key_input(VK_C, True),
        _key_input(VK_CONTROL, True),
    )
    sent = user32.SendInput(4, inputs, ctypes.sizeof(INPUT))
    if sent != 4:
        raise OSError(f"SendInput 只发送了 {sent}/4 个键盘事件")


def foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0)


def window_pid(hwnd: int) -> int:
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _clean_selected(text: str) -> str:
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    return cleaned.strip()


def capture_selected_text(
    timeout: float = 0.85,
    expected_hwnd: int | None = None,
    *,
    allow_own_process: bool = False,
) -> str | None:
    """捕获当前前台应用中已选中的文字，并还原原有剪贴板内容。

    调用前用户已通过鼠标拖选文字；本函数保存剪贴板、发送 Ctrl+C、读取文字并恢复。
    allow_own_process=True 时允许捕获 Nov 自身界面中的选中文字（仍排除划词弹窗内部）。
    失败或没有选中文字时返回 None。
    """
    if os.name != "nt":
        return None
    fg = foreground_window()
    if expected_hwnd and fg and fg != expected_hwnd:
        # 延迟期间焦点已经切换（例如用户按了 Alt+Tab），放弃本次捕获
        return None
    if not allow_own_process and fg and window_pid(fg) == os.getpid():
        return None

    try:
        snapshot = snapshot_clipboard()
    except Exception:
        return None

    seq0 = int(user32.GetClipboardSequenceNumber())
    try:
        send_ctrl_c()
    except Exception:
        return None

    deadline = time.perf_counter() + timeout
    changed_at: float | None = None
    selected: str | None = None
    while time.perf_counter() < deadline:
        seq = int(user32.GetClipboardSequenceNumber())
        if seq != seq0:
            now = time.perf_counter()
            if changed_at is None:
                changed_at = now
            text = read_clipboard_text()
            if text is not None:
                selected = text
                break
            if now - changed_at > 0.18:
                # 剪贴板已变化但没有文本（例如复制了图片或文件）
                break
        time.sleep(0.012)

    if changed_at is not None or int(user32.GetClipboardSequenceNumber()) != seq0:
        # 无论是否读到文本，只要剪贴板被本次 Ctrl+C 改动过，就还原原内容
        for _ in range(3):
            try:
                restore_clipboard(snapshot)
                break
            except Exception:
                time.sleep(0.03)

    if not selected:
        return None
    cleaned = _clean_selected(selected)
    return cleaned or None
