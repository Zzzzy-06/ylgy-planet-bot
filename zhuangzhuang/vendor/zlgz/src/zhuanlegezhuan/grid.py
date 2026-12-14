"""棋盘网格：定木框内边界，再按给定行列均分画线。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

MINT_HSV_LO = (20, 12, 200)
MINT_HSV_HI = (55, 90, 255)
WOOD_HSV_LO = (8, 170, 80)
WOOD_HSV_HI = (28, 255, 220)

BOARD_COLS = 10
BOARD_ROWS = 14


@dataclass(frozen=True)
class Grid:
    """像素坐标均相对整张客户区截图。"""

    x0: int
    y0: int
    x1: int
    y1: int
    xs: tuple[int, ...]
    ys: tuple[int, ...]

    @property
    def rows(self) -> int:
        return max(0, len(self.ys) - 1)

    @property
    def cols(self) -> int:
        return max(0, len(self.xs) - 1)

    def cell_rect(self, row: int, col: int) -> tuple[int, int, int, int]:
        """返回 (x0, y0, x1, y1)，左右/上下边界落在分割线中心。"""
        return self.xs[col], self.ys[row], self.xs[col + 1], self.ys[row + 1]


def _wood_mask(image_bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, WOOD_HSV_LO, WOOD_HSV_HI)


def find_outer_frame(image_bgr: np.ndarray) -> tuple[int, int, int, int]:
    """高饱和棕色连通块：木框加棋盘泥地，不含上方天空。"""
    wood = _wood_mask(image_bgr)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    wood = cv2.morphologyEx(wood, cv2.MORPH_CLOSE, kernel, iterations=1)
    contours, _ = cv2.findContours(wood, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError("未找到木色棋盘外框")
    contour = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(contour)
    area = image_bgr.shape[0] * image_bgr.shape[1]
    if w * h < area * 0.20:
        raise ValueError("木色连通块过小，不像棋盘外框")
    return x, y, x + w - 1, y + h - 1


def find_inner_frame(image_bgr: np.ndarray) -> tuple[int, int, int, int]:
    """外框亮木面之后、薄荷格或泥地开始处，才是内边界。"""
    x0, y0, x1, y1 = find_outer_frame(image_bgr)
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    mint = cv2.inRange(hsv, MINT_HSV_LO, MINT_HSV_HI)
    wood = _wood_mask(image_bgr)

    def is_playfield(y: int, x: int) -> bool:
        if mint[y, x]:
            return True
        value = int(hsv[y, x, 2])
        return bool(wood[y, x] and 140 <= value <= 165)

    def inward(side: str) -> int:
        hits: list[int] = []
        if side in ("L", "R"):
            span = range(y0 + (y1 - y0) // 8, y1 - (y1 - y0) // 8, 3)
            run = range(x0, x1 + 1) if side == "L" else range(x1, x0 - 1, -1)
            for y in span:
                seen_face = False
                for x in run:
                    if wood[y, x] and int(hsv[y, x, 2]) >= 180:
                        seen_face = True
                        continue
                    if seen_face and is_playfield(y, x):
                        hits.append(x)
                        break
        else:
            span = range(x0 + (x1 - x0) // 8, x1 - (x1 - x0) // 8, 3)
            run = range(y0, y1 + 1) if side == "T" else range(y1, y0 - 1, -1)
            for x in span:
                seen_face = False
                for y in run:
                    if wood[y, x] and int(hsv[y, x, 2]) >= 180:
                        seen_face = True
                        continue
                    if seen_face and is_playfield(y, x):
                        hits.append(y)
                        break
        if not hits:
            return {"L": x0, "R": x1, "T": y0, "B": y1}[side]
        return int(np.median(hits))

    left, right, top, bottom = inward("L"), inward("R"), inward("T"), inward("B")
    if right - left < 80 or bottom - top < 80:
        raise ValueError("内边界过小")
    return left, top, right, bottom


def _uniform_lines(start: int, end: int, count: int) -> tuple[int, ...]:
    return tuple(int(round(start + i * (end - start) / count)) for i in range(count + 1))


def detect_grid(
    image_bgr: np.ndarray,
    cols: int = BOARD_COLS,
    rows: int = BOARD_ROWS,
) -> Grid:
    x0, y0, x1, y1 = find_inner_frame(image_bgr)
    xs = _uniform_lines(x0, x1, cols)
    ys = _uniform_lines(y0, y1, rows)
    return Grid(x0=x0, y0=y0, x1=x1, y1=y1, xs=xs, ys=ys)
