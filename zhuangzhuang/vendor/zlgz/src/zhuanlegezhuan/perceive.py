"""从对齐后的格子提取图标特征，并聚类成类型 ID。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np

from zhuanlegezhuan.grid import (
    BOARD_COLS,
    BOARD_ROWS,
    MINT_HSV_HI,
    MINT_HSV_LO,
    Grid,
    detect_grid,
)

EMPTY = -1
CANON = 32
SHIFT = 2
SSIM_JOIN = 0.32


@dataclass(frozen=True)
class TileFeature:
    canon: np.ndarray
    icon_ratio: float


@dataclass
class BoardRead:
    grid: Grid
    types: np.ndarray
    crops: list[list[np.ndarray | None]]


def _icon_mask(bgr: np.ndarray) -> np.ndarray:
    """用格子边框中位色当底，距离足够远的像素视为图标。"""
    border = np.concatenate(
        [
            bgr[0, :],
            bgr[-1, :],
            bgr[:, 0],
            bgr[:, -1],
        ],
        axis=0,
    ).astype(np.float32)
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(bgr.astype(np.float32) - bg, axis=2)
    mask = dist > 28.0
    if int(mask.sum()) < 40:
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        mint = cv2.inRange(hsv, (20, 12, 200), (55, 90, 255))
        mask = mint == 0
    return mask


def _fill_bg(bgr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    filled = bgr.copy()
    filled[~mask] = 255
    return filled


def _elongation(mask: np.ndarray) -> float:
    """图标外接框长宽比。番茄接近 1，辣椒明显更长。"""
    ys, xs = np.where(mask)
    if xs.size < 10:
        return 1.0
    height = int(ys.max() - ys.min() + 1)
    width = int(xs.max() - xs.min() + 1)
    short = max(1, min(height, width))
    return float(max(height, width) / short)


def extract_feature(bgr: np.ndarray) -> TileFeature:
    mask = _icon_mask(bgr)
    filled = _fill_bg(bgr, mask)
    lab = cv2.cvtColor(filled, cv2.COLOR_BGR2LAB)
    canon = cv2.resize(lab, (CANON, CANON), interpolation=cv2.INTER_AREA).astype(np.float32)
    return TileFeature(canon=canon, icon_ratio=float(mask.mean()))


def _mean_ssim(left: np.ndarray, right: np.ndarray, data_range: float = 255.0) -> float:
    """窗口平均 SSIM，在每个通道上算再取平均。"""
    c1 = (0.01 * data_range) ** 2
    c2 = (0.03 * data_range) ** 2
    ksize = 7
    sigma = 1.0
    scores = []
    channels = 1 if left.ndim == 2 else left.shape[2]
    for ch in range(channels):
        x = (left if left.ndim == 2 else left[:, :, ch]).astype(np.float64)
        y = (right if right.ndim == 2 else right[:, :, ch]).astype(np.float64)
        mu_x = cv2.GaussianBlur(x, (ksize, ksize), sigma)
        mu_y = cv2.GaussianBlur(y, (ksize, ksize), sigma)
        mu_x2 = mu_x * mu_x
        mu_y2 = mu_y * mu_y
        mu_xy = mu_x * mu_y
        sigma_x2 = cv2.GaussianBlur(x * x, (ksize, ksize), sigma) - mu_x2
        sigma_y2 = cv2.GaussianBlur(y * y, (ksize, ksize), sigma) - mu_y2
        sigma_xy = cv2.GaussianBlur(x * y, (ksize, ksize), sigma) - mu_xy
        num = (2 * mu_xy + c1) * (2 * sigma_xy + c2)
        den = (mu_x2 + mu_y2 + c1) * (sigma_x2 + sigma_y2 + c2)
        scores.append(float(np.mean(num / (den + 1e-12))))
    return float(np.mean(scores))


def _shift_xy(image: np.ndarray, dx: int, dy: int) -> np.ndarray:
    if dx == 0 and dy == 0:
        return image
    matrix = np.float32([[1, 0, dx], [0, 1, dy]])
    value = 255
    if image.ndim == 3:
        border = (value, value, value)
    else:
        border = value
    return cv2.warpAffine(
        image,
        matrix,
        (image.shape[1], image.shape[0]),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border,
    )


def aligned_ssim(
    left: np.ndarray,
    right: np.ndarray,
    max_shift: int = SHIFT,
) -> float:
    """零位移始终在内；只在中间地带才搜平移，取最高 SSIM。"""
    best = _mean_ssim(left, right)
    # 同类未对齐大约 >0.88，异类大约 <0.60；只在中间地带搜平移。
    if max_shift <= 0 or best >= 0.92 or best <= 0.70:
        return best
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            if dx == 0 and dy == 0:
                continue
            score = _mean_ssim(left, _shift_xy(right, dx, dy))
            if score > best:
                best = score
    return best


def feature_distance(left: TileFeature, right: TileFeature) -> float:
    """1 - 对齐后 SSIM。同类接近 0。"""
    return 1.0 - aligned_ssim(left.canon, right.canon)


def _pairwise(features: list[TileFeature]) -> np.ndarray:
    count = len(features)
    dist = np.zeros((count, count), dtype=np.float64)
    for i in range(count):
        for j in range(i + 1, count):
            value = feature_distance(features[i], features[j])
            dist[i, j] = value
            dist[j, i] = value
    return dist


def _relabel(labels: np.ndarray) -> np.ndarray:
    mapping = {}
    next_id = 0
    out = np.empty_like(labels)
    for index, label in enumerate(labels):
        if label not in mapping:
            mapping[int(label)] = next_id
            next_id += 1
        out[index] = mapping[int(label)]
    return out


def _groups(labels: np.ndarray) -> dict[int, list[int]]:
    grouped: dict[int, list[int]] = defaultdict(list)
    for index, label in enumerate(labels):
        grouped[int(label)].append(index)
    return grouped


def cluster_features(
    features: list[TileFeature],
    join_threshold: float = SSIM_JOIN,
    linkage: str = "average",
) -> np.ndarray:
    """层次聚类（简化版）：距离低于阈值即合并，不依赖 sklearn。"""
    n = len(features)
    if n == 0:
        return np.zeros((0,), dtype=np.int32)
    if n == 1:
        return np.array([0], dtype=np.int32)
    dist = _pairwise(features)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if dist[i, j] < join_threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    labels = np.empty(n, dtype=np.int32)
    mapping: dict[int, int] = {}
    for i in range(n):
        root = find(i)
        if root not in mapping:
            mapping[root] = len(mapping)
        labels[i] = mapping[root]
    return _relabel(labels)


def _strip_select_glow(bgr: np.ndarray) -> np.ndarray:
    """点中后的浅黄高光当成底，避免同一图标被拆成两类。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    glow = cv2.inRange(hsv, (12, 15, 185), (45, 140, 255))
    if float(glow.mean()) / 255.0 < 0.08:
        return bgr
    border = np.concatenate([bgr[0, :], bgr[-1, :], bgr[:, 0], bgr[:, -1]], axis=0)
    fill = np.median(border, axis=0).astype(np.uint8)
    out = bgr.copy()
    out[glow > 0] = fill
    return out


