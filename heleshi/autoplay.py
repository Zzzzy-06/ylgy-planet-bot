"""合了个十 —— 一键执行入口

双击 play.bat 即可。流程：
  1. 识别当前页面（棋盘 / 大厅 / 结算 / 商店）
  2. 需要时自动点掉结算页、点「开始游戏」
  3. 截图 -> OCR -> 求解 -> 鼠标拖拽，直到棋盘无解
  4. 等结算，报告本局消除数
"""
import ctypes
import sys
import time
import traceback

import bot
import runner
import round as R

BASELINE = 160


def log(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def state(img=None):
    img = img or bot.capture()[0]
    try:
        bot.detect_grid(img)
        return 'board', img
    except RuntimeError:
        pass
    bs = runner.blobs(img, 0.45, 1.0)
    if any(b[2] > 650 and b[3] > 600 for b in bs):
        return 'shop', img
    if any(b[2] > 450 and b[3] > 500 for b in bs):
        return 'popup', img
    if any(b[2] > 380 and b[3] > 100 for b in bs):
        return 'lobby', img
    if any(250 < b[2] < 340 and 60 < b[3] < 95 for b in bs):
        return 'result', img
    return 'unknown', img


def click_button(org, img, wmin=0, wmax=9999, hmin=0, hmax=9999):
    bs = [b for b in runner.blobs(img, 0.45, 1.0)
          if wmin <= b[2] <= wmax and hmin <= b[3] <= hmax]
    if not bs:
        return False
    b = max(bs, key=lambda x: x[2] * x[3])
    runner.click(org, b[0] + b[2] // 2, b[1] + b[3] // 2, 1.3)
    return True


def wait_state(targets, timeout=20.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s, img = state()
        if s in targets:
            return s, img
        time.sleep(0.5)
    return None, None


BLOCK = {'reason': None}


def ensure_board(max_try=10):
    BLOCK['reason'] = None
    unknown = 0
    for i in range(max_try):
        s, img = state()
        org = bot.rect_of(bot.hwnd_of())
        if s == 'board':
            return True
        if s == 'shop':
            log('星球币不足（需 200/局），兑换商店已弹出。请领币后重新运行，脚本不会自动点击商店')
            BLOCK['reason'] = 'shop'
            return False
        if s == 'popup':
            log('弹窗 -> 点「我知道了」/「确定」')
            click_button(org, img, 240, 430, 60, 100)
            unknown = 0
        elif s == 'result':
            log('结算页 -> 点「确定」')
            click_button(org, img, 250, 340, 60, 95)
            unknown = 0
        elif s == 'lobby':
            log('大厅 -> 点「开始游戏」')
            click_button(org, img, 380, 520, 100, 200)
            unknown = 0
        else:
            unknown += 1
            if unknown >= 5:
                log('当前页面不是「合了个十」，请先进到有「开始游戏」按钮的页面')
                return False
        time.sleep(1.6)
    s, _ = state()
    return s == 'board'


def play_one():
    try:
        import setsize
        if setsize.normalize():
            log(f'窗口已统一为 {setsize.TARGET_W}x{setsize.TARGET_H}（格距更大，识别更稳）')
            time.sleep(0.5)
    except Exception as e:
        log(f'窗口尺寸调整跳过：{e}')

    if not ensure_board():
        if BLOCK['reason'] == 'shop':
            return None
        log('页面判定未通过，再尝试直接等待棋盘 10 秒...')
        try:
            geo = None
            t0 = time.time()
            while time.time() - t0 < 10:
                img, org = bot.capture()
                try:
                    bot.detect_grid(img)
                    geo = True
                    break
                except RuntimeError:
                    time.sleep(0.8)
            if not geo:
                log('确实没有棋盘，退出')
                return None
        except RuntimeError:
            return None

    bot.focus()
    grid, org, geo = R.stable_board()
    if grid is None:
        log('棋盘未稳定，退出')
        return None
    start_left = sum(1 for r in grid for v in r if v)
    log(f'开局：场上 {start_left} 格，格距 {geo[2]:.2f}')

    t0 = time.time()
    planned, steps = R.long_plan(grid, 18.0)
    log(f'求解：预计消 {planned} 格 / {len(steps)} 步（{time.time()-t0:.1f}s）')
    R.execute(org, steps, mode='msg')

    sweep = 0
    last_left = start_left
    while sweep < 15:
        sweep += 1
        bot.focus()
        grid, org, w = R.read_now()
        left = sum(1 for r in grid for v in r if v)
        s, tot = bot.solve(grid)
        log(f'  第{sweep}轮校正：剩 {left} 格，可消 {tot}（识别误差 {w:.3f}）')
        if not s:
            last_left = left
            break
        R.execute(org, s, mode='msg')
        time.sleep(0.25)
        g2, _, _ = R.read_now()
        left2 = sum(1 for r in g2 for v in r if v)
        if left2 >= left:
            log('  无进展，停止')
            last_left = left2
            break
        last_left = left2

    cleared = start_left - last_left
    log(f'棋盘已无可消：本局消除 {cleared} 格（剩余 {last_left}）')
    return cleared


def wait_window(timeout=60.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            return bot.hwnd_of()
        except RuntimeError:
            if time.time() - t0 < 1:
                log('未找到游戏窗口，请先在微信里打开「羊了个羊：星球」...')
            time.sleep(1.5)
    raise RuntimeError('等待游戏窗口超时（60 秒）')


def banner():
    try:
        ctypes.windll.kernel32.SetConsoleTitleW('合了个十 · 自动通关')
    except Exception:
        pass
    line = '=' * 46
    print(line)
    print('  合了个十 · 自动通关')
    print(line)
    print()


def main():
    banner()
    rounds = 1
    if len(sys.argv) > 1:
        if sys.argv[1].lower() in ('check', '-c', '--check'):
            h = wait_window(15)
            bot.u32.SetForegroundWindow(h)
            time.sleep(0.3)
            s, _ = state()
            log(f'窗口已就绪，当前页面：{s}')
            log('自检通过（未开局，未消耗星球币）')
            return
        try:
            rounds = max(1, int(sys.argv[1]))
        except ValueError:
            pass

    h = wait_window()
    bot.u32.SetForegroundWindow(h)
    time.sleep(0.4)
    log(f'已连接窗口：{bot.WIN_TITLE}')

    for i in range(rounds):
        log(f'===== 第 {i+1}/{rounds} 局 =====')
        n = play_one()
        if n is None:
            break
        if i + 1 < rounds:
            log('等待结算页...')
            wait_state({'result'}, 40)
            time.sleep(1.0)
        else:
            log('等待本局时间结束（留在结算页给你看成绩）...')
            s, _ = wait_state({'result'}, 180)
            if s == 'result':
                log('已到结算页，可以查看排名了')
            else:
                log('未检测到结算页，可能还在计时')

    log('全部结束。')


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as e:
        print(f'\n[提示] {e}', file=sys.stderr)
        sys.exit(2)
    except Exception:
        print('\n执行出错：', file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
