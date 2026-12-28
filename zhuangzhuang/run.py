"""砖了个砖 —— 一键执行入口（包装 zhuanlegezhuan 的 play）

依赖同目录下的 zlgz 仓库；识别层已换成本地轻量特征，
不需要 torch / DINOv2 / Go 求解器。

流程：若停在开始界面，自动点「开始挑战」；若已在对局中，直接求解。
遇到兑换商店（星球币不足）会停手，不点任何东西。
"""
import ctypes
from ctypes import wintypes
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "vendor" / "zlgz" / "src"
sys.path.insert(0, str(SRC))

COLS, ROWS = 10, 14
RETRY = 4


def banner():
    try:
        ctypes.windll.kernel32.SetConsoleTitleW('砖了个砖 · 自动通关')
    except Exception:
        pass
    line = '=' * 46
    print(line)
    print('  砖了个砖 · 自动通关')
    print('  停在开始界面或棋盘界面都可以，脚本会自动处理')
    print(line)
    print()



def move_console_aside():
    """把命令行窗口挪到不遮挡游戏的位置，避免点击落到控制台上"""
    try:
        k32 = ctypes.windll.kernel32
        u32 = ctypes.windll.user32
        con = k32.GetConsoleWindow()
        if not con:
            return
        from zhuanlegezhuan.capture import capture_window

        shot = capture_window()
        gl, gt = shot.client_left, shot.client_top
        gw, gh = shot.client_width, shot.client_height
        sw = u32.GetSystemMetrics(0)
        sh = u32.GetSystemMetrics(1)

        r = wintypes.RECT()
        u32.GetWindowRect(con, ctypes.byref(r))
        cw, ch = r.right - r.left, r.bottom - r.top

        # 优先放右侧，其次左侧，都没有就缩到右下角
        if sw - (gl + gw) >= cw + 16:
            x, y = gl + gw + 16, max(0, min(gt, sh - ch - 8))
        elif gl >= cw + 16:
            x, y = gl - cw - 16, max(0, min(gt, sh - ch - 8))
        else:
            x, y = max(0, sw - cw - 8), max(0, sh - ch - 8)

        u32.SetWindowPos(con, 0, x, y, cw, ch, 0x0004 | 0x0010)
        log(f'控制台已移到 ({x},{y})，避免遮挡游戏')
    except Exception as e:
        log(f'移动控制台失败（忽略）：{e}')


def log(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def white_blobs(shot):
    import cv2
    import numpy as np

    img = shot.image
    b = img[:, :, 0].astype(int)
    g = img[:, :, 1].astype(int)
    r = img[:, :, 2].astype(int)
    mask = ((r > 235) & (g > 235) & (b > 235)).astype(np.uint8)
    n, _lab, stats, cent = cv2.connectedComponentsWithStats(mask, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        out.append((int(x), int(y), int(w), int(h), int(area), float(cent[i][0]), float(cent[i][1])))
    return out, img.shape[1], img.shape[0]


def probe():
    """读一次棋盘，返回 (块数, 类型数, 奇数类型列表)。识别不了返回 None。"""
    from zhuanlegezhuan.capture import capture_window
    from zhuanlegezhuan.perceive import EMPTY, read_board

    shot = capture_window()
    try:
        br = read_board(shot.image)
    except Exception:
        return None
    t = br.types
    cnt = Counter(t[t != EMPTY].tolist())
    odd = [k for k, v in cnt.items() if v % 2]
    return int((t != EMPTY).sum()), len(cnt), odd


def click_image_point(shot, x, y):
    """按图像坐标用真实鼠标点击（先把游戏窗口置顶，防止点到盖在上面的窗口）"""
    from zhuanlegezhuan.act import click_image

    click_image(shot, int(x), int(y))


def ensure_board():
    """没有棋盘时尝试点「开始挑战」。遇到商店则停手。"""
    from zhuanlegezhuan.capture import capture_window

    for attempt in range(3):
        shot = capture_window()
        blobs, W, H = white_blobs(shot)

        shop = [b for b in blobs if b[2] > W * 0.55 and b[3] > H * 0.40]
        if shop:
            log('检测到兑换商店（星球币不足），已停手。请充值/领币后重试')
            return False

        start = [
            b for b in blobs
            if 0.35 * W < b[2] < 0.65 * W and 0.05 * H < b[3] < 0.13 * H and b[1] > H * 0.6
        ]
        if not start:
            log('没找到「开始挑战」按钮，等待中...')
            time.sleep(1.2)
            continue

        b = max(start, key=lambda v: v[4])
        log(f'点击「开始挑战」({int(b[5])},{int(b[6])})')
        click_image_point(shot, b[5], b[6])
        time.sleep(2.5)

        state = probe()
        if state and state[0] > 0:
            return True

    return False


def screen_kind():
    """返回 (类型, shot)：shop / start / board"""
    from zhuanlegezhuan.capture import capture_window

    shot = capture_window()
    blobs, W, H = white_blobs(shot)
    if any(b[2] > W * 0.55 and b[3] > H * 0.40 for b in blobs):
        return 'shop', shot
    start = [
        b for b in blobs
        if 0.35 * W < b[2] < 0.65 * W and 0.05 * H < b[3] < 0.13 * H and b[1] > H * 0.6
    ]
    if start:
        return 'start', shot
    return 'board', shot


def click_start(shot):
    blobs, W, H = white_blobs(shot)
    start = [
        b for b in blobs
        if 0.35 * W < b[2] < 0.65 * W and 0.05 * H < b[3] < 0.13 * H and b[1] > H * 0.6
    ]
    if not start:
        return False
    b = max(start, key=lambda v: v[4])
    log(f'点击「开始挑战」({int(b[5])},{int(b[6])})')
    click_image_point(shot, b[5], b[6])
    return True


def main():
    banner()
    move_console_aside()
    try:
        from zhuanlegezhuan.cli import cmd_play
    except Exception as e:
        log(f'加载求解器失败：{e}')
        return 2

    kind, shot = screen_kind()
    if kind == 'shop':
        log('检测到兑换商店（星球币不足），已停手。请充值/领币后重试')
        return 3

    if kind == 'start':
        if not click_start(shot):
            log('找不到「开始挑战」按钮，已退出')
            return 3
        time.sleep(2.5)
        kind, shot = screen_kind()
        if kind == 'shop':
            log('星球币不足（开局需 200），已停手，未点击任何格子')
            return 3

    state = None
    for i in range(RETRY):
        state = probe()
        if state and state[0] > 0 and not state[2]:
            break
        if state and state[2]:
            log(f'第 {i+1} 次：类型 {state[2]} 数量为奇数，可能识别有误，重试')
        elif state and state[0] == 0:
            log(f'第 {i+1} 次：棋盘是空的')
        else:
            log(f'第 {i+1} 次：没检测到棋盘')
        state = None
        time.sleep(0.6)

    if state is None:
        log('当前不是棋盘界面，已退出（未点击任何格子）')
        return 3

    total, kinds, _ = state
    log(f'识别正常：{total} 块 / {kinds} 类，全部成对')
    log('开始求解并自动消除...')
    t0 = time.time()
    cmd_play(False, COLS, ROWS)
    log(f'结束，用时 {time.time() - t0:.0f} 秒')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        print('\n执行出错：', file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
