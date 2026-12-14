"""合了个十 PC 端实时流水线：截图 -> 模板 OCR -> 贪心求解 -> 鼠标拖拽"""
import ctypes, json, time
from ctypes import wintypes
import numpy as np
from PIL import Image

ctypes.windll.shcore.SetProcessDpiAwareness(2)
u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32
WIN_TITLE = '羊了个羊：星球'

X0, Y0, P = 93.0, 293.0, 76.8333
ROWS, COLS = 16, 10
CELL = 32


class BIH(ctypes.Structure):
    _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG),
                ('biYPelsPerMeter', wintypes.LONG), ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD)]


def restore(h):
    r = wintypes.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    if u32.IsIconic(h) or (r.right - r.left) < 400 or (r.bottom - r.top) < 600:
        u32.ShowWindow(h, 9)
        time.sleep(0.5)
        u32.SetForegroundWindow(h)
        time.sleep(0.4)
    return h


def hwnd_of(title=None):
    t = title or WIN_TITLE
    h = u32.FindWindowW(None, t)
    if h:
        return restore(h)
    found = []

    def cb(hwnd, _):
        if not u32.IsWindowVisible(hwnd):
            return True
        n = u32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        r = wintypes.RECT()
        u32.GetWindowRect(hwnd, ctypes.byref(r))
        w, hh = r.right - r.left, r.bottom - r.top
        if w > 300 and hh > 400 and ('羊了个羊' in buf.value or '合并' in buf.value):
            found.append(hwnd)
            return False
        return True

    u32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    if found:
        return found[0]
    raise RuntimeError('未找到游戏窗口，请先在微信里打开「羊了个羊：星球」')


def rect_of(h):
    r = wintypes.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def capture(path=None):
    h = hwnd_of()
    l, t, w, hh = rect_of(h)
    hdc = u32.GetWindowDC(h)
    mdc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, hh)
    g32.SelectObject(mdc, bmp)
    u32.PrintWindow(h, mdc, 2)
    bi = BIH()
    bi.biSize = ctypes.sizeof(BIH)
    bi.biWidth = w
    bi.biHeight = -hh
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * hh * 4)
    g32.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
    img = Image.frombuffer('RGBA', (w, hh), buf, 'raw', 'BGRA', 0, 1).convert('RGB')
    g32.DeleteObject(bmp)
    g32.DeleteDC(mdc)
    u32.ReleaseDC(h, hdc)
    if path:
        img.save(path)
    return img, (l, t, w, hh)


def glyph(img, cx, cy, half=CELL):
    crop = img.crop((int(cx - half), int(cy - half), int(cx + half), int(cy + half)))
    a = np.array(crop).astype(int)
    m = (a[:, :, 0] < 150) & (a[:, :, 1] < 150) & (a[:, :, 2] < 150)
    if m.sum() < 40:
        return None
    ys, xs = np.where(m)
    sub = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    im = Image.fromarray((sub * 255).astype(np.uint8)).resize((20, 20), Image.BILINEAR)
    return np.array(im).astype(np.float32).ravel() / 255.0


def _set_geo(x0, y0, px, py):
    global X0, Y0, P
    X0, Y0, P = float(x0), float(y0), float((px + py) / 2)


def detect_grid(img):
    a = np.array(img).astype(int)
    R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    white = ((R > 205) & (G > 205) & (B > 195)).astype(int)
    h, w = white.shape
    col = white[int(h * 0.13):int(h * 0.97), :].sum(0)
    row = white[:, int(w * 0.06):int(w * 0.94)].sum(1)

    def bands(v, thr, minlen):
        out, s = [], None
        for i, x in enumerate(v):
            if x > thr and s is None:
                s = i
            elif x <= thr and s is not None:
                if i - s >= minlen:
                    out.append((s + i - 1) / 2)
                s = None
        return out

    bc = bands(col, 25, 25)
    br = [b for b in bands(row, 25, 25) if b > h * 0.13]
    if len(bc) == COLS and len(br) == ROWS:
        _set_geo(bc[0], br[0], (bc[-1] - bc[0]) / (COLS - 1), (br[-1] - br[0]) / (ROWS - 1))
        return bc[0], br[0], (bc[-1] - bc[0]) / (COLS - 1), (br[-1] - br[0]) / (ROWS - 1)

    # 稀疏棋盘：白色方块不足，改用橙色底板推算
    orange = (R > 170) & (R < 245) & (G > 110) & (G < 185) & (B < 120)
    rs, cs = orange.sum(1), orange.sum(0)
    rw = np.where(rs > w * 0.45)[0]
    cw = np.where(cs > h * 0.30)[0]
    if len(rw) == 0 or len(cw) == 0:
        raise RuntimeError('grid detect failed')
    y0, y1 = int(rw.min()), int(rw.max())
    x0, x1 = int(cw.min()), int(cw.max())
    bw, bh = x1 - x0, y1 - y0
    if bw < w * 0.85 or bh < h * 0.75:
        raise RuntimeError(f'grid detect failed cols={len(bc)} rows={len(br)}')
    inset = bw * 0.024
    px = (bw - 2 * inset) / COLS
    py = (bh - 2 * inset) / ROWS
    _set_geo(x0 + inset + px / 2, y0 + inset + py / 2, px, py)
    return x0 + inset + px / 2, y0 + inset + py / 2, px, py


def build_templates(src='now.png', labels=None, out='templates.npz'):
    img = Image.open(src).convert('RGB')
    buckets = {d: [] for d in range(1, 10)}
    for r in range(ROWS):
        for c in range(COLS):
            v = glyph(img, X0 + c * P, Y0 + r * P, half=max(20, int(P * 0.40)))
            if v is None:
                continue
            buckets[labels[r][c]].append(v)
    means = {d: np.mean(vs, axis=0) for d, vs in buckets.items() if vs}
    np.savez(out, **{str(k): v for k, v in means.items()})
    return means


