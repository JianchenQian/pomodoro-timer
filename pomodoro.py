#!/usr/bin/env python3
"""
番茄钟 — Pomodoro Timer
一个简洁美观的桌面番茄钟应用
"""

import tkinter as tk
from tkinter import simpledialog, messagebox
import math
import os
import json
import threading
from pathlib import Path

# ── 默认配置 ──────────────────────────────────────────────
DEFAULT_CONFIG = {
    "work_mins": 25,
    "short_break_mins": 5,
    "long_break_mins": 15,
    "pomodoros_before_long": 4,
    "auto_start_breaks": False,
    "auto_start_work": False,
}

CONFIG_PATH = Path.home() / ".pomodoro_config.json"

# ── 颜色主题 ──────────────────────────────────────────────
THEMES = {
    "work": {
        "bg":       "#1C1C2E",
        "panel":    "#252540",
        "arc":      "#FF6B6B",
        "track":    "#3A3A5C",
        "primary":  "#FF6B6B",
        "label":    "#FF9999",
        "btn_bg":   "#FF6B6B",
        "btn_fg":   "#FFFFFF",
    },
    "short_break": {
        "bg":       "#0D2137",
        "panel":    "#132E4A",
        "arc":      "#43C6AC",
        "track":    "#1A3D52",
        "primary":  "#43C6AC",
        "label":    "#80DDD0",
        "btn_bg":   "#43C6AC",
        "btn_fg":   "#FFFFFF",
    },
    "long_break": {
        "bg":       "#0A1A2E",
        "panel":    "#122240",
        "arc":      "#6DD5FA",
        "track":    "#1A3050",
        "primary":  "#6DD5FA",
        "label":    "#A0E8FF",
        "btn_bg":   "#6DD5FA",
        "btn_fg":   "#111111",
    },
}

MODE_NAMES = {
    "work":        "专注",
    "short_break": "短休息",
    "long_break":  "长休息",
}

SOUNDS = [
    "/System/Library/Sounds/Glass.aiff",
    "/System/Library/Sounds/Ping.aiff",
    "/System/Library/Sounds/Purr.aiff",
]


# ── 工具函数 ──────────────────────────────────────────────

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH) as f:
                cfg = json.load(f)
            # 补全缺失 key
            for k, v in DEFAULT_CONFIG.items():
                cfg.setdefault(k, v)
            return cfg
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def play_sound():
    for s in SOUNDS:
        if os.path.exists(s):
            threading.Thread(target=lambda: os.system(f"afplay '{s}'"), daemon=True).start()
            return


# ── 主应用 ────────────────────────────────────────────────

