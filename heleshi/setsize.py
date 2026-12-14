"""统一游戏窗口尺寸（物理像素）"""
import ctypes
import time
import bot

TARGET_W = 886
TARGET_H = 1572

SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010


def current():
    h = bot.hwnd_of()
    l, t, w, hh = bot.rect_of(h)
    return h, l, t, w, hh


def normalize(w=None, h=None, settle=0.7):
    """把窗口设成统一尺寸，返回是否发生了调整"""
    tw = int(w or TARGET_W)
    th = int(h or TARGET_H)
    hwnd, l, t, cw, ch = current()
    if abs(cw - tw) <= 2 and abs(ch - th) <= 2:
        return False
    bot.u32.SetWindowPos(hwnd, 0, l, t, tw, th, SWP_NOZORDER | SWP_NOACTIVATE)
    time.sleep(settle)
    return True


def describe():
    hwnd, l, t, w, h = current()
    return f'{w}x{h} @ ({l},{t})'


if __name__ == '__main__':
    try:
        ctypes.windll.kernel32.SetConsoleTitleW('合了个十 · 统一窗口尺寸')
    except Exception:
        pass
    before = describe()
    changed = normalize()
    print(('已调整: ' if changed else '无需调整: ') + before + ' -> ' + describe())