def load_templates(path='templates.npz'):
    z = np.load(path)
    return {int(k): z[k] for k in z.files}


def read_board(img, temps):
    keys = list(temps.keys())
    T = np.stack([temps[k] for k in keys])
    grid = [[0] * COLS for _ in range(ROWS)]
    conf = []
    for r in range(ROWS):
        for c in range(COLS):
            v = glyph(img, X0 + c * P, Y0 + r * P, half=max(20, int(P * 0.40)))
            if v is None:
                grid[r][c] = 0
                continue
            d = np.mean((T - v) ** 2, axis=1)
            i = int(np.argmin(d))
            grid[r][c] = keys[i]
            conf.append(float(d[i]))
    return grid, (max(conf) if conf else 0.0)


def find_all_rects(grid, rows=ROWS, cols=COLS):
    rects = []
    for r1 in range(rows):
        col_sum = [0] * cols
        for r2 in range(r1, rows):
            for c in range(cols):
                col_sum[c] += grid[r2][c]
            left = 0
            s = 0
            for right in range(cols):
                s += col_sum[right]
                while s > 10 and left <= right:
                    s -= col_sum[left]
                    left += 1
                if s == 10 and (r2 - r1 + 1) * (right - left + 1) >= 2:
                    rects.append((r1, left, r2, right))
    return rects


def solve(grid, rng=None, prefer='small'):
    g = [row[:] for row in grid]
    steps = []
    total = 0
    while True:
        rs = find_all_rects(g)
        if not rs:
            break
        if prefer == 'gain':
            def key(x):
                r1, c1, r2, c2 = x
                gain = sum(1 for r in range(r1, r2 + 1) for c in range(c1, c2 + 1) if g[r][c])
                return -gain
        else:
            def key(x):
                return (x[2] - x[0] + 1) * (x[3] - x[1] + 1)
        if rng is not None:
            rs.sort(key=lambda x: key(x) + rng.random() * 2.5)
            rect = rs[0]
        else:
            rect = min(rs, key=key)
        r1, c1, r2, c2 = rect
        gain = 0
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if g[r][c]:
                    gain += 1
                g[r][c] = 0
        total += gain
        steps.append((rect, gain))
    return steps, total


def drag(origin, rect, inset=13, steps=7, hold=0.008, settle=0.10):
    l, t, w, h = origin
    r1, c1, r2, c2 = rect
    sx = l + X0 + c1 * P + inset
    sy = t + Y0 + r1 * P + inset
    ex = l + X0 + c2 * P - inset
    ey = t + Y0 + r2 * P - inset
    u32.SetCursorPos(int(sx), int(sy))
    time.sleep(0.01)
    u32.mouse_event(0x0002, 0, 0, 0, 0)
    for i in range(1, steps + 1):
        x = int(sx + (ex - sx) * i / steps)
        y = int(sy + (ey - sy) * i / steps)
        u32.SetCursorPos(x, y)
        time.sleep(hold)
    u32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def _lp(x, y):
    return (int(y) << 16) | (int(x) & 0xFFFF)


def _client_pt(sx, sy):
    hwnd = u32.WindowFromPoint(wintypes.POINT(int(sx), int(sy)))
    p = wintypes.POINT(int(sx), int(sy))
    u32.ScreenToClient(hwnd, ctypes.byref(p))
    return hwnd, p


def post_click(sx, sy, settle=0.5):
    hwnd, p = _client_pt(sx, sy)
    l = _lp(p.x, p.y)
    u32.PostMessageW(hwnd, 0x0200, 0, l)
    time.sleep(0.02)
    u32.PostMessageW(hwnd, 0x0201, 1, l)
    time.sleep(0.05)
    u32.PostMessageW(hwnd, 0x0202, 0, l)
    time.sleep(settle)
    return True


def drag_msg(origin, rect, inset=13, steps=8, hold=0.012, settle=0.12):
    """通过 PostMessage 投递拖拽，物理鼠标指针不动"""
    l, t, w, h = origin
    r1, c1, r2, c2 = rect
    sx = l + X0 + c1 * P + inset
    sy = t + Y0 + r1 * P + inset
    ex = l + X0 + c2 * P - inset
    ey = t + Y0 + r2 * P - inset
    hwnd, p1 = _client_pt(sx, sy)
    _, p2 = _client_pt(ex, ey)
    u32.PostMessageW(hwnd, 0x0200, 0, _lp(p1.x, p1.y))
    time.sleep(0.008)
    u32.PostMessageW(hwnd, 0x0201, 1, _lp(p1.x, p1.y))
    time.sleep(hold)
    for i in range(1, steps + 1):
        x = p1.x + (p2.x - p1.x) * i / steps
        y = p1.y + (p2.y - p1.y) * i / steps
        u32.PostMessageW(hwnd, 0x0200, 1, _lp(x, y))
        time.sleep(hold)
    u32.PostMessageW(hwnd, 0x0202, 0, _lp(p2.x, p2.y))
    time.sleep(settle)


def focus():
    h = hwnd_of()
    u32.SetForegroundWindow(h)
    time.sleep(0.2)
    return rect_of(h)


if __name__ == '__main__':
    temps = load_templates()
    img, org = capture()
    grid, worst = read_board(img, temps)
    for row in grid:
        print(' '.join(map(str, row)))
    print('worst dist', round(worst, 4))
    steps = solve(grid)
    print('steps', len(steps), 'cells', sum((b - a + 1) * (d - c + 1) for a, c, b, d in steps))
