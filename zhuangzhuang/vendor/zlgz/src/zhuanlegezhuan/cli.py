"""命令行：inspect / play。"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

from zhuanlegezhuan.capture import capture_window
from zhuanlegezhuan.grid import BOARD_COLS, BOARD_ROWS, detect_grid, find_inner_frame, find_outer_frame
from zhuanlegezhuan.loop import climb, play
from zhuanlegezhuan.perceive import EMPTY, read_board
from zhuanlegezhuan.vis import groups_from_read, render_labeled_board, render_type_rows


def cmd_inspect(out: Path, cols: int, rows: int) -> None:
    shot = capture_window()
    out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out / "window.png"), shot.image)
    outer = find_outer_frame(shot.image)
    inner = find_inner_frame(shot.image)
    grid = detect_grid(shot.image, cols=cols, rows=rows)
    overlay = shot.image.copy()
    cv2.rectangle(overlay, (outer[0], outer[1]), (outer[2], outer[3]), (255, 0, 0), 2)
    cv2.rectangle(overlay, (inner[0], inner[1]), (inner[2], inner[3]), (0, 255, 0), 3)
    for x in grid.xs:
        cv2.line(overlay, (x, grid.y0), (x, grid.y1), (0, 0, 255), 1)
    for y in grid.ys:
        cv2.line(overlay, (grid.x0, y), (grid.x1, y), (0, 0, 255), 1)
    cv2.imwrite(str(out / "grid.png"), overlay)
    print(f"外框 {outer}  内边界 {inner}  网格 {grid.cols}x{grid.rows}")
    board = read_board(shot.image, grid=grid)
    type_rows = render_type_rows(groups_from_read(board))
    cv2.imwrite(str(out / "tile_type_rows.png"), type_rows)
    labeled = render_labeled_board(board, shot.image)
    cv2.imwrite(str(out / "labeled.png"), labeled)
    remaining = int(np.count_nonzero(board.types != EMPTY))
    print(f"窗口客户区 {shot.client_width}x{shot.client_height} @ ({shot.client_left},{shot.client_top})")
    print(f"棋盘 {grid.cols}x{grid.rows}，剩余 {remaining}")
    print("写出", out)


def cmd_play(dry_run: bool, cols: int, rows: int) -> None:
    snap = Path(__file__).resolve().parents[2] / "out" / "play"
    result = play(dry_run=dry_run, snapshot_dir=snap, cols=cols, rows=rows)
    print(f"结束：cleared={result.cleared} moves={result.moves} {result.reason}", flush=True)


def cmd_aim(out: Path, click: bool) -> None:
    """只对准第一步：保存瞄点图，可选真正点一次。"""
    from zhuanlegezhuan.act import _cell_center, execute_move
    from zhuanlegezhuan.board import enumerate_moves

    shot = capture_window()
    board = read_board(shot.image)
    moves = enumerate_moves(board.types)
    if not moves:
        raise SystemExit("没有可走步")
    move = moves[0]
    ix, iy = _cell_center(board.grid, *move.source)
    overlay = shot.image.copy()
    x0, y0, x1, y1 = board.grid.cell_rect(*move.source)
    cv2.rectangle(overlay, (x0, y0), (x1, y1), (0, 255, 0), 2)
    cv2.drawMarker(overlay, (ix, iy), (0, 255, 255), cv2.MARKER_CROSS, 28, 2)
    tx, ty = _cell_center(board.grid, *move.target)
    x2, y2, x3, y3 = board.grid.cell_rect(*move.target)
    cv2.rectangle(overlay, (x2, y2), (x3, y3), (255, 0, 0), 2)
    cv2.drawMarker(overlay, (tx, ty), (0, 0, 255), cv2.MARKER_CROSS, 28, 2)
    out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out / "aim_step.png"), overlay)
    print(move.text)
    print("source screen", shot.image_to_screen(ix, iy), "target", shot.image_to_screen(tx, ty))
    print("写出", out / "aim_step.png")
    if click:
        execute_move(shot, board.grid, move, dry_run=False)
    else:
        from zhuanlegezhuan.act import _foreground
        from zhuanlegezhuan.capture import user32
        import time as _time

        _foreground(shot.hwnd)
        sx, sy = shot.image_to_screen(ix, iy)
        user32.SetCursorPos(sx, sy)
        print("已把鼠标移到源格子中心，未点击。确认位置后可再跑：python -m zhuanlegezhuan aim --click")
        _time.sleep(1.2)


def main() -> None:
    parser = argparse.ArgumentParser(description="砖了个砖 识别与通关")
    sub = parser.add_subparsers(dest="cmd", required=True)
    inspect = sub.add_parser("inspect", help="截图、识别，不点击")
    inspect.add_argument("--out", type=Path, default=Path("out"))
    inspect.add_argument("--cols", type=int, default=BOARD_COLS)
    inspect.add_argument("--rows", type=int, default=BOARD_ROWS)
    play_p = sub.add_parser("play", help="自动点击通关")
    play_p.add_argument("--dry-run", action="store_true")
    play_p.add_argument("--cols", type=int, default=BOARD_COLS)
    play_p.add_argument("--rows", type=int, default=BOARD_ROWS)
    aim = sub.add_parser("aim", help="只对准并可选执行一步")
    aim.add_argument("--out", type=Path, default=Path("out/click_probe"))
    aim.add_argument("--click", action="store_true", help="真正点这一步，默认只移鼠标并画图")
    sub.add_parser("ui", help="简易操作窗：捕捉规划、暂停继续、进度")
    climb_p = sub.add_parser("climb", help="连爬：打完一轮等 30 秒再打，不设上限")
    climb_p.add_argument("--wait", type=float, default=30.0)
    climb_p.add_argument("--cols", type=int, default=BOARD_COLS)
    climb_p.add_argument("--rows", type=int, default=BOARD_ROWS)
    args = parser.parse_args()
    if args.cmd == "inspect":
        cmd_inspect(args.out, args.cols, args.rows)
    elif args.cmd == "aim":
        cmd_aim(args.out, click=args.click)
    elif args.cmd == "ui":
        from zhuanlegezhuan.ui import run

        run()
    elif args.cmd == "climb":
        climb(wait_s=args.wait, cols=args.cols, rows=args.rows)
    else:
        cmd_play(args.dry_run, args.cols, args.rows)
