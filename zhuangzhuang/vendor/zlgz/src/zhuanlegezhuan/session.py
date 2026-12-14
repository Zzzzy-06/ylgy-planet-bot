"""可暂停：捕捉规划与按计划拖动。"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from zhuanlegezhuan.act import execute_move
from zhuanlegezhuan.board import Move, apply_move
from zhuanlegezhuan.capture import WindowShot, capture_window
from zhuanlegezhuan.grid import BOARD_COLS, BOARD_ROWS
from zhuanlegezhuan.perceive import EMPTY, BoardRead, read_board
from zhuanlegezhuan.solver import lookahead, solve

EventFn = Callable[[dict], None]


@dataclass
class Session:
    cols: int = BOARD_COLS
    rows: int = BOARD_ROWS
    move_pause: float = 0.10
    depth: int = 16
    snapshot_dir: Path | None = None
    on_event: EventFn | None = None

    shot: WindowShot | None = None
    board: BoardRead | None = None
    state: np.ndarray | None = None
    steps: list[Move] = field(default_factory=list)
    solved: bool = False
    reason: str = ""
    done: int = 0
    total: int = 0
    playing: bool = False
    planning: bool = False
    paused: bool = False

    _pause: threading.Event = field(default_factory=threading.Event)
    _stop: threading.Event = field(default_factory=threading.Event)
    _cancel: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def emit(self, **payload: object) -> None:
        if self.on_event is not None:
            self.on_event(payload)

    def pause(self) -> None:
        self._pause.set()
        self.paused = True
        self.emit(kind="status", text="暂停：这手结束后停下")

    def continue_play(self) -> None:
        if self.planning:
            self.emit(kind="status", text="还在规划，等一下")
            return
        if self.board is None or self.state is None:
            self.emit(kind="status", text="先捕捉并规划")
            return
        leftover = int(np.count_nonzero(self.state != EMPTY))
        if leftover == 0:
            self.emit(kind="status", text="棋盘已空")
            return
        self._stop.clear()
        self._pause.clear()
        self.paused = False
        with self._lock:
            if self.playing:
                self.emit(kind="status", text="继续")
                return
            self.playing = True
        threading.Thread(target=self._run, daemon=True).start()

    def cancel_plan(self) -> None:
        if not self.planning:
            return
        self._cancel.set()
        from zhuanlegezhuan.native_solver import abort

        abort()
        self.emit(kind="status", text="正在停止规划…")

    def capture_and_plan(self) -> None:
        with self._lock:
            if self.planning:
                return
            self.planning = True
        self._stop.set()
        self._pause.clear()
        self._cancel.clear()
        self.paused = False
        threading.Thread(target=self._capture_and_plan, daemon=True).start()

    def _wait_gate(self) -> bool:
        while self._pause.is_set() and not self._stop.is_set():
            time.sleep(0.05)
        return not self._stop.is_set()

    def _sleep_pause(self, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self._stop.is_set():
                return False
            if self._pause.is_set():
                if not self._wait_gate():
                    return False
            time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
        return not self._stop.is_set()

    def _snap(self, done: int) -> None:
        if self.snapshot_dir is None or self.shot is None:
            return
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        frame = capture_window(self.shot.hwnd)
        cv2.imwrite(str(self.snapshot_dir / f"step_{done:03d}.png"), frame.image)

    def _capture_and_plan(self) -> None:
        self._stop.set()
        self._pause.clear()
        deadline = time.monotonic() + 8.0
        while self.playing and time.monotonic() < deadline:
            time.sleep(0.05)
        self._stop.clear()
        try:
            self.emit(kind="planning", text="捕捉窗口…")
            shot = capture_window()
            board = read_board(shot.image, cols=self.cols, rows=self.rows)
            state = board.types.copy()
            remaining = int(np.count_nonzero(state != EMPTY))
            if self._cancel.is_set():
                self.emit(kind="cancelled", text="规划已停止")
                return
            if self.snapshot_dir is not None:
                self.snapshot_dir.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(self.snapshot_dir / "start.png"), shot.image)
            if remaining == 0:
                self.shot = shot
                self.board = board
                self.state = state
                self.steps = []
                self.solved = True
                self.reason = "棋盘已空"
                self.done = 0
                self.total = 0
                self.emit(
                    kind="planned",
                    remaining=0,
                    total=0,
                    done=0,
                    solved=True,
                    text="棋盘已空",
                )
                return
            self.emit(kind="planning", text=f"开局 {remaining} 块，整盘 DFS…")
            from zhuanlegezhuan.native_solver import SolverAborted

            try:
                planned = solve(state, max_ms=0, max_nodes=0, beam=48)
            except SolverAborted:
                self.emit(kind="cancelled", text="规划已停止")
                return
            if self._cancel.is_set():
                self.emit(kind="cancelled", text="规划已停止")
                return
            self.shot = shot
            self.board = board
            self.state = state
            self.steps = list(planned.steps)
            self.solved = bool(planned.solved)
            self.reason = planned.reason
            self.done = 0
            if planned.solved:
                self.total = len(self.steps)
                text = (
                    f"剩余 {remaining} 块，DFS {self.total} 步"
                    f"（{planned.elapsed_ms}ms）"
                )
            else:
                self.total = max(1, remaining // 2)
                text = (
                    f"剩余 {remaining} 块，DFS 未完成：{planned.reason}。"
                    f"继续将用 {self.depth} 步预谋"
                )
            self.emit(
                kind="planned",
                remaining=remaining,
                total=self.total,
                done=0,
                solved=self.solved,
                text=text,
            )
        except Exception as exc:
            self.emit(kind="error", text=f"规划失败：{exc}")
        finally:
            with self._lock:
                self.planning = False

    def _run(self) -> None:
        try:
            self.emit(kind="status", text="开始执行")
            if self.solved and self.steps:
                ok = self._run_steps(self.steps[self.done :])
            else:
                ok = self._run_lookahead()
            if not ok:
                if self._stop.is_set() and not self.paused:
                    self.emit(kind="status", text="已停下")
                return
            leftover = int(np.count_nonzero(self.state != EMPTY)) if self.state is not None else 0
            if leftover == 0:
                self.emit(
                    kind="done",
                    remaining=0,
                    done=self.done,
                    total=max(self.total, self.done),
                    text=f"棋盘已空，走了 {self.done} 步",
                )
            else:
                self.emit(
                    kind="status",
                    remaining=leftover,
                    done=self.done,
                    total=self.total,
                    text=f"停住，还剩 {leftover} 块",
                )
        except Exception as exc:
            self.emit(kind="error", text=f"执行失败：{exc}")
        finally:
            with self._lock:
                self.playing = False

    def _do_move(self, move: Move, remaining: int, label: str) -> bool:
        if not self._wait_gate():
            return False
        assert self.shot is not None and self.board is not None and self.state is not None
        self.emit(
            kind="progress",
            remaining=remaining,
            done=self.done,
            total=max(self.total, self.done + 1),
            text=f"剩余 {remaining} {label}：{move.text}",
        )
        execute_move(
            self.shot,
            self.board.grid,
            move,
            dry_run=False,
            bring_front=(self.done == 0),
        )
        self.state = apply_move(self.state, move)
        self.done += 1
        leftover = int(np.count_nonzero(self.state != EMPTY))
        if leftover == 0:
            self.total = self.done
        elif not self.solved:
            self.total = self.done + leftover // 2
        self.emit(
            kind="progress",
            remaining=leftover,
            done=self.done,
            total=self.total,
            text=f"剩余 {leftover} {label}：{move.text}",
        )
        self._snap(self.done)
        return self._sleep_pause(self.move_pause)

    def _run_steps(self, moves: list[Move]) -> bool:
        for move in moves:
            if self.state is None:
                return False
            remaining = int(np.count_nonzero(self.state != EMPTY))
            try:
                if not self._do_move(move, remaining, "DFS"):
                    return False
            except ValueError:
                self.emit(kind="error", text="内存推演失败")
                return False
        return True

    def _run_lookahead(self) -> bool:
        for _ in range(200):
            if self.state is None:
                return False
            remaining = int(np.count_nonzero(self.state != EMPTY))
            if remaining == 0:
                return True
            move = lookahead(self.state, depth=self.depth)
            if move is None:
                self.emit(kind="error", text="内存棋盘没有可走步")
                return False
            try:
                if not self._do_move(move, remaining, "预谋"):
                    return False
            except ValueError:
                self.emit(kind="error", text="内存推演失败")
                return False
        self.emit(kind="error", text="超过 200 步仍未清空")
        return False
