"""把格子坐标变成操作：紧挨着点两点，其余只拖。"""

from __future__ import annotations

import math
import time
import ctypes
from ctypes import wintypes

from zhuanlegezhuan.board import Move
from zhuanlegezhuan.capture import WindowShot
from zhuanlegezhuan.grid import Grid

user32 = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
SW_RESTORE = 9
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010


def _foreground(hwnd: int) -> None:
    """把游戏窗口提到前台并置顶，避免点击落到盖在上面的窗口。"""
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.01)
    if user32.GetForegroundWindow() == hwnd:
        return
    user32.keybd_event(0x12, 0, 0, 0)          # ALT down
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x12, 0, 2, 0)          # ALT up


def _ensure_foreground(hwnd: int) -> bool:
    if user32.GetForegroundWindow() == hwnd:
        return True
    _foreground(hwnd)
    time.sleep(0.05)
    return user32.GetForegroundWindow() == hwnd


def _adjacent(move: Move) -> bool:
    sr, sc = move.source
    tr, tc = move.target
    return abs(sr - tr) + abs(sc - tc) == 1


def _drag_steps(move: Move) -> int:
    sr, sc = move.source
    tr, tc = move.drag_to
    dist = abs(sr - tr) + abs(sc - tc)
    return max(1, round(4 * math.log2(dist + 1)))


def _drag_xy(x0: int, y0: int, x1: int, y1: int, steps: int) -> None:
    user32.SetCursorPos(x0, y0)
    time.sleep(0.02)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.02)
    for i in range(1, steps + 1):
        x = int(x0 + (x1 - x0) * i / steps)
        y = int(y0 + (y1 - y0) * i / steps)
        user32.SetCursorPos(x, y)
        time.sleep(0.012)
    time.sleep(0.02)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def click_xy(x: int, y: int) -> None:
    user32.SetCursorPos(x, y)
    time.sleep(0.01)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.01)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)



def _to_child(sx: int, sy: int):
    """把屏幕坐标转成实际渲染子窗口的客户区坐标"""
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(sx), int(sy)))
    p = wintypes.POINT(int(sx), int(sy))
    user32.ScreenToClient(hwnd, ctypes.byref(p))
    return hwnd, p.x, p.y


def _post(hwnd: int, msg: int, wparam: int, x: float, y: float) -> None:
    lparam = (int(y) << 16) | (int(x) & 0xFFFF)
    user32.PostMessageW(hwnd, msg, wparam, lparam)


def post_click(shot, x: float, y: float) -> None:
    """按图像坐标投递点击到渲染子窗口，窗口被遮挡也不影响，指针不动。"""
    sx = shot.client_left + x
    sy = shot.client_top + y
    hwnd, cx, cy = _to_child(sx, sy)
    _post(hwnd, 0x0200, 0, cx, cy)
    time.sleep(0.006)
    _post(hwnd, 0x0201, 1, cx, cy)
    time.sleep(0.010)
    _post(hwnd, 0x0202, 0, cx, cy)


def post_drag(shot, x0: float, y0: float, x1: float, y1: float,
              steps: int = 8, hold: float = 0.012, settle: float = 0.12) -> None:
    sx0, sy0 = shot.client_left + x0, shot.client_top + y0
    hwnd, cx0, cy0 = _to_child(sx0, sy0)
    sx1, sy1 = shot.client_left + x1, shot.client_top + y1
    _, cx1, cy1 = _to_child(sx1, sy1)
    _post(hwnd, 0x0200, 0, cx0, cy0)
    time.sleep(0.006)
    _post(hwnd, 0x0201, 1, cx0, cy0)
    time.sleep(hold)
    for i in range(1, steps + 1):
        x = cx0 + (cx1 - cx0) * i / steps
        y = cy0 + (cy1 - cy0) * i / steps
        _post(hwnd, 0x0200, 1, x, y)
        time.sleep(hold)
    _post(hwnd, 0x0202, 0, cx1, cy1)
    time.sleep(settle)


def release_topmost(hwnd: int) -> None:
    try:
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


def click_image(shot, x: float, y: float, wait: float = 0.05) -> None:
    """按图像坐标用真实鼠标点击（先置顶游戏窗口）。"""
    _foreground(shot.hwnd)
    sx, sy = shot.image_to_screen(int(x), int(y))
    click_xy(sx, sy)
    time.sleep(wait)


def _cell_center(grid: Grid, row: int, col: int) -> tuple[int, int]:
    x0, y0, x1, y1 = grid.cell_rect(row, col)
    return (x0 + x1) // 2, (y0 + y1) // 2


def execute_move(
    shot: WindowShot,
    grid: Grid,
    move: Move,
    dry_run: bool = False,
    bring_front: bool = True,
) -> None:
    """用 PostMessage 投递点击/拖拽：窗口被命令行盖住也不影响。"""
    sx, sy = _cell_center(grid, *move.source)
    dest = move.target if _adjacent(move) else move.drag_to
    dx, dy = _cell_center(grid, *dest)
    if dry_run:
        print(f"[dry-run] {move.text} client {sx},{sy} -> {dx},{dy}")
        return
    # 方块交互只认真实鼠标事件，PostMessage 无法触发，这里保持真实输入
    if bring_front:
        _foreground(shot.hwnd)
    if _adjacent(move):
        s_screen = shot.image_to_screen(sx, sy)
        d_screen = shot.image_to_screen(dx, dy)
        click_xy(*s_screen)
        time.sleep(0.03)
        click_xy(*d_screen)
        return
    s_screen = shot.image_to_screen(sx, sy)
    d_screen = shot.image_to_screen(dx, dy)
    _drag_xy(*s_screen, *d_screen, _drag_steps(move))
