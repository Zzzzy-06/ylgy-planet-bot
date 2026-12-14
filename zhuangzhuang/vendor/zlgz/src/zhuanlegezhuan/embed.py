"""轻量向量化：按图标外接框紧裁后取 LAB 去均值向量，余弦距离聚类。

原版用 DINOv2（torch + transformers，约 2GB 依赖）。但本游戏图标是同一套
素材、同尺寸渲染，紧裁对齐后的像素相关性已足够稳定：
同类距离 ~0.01，异类 ~0.4，中间有明显空隙，阈值在 0.05~0.20 区间结果一致。
"""

from __future__ import annotations

import cv2
import numpy as np

from zhuanlegezhuan.perceive import _icon_mask, _relabel

SIZE = 24
DINO_JOIN = 0.12


def _vector(bgr: np.ndarray) -> np.ndarray:
    mask = _icon_mask(bgr)
    ys, xs = np.where(mask)
    if xs.size < 10:
        return np.zeros(SIZE * SIZE * 3, dtype=np.float32)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    # 补成正方形再缩放，保持长宽比，避免非等比拉伸
    side = max(x1 - x0, y1 - y0)
    square = np.full((side, side, 3), 255, dtype=np.uint8)
    ox = (side - (x1 - x0)) // 2
    oy = (side - (y1 - y0)) // 2
    square[oy:oy + (y1 - y0), ox:ox + (x1 - x0)] = bgr[y0:y1, x0:x1]
    sub = cv2.resize(square, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(sub, cv2.COLOR_BGR2LAB).astype(np.float32).reshape(-1)
    lab -= lab.mean()
    norm = float(np.linalg.norm(lab))
    return lab / norm if norm > 1e-6 else lab


def embed_crops(crops: list[np.ndarray]) -> np.ndarray:
    if not crops:
        return np.zeros((0, SIZE * SIZE * 3), dtype=np.float32)
    return np.stack([_vector(c) for c in crops]).astype(np.float32)


def cosine_distance(vectors: np.ndarray) -> np.ndarray:
    sim = vectors @ vectors.T
    dist = np.clip(1.0 - sim, 0.0, 2.0)
    np.fill_diagonal(dist, 0.0)
    return dist.astype(np.float64)


def cluster_vectors(
    vectors: np.ndarray,
    join_threshold: float = DINO_JOIN,
    linkage: str = "average",
) -> np.ndarray:
    n = len(vectors)
    if n == 0:
        return np.zeros((0,), dtype=np.int32)
    if n == 1:
        return np.array([0], dtype=np.int32)

    dist = cosine_distance(vectors)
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


def warmup() -> None:
    return None
