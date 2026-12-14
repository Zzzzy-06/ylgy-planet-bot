"""Go 求解进程：stdin/stdout 一行一条 JSON。"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path

import numpy as np

from zhuanlegezhuan.board import DIRS, Move

_LOCK = threading.Lock()
_PROC: subprocess.Popen[str] | None = None


class SolverAborted(RuntimeError):
    """求解进程被主动杀掉。"""


def _exe() -> Path:
    here = Path(__file__).resolve()
    candidates = (
        here.parents[2] / "native" / "zlgz-solver.exe",
        here.parent / "zlgz-solver.exe",
    )
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def available() -> bool:
    if os.environ.get("ZLGZ_SOLVER") == "python":
        return False
    return _exe().is_file()


def _start() -> subprocess.Popen[str]:
    return subprocess.Popen(
        [str(_exe())],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )


def _proc() -> subprocess.Popen[str]:
    global _PROC
    if _PROC is None or _PROC.poll() is not None:
        _PROC = _start()
    return _PROC


def abort() -> None:
    """杀掉当前求解进程，阻塞在 readline 的调用会马上返回。"""
    global _PROC
    proc = _PROC
    _PROC = None
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass


def _request(payload: dict) -> dict:
    with _LOCK:
        proc = _proc()
        assert proc.stdin is not None and proc.stdout is not None
        try:
            proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
        except Exception as exc:
            raise SolverAborted("求解已停止") from exc
        if not line:
            raise SolverAborted("求解已停止")
        return json.loads(line)


def _move(raw: dict) -> Move:
    source = (int(raw["sr"]), int(raw["sc"]))
    target = (int(raw["tr"]), int(raw["tc"]))
    landing = (int(raw["lr"]), int(raw["lc"]))
    dr, dc = int(raw["dr"]), int(raw["dc"])
    shift = int(raw["shift"])
    name = "?"
    for adr, adc, dname, _key in DIRS:
        if adr == dr and adc == dc:
            name = dname
            break
    text = (
        f"直接消除 {source} 与 {target}"
        if shift == 0
        else f"把 {source} 向{name}推 {shift} 格，消除 {target}"
    )
    return Move(
        tile_id=int(raw["tile_id"]),
        source=source,
        target=target,
        landing=landing,
        dr=dr,
        dc=dc,
        shift=shift,
        text=text,
    )


def _board_payload(state: np.ndarray) -> dict:
    rows, cols = int(state.shape[0]), int(state.shape[1])
    return {
        "board": [int(v) for v in np.ascontiguousarray(state, dtype=np.int8).ravel()],
        "rows": rows,
        "cols": cols,
    }


def solve_native(
    state: np.ndarray,
    max_ms: int,
    max_nodes: int,
    beam: int,
) -> dict:
    payload = _board_payload(state)
    payload.update(cmd="solve", max_ms=max_ms, max_nodes=max_nodes, beam=beam)
    return _request(payload)


def lookahead_native(state: np.ndarray, depth: int, beam: int) -> Move | None:
    payload = _board_payload(state)
    payload.update(cmd="lookahead", depth=depth, beam=beam)
    got = _request(payload)
    moves = got.get("moves") or []
    if not moves:
        return None
    return _move(moves[0])


def moves_from_native(got: dict) -> list[Move]:
    return [_move(item) for item in got.get("moves") or []]