class PomodoroApp:
    ARC_SIZE   = 280      # 圆弧画布尺寸
    ARC_RADIUS = 120      # 圆弧半径
    ARC_WIDTH  = 12       # 圆弧线宽

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("番茄钟")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.config = load_config()

        # 状态变量
        self.mode          = "work"          # work / short_break / long_break
        self.running       = False
        self.paused        = False
        self.total_secs    = self._mode_secs("work")
        self.remaining     = self.total_secs
        self.pomodoro_count = 0              # 本次已完成专注数
        self._after_id     = None

        self._build_ui()
        self._apply_theme()
        self._update_display()

    # ── 构建 UI ──────────────────────────────────────────

    def _build_ui(self):
        root = self.root

        # 顶部菜单栏
        menubar = tk.Menu(root, tearoff=False)
        settings_menu = tk.Menu(menubar, tearoff=False)
        settings_menu.add_command(label="时间设置…", command=self._open_settings)
        settings_menu.add_separator()
        settings_menu.add_command(label="重置今日记录", command=self._reset_stats)
        menubar.add_cascade(label="设置", menu=settings_menu)
        root.config(menu=menubar)

        # 外层容器
        self.outer = tk.Frame(root)
        self.outer.pack(fill="both", expand=True, padx=0, pady=0)

        # 模式选择标签栏
        tab_frame = tk.Frame(self.outer)
        tab_frame.pack(fill="x", pady=(18, 0))

        self.tab_btns = {}
        for mode, label in MODE_NAMES.items():
            btn = tk.Button(
                tab_frame, text=label,
                font=("PingFang SC", 12),
                relief="flat", bd=0, cursor="hand2",
                padx=14, pady=6,
                command=lambda m=mode: self._switch_mode(m)
            )
            btn.pack(side="left", padx=6)
            self.tab_btns[mode] = btn

        # 圆弧计时器
        self.canvas = tk.Canvas(
            self.outer,
            width=self.ARC_SIZE, height=self.ARC_SIZE,
            highlightthickness=0
        )
        self.canvas.pack(pady=(10, 0))

        cx = cy = self.ARC_SIZE // 2
        r = self.ARC_RADIUS
        self._arc_cx = cx
        self._arc_cy = cy

        # 背景轨道
        self._track_id = self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=-360,
            style="arc", width=self.ARC_WIDTH,
            outline="#3A3A5C"
        )
        # 进度弧
        self._arc_id = self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=90, extent=-360,
            style="arc", width=self.ARC_WIDTH,
            outline="#FF6B6B"
        )
        # 时间文字
        self._time_id = self.canvas.create_text(
            cx, cy - 14,
            text="25:00",
            font=("Helvetica Neue", 52, "bold"),
            fill="#FFFFFF"
        )
        # 模式文字
        self._mode_id = self.canvas.create_text(
            cx, cy + 40,
            text="专注",
            font=("PingFang SC", 14),
            fill="#8888AA"
        )

        # 番茄计数点
        dots_frame = tk.Frame(self.outer)
        dots_frame.pack(pady=(4, 0))
        self._dot_labels = []
        for _ in range(self.config["pomodoros_before_long"]):
            lbl = tk.Label(dots_frame, text="○", font=("Arial", 16))
            lbl.pack(side="left", padx=3)
            self._dot_labels.append(lbl)

        # 按钮区
        btn_frame = tk.Frame(self.outer)
        btn_frame.pack(pady=(16, 20))

        self.btn_start = tk.Button(
            btn_frame, text="开始",
            font=("PingFang SC", 14, "bold"),
            width=8, height=1,
            relief="flat", bd=0, cursor="hand2",
            command=self._toggle_start
        )
        self.btn_start.pack(side="left", padx=8)

        self.btn_reset = tk.Button(
            btn_frame, text="重置",
            font=("PingFang SC", 13),
            width=5, height=1,
            relief="flat", bd=0, cursor="hand2",
            command=self._reset_timer
        )
        self.btn_reset.pack(side="left", padx=8)

        # 底部统计
        self.stats_var = tk.StringVar(value="今日已完成: 0 个番茄")
        self._today_count = 0
        stats_lbl = tk.Label(
            self.outer,
            textvariable=self.stats_var,
            font=("PingFang SC", 11),
        )
        stats_lbl.pack(pady=(0, 14))
        self._stats_lbl = stats_lbl

    # ── 主题应用 ─────────────────────────────────────────

    def _apply_theme(self):
        t = THEMES[self.mode]
        root = self.root

        root.config(bg=t["bg"])
        self.outer.config(bg=t["bg"])
        self.canvas.config(bg=t["bg"])

        # 更新轨道、弧线颜色
        self.canvas.itemconfig(self._track_id, outline=t["track"])
        self.canvas.itemconfig(self._arc_id,   outline=t["arc"])
        self.canvas.itemconfig(self._time_id,  fill="#FFFFFF")
        self.canvas.itemconfig(self._mode_id,  fill=t["label"])

        # 模式标签栏
        for frame_widget in self.outer.winfo_children():
            if isinstance(frame_widget, tk.Frame):
                frame_widget.config(bg=t["bg"])
                for child in frame_widget.winfo_children():
                    if isinstance(child, (tk.Button, tk.Label)):
                        child.config(bg=t["bg"], fg="#888899",
                                     activebackground=t["bg"],
                                     activeforeground=t["primary"])
        # 高亮当前模式 tab
        for mode, btn in self.tab_btns.items():
            if mode == self.mode:
                btn.config(fg=t["primary"], font=("PingFang SC", 12, "bold"))
            else:
                btn.config(fg="#666688", font=("PingFang SC", 12))

        # 开始/重置按钮
        self.btn_start.config(
            bg=t["btn_bg"], fg=t["btn_fg"],
            activebackground=t["arc"], activeforeground=t["btn_fg"]
        )
        self.btn_reset.config(
            bg=t["panel"], fg="#AAAACC",
            activebackground=t["track"], activeforeground="#FFFFFF"
        )

        # 计数点
        for lbl in self._dot_labels:
            lbl.config(bg=t["bg"], fg=t["arc"] if lbl.cget("text") == "●" else t["track"])

        self._stats_lbl.config(bg=t["bg"], fg="#666688")

    # ── 计时逻辑 ─────────────────────────────────────────

    def _mode_secs(self, mode):
        mapping = {
            "work":        self.config["work_mins"] * 60,
            "short_break": self.config["short_break_mins"] * 60,
            "long_break":  self.config["long_break_mins"] * 60,
        }
        return mapping[mode]

    def _tick(self):
        if not self.running:
            return
        if self.remaining > 0:
            self.remaining -= 1
            self._update_display()
            self._after_id = self.root.after(1000, self._tick)
        else:
            self._timer_done()

    def _timer_done(self):
        self.running = False
        play_sound()
        self._update_display()

        if self.mode == "work":
            self.pomodoro_count += 1
            self._today_count  += 1
            self.stats_var.set(f"今日已完成: {self._today_count} 个番茄")
            self._update_dots()

            if self.pomodoro_count >= self.config["pomodoros_before_long"]:
                self.pomodoro_count = 0
                next_mode = "long_break"
                msg = f"太棒了！完成了 {self.config['pomodoros_before_long']} 个番茄！\n休息 {self.config['long_break_mins']} 分钟吧。"
            else:
                next_mode = "short_break"
                msg = f"专注时间结束！\n休息 {self.config['short_break_mins']} 分钟。"

            self.root.lift()
            self.root.bell()
            if messagebox.askyesno("番茄完成", msg + "\n\n现在开始休息？", parent=self.root):
                self._switch_mode(next_mode, auto_start=self.config["auto_start_breaks"])
            else:
                self._switch_mode(next_mode, auto_start=False)
        else:
            self.root.lift()
            self.root.bell()
            if messagebox.askyesno("休息结束", "休息时间结束！\n\n开始新的专注？", parent=self.root):
                self._switch_mode("work", auto_start=self.config["auto_start_work"])
            else:
                self._switch_mode("work", auto_start=False)

    def _toggle_start(self):
        if self.running:
            # 暂停
            self.running = False
            if self._after_id:
                self.root.after_cancel(self._after_id)
            self.btn_start.config(text="继续")
        else:
            # 开始 / 继续
            self.running = True
            self.btn_start.config(text="暂停")
            self._tick()

    def _reset_timer(self):
        self.running = False
        if self._after_id:
            self.root.after_cancel(self._after_id)
        self.remaining = self.total_secs
        self.btn_start.config(text="开始")
        self._update_display()

    def _switch_mode(self, mode, auto_start=False):
        self.running = False
        if self._after_id:
            self.root.after_cancel(self._after_id)
        self.mode = mode
        self.total_secs = self._mode_secs(mode)
        self.remaining  = self.total_secs
        self.btn_start.config(text="开始")
        self.canvas.itemconfig(self._mode_id, text=MODE_NAMES[mode])
        self._apply_theme()
        self._update_display()
        if auto_start:
            self._toggle_start()

    # ── 显示更新 ─────────────────────────────────────────

    def _update_display(self):
        mins = self.remaining // 60
        secs = self.remaining % 60
        self.canvas.itemconfig(self._time_id, text=f"{mins:02d}:{secs:02d}")

        # 更新弧线进度
        frac    = self.remaining / max(self.total_secs, 1)
        extent  = -360 * frac
        self.canvas.itemconfig(self._arc_id, extent=extent)

        # 更新窗口标题
        mode_label = MODE_NAMES[self.mode]
        self.root.title(f"{mins:02d}:{secs:02d} — {mode_label} · 番茄钟")

    def _update_dots(self):
        t = THEMES[self.mode]
        n = self.config["pomodoros_before_long"]
        # 确保点的数量匹配
        for i, lbl in enumerate(self._dot_labels):
            if i < self.pomodoro_count:
                lbl.config(text="●", fg=t["arc"])
            else:
                lbl.config(text="○", fg=t["track"])

    # ── 设置窗口 ─────────────────────────────────────────

    def _open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("时间设置")
        win.resizable(False, False)
        win.grab_set()

        t = THEMES[self.mode]
        win.config(bg=t["bg"], padx=24, pady=20)

        fields = [
            ("专注时长 (分钟)",  "work_mins"),
            ("短休息时长 (分钟)", "short_break_mins"),
            ("长休息时长 (分钟)", "long_break_mins"),
            ("几个番茄后长休息", "pomodoros_before_long"),
        ]

        entries = {}
        for i, (label, key) in enumerate(fields):
            tk.Label(win, text=label, bg=t["bg"], fg="#CCCCDD",
                     font=("PingFang SC", 12)).grid(row=i, column=0, sticky="w", pady=6)
            var = tk.StringVar(value=str(self.config[key]))
            ent = tk.Entry(win, textvariable=var, width=6,
                           font=("Helvetica", 13), justify="center",
                           bg=t["panel"], fg="#FFFFFF", insertbackground="#FFFFFF",
                           relief="flat", bd=4)
            ent.grid(row=i, column=1, padx=(16, 0), pady=6)
            entries[key] = var

        # 自动开始选项
        auto_break_var = tk.BooleanVar(value=self.config["auto_start_breaks"])
        auto_work_var  = tk.BooleanVar(value=self.config["auto_start_work"])

        cb_style = dict(bg=t["bg"], fg="#CCCCDD", selectcolor=t["panel"],
                        activebackground=t["bg"], activeforeground=t["arc"],
                        font=("PingFang SC", 12))
        r = len(fields)
        tk.Checkbutton(win, text="完成后自动开始休息", variable=auto_break_var,
                       **cb_style).grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 4))
        tk.Checkbutton(win, text="休息后自动开始专注", variable=auto_work_var,
                       **cb_style).grid(row=r+1, column=0, columnspan=2, sticky="w", pady=4)

        def _save():
            try:
                for key, var in entries.items():
                    val = int(var.get())
                    if val <= 0:
                        raise ValueError
                    self.config[key] = val
                self.config["auto_start_breaks"] = auto_break_var.get()
                self.config["auto_start_work"]   = auto_work_var.get()
            except ValueError:
                messagebox.showerror("输入错误", "请输入正整数", parent=win)
                return
            save_config(self.config)
            # 重建计数点（数量可能变化）
            self._rebuild_dots()
            # 刷新当前模式时长
            self.total_secs = self._mode_secs(self.mode)
            self.remaining  = self.total_secs
            if not self.running:
                self._reset_timer()
            win.destroy()

        tk.Button(win, text="保存", command=_save,
                  bg=t["btn_bg"], fg=t["btn_fg"],
                  font=("PingFang SC", 13, "bold"),
                  width=10, relief="flat", bd=0, cursor="hand2",
                  activebackground=t["arc"]).grid(
            row=r+2, column=0, columnspan=2, pady=(18, 4))

    def _rebuild_dots(self):
        # 销毁旧的点
        for lbl in self._dot_labels:
            lbl.destroy()
        self._dot_labels.clear()

        # 找到 dots_frame（outer 中的第三个 Frame）
        frames = [w for w in self.outer.winfo_children() if isinstance(w, tk.Frame)]
        # dots_frame 是第二个 Frame（第一个是 tab_frame，第三个是 btn_frame）
        dots_frame = frames[1] if len(frames) > 1 else None
        if dots_frame is None:
            return

        t = THEMES[self.mode]
        n = self.config["pomodoros_before_long"]
        for _ in range(n):
            lbl = tk.Label(dots_frame, text="○", font=("Arial", 16),
                           bg=t["bg"], fg=t["track"])
            lbl.pack(side="left", padx=3)
            self._dot_labels.append(lbl)
        self.pomodoro_count = 0

    def _reset_stats(self):
        if messagebox.askyesno("重置", "确认重置今日番茄记录？", parent=self.root):
            self._today_count = 0
            self.pomodoro_count = 0
            self.stats_var.set("今日已完成: 0 个番茄")
            self._update_dots()

    def _on_close(self):
        self.running = False
        if self._after_id:
            self.root.after_cancel(self._after_id)
        self.root.destroy()


# ── 启动 ─────────────────────────────────────────────────

def main():
    root = tk.Tk()

    # macOS 高分辨率支持
    try:
        root.tk.call("tk", "scaling", 2.0)
    except Exception:
        pass

    # 设置窗口尺寸居中
    w, h = 360, 520
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    x = (screen_w - w) // 2
    y = (screen_h - h) // 3
    root.geometry(f"{w}x{h}+{x}+{y}")

    app = PomodoroApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