def _crop_cell(image_bgr: np.ndarray, grid: Grid, row: int, col: int) -> np.ndarray:
    x0, y0, x1, y1 = grid.cell_rect(row, col)
    pad_x = max(2, int((x1 - x0) * 0.10))
    pad_y = max(2, int((y1 - y0) * 0.10))
    return _strip_select_glow(image_bgr[y0 + pad_y : y1 - pad_y, x0 + pad_x : x1 - pad_x])


def cell_is_tile(crop: np.ndarray) -> bool:
    """薄荷底是砖；被点中发黄/发白时薄荷会掉，仍按图标算占用。"""
    if crop.size == 0:
        return False
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    mint_frac = float(cv2.inRange(hsv, MINT_HSV_LO, MINT_HSV_HI).mean()) / 255.0
    feat = extract_feature(crop)
    if feat.icon_ratio < 0.04:
        return False
    if mint_frac >= 0.12:
        return True
    glow = float(cv2.inRange(hsv, (8, 20, 170), (50, 255, 255)).mean()) / 255.0
    white = float(cv2.inRange(hsv, (0, 0, 200), (180, 40, 255)).mean()) / 255.0
    return (glow + white) >= 0.18 and feat.icon_ratio >= 0.08


def count_tiles(image_bgr: np.ndarray, grid: Grid) -> int:
    total = 0
    for row in range(grid.rows):
        for col in range(grid.cols):
            if cell_is_tile(_crop_cell(image_bgr, grid, row, col)):
                total += 1
    return total


def read_board(
    image_bgr: np.ndarray,
    grid: Grid | None = None,
    cols: int = BOARD_COLS,
    rows: int = BOARD_ROWS,
) -> BoardRead:
    if grid is None:
        grid = detect_grid(image_bgr, cols=cols, rows=rows)
    features: list[TileFeature] = []
    coords: list[tuple[int, int]] = []
    crops: list[list[np.ndarray | None]] = [
        [None for _ in range(grid.cols)] for _ in range(grid.rows)
    ]
    empties: list[tuple[int, int]] = []
    for row in range(grid.rows):
        for col in range(grid.cols):
            crop = _crop_cell(image_bgr, grid, row, col)
            crops[row][col] = crop
            if not cell_is_tile(crop):
                empties.append((row, col))
                continue
            features.append(extract_feature(crop))
            coords.append((row, col))
    from zhuanlegezhuan.embed import cluster_vectors, embed_crops

    valid_crops = [crops[row][col] for row, col in coords]
    labels = cluster_vectors(embed_crops(valid_crops))
    types = np.full((grid.rows, grid.cols), EMPTY, dtype=np.int32)
    for (row, col), label in zip(coords, labels):
        types[row, col] = int(label)
    return BoardRead(grid=grid, types=types, crops=crops)
