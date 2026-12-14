"""通关弹窗、看广告复活。"""

from __future__ import annotations

import time

import cv2

from zhuanlegezhuan.act import _foreground, click_xy
from zhuanlegezhuan.capture import WindowShot, capture_window


def _click_frac(shot: WindowShot, fx: float, fy: float) -> None:
    x = int(shot.image.shape[1] * fx)
    y = int(shot.image.shape[0] * fy)
    sx, sy = shot.image_to_screen(x, y)
    _foreground(shot.hwnd)
    click_xy(sx, sy)


def find_revive_button(image: np.ndarray) -> tuple[int, int] | None:
    """木框内、宽条金色按钮。排除底部灯泡道具。"""
    from zhuanlegezhuan.grid import find_inner_frame

    try:
        x0, y0, x1, y1 = find_inner_frame(image)
    except Exception:
        height, width = image.shape[:2]
        x0, y0, x1, y1 = int(width * 0.08), int(height * 0.18), int(width * 0.92), int(height * 0.78)
    # 只要棋盘下半，不要底栏
    y0 = y0 + (y1 - y0) // 2
    roi = image[y0:y1, x0:x1]
    if roi.size == 0:
        return None
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    gold = cv2.inRange(hsv, (8, 90, 160), (35, 255, 255))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 7))
    gold = cv2.morphologyEx(gold, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(gold, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 0
    for contour in contours:
        mx, my, mw, mh = cv2.boundingRect(contour)
        if mw < 160 or mh < 48 or mh > 160:
            continue
        if mw / max(1, mh) < 2.2:
            continue
        area = mw * mh
        if area > best_area:
            best_area = area
            best = (x0 + mx + mw // 2, y0 + my + mh // 2)
    return best


def try_revive(ad_wait: float = 35.0) -> bool:
    shot = capture_window()
    pos = find_revive_button(shot.image)
    if pos is None:
        return False
    print(f"点复活按钮 {pos}", flush=True)
    sx, sy = shot.image_to_screen(*pos)
    _foreground(shot.hwnd)
    click_xy(sx, sy)
    time.sleep(ad_wait)
    # 广告关闭：右上角常见叉
    for fx, fy in ((0.93, 0.06), (0.88, 0.07), (0.95, 0.04), (0.50, 0.90)):
        _click_frac(shot, fx, fy)
        time.sleep(0.6)
    time.sleep(1.2)
    return True


def tap_continue() -> None:
    """空棋盘/结算后点屏幕中下部，推进下一关。"""
    shot = capture_window()
    _click_frac(shot, 0.50, 0.78)
    time.sleep(0.4)
    _click_frac(shot, 0.50, 0.84)
