"""稳定版：整局固定网格，一次长规划，执行到底，再循环扫尾"""
import random, time
import bot, runner

_T = None


def temps():
    global _T
    if _T is None:
        _T = bot.load_templates()
    return _T


def on_board(img):
    try:
        bot.detect_grid(img)
        return True
    except RuntimeError:
        return False


def is_lobby(img):
    bs = runner.blobs(img, 0.55, 1.0)
    return any(b[2] > 380 and b[3] > 100 for b in bs)


def goto_lobby(max_steps=4):
    for _ in range(max_steps):
        img, org = bot.capture()
        if on_board(img):
            return True
        if is_lobby(img):
            return True
        bs = runner.blobs(img, 0.55, 1.0)
        if not bs:
            time.sleep(1.0)
            continue
        b = max(bs, key=lambda x: x[2] * x[3])
        runner.click(org, b[0] + b[2] // 2, b[1] + b[3] // 2, 1.5)
    return False


def start_round():
    img, org = bot.capture()
    bs = [b for b in runner.blobs(img, 0.55, 1.0) if b[2] > 380 and b[3] > 100]
    if not bs:
        raise RuntimeError('start button missing')
    b = max(bs, key=lambda x: x[2] * x[3])
    runner.click(org, b[0] + b[2] // 2, b[1] + b[3] // 2, 1.0)


def stable_board(timeout=25.0, need=3):
    prev, geo, org = None, None, None
    hits = 0
    t0 = time.time()
    while time.time() - t0 < timeout:
        img, org = bot.capture()
        try:
            geo = bot.detect_grid(img)
        except RuntimeError:
            time.sleep(0.3)
            continue
        bot.X0, bot.Y0 = float(geo[0]), float(geo[1])
        g, _ = bot.read_board(img, temps())
        if prev is not None and g == prev:
            hits += 1
            if hits >= need - 1:
                return g, org, geo
        else:
            hits = 0
        prev = g
        time.sleep(0.3)
    return prev, org, geo


def read_now():
    img, org = bot.capture()
    g, w = bot.read_board(img, temps())
    return g, org, w


def long_plan(grid, seconds=18.0, seed=None):
    rng = random.Random(seed if seed is not None else int(time.time() * 1000) % 99991)
    best = (0, None)
    t0 = time.time()
    first = True
    while first or time.time() - t0 < seconds:
        first = False
        s, tot = bot.solve(grid, rng=rng, prefer='small')
        if tot > best[0]:
            best = (tot, s)
    return best


def execute(org, steps, settle=0.15, mode='msg'):
    for rect, gain in steps:
        if mode == 'msg':
            bot.drag_msg(org, rect, settle=settle)
        else:
            bot.drag(org, rect, settle=settle)


def play(plan_seconds=18.0, verbose=True):
    grid, org, geo = stable_board()
    if grid is None:
        return None
    left0 = sum(1 for r in grid for v in r if v)
    if verbose:
        print(f'[start] {left0} 格 geo={[round(v,1) for v in geo]}')
    t0 = time.time()
    planned, steps = long_plan(grid, plan_seconds)
    if verbose:
        print(f'[plan] 预计消 {planned} 格 / {len(steps)} 步，耗时 {time.time()-t0:.1f}s')
    execute(org, steps)

    rounds = 0
    while rounds < 12:
        rounds += 1
        grid, org, w = read_now()
        left = sum(1 for r in grid for v in r if v)
        s, tot = bot.solve(grid)
        if verbose:
            print(f'[sweep {rounds}] 剩 {left} 可消 {tot} 最差距离 {w:.3f}')
        if not s:
            break
        before = left
        execute(org, s)
        time.sleep(0.25)
        g2, _, _ = read_now()
        left2 = sum(1 for r in g2 for v in r if v)
        if left2 >= before:
            if verbose:
                print('  无进展，停止')
            break
    return planned


if __name__ == '__main__':
    print(play())
