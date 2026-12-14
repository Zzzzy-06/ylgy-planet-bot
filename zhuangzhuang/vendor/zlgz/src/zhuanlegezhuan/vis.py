"""识别结果可视化。"""

from __future__ import annotations

from collections import defaultdict

import cv2
import numpy as np

from zhuanlegezhuan.perceive import EMPTY, BoardRead


def render_type_rows(
    groups: dict[int, list[np.ndarray]],
    cell: int = 72,
    label_w: int = 88,
) -> np.ndarray:
    """每一行：左侧编号，右侧该编号下全部砖块横拼。"""
    if not groups:
        return np.zeros((cell, label_w, 3), dtype=np.uint8)
    rows = []
    for tile_id in sorted(groups):
        crops = groups[tile_id]
        thumbs = [
            cv2.resize(crop, (cell, cell), interpolation=cv2.INTER_AREA) for crop in crops
        ]
        label = np.full((cell, label_w, 3), 40, np.uint8)
        text = f"{tile_id} x{len(thumbs)}"
        cv2.putText(
            label,
            text,
            (6, cell // 2 + 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        gap = np.full((cell, 4, 3), 255, np.uint8)
        pieces = [label]
        for thumb in thumbs:
            pieces.extend([gap, thumb])
        rows.append(np.hstack(pieces))
    max_w = max(row.shape[1] for row in rows)
    padded = []
    for row in rows:
        if row.shape[1] < max_w:
            pad = np.full((row.shape[0], max_w - row.shape[1], 3), 255, np.uint8)
            row = np.hstack([row, pad])
        padded.append(row)
        padded.append(np.full((3, max_w, 3), 230, np.uint8))
    return np.vstack(padded[:-1])


def render_labeled_board(read: BoardRead, image_bgr: np.ndarray) -> np.ndarray:
    """在每格中心写类型编号。"""
    overlay = image_bgr.copy()
    grid = read.grid
    for row in range(grid.rows):
        for col in range(grid.cols):
            tile_id = int(read.types[row, col])
            x0, y0, x1, y1 = grid.cell_rect(row, col)
            cv2.rectangle(overlay, (x0, y0), (x1, y1), (0, 0, 255), 1)
            if tile_id == EMPTY:
                continue
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            text = str(tile_id)
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
            cv2.putText(
                overlay,
                text,
                (cx - tw // 2, cy + th // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
    return overlay


def groups_from_read(read: BoardRead) -> dict[int, list[np.ndarray]]:
    groups: dict[int, list[np.ndarray]] = defaultdict(list)
    rows, cols = read.types.shape
    for row in range(rows):
        for col in range(cols):
            tile_id = int(read.types[row, col])
            crop = read.crops[row][col]
            if tile_id == EMPTY or crop is None or crop.size == 0:
                continue
            groups[tile_id].append(crop)
    return groups
