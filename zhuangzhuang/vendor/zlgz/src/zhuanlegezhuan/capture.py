"""DPI 感知下 PrintWindow 截取微信小程序客户区。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

import cv2
import numpy as np

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

PW_CLIENTONLY = 1
PW_RENDERFULLCONTENT = 2
BI_RGB = 0
DIB_RGB_COLORS = 0
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)

_DPI_READY = False


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


@dataclass(frozen=True)
class WindowShot:
    hwnd: int
    image: np.ndarray
    client_left: int
    client_top: int
    client_width: int
    client_height: int

    def image_to_screen(self, x: int, y: int) -> tuple[int, int]:
        height, width = self.image.shape[:2]
        sx = self.client_left + x * self.client_width / max(1, width)
        sy = self.client_top + y * self.client_height / max(1, height)
        return int(round(sx)), int(round(sy))


def enable_dpi() -> None:
    global _DPI_READY
    if _DPI_READY:
        return
    try:
        user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            user32.SetProcessDPIAware()
    _DPI_READY = True


def find_game_hwnd() -> int:
    enable_dpi()
    hits: list[int] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @proc
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(512)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 512)
        user32.GetClassNameW(hwnd, cls, 256)
        if ("砖了个砖" in title.value or "羊了个羊" in title.value) and cls.value.startswith("Chrome_WidgetWin"):
            hits.append(int(hwnd))
        return True

    user32.EnumWindows(callback, 0)
    if not hits:
        raise RuntimeError("未找到「砖了个砖」/「羊了个羊」的微信小程序窗口")
    return hits[0]


def capture_window(hwnd: int | None = None) -> WindowShot:
    enable_dpi()
    handle = hwnd if hwnd is not None else find_game_hwnd()
    client = wintypes.RECT()
    user32.GetClientRect(handle, ctypes.byref(client))
    width, height = int(client.right), int(client.bottom)
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(handle, ctypes.byref(origin))
    if width <= 0 or height <= 0:
        raise RuntimeError("客户区尺寸无效")

    hdc = user32.GetDC(handle)
    hdc_mem = gdi32.CreateCompatibleDC(hdc)
    hbmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    old = gdi32.SelectObject(hdc_mem, hbmp)
    ok = user32.PrintWindow(handle, hdc_mem, PW_RENDERFULLCONTENT | PW_CLIENTONLY)
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = BI_RGB
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, height, buf, ctypes.byref(info), DIB_RGB_COLORS)
    gdi32.SelectObject(hdc_mem, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(handle, hdc)
    if not ok:
        raise RuntimeError("PrintWindow 失败")
    bgr = np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 4)[:, :, :3].copy()
    gray_unique = len(np.unique(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)))
    if gray_unique < 16:
        raise RuntimeError("截图几乎无内容，窗口可能被最小化或 PrintWindow 未合成")
    return WindowShot(
        hwnd=handle,
        image=bgr,
        client_left=int(origin.x),
        client_top=int(origin.y),
        client_width=width,
        client_height=height,
    )
