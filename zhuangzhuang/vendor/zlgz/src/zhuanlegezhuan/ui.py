"""简易操作窗：捕捉规划、暂停继续、进度。"""

from __future__ import annotations

import ctypes
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from zhuanlegezhuan.grid import BOARD_COLS, BOARD_ROWS
from zhuanlegezhuan.session import Session

VK_SPACE = 0x20


def _enable_dpi() -> float:
    """按系统缩放拉清晰位图，返回 96DPI 为 1 的倍率。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    dpi = 96
    try:
        dpi = int(ctypes.windll.user32.GetDpiForSystem())
    except Exception:
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))
            ctypes.windll.user32.ReleaseDC(0, hdc)
        except Exception:
            dpi = 96
    if dpi <= 0:
        dpi = 96
    return dpi / 96.0


def _default_snap() -> Path:
    return Path(__file__).resolve().parents[2] / "out" / "play"


class App(tk.Tk):
    def __init__(self, scale: float) -> None:
        super().__init__()
        self._scale = scale
        self.title("砖了个砖")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.tk.call("tk", "scaling", (96.0 / 72.0) * scale)
        self.geometry(f"{self._px(520)}x{self._px(200)}")

        style = ttk.Style(self)
        style.configure(".", font=("Microsoft YaHei UI", 9))
        style.configure("TButton", padding=(self._px(8), self._px(4)))

        self.status_var = tk.StringVar(value="先点「捕捉并规划」")
        self.progress_var = tk.StringVar(value="0 / 0")
        self._space_down = False

        pad = {"padx": self._px(12), "pady": self._px(6)}
        ttk.Label(self, text="砖了个砖", font=("Microsoft YaHei UI", 14, "bold")).pack(
            anchor="w", **pad
        )

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=self._px(12))
        self.btn_plan = ttk.Button(buttons, text="捕捉并规划", command=self._plan)
        self.btn_cancel = ttk.Button(buttons, text="停止规划", command=self._cancel_plan)
        self.btn_pause = ttk.Button(buttons, text="暂停", command=self._pause)
        self.btn_go = ttk.Button(buttons, text="继续", command=self._go)
        self.btn_plan.pack(side="left", padx=(0, self._px(8)))
        self.btn_cancel.pack(side="left", padx=(0, self._px(8)))
        self.btn_pause.pack(side="left", padx=(0, self._px(8)))
        self.btn_go.pack(side="left")

        bar_row = ttk.Frame(self)
        bar_row.pack(fill="x", padx=self._px(12), pady=(self._px(12), 0))
        self.bar = ttk.Progressbar(bar_row, mode="determinate", maximum=1, value=0)
        self.bar.pack(side="left", fill="x", expand=True)
        ttk.Label(
            bar_row,
            textvariable=self.progress_var,
            width=10,
            anchor="e",
        ).pack(side="left", padx=(self._px(8), 0))

        ttk.Label(
            self,
            textvariable=self.status_var,
            wraplength=self._px(490),
            justify="left",
            font=("Microsoft YaHei UI", 9),
        ).pack(fill="x", padx=self._px(12), pady=self._px(12))

        self.bind_all("<space>", self._on_space)
        self.after(40, self._poll_space)

        self.session = Session(
            cols=BOARD_COLS,
            rows=BOARD_ROWS,
            snapshot_dir=_default_snap(),
            on_event=self._on_event,
        )
        self._set_buttons(planning=False, playing=False, paused=False, has_plan=False)
        self.after(50, self._warmup)

    def _px(self, value: int) -> int:
        return max(1, int(round(value * self._scale)))

    def _space_pressed(self) -> bool:
        try:
            return bool(ctypes.windll.user32.GetAsyncKeyState(VK_SPACE) & 0x8000)
        except Exception:
            return False

    def _on_space(self, _event: object = None) -> str:
        self._try_pause_from_space()
        return "break"

    def _poll_space(self) -> None:
        down = self._space_pressed()
        if down and not self._space_down:
            self._try_pause_from_space()
        self._space_down = down
        self.after(40, self._poll_space)

    def _try_pause_from_space(self) -> None:
        if self.session.playing and not self.session.paused:
            self._pause()

    def _warmup(self) -> None:
        import threading

        def job() -> None:
            from zhuanlegezhuan.embed import warmup

            warmup()
            self.after(0, lambda: self.status_var.set("模型已在内存。先点「捕捉并规划」"))

        threading.Thread(target=job, daemon=True).start()

    def _set_buttons(self, planning: bool, playing: bool, paused: bool, has_plan: bool) -> None:
        self.btn_plan.configure(state="disabled" if planning else "normal")
        self.btn_cancel.configure(state="normal" if planning else "disabled")
        self.btn_pause.configure(state="normal" if playing and not paused else "disabled")
        can_go = has_plan and not planning and (paused or not playing)
        self.btn_go.configure(state="normal" if can_go else "disabled")

    def _cancel_plan(self) -> None:
        self.session.cancel_plan()

    def _plan(self) -> None:
        self.bar.configure(mode="indeterminate")
        self.bar.start(12)
        self.progress_var.set("…")
        self.status_var.set("捕捉并规划…")
        self._set_buttons(planning=True, playing=False, paused=False, has_plan=False)
        self.session.capture_and_plan()

    def _pause(self) -> None:
        self.session.pause()
        self._set_buttons(
            planning=False,
            playing=True,
            paused=True,
            has_plan=True,
        )

    def _go(self) -> None:
        self.session.continue_play()
        self._set_buttons(
            planning=False,
            playing=True,
            paused=False,
            has_plan=True,
        )

    def _on_event(self, event: dict) -> None:
        self.after(0, lambda e=event: self._apply(e))

    def _apply(self, event: dict) -> None:
        kind = str(event.get("kind", ""))
        text = str(event.get("text", ""))
        if text:
            self.status_var.set(text)
        done = int(event.get("done", self.session.done) or 0)
        total = int(event.get("total", self.session.total) or 0)
        if kind == "planning":
            if str(self.bar["mode"]) != "indeterminate":
                self.bar.configure(mode="indeterminate")
                self.bar.start(12)
            self._set_buttons(planning=True, playing=False, paused=False, has_plan=False)
            return
        if str(self.bar["mode"]) == "indeterminate":
            self.bar.stop()
            self.bar.configure(mode="determinate")
        maximum = max(1, total)
        self.bar.configure(maximum=maximum, value=min(done, maximum))
        self.progress_var.set(f"{done} / {total}")
        has_plan = self.session.board is not None
        if kind == "planned":
            leftover = int(event.get("remaining", 0) or 0)
            self._set_buttons(
                planning=False,
                playing=False,
                paused=False,
                has_plan=has_plan and leftover > 0,
            )
        elif kind == "progress":
            self._set_buttons(
                planning=False,
                playing=self.session.playing,
                paused=self.session.paused,
                has_plan=True,
            )
        elif kind in ("done", "error", "cancelled"):
            leftover = int(event.get("remaining", 1) or 0)
            self._set_buttons(
                planning=False,
                playing=False,
                paused=False,
                has_plan=has_plan and leftover > 0 and kind != "done",
            )
        elif kind == "status":
            self._set_buttons(
                planning=self.session.planning,
                playing=self.session.playing,
                paused=self.session.paused,
                has_plan=has_plan,
            )


def run() -> None:
    App(_enable_dpi()).mainloop()


if __name__ == "__main__":
    run()
