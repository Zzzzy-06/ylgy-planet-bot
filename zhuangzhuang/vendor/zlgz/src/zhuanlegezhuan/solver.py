"""对当前棋盘搜索一条消到空的步骤序列。"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from zhuanlegezhuan.board import Move, apply_move, enumerate_moves
from zhuanlegezhuan.perceive import EMPTY


@dataclass
class SolveResult:
    solved: bool
    steps: list[Move]
    nodes: int
    reason: str
    elapsed_ms: int


def _key(state: np.ndarray) -> bytes:
    return state.tobytes()


def _odd_types(state: np.ndarray) -> list[int]:
    values = state[state != EMPTY]
    if values.size == 0:
        return []
    unique, counts = np.unique(values, return_counts=True)
    return [int(v) for v, n in zip(unique, counts) if int(n) % 2]


def solve(
    state: np.ndarray,
    max_ms: int = 8000,
    max_nodes: int = 200_000,
    beam: int = 24,
) -> SolveResult:
    odds = _odd_types(state)
    if odds:
        return SolveResult(False, [], 0, f"存在奇数数量类型 {odds}，识别可能有误", 0)
    from zhuanlegezhuan.native_solver import (
        SolverAborted,
        available,
        moves_from_native,
        solve_native,
    )

    if available():
        try:
            got = solve_native(state, max_ms=max_ms, max_nodes=max_nodes, beam=beam)
            if got.get("ok"):
                reason_map = {
                    "solved": "已找到完整解",
                    "timeout": "搜索超时",
                    "nodes": "达到节点上限",
                    "unsolved": "未找到解",
                    "odd": "存在奇数数量类型，识别可能有误",
                }
                reason = reason_map.get(str(got.get("reason")), str(got.get("reason")))
                return SolveResult(
                    bool(got.get("solved")),
                    moves_from_native(got),
                    int(got.get("nodes") or 0),
                    reason,
                    int(got.get("elapsed_ms") or 0),
                )
        except SolverAborted:
            raise
        except Exception:
            pass
    return _solve_py(state, max_ms=max_ms, max_nodes=max_nodes, beam=beam)


def _solve_py(
    state: np.ndarray,
    max_ms: int = 8000,
    max_nodes: int = 200_000,
    beam: int = 24,
) -> SolveResult:
    started = time.perf_counter()
    path: list[Move] = []
    memo: set[bytes] = set()
    nodes = 0
    timed_out = False
    node_limited = False

    def remaining(board: np.ndarray) -> int:
        return int(np.count_nonzero(board != EMPTY))

    def dfs(board: np.ndarray) -> bool:
        nonlocal nodes, timed_out, node_limited
        nodes += 1
        if max_nodes > 0 and nodes >= max_nodes:
            node_limited = True
            return False
        if max_ms > 0 and (time.perf_counter() - started) * 1000 > max_ms:
            timed_out = True
            return False
        if remaining(board) == 0:
            return True
        if remaining(board) % 2:
            return False
        stamp = _key(board)
        if stamp in memo:
            return False
        moves = enumerate_moves(board)
        if not moves:
            memo.add(stamp)
            return False
        if beam and len(moves) > beam:
            moves = moves[:beam]
        for move in moves:
            try:
                nxt = apply_move(board, move)
            except ValueError:
                continue
            path.append(move)
            if dfs(nxt):
                return True
            path.pop()
            if timed_out or node_limited:
                return False
        memo.add(stamp)
        return False

    ok = dfs(state.copy())
    elapsed = int((time.perf_counter() - started) * 1000)
    if ok:
        return SolveResult(True, list(path), nodes, "已找到完整解", elapsed)
    reason = "搜索超时" if timed_out else ("达到节点上限" if node_limited else "未找到解")
    return SolveResult(False, list(path), nodes, reason, elapsed)


def _remaining(board: np.ndarray) -> int:
    return int(np.count_nonzero(board != EMPTY))


def lookahead(
    state: np.ndarray,
    depth: int = 16,
    beam: int = 24,
) -> Move | None:
    """在内存里看 depth 步，返回第一条应执行的着法。"""
    if _remaining(state) == 0:
        return None
    from zhuanlegezhuan.native_solver import available, lookahead_native

    if available():
        try:
            return lookahead_native(state, depth=depth, beam=beam)
        except Exception:
            pass
    # (remaining, -mobility, board, first_move)
    frontier: list[tuple[int, int, np.ndarray, Move | None]] = [
        (_remaining(state), 0, state, None)
    ]
    for _ in range(depth):
        nxt: list[tuple[int, int, np.ndarray, Move | None]] = []
        for rem, _mob, board, first in frontier:
            if rem == 0:
                nxt.append((0, 0, board, first))
                continue
            moves = enumerate_moves(board)
            if not moves:
                nxt.append((rem, 0, board, first))
                continue
            if len(moves) > beam:
                moves = moves[:beam]
            for move in moves:
                try:
                    child = apply_move(board, move)
                except ValueError:
                    continue
                child_rem = _remaining(child)
                first_move = move if first is None else first
                if child_rem == 0:
                    return first_move
                nxt.append((child_rem, 0, child, first_move))
        if not nxt:
            break
        nxt.sort(key=lambda item: (item[0], item[1]))
        frontier = nxt[:beam]
        if frontier[0][0] == 0:
            return frontier[0][3]
    if not frontier or frontier[0][3] is None:
        moves = enumerate_moves(state)
        return moves[0] if moves else None
    return frontier[0][3]
