"""在固定棋盘上比较多种策略，找最高消除数"""
import json, random, time
import bot

ROWS, COLS = 16, 10


def rects(grid):
    return bot.find_all_rects(grid)


def gain_of(grid, rect):
    r1, c1, r2, c2 = rect
    return sum(1 for r in range(r1, r2 + 1) for c in range(c1, c2 + 1) if grid[r][c])


def play_out(grid, rng, mode):
    g = [row[:] for row in grid]
    total = 0
    steps = 0
    while True:
        rs = rects(g)
        if not rs:
            break
        if mode == 'small':
            rs.sort(key=lambda x: (x[2] - x[0] + 1) * (x[3] - x[1] + 1) + rng.random() * 2.5)
        elif mode == 'gain':
            rs.sort(key=lambda x: -gain_of(g, x) + rng.random() * 1.5)
        elif mode == 'ratio':
            rs.sort(key=lambda x: -gain_of(g, x) / ((x[2] - x[0] + 1) * (x[3] - x[1] + 1)) + rng.random() * 1.2)
        elif mode == 'edge':
            def key(x):
                r1, c1, r2, c2 = x
                area = (r2 - r1 + 1) * (c2 - c1 + 1)
                gsum = sum(g[r][c] for r in range(r1, r2 + 1) for c in range(c1, c2 + 1))
                return area + rng.random() * 2.0
            rs.sort(key=key)
        r = rs[0]
        total += gain_of(g, r)
        r1, c1, r2, c2 = r
        for rr in range(r1, r2 + 1):
            for cc in range(c1, c2 + 1):
                g[rr][cc] = 0
        steps += 1
    return total, steps


def bench(grid, seconds=20):
    res = {}
    for mode in ('small', 'gain', 'ratio'):
        rng = random.Random(12345)
        best, bs = 0, 0
        t0 = time.time()
        n = 0
        while time.time() - t0 < seconds:
            tot, st = play_out(grid, rng, mode)
            n += 1
            if tot > best:
                best, bs = tot, st
        res[mode] = (best, bs, n)
        print(f'{mode:6} best={best} steps={bs} trials={n}')
    return res


if __name__ == '__main__':
    grid = json.load(open('b2.json'))
    print('board sum', sum(map(sum, grid)))
    bench(grid, 20)
