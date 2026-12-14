"""棋盘规则：同行或同列、空格透明；朝某方向推时，该方向相连的砖一起移动。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from zhuanlegezhuan.perceive import EMPTY

DIRS = (
    (-1, 0, "上", "U"),
    (1, 0, "下", "D"),
    (0, -1, "左", "L"),
    (0, 1, "右", "R"),
)


@dataclass(frozen=True)
class Move:
    tile_id: int
    source: tuple[int, int]
    target: tuple[int, int]
    landing: tuple[int, int]
    dr: int
    dc: int
    shift: int
    text: str

    @property
    def dir_name(self) -> str:
        for dr, dc, name, _key in DIRS:
            if dr == self.dr and dc == self.dc:
                return name
        return "?"

    @property
    def drag_to(self) -> tuple[int, int]:
        """屏幕只拖不点：紧挨或已通视拖到对方格，否则拖到落点。"""
        if self.shift == 0:
            return self.target
        return self.landing


def _inside(row: int, col: int, rows: int, cols: int) -> bool:
    return 0 <= row < rows and 0 <= col < cols


def _find_end(state: np.ndarray, row: int, col: int, dr: int, dc: int) -> tuple[int, int]:
    """该方向上连续砖的最外一格。"""
    rows, cols = state.shape
    cr, cc = row, col
    while True:
        nr, nc = cr + dr, cc + dc
        if not _inside(nr, nc, rows, cols) or int(state[nr, nc]) == EMPTY:
            return cr, cc
        cr, cc = nr, nc


def shift_capacity(state: np.ndarray, row: int, col: int, dr: int, dc: int) -> int:
    """最外一格前面的连续空格数。整串可以一起推进这么多格。"""
    rows, cols = state.shape
    cr, cc = _find_end(state, row, col, dr, dc)
    dist = 0
    while True:
        nr, nc = cr + dr, cc + dc
        if not _inside(nr, nc, rows, cols) or int(state[nr, nc]) != EMPTY:
            return dist
        dist += 1
        cr, cc = nr, nc


def _find_same(
    state: np.ndarray,
    source: tuple[int, int],
    cand: tuple[int, int],
    tile_id: int,
) -> tuple[int, int] | None:
    rows, cols = state.shape
    sr, sc = source
    for dr, dc, _name, _key in DIRS:
        row, col = cand[0] + dr, cand[1] + dc
        while _inside(row, col, rows, cols):
            if row == sr and col == sc:
                break
            value = int(state[row, col])
            if value == EMPTY:
                row += dr
                col += dc
                continue
            if value == tile_id:
                return row, col
            break
    return None


def _on_ray(source: tuple[int, int], target: tuple[int, int], dr: int, dc: int) -> bool:
    if dr != 0:
        return source[1] == target[1] and (target[0] - source[0]) * dr > 0
    return source[0] == target[0] and (target[1] - source[1]) * dc > 0


def _blocked_by_ray(
    state: np.ndarray, source: tuple[int, int], target: tuple[int, int], dr: int, dc: int
) -> bool:
    if not _on_ray(source, target, dr, dc):
        return False
    rows, cols = state.shape
    row, col = source[0] + dr, source[1] + dc
    while _inside(row, col, rows, cols):
        if (row, col) == target:
            return False
        if int(state[row, col]) != EMPTY:
            return True
        row += dr
        col += dc
    return False


def apply_move(state: np.ndarray, move: Move) -> np.ndarray:
    """先消掉这一对，再把该方向剩余相连的砖整体平移 shift 格。"""
    next_state = state.copy()
    sr, sc = move.source
    tr, tc = move.target
    next_state[sr, sc] = EMPTY
    next_state[tr, tc] = EMPTY
    if move.shift <= 0:
        return next_state
    end_r, end_c = _find_end(next_state, sr, sc, move.dr, move.dc)
    cells: list[tuple[int, int]] = []
    cr, cc = end_r, end_c
    while (cr, cc) != (sr, sc):
        cells.append((cr, cc))
        cr -= move.dr
        cc -= move.dc
    rows, cols = next_state.shape
    for row, col in cells:
        nr, nc = row + move.dr * move.shift, col + move.dc * move.shift
        if not _inside(nr, nc, rows, cols):
            raise ValueError("推动后越界")
        next_state[nr, nc] = next_state[row, col]
        next_state[row, col] = EMPTY
    return next_state


def enumerate_moves(state: np.ndarray) -> list[Move]:
    rows, cols = state.shape
    moves: list[Move] = []
    seen: set[str] = set()
    counts: dict[int, int] = {}
    for value in state.ravel():
        vid = int(value)
        if vid == EMPTY:
            continue
        counts[vid] = counts.get(vid, 0) + 1

    for row in range(rows):
        for col in range(cols):
            tile_id = int(state[row, col])
            if tile_id == EMPTY:
                continue
            source = (row, col)
            for dr, dc, name, key in DIRS:
                max_shift = shift_capacity(state, row, col, dr, dc)
                for shift in range(0, max_shift + 1):
                    landing = (row + dr * shift, col + dc * shift)
                    target = _find_same(state, source, landing, tile_id)
                    if target is None or target == source:
                        continue
                    if _blocked_by_ray(state, source, target, dr, dc):
                        continue
                    if shift == 0:
                        a, b = sorted((source, target))
                        stamp = f"Z:{a}:{b}"
                    else:
                        stamp = f"{source}:{target}:{key}:{shift}"
                    if stamp in seen:
                        continue
                    seen.add(stamp)
                    text = (
                        f"直接消除 {source} 与 {target}"
                        if shift == 0
                        else f"把 {source} 向{name}推 {shift} 格，消除 {target}"
                    )
                    moves.append(
                        Move(
                            tile_id=tile_id,
                            source=source,
                            target=target,
                            landing=landing,
                            dr=dr,
                            dc=dc,
                            shift=shift,
                            text=text,
                        )
                    )
    remaining = lambda move: counts.get(move.tile_id, 0)
    dist = lambda move: abs(move.source[0] - move.target[0]) + abs(
        move.source[1] - move.target[1]
    )
    moves.sort(key=lambda move: (move.shift, remaining(move), dist(move)))
    return moves
