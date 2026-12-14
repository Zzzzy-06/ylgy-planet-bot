"""自动化外壳：找白色按钮、点击、开一局、打完一局"""
import ctypes, time
import numpy as np
from PIL import Image
import bot

u32 = ctypes.windll.user32


def white_mask(img):
    a = np.array(img).astype(int)
    return (a[:, :, 0] > 235) & (a[:, :, 1] > 235) & (a[:, :, 2] > 230)


def blobs(img, y_from=0.55, y_to=1.0, min_w=60, min_h=40):
    m = white_mask(img)
    h, w = m.shape
    y0, y1 = int(h * y_from), int(h * y_to)
    sub = m[y0:y1, :]
    step = 4
    small = sub[::step, ::step]
    seen = np.zeros_like(small, dtype=bool)
    out = []
    sh, sw = small.shape
    for yy in range(sh):
        for xx in range(sw):
            if not small[yy, xx] or seen[yy, xx]:
                continue
            stack = [(yy, xx)]
            seen[yy, xx] = True
            miny = maxy = yy
            minx = maxx = xx
            cnt = 0
            while stack:
                cy, cx = stack.pop()
                cnt += 1
                if cy < miny: miny = cy
                if cy > maxy: maxy = cy
                if cx < minx: minx = cx
                if cx > maxx: maxx = cx
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            bw = (maxx - minx + 1) * step
            bh = (maxy - miny + 1) * step
            if bw >= min_w and bh >= min_h and cnt > 200:
                out.append((minx * step, y0 + miny * step, bw, bh, cnt))
    return sorted(out, key=lambda b: -b[4])


def click(origin, x, y, pause=0.6):
    l, t, w, h = origin
    u32.SetCursorPos(int(l + x), int(t + y))
    time.sleep(0.05)
    u32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.03)
    u32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(pause)


def biggest_button(origin, img=None, y_from=0.55):
    img = img or bot.capture()[0]
    bs = blobs(img, y_from=y_from)
    return bs[0] if bs else None
