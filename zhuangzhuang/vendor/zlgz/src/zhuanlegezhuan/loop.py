"""第一帧识别；整盘 DFS，不成则内存里预谋 16 步并点第一手。"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from zhuanlegezhuan.act import execute_move
from zhuanlegezhuan.board import apply_move
from zhuanlegezhuan.capture import capture_window
from zhuanlegezhuan.grid import BOARD_COLS, BOARD_ROWS
from zhuanlegezhuan.perceive import EMPTY, count_tiles, read_board
from zhuanlegezhuan.solver import lookahead, solve


@dataclass
class PlayResult:
    cleared: bool
    moves: int
    reason: str


def play(
    dry_run: bool = False,
    move_pause: float = 0.10,
    max_moves: int = 200,
    snapshot_dir: Path | None = None,
    depth: int = 16,
    cols: int = BOARD_COLS,
    rows: int = BOARD_ROWS,
) -> PlayResult:
    shot = capture_window()
    board = read_board(shot.image, cols=cols, rows=rows)
    state = board.types.copy()
    remaining = int(np.count_nonzero(state != EMPTY))
    print(
        f"开局剩余 {remaining} 块，棋盘 {board.grid.rows}x{board.grid.cols}",
        flush=True,
    )
    if snapshot_dir is not None:
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(snapshot_dir / "start.png"), shot.image)
    if remaining == 0:
        return PlayResult(True, 0, "棋盘已空")

    def snap(done: int) -> None:
        if snapshot_dir is None:
            return
        frame = capture_window(shot.hwnd)
        cv2.imwrite(str(snapshot_dir / f"step_{done:03d}.png"), frame.image)

    print("整盘 DFS…", flush=True)
    planned = solve(state, max_ms=0, max_nodes=0, beam=48)
    print(
        f"DFS：solved={planned.solved} steps={len(planned.steps)} "
        f"{planned.reason} {planned.elapsed_ms}ms nodes={planned.nodes}",
        flush=True,
    )
    if planned.solved:
        done = 0
        for move in planned.steps:
            print(f"剩余 {int(np.count_nonzero(state != EMPTY))} DFS：{move.text}", flush=True)
            execute_move(shot, board.grid, move, dry_run=dry_run, bring_front=(done == 0))
            try:
                state = apply_move(state, move)
            except ValueError:
                return PlayResult(False, done + 1, "内存推演失败")
            done += 1
            if dry_run:
                return PlayResult(False, done, "dry-run 只走一步")
            time.sleep(move_pause)
            snap(done)
        leftover = int(np.count_nonzero(state != EMPTY))
        time.sleep(0.45)
        live = count_tiles(capture_window(shot.hwnd).image, board.grid)
        if live > 0:
            return PlayResult(False, done, f"内存剩 {leftover}，画面仍剩 {live}")
        return PlayResult(leftover == 0, done, "棋盘已空" if leftover == 0 else f"DFS 走完仍剩 {leftover}")

    print(f"DFS 未完成，改 {depth} 步预谋", flush=True)
    done = 0
    for _ in range(max_moves):
        remaining = int(np.count_nonzero(state != EMPTY))
        if remaining == 0:
            return PlayResult(True, done, "棋盘已空")
        move = lookahead(state, depth=depth)
        if move is None:
            if snapshot_dir is not None:
                cv2.imwrite(str(snapshot_dir / "stuck.png"), shot.image)
            return PlayResult(False, done, "内存棋盘没有可走步")
        print(f"剩余 {remaining} 预谋：{move.text}", flush=True)
        execute_move(shot, board.grid, move, dry_run=dry_run, bring_front=(done == 0))
        try:
            state = apply_move(state, move)
        except ValueError:
            return PlayResult(False, done + 1, "内存推演失败")
        done += 1
        if dry_run:
            return PlayResult(False, done, "dry-run 只走一步")
        time.sleep(move_pause)
        snap(done)

    time.sleep(0.45)
    live = count_tiles(capture_window(shot.hwnd).image, board.grid)
    if live > 0:
        return PlayResult(False, done, f"超过 {max_moves} 步，画面仍剩 {live}")
    return PlayResult(False, done, f"超过 {max_moves} 步仍未清空")


def climb(
    wait_s: float = 30.0,
    cols: int = BOARD_COLS,
    rows: int = BOARD_ROWS,
    stop_path: Path | None = None,
) -> None:
    """一轮 play 结束等 wait_s 秒，再打下一盘，不设层数上限。"""
    from zhuanlegezhuan.embed import warmup
    from zhuanlegezhuan.revive import tap_continue, try_revive

    warmup()
    stop = stop_path or (Path(__file__).resolve().parents[2] / "out" / "climb" / "STOP")
    stop.parent.mkdir(parents=True, exist_ok=True)
    round_id = 0
    while True:
        if stop.exists():
            print("遇到 STOP，结束连爬", flush=True)
            return
        round_id += 1
        print(f"=== 第 {round_id} 轮 ===", flush=True)
        try:
            result = play(snapshot_dir=None, cols=cols, rows=rows)
            print(
                f"结束：cleared={result.cleared} moves={result.moves} {result.reason}",
                flush=True,
            )
            if result.cleared or result.moves == 0:
                tap_continue()
            else:
                try_revive()
        except Exception as exc:
            print(f"本轮异常：{exc}", flush=True)
            try:
                try_revive()
            except Exception:
                pass
        print(f"等待 {wait_s:.0f}s 后下一轮", flush=True)
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if stop.exists():
                print("遇到 STOP，结束连爬", flush=True)
                return
            time.sleep(1.0)
