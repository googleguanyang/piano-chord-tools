#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
桌面和弦小窗（纯文字 · 静音）

- 无边框、置顶的独立小窗口，默认只显示当前和弦名（可选显示极简构成音）
- 按设定间隔自动随机换和弦，或切换为「手动」模式（双击 / F5 换一批）
- 支持三和弦 / 七和弦 / 挂留六九和弦共 16 种，支持全 12 音 / 仅白键 / 仅黑键
- 支持单击某行打卡（变暗标记已练），顶部 2px 极细进度条兼作暂停提示
- 不播放任何声音，也不依赖任何音频库

用法：
    双击 和弦小窗.vbs
    或 pythonw chord_mini.py
    或 python chord_mini.py --interval 1.5 --types min,m7 --accidental flat

快捷键：空格 暂停/继续 · F5 立刻换一批（右键菜单点击退出）
鼠标：左键单击某行打卡 · 左键双击立刻换一批 · 拖动移动 · 四边/四角缩放 · 右键菜单
"""

import argparse
import json
import os
import random
import sys
import time

if getattr(sys, "frozen", False):
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from chord_gen import (  # noqa: E402
    BLACK_KEYS, CHORD_TYPES, EXT_KEYS, FLAT, SEVENTH_KEYS, SHARP,
    TRIAD_KEYS, WHITE_KEYS, build_chord, parse_note, parse_roots,
)


def _resolve_config_path():
    primary = os.path.join(HERE, "chord_mini.json")
    if os.path.exists(primary) or os.access(HERE, os.W_OK):
        return primary
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    fallback_dir = os.path.join(appdata, "ChordMini")
    try:
        os.makedirs(fallback_dir, exist_ok=True)
        return os.path.join(fallback_dir, "chord_mini.json")
    except Exception:
        return primary


CONFIG_PATH = _resolve_config_path()

BG = "#0f141b"
DEFAULT_FG = "#e6edf3"
DONE_FG = "#384454"
NOTES_FG = "#6f7f93"
PROG_RUN = "#3c6391"
PROG_PAUSE = "#e3b341"
POMO_WORK_BAR_BG = "#162842"
POMO_WORK_FILL = "#244573"
POMO_WORK_FG = "#8cc8ff"
BREAK_WIN_BG = "#0c2920"
BREAK_CHORD_FG = "#3e705e"
BREAK_NOTES_FG = "#2f5749"
POMO_BREAK_BAR_BG = "#164f3c"
POMO_BREAK_FILL = "#25785c"
POMO_BREAK_FG = "#b2ffe4"
POMO_BREAK_BORDER = "#39d996"
POMO_PAUSE_BAR_BG = "#3b2a0e"
POMO_PAUSE_FILL = "#5c4114"
POMO_PAUSE_FG = "#f7c948"
POMO_PAUSE_BORDER = "#d49b27"
SEP_COLOR = "#1b2636"
BREAK_SEP_COLOR = "#164234"
DEFAULT_FONT = "Microsoft YaHei UI"
PANEL_BG, PANEL_FG = "#1b2330", "#e6edf3"

# 按和弦性质着色
TYPE_COLORS = {
    "maj": "#59c2ff", "maj7": "#59c2ff", "7": "#59c2ff",
    "6": "#59c2ff", "9": "#59c2ff", "maj9": "#59c2ff",
    "min": "#c792ea", "m7": "#c792ea", "m7b5": "#c792ea",
    "m6": "#c792ea", "m9": "#c792ea",
    "dim": "#ff9f6b", "dim7": "#ff9f6b",
    "aug": "#e3b341",
    "sus4": "#5fd3b3", "7sus4": "#5fd3b3",
}

DEFAULTS = {
    "interval": 2.0,            # 0 表示手动模式（不自动刷新）
    "count": 1,                 # 同时显示的和弦个数
    "types": ["min", "maj", "maj7", "m7"],
    "accidental": "sharp",      # sharp | flat | mixed
    "spelling": "auto",         # auto | simple
    "root_mode": "all",         # all | white | black | custom
    "root_list": "",
    "show_notes": False,        # 是否在和弦名下方显示极简构成音
    "show_progress": True,      # 顶部 2px 倒计时 / 暂停提示条
    "octave": 4,
    "font": DEFAULT_FONT,
    "width": 420,
    "height": 180,
    "x": None,
    "y": None,
    "topmost": True,
    "opacity": 0.85,            # 窗口不透明度
    "hover_solid": True,        # 鼠标移入时变清晰
    "focus_on_hover": True,     # 鼠标移入时激活窗口（保证第一次点击不被吞）
    "layout": "vertical",       # vertical 竖排 | horizontal 横排长条
    "pomo_enabled": False,      # 是否开启极简番茄计时器（纯视觉静音）
    "pomo_pos": "top",          # top 顶部 | bottom 底部
    "pomo_work": 25,            # 专注分钟数
    "pomo_break": 5,            # 休息分钟数
}

_MUTEX_HANDLE = None


def acquire_single_instance():
    """Windows 下防止重复双击叠出多个无边框窗口。"""
    global _MUTEX_HANDLE
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Local\\ChordMiniWindowMutex_v1")
        if not handle:
            return True
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _MUTEX_HANDLE = handle
        return True
    except Exception:
        return True


def virtual_screen_bounds(root):
    """获取可见桌面范围（Windows 支持多显示器虚拟桌面）。"""
    if os.name == "nt":
        try:
            import ctypes
            u = ctypes.windll.user32
            vx = u.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
            vy = u.GetSystemMetrics(77)   # SM_YVIRTUALSCREEN
            vw = u.GetSystemMetrics(78)   # SM_CXVIRTUALSCREEN
            vh = u.GetSystemMetrics(79)   # SM_CYVIRTUALSCREEN
            if vw > 0 and vh > 0:
                return vx, vy, vx + vw, vy + vh
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def dpi_aware():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def load_config():
    cfg = dict(DEFAULTS)
    data = {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            data = raw
            for k in DEFAULTS:
                if k in data:
                    cfg[k] = data[k]
    except Exception:
        data = {}

    # 旧版字段迁移：flat / simple → accidental / spelling
    if "accidental" not in data and data.get("flat") is True:
        cfg["accidental"] = "flat"
    if "spelling" not in data and data.get("simple") is True:
        cfg["spelling"] = "simple"

    # 兜底校正
    try:
        iv = float(cfg["interval"])
        cfg["interval"] = 0.0 if iv <= 0 else min(86400.0, max(0.2, iv))
    except Exception:
        cfg["interval"] = DEFAULTS["interval"]
    types = [t for t in (cfg.get("types") or []) if t in CHORD_TYPES]
    cfg["types"] = types or list(DEFAULTS["types"])
    if cfg.get("accidental") not in ("sharp", "flat", "mixed", "practical"):
        cfg["accidental"] = "sharp"
    if cfg.get("spelling") not in ("auto", "simple"):
        cfg["spelling"] = "auto"
    if cfg.get("root_mode") not in ("all", "white", "black", "custom"):
        cfg["root_mode"] = "all"
    try:
        cfg["count"] = max(1, min(12, int(cfg.get("count") or 1)))
    except Exception:
        cfg["count"] = 1
    cfg["width"] = max(50, int(cfg.get("width") or 420))
    cfg["height"] = max(34, int(cfg.get("height") or 180))
    try:
        cfg["opacity"] = min(1.0, max(0.3, float(cfg.get("opacity", 1.0))))
    except Exception:
        cfg["opacity"] = DEFAULTS["opacity"]
    cfg["hover_solid"] = bool(cfg.get("hover_solid", True))
    cfg["focus_on_hover"] = bool(cfg.get("focus_on_hover", True))
    cfg["show_notes"] = bool(cfg.get("show_notes", False))
    cfg["show_progress"] = bool(cfg.get("show_progress", True))
    if not isinstance(cfg.get("font"), str) or not cfg["font"].strip():
        cfg["font"] = DEFAULT_FONT
    cfg.pop("flat", None)
    cfg.pop("simple", None)
    return cfg


def save_config(cfg):
    if cfg.get("_selftest"):
        return
    out = {k: v for k, v in cfg.items() if not k.startswith("_")}
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class ChordWindow:
    SECONDS = (0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 15.0, 30.0)
    MINUTES = (60.0, 120.0, 300.0, 600.0, 900.0, 1800.0, 3600.0)
    COUNTS = (1, 2, 3, 4, 6, 8, 12)
    POMO_PRESETS = ((15, 3), (25, 5), (45, 10))

    def __init__(self, cfg, roots=None, selftest=False):
        import tkinter as tk
        import tkinter.font as tkfont

        self.tk = tk
        self.tkfont = tkfont
        self.cfg = cfg
        self.roots = roots or []
        self.selftest = selftest
        self.paused = False
        self.timer = None
        self._prog_job = None
        self._next_tick_at = 0.0
        self.pomo_phase = "work"     # "work" | "break"
        self.pomo_paused = False
        self.pomo_remaining = max(1, int(cfg.get("pomo_work", 25))) * 60.0
        self._pomo_last_ts = time.monotonic()
        self._pomo_job = None
        self._pomo_flash_job = None
        self._pomo_paused_chords = False
        self._pomo_rect = None
        self._pomo_reset_rect = None
        self._pomo_skip_rect = None
        self._press_in_pomo = False
        self._press_in_pomo_reset = False
        self._press_in_pomo_skip = False
        self._pomo_drawn_text = ""
        self._pomo_drawn_text_fits = True
        self._edge = None
        self._geo0 = (0, 0, 0, 0)
        self._px = self._py = 0
        self._press_row = -1
        self._just_flipped = False
        self._fit_job = None
        self._hover = False
        self._hover_job = None
        self._panel = None
        self._panel_vars = {}
        self._panel_refreshers = []
        self._last_press_t = 0.0
        self._last_press_x = self._last_press_y = -9999
        self.bag = []
        self.current = []       # [(root_tuple, ctype_key), ...]
        self.current_chords = []
        self.done_rows = set()  # 单击打卡已练的行索引
        self.rows = []          # [(container, name_label, notes_label), ...]

        self.root = tk.Tk()
        self.root.title("和弦小窗")
        self.root.overrideredirect(True)
        self.root.configure(bg=BG)
        if cfg.get("topmost", True):
            self.root.attributes("-topmost", True)

        w, h = max(50, int(cfg["width"])), max(34, int(cfg["height"]))
        self.row_count = max(1, int(cfg.get("count", 1)))

        vx0, vy0, vx1, vy1 = virtual_screen_bounds(self.root)
        x, y = cfg.get("x"), cfg.get("y")
        if x is None or y is None:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            x, y = sw - w - 48, sh - h - 120
        else:
            # 屏幕边界保护：确保窗口至少大部分在当前可见桌面内
            if x + w < vx0 + 40 or x > vx1 - 40:
                x = max(vx0 + 20, vx1 - w - 48)
            if y + h < vy0 + 40 or y > vy1 - 40:
                y = max(vy0 + 20, min(vy1 - h - 60, vy0 + 40))
        self.root.geometry(f"{w}x{h}+{int(x)}+{int(y)}")

        self.frame = tk.Frame(self.root, bg=BG, bd=0, highlightthickness=0)
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)

        # 顶部 2px 极细倒计时 / 暂停提示条
        self.prog_canvas = tk.Canvas(self.frame, height=2, bg=BG, bd=0, highlightthickness=0)
        self.prog_canvas.pack(side="top", fill="x")
        self._prog_bar = self.prog_canvas.create_rectangle(0, 0, 0, 2, fill=PROG_RUN, width=0)

        # 主和弦画布（单 Canvas 直绘和弦与番茄条，零嵌套留白与挤压，缩放丝滑）
        self.canvas = tk.Canvas(self.frame, width=1, height=1, bg=BG, bd=0, highlightthickness=0)
        self.canvas.pack(side="top", fill="both", expand=True)
        self._bind_enter_leave(self.canvas)

        self.font = tkfont.Font(family=cfg["font"], size=-64, weight="bold")
        self.notes_font = tkfont.Font(family=cfg["font"], size=-14)
        self.pomo_font = tkfont.Font(family=cfg["font"], size=-12, weight="bold")
        self.pomo_sub_font = tkfont.Font(family=cfg["font"], size=-10, weight="bold")
        self.pomo_btn_font = tkfont.Font(family=cfg["font"], size=-12)
        self._type_vars = {k: tk.BooleanVar(value=k in cfg["types"]) for k in CHORD_TYPES}

        self._build_rows(cfg.get("count", 1))
        self._apply_pomo_bar_layout()
        self._apply_alpha()

        # 事件绑定（鼠标事件只绑在顶层窗口上；子控件会冒泡）
        self.root.bind("<Button-1>", self.on_press)
        self.root.bind("<B1-Motion>", self.on_drag)
        self.root.bind("<ButtonRelease-1>", self.on_release)
        self.root.bind("<Double-Button-1>", self.on_double_click)
        self.root.bind("<Button-3>", self._open_panel)
        self.root.bind("<Motion>", self.on_motion)
        self.root.bind("<Configure>", self.on_configure)
        self.root.bind("<space>", lambda e: self.toggle_pause())
        self.root.bind("<F5>", lambda e: self.flip())
        self.root.bind("<KeyPress-t>", lambda e: self.toggle_pomo_pause())
        self.root.bind("<KeyPress-T>", lambda e: self.toggle_pomo_pause())
        self.root.bind("<Enter>", self.on_enter)
        self.root.bind("<Leave>", self.on_leave)

        if not self.roots:
            self.rebuild_roots()

        self.root.update_idletasks()
        self.fit_font()
        self.refill_bag()
        self.tick()
        self._start_progress_loop()
        self._pomo_update_badge()
        if self.cfg.get("pomo_enabled", False):
            self._pomo_start_loop()
        try:
            self.root.focus_force()
        except Exception:
            pass

        if selftest:
            self.root.after(700, lambda: self.root.event_generate("<space>"))
            self.root.after(1200, lambda: self.root.event_generate("<space>"))
            self.root.after(1700, self.quit)

    # ── 行 ───────────────────────────────────────────────
    @property
    def label(self):
        """兼容单行用法，返回第一行主标签。"""
        return self.rows[0][1] if self.rows else None

    def _bind_enter_leave(self, widget):
        widget.bind("<Enter>", self.on_enter)
        widget.bind("<Leave>", self.on_leave)

    def _grid_dims(self):
        """返回当前布局的 (列数, 行数)。"""
        n = max(1, len(self.rows))
        layout = self.cfg.get("layout", "vertical")
        if layout == "horizontal":
            return n, 1
        if layout == "grid" and n > 1:
            return 2, (n + 1) // 2
        return 1, n

    def _build_rows(self, n):
        self.row_count = max(1, int(n))
        self.rows = [None] * self.row_count

    def _layout_regions(self, cw, ch):
        """将画布精确切分为 (chord_rect, pomo_rect)，优先保证番茄时间与按钮清晰不缩水。"""
        if not self.cfg.get("pomo_enabled", False):
            return (0.0, 0.0, float(cw), float(ch)), None
        pos = self.cfg.get("pomo_pos", "top")
        horiz = (self.cfg.get("layout", "vertical") == "horizontal")
        if horiz:
            pomo_w = max(72.0, min(132.0, round(cw * 0.25)))
            pomo_w = min(pomo_w, max(54.0, cw * 0.48))
            if pos == "top":
                return (pomo_w, 0.0, float(cw), float(ch)), (0.0, 0.0, pomo_w, float(ch))
            return (0.0, 0.0, float(cw) - pomo_w, float(ch)), (float(cw) - pomo_w, 0.0, float(cw), float(ch))
        # 竖排 / 双列：宽窗单行 28px，窄窗自动双行 40px（第 1 行时间 + 第 2 行 ⏸ ↺ ⏭ 按钮）
        target_h = 28.0 if cw >= 156.0 else 40.0
        pomo_h = min(target_h, max(28.0, ch * 0.55))
        if pos == "top":
            return (0.0, pomo_h, float(cw), float(ch)), (0.0, 0.0, float(cw), pomo_h)
        return (0.0, 0.0, float(cw), float(ch) - pomo_h), (0.0, float(ch) - pomo_h, float(cw), float(ch))

    def _fit_single_line_font(self, font_obj, text, max_w, max_h, min_px=8, max_px=18):
        """像素级二分缩字，保证单行番茄文本严格不超出可用宽高。"""
        cap_h = max(min_px, min(max_px, int(max_h * 0.78)))
        lo, hi = min_px, cap_h
        best = min_px
        while lo <= hi:
            mid = (lo + hi) // 2
            font_obj.configure(size=-mid)
            if font_obj.measure(text) <= max_w:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        font_obj.configure(size=-best)
        return best, font_obj.measure(text) <= max_w + 1

    def _draw_pomo_region(self, pomo_rect):
        """在主画布内直接绘制番茄条：状态强反差底色 + 动态进度底纹 + 三档自适应排版。"""
        self._pomo_rect = pomo_rect
        self._pomo_reset_rect = None
        self._pomo_skip_rect = None
        if not pomo_rect:
            self._pomo_drawn_text = ""
            self._pomo_drawn_text_fits = True
            return

        x0, y0, x1, y1 = pomo_rect
        pw = max(1.0, x1 - x0)
        ph = max(1.0, y1 - y0)
        horiz = (self.cfg.get("layout", "vertical") == "horizontal")
        is_break = (self.pomo_phase == "break")

        if self.pomo_paused:
            bar_bg, fill_bg, fg = POMO_PAUSE_BAR_BG, POMO_PAUSE_FILL, POMO_PAUSE_FG
        elif is_break:
            bar_bg, fill_bg, fg = POMO_BREAK_BAR_BG, POMO_BREAK_FILL, POMO_BREAK_FG
        else:
            bar_bg, fill_bg, fg = POMO_WORK_BAR_BG, POMO_WORK_FILL, POMO_WORK_FG

        total_sec = max(60.0, int(self.cfg.get("pomo_break" if is_break else "pomo_work", 5 if is_break else 25)) * 60.0)
        ratio = max(0.0, min(1.0, self.pomo_remaining / total_sec))

        # 番茄条底色 + 实时缩短的进度底纹
        self.canvas.create_rectangle(x0, y0, x1, y1, fill=bar_bg, width=0)
        if ratio > 0.005:
            self.canvas.create_rectangle(x0, y0, x0 + pw * ratio, y1, fill=fill_bg, width=0)

        # 与和弦区之间的清晰分隔线
        pos = self.cfg.get("pomo_pos", "top")
        div_col = POMO_BREAK_BORDER if is_break else (POMO_PAUSE_BORDER if self.pomo_paused else "#2b4d78")
        if horiz:
            dx = x1 - 1 if pos == "top" else x0
            self.canvas.create_line(dx, y0, dx, y1, fill=div_col, width=1)
        else:
            dy = y1 - 1 if pos == "top" else y0
            self.canvas.create_line(x0, dy, x1, dy, fill=div_col, width=1)

        t_str = self._fmt_pomo(self.pomo_remaining)
        cx = (x0 + x1) * 0.5
        cy = (y0 + y1) * 0.5

        # 档位 1：宽裕单行（非横排且宽度 >= 156px，左时间 + 右 ⏸ ↺ ⏭）
        if (not horiz) and pw >= 156.0 and ph >= 20.0:
            btn_zone = 62.0
            avail_w = max(20.0, pw - btn_zone - 12.0)
            if self.pomo_paused:
                label = f"暂停 {t_str}" if not is_break else f"休停 {t_str}"
            else:
                label = f"休息 {t_str}" if is_break else f"专注 {t_str}"
            px, fits = self._fit_single_line_font(self.pomo_font, label, avail_w, ph, min_px=10, max_px=14)
            self.canvas.create_text(
                x0 + 8.0, cy, text=label, fill=fg, font=self.pomo_font, anchor="w",
            )
            self.pomo_btn_font.configure(size=-max(10, min(14, px)))
            pause_icon = "▶" if self.pomo_paused else "⏸"
            self.canvas.create_text(
                x1 - 50.0, cy, text=pause_icon, fill=fg, font=self.pomo_btn_font, anchor="center",
            )
            self.canvas.create_text(
                x1 - 31.0, cy, text="↺", fill=fg, font=self.pomo_btn_font, anchor="center",
            )
            self.canvas.create_text(
                x1 - 12.0, cy, text="⏭", fill=fg, font=self.pomo_btn_font, anchor="center",
            )
            self._pomo_reset_rect = (x1 - 40.5, y0, x1 - 21.5, y1)
            self._pomo_skip_rect = (x1 - 21.5, y0, x1, y1)
            self._pomo_drawn_text = label
            self._pomo_drawn_text_fits = fits
            return

        # 档位 2：窄窗 & 横排侧栏统一双行模式（第 1 行时间 + 第 2 行 ⏸ ↺ ⏭ 按钮，永不隐藏）
        row_split = y0 + ph * 0.52
        top_h = max(12.0, row_split - y0)
        bot_h = max(12.0, y1 - row_split)
        avail_w = max(18.0, pw - 6.0)
        if pw >= 84.0:
            label = ("暂停 " if self.pomo_paused else ("休息 " if is_break else "专注 ")) + t_str
        elif pw >= 56.0:
            label = ("停" if self.pomo_paused else ("休" if is_break else "专")) + " " + t_str
        else:
            label = t_str
        _, fits = self._fit_single_line_font(self.pomo_font, label, avail_w, top_h, min_px=9, max_px=14)
        if not fits and label != t_str:
            label = t_str
            _, fits = self._fit_single_line_font(self.pomo_font, label, avail_w, top_h, min_px=9, max_px=14)
        self.canvas.create_text(
            cx, y0 + top_h * 0.52, text=label, fill=fg, font=self.pomo_font, anchor="center",
        )

        # 第 2 行：三等分独立控制按钮（⏸/▶、↺ 重置、⏭ 跳过）
        btn_px = max(9, min(13, int(bot_h * 0.72), int(pw / 4.2)))
        self.pomo_btn_font.configure(size=-btn_px)
        pause_icon = "▶" if self.pomo_paused else "⏸"
        by = row_split + bot_h * 0.5
        third = pw / 3.0
        self.canvas.create_text(x0 + third * 0.5, by, text=pause_icon, fill=fg, font=self.pomo_btn_font, anchor="center")
        self.canvas.create_text(x0 + third * 1.5, by, text="↺", fill=fg, font=self.pomo_btn_font, anchor="center")
        self.canvas.create_text(x0 + third * 2.5, by, text="⏭", fill=fg, font=self.pomo_btn_font, anchor="center")
        self._pomo_reset_rect = (x0 + third, row_split, x0 + third * 2.0, y1)
        self._pomo_skip_rect = (x0 + third * 2.0, row_split, x1, y1)
        self._pomo_drawn_text = label
        self._pomo_drawn_text_fits = fits

    def _row_index_at_pos(self, x_root, y_root):
        """根据屏幕坐标判断点中了第几个和弦格（自动兼容竖排/双列/横排与内置番茄条）。"""
        n = len(self.rows)
        if n <= 0:
            return -1
        rx = self.canvas.winfo_rootx()
        ry = self.canvas.winfo_rooty()
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        lx = x_root - rx
        ly = y_root - ry
        (cx0, cy0, cx1, cy1), _ = self._layout_regions(cw, ch)
        if not (cx0 <= lx < cx1 and cy0 <= ly < cy1):
            return -1
        rw = max(1.0, cx1 - cx0)
        rh = max(1.0, cy1 - cy0)
        cols, rows = self._grid_dims()
        c = min(cols - 1, max(0, int((lx - cx0) * cols / rw)))
        r = min(rows - 1, max(0, int((ly - cy0) * rows / rh)))
        idx = r * cols + c
        return idx if idx < n else -1

    def _row_index_at_y(self, y_root):
        """兼容旧调用。"""
        return self._row_index_at_pos(self.canvas.winfo_rootx() + 1, y_root)

    def _redraw_canvas(self):
        """在单 Canvas 上直接绘制全部和弦格、分隔线、构成音与番茄计时条。"""
        try:
            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()
            if cw <= 2 or ch <= 2:
                return
            is_break = bool(self.cfg.get("pomo_enabled", False) and self.pomo_phase == "break")
            win_bg = BREAK_WIN_BG if is_break else BG
            sep_col = BREAK_SEP_COLOR if is_break else SEP_COLOR
            self.canvas.configure(bg=win_bg)
            self.prog_canvas.configure(bg=win_bg)
            self.frame.configure(bg=win_bg)

            self.canvas.delete("all")
            (cx0, cy0, cx1, cy1), pomo_rect = self._layout_regions(cw, ch)
            rw = max(1.0, cx1 - cx0)
            rh = max(1.0, cy1 - cy0)

            n = max(1, len(self.rows))
            cols, rows = self._grid_dims()
            cell_w = rw / cols
            cell_h = rh / rows
            show_notes = bool(self.cfg.get("show_notes", False))

            # 极淡分隔线（横排竖线 / 双列网格线）
            if cols > 1:
                pad_y = min(8.0, cell_h * 0.14)
                for c in range(1, cols):
                    x = cx0 + c * cell_w
                    self.canvas.create_line(x, cy0 + pad_y, x, cy1 - pad_y, fill=sep_col, width=1)
            if rows > 1 and cols > 1:
                pad_x = min(8.0, cell_w * 0.1)
                for r in range(1, rows):
                    y = cy0 + r * cell_h
                    self.canvas.create_line(cx0 + pad_x, y, cx1 - pad_x, y, fill=sep_col, width=1)

            for idx in range(min(n, len(self.current_chords))):
                c = self.current_chords[idx]
                col = idx % cols
                row = idx // cols
                cx = cx0 + (col + 0.5) * cell_w
                y0 = cy0 + row * cell_h
                done = idx in self.done_rows
                if is_break:
                    fg = BREAK_NOTES_FG if done else BREAK_CHORD_FG
                    nfg = BREAK_NOTES_FG
                else:
                    fg = DONE_FG if done else TYPE_COLORS.get(c["type"], DEFAULT_FG)
                    nfg = DONE_FG if done else NOTES_FG
                if show_notes:
                    self.canvas.create_text(
                        cx, y0 + cell_h * 0.39, text=c["name"],
                        fill=fg, font=self.font, anchor="center",
                    )
                    self.canvas.create_text(
                        cx, y0 + cell_h * 0.80, text=" ".join(c["notes"]),
                        fill=nfg, font=self.notes_font, anchor="center",
                    )
                else:
                    self.canvas.create_text(
                        cx, y0 + cell_h * 0.50, text=c["name"],
                        fill=fg, font=self.font, anchor="center",
                    )

            self._draw_pomo_region(pomo_rect)
        except Exception:
            pass

    # ── 顶部进度条 / 暂停指示 ────────────────────────────
    def _start_progress_loop(self):
        if self._prog_job:
            try:
                self.root.after_cancel(self._prog_job)
            except Exception:
                pass
        self._update_progress_bar()

    def _update_progress_bar(self):
        self._prog_job = None
        try:
            w = max(1, self.prog_canvas.winfo_width())
            iv = float(self.cfg.get("interval", 0.0))
            show = bool(self.cfg.get("show_progress", True))
            if not show:
                self.prog_canvas.coords(self._prog_bar, 0, 0, 0, 2)
            elif self.paused:
                self.prog_canvas.coords(self._prog_bar, 0, 0, w, 2)
                self.prog_canvas.itemconfigure(self._prog_bar, fill=PROG_PAUSE)
            elif iv <= 0:
                # 手动模式：不显示倒计时条
                self.prog_canvas.coords(self._prog_bar, 0, 0, 0, 2)
            else:
                rem = max(0.0, self._next_tick_at - time.monotonic())
                ratio = max(0.0, min(1.0, rem / iv))
                self.prog_canvas.coords(self._prog_bar, 0, 0, int(w * ratio), 2)
                self.prog_canvas.itemconfigure(self._prog_bar, fill=PROG_RUN)
        except Exception:
            return
        self._prog_job = self.root.after(120, self._update_progress_bar)

    # ── 极简番茄计时器（纯视觉静音 · 专注/休息循环）─────────
    @staticmethod
    def _fmt_pomo(seconds):
        s = max(0, int(round(seconds)))
        return f"{s // 60:02d}:{s % 60:02d}"

    def _pomo_badge_click(self, _e=None):
        if self.cfg.get("pomo_enabled", False):
            self.toggle_pomo_pause()
        return "break"

    def _pomo_skip_click(self, _e=None):
        if self.cfg.get("pomo_enabled", False):
            self.skip_pomo_phase()
        return "break"

    def _apply_pomo_bar_layout(self):
        """单 Canvas 分区模式下，直接刷新外框状态与字体重排。"""
        try:
            self._pomo_update_badge()
            self.fit_font()
        except Exception:
            pass

    def _pomo_update_badge(self):
        try:
            en = bool(self.cfg.get("pomo_enabled", False))
            if not self._pomo_flash_job:
                if not en:
                    self.frame.configure(highlightthickness=0)
                elif self.pomo_paused:
                    self.frame.configure(highlightthickness=1, highlightbackground=POMO_PAUSE_BORDER)
                elif self.pomo_phase == "break":
                    self.frame.configure(highlightthickness=2, highlightbackground=POMO_BREAK_BORDER)
                else:
                    self.frame.configure(highlightthickness=0)
            self._redraw_canvas()
        except Exception:
            pass

    def _pomo_start_loop(self):
        if self._pomo_job:
            try:
                self.root.after_cancel(self._pomo_job)
            except Exception:
                pass
            self._pomo_job = None
        self._pomo_last_ts = time.monotonic()
        self._pomo_tick()

    def _pomo_stop_loop(self):
        if self._pomo_job:
            try:
                self.root.after_cancel(self._pomo_job)
            except Exception:
                pass
            self._pomo_job = None

    def _pomo_tick(self):
        self._pomo_job = None
        if not self.cfg.get("pomo_enabled", False):
            return
        now = time.monotonic()
        if not self.pomo_paused:
            dt = max(0.0, now - self._pomo_last_ts)
            self.pomo_remaining = max(0.0, self.pomo_remaining - dt)
            if self.pomo_remaining <= 0.0:
                next_phase = "break" if self.pomo_phase == "work" else "work"
                self._pomo_enter_phase(next_phase, flash=True)
        self._pomo_last_ts = now
        self._pomo_update_badge()
        self._pomo_job = self.root.after(250, self._pomo_tick)

    def _pomo_enter_phase(self, phase, flash=True):
        self.pomo_phase = phase
        self.pomo_paused = False
        mins = int(self.cfg.get("pomo_break" if phase == "break" else "pomo_work", 5 if phase == "break" else 25))
        self.pomo_remaining = max(1, mins) * 60.0
        self._pomo_last_ts = time.monotonic()
        if phase == "break":
            # 进入休息：自动暂停和弦滚动，并记录是否由番茄钟触发
            if not self.paused:
                self._pomo_paused_chords = True
                self.paused = True
                if self.timer:
                    try:
                        self.root.after_cancel(self.timer)
                    except Exception:
                        pass
                    self.timer = None
                self._update_progress_bar()
            if flash:
                self._pomo_flash(POMO_PAUSE_FG, 6)
        else:
            # 回到专注：若先前由休息自动暂停了和弦，则自动恢复
            if self._pomo_paused_chords:
                self._pomo_paused_chords = False
                if self.paused:
                    self.paused = False
                    if float(self.cfg.get("interval", 0.0)) > 0:
                        self.schedule()
                    self._update_progress_bar()
            if flash:
                self._pomo_flash(POMO_BREAK_FG, 6)
        self._pomo_update_badge()

    def _pomo_flash(self, color, remaining_steps):
        if self._pomo_flash_job:
            try:
                self.root.after_cancel(self._pomo_flash_job)
            except Exception:
                pass
            self._pomo_flash_job = None
        if not self.cfg.get("pomo_enabled", False) or remaining_steps <= 0:
            self._pomo_update_badge()
            return
        on = (remaining_steps % 2 == 0)
        try:
            if on:
                self.frame.configure(highlightthickness=2, highlightbackground=color)
            else:
                self.frame.configure(highlightthickness=0)
        except Exception:
            return
        self._pomo_flash_job = self.root.after(260, lambda: self._pomo_flash(color, remaining_steps - 1))

    def toggle_pomo_enabled(self):
        en = not bool(self.cfg.get("pomo_enabled", False))
        self.cfg["pomo_enabled"] = en
        if en:
            self.pomo_phase = "work"
            self.pomo_paused = False
            self.pomo_remaining = max(1, int(self.cfg.get("pomo_work", 25))) * 60.0
            self._pomo_paused_chords = False
            self._apply_pomo_bar_layout()
            self._pomo_update_badge()
            self._pomo_start_loop()
        else:
            self._pomo_stop_loop()
            if self._pomo_flash_job:
                try:
                    self.root.after_cancel(self._pomo_flash_job)
                except Exception:
                    pass
                self._pomo_flash_job = None
            # 若关闭时正处于休息自动暂停状态，恢复和弦刷新
            if self._pomo_paused_chords:
                self._pomo_paused_chords = False
                if self.paused:
                    self.paused = False
                    if float(self.cfg.get("interval", 0.0)) > 0:
                        self.schedule()
                    self._update_progress_bar()
            self._apply_pomo_bar_layout()
            self._pomo_update_badge()
        self._sync_panel_vars()
        self._save()

    def set_pomo_pos(self, pos):
        if pos not in ("top", "bottom"):
            return
        self.cfg["pomo_pos"] = pos
        self._apply_pomo_bar_layout()
        self._save()

    def set_pomo_work(self, mins):
        m = max(1, min(90, int(mins)))
        self.cfg["pomo_work"] = m
        if not self.cfg.get("pomo_enabled", False):
            self.cfg["pomo_enabled"] = True
            self._apply_pomo_bar_layout()
            self._pomo_start_loop()
        if self.pomo_phase == "work":
            self.pomo_remaining = m * 60.0
            self._pomo_last_ts = time.monotonic()
        self._pomo_update_badge()
        self._sync_panel_vars()
        self._save()

    def set_pomo_break(self, mins):
        m = max(1, min(30, int(mins)))
        self.cfg["pomo_break"] = m
        if not self.cfg.get("pomo_enabled", False):
            self.cfg["pomo_enabled"] = True
            self._apply_pomo_bar_layout()
            self._pomo_start_loop()
        if self.pomo_phase == "break":
            self.pomo_remaining = m * 60.0
            self._pomo_last_ts = time.monotonic()
        self._pomo_update_badge()
        self._sync_panel_vars()
        self._save()

    def set_pomo_preset(self, work_min, break_min):
        self.cfg["pomo_work"] = int(work_min)
        self.cfg["pomo_break"] = int(break_min)
        was_off = not self.cfg.get("pomo_enabled", False)
        if was_off:
            self.cfg["pomo_enabled"] = True
        self.pomo_phase = "work"
        self.pomo_paused = False
        self.pomo_remaining = max(1, int(work_min)) * 60.0
        if self._pomo_paused_chords:
            self._pomo_paused_chords = False
            if self.paused:
                self.paused = False
                if float(self.cfg.get("interval", 0.0)) > 0:
                    self.schedule()
                self._update_progress_bar()
        if was_off:
            self._apply_pomo_bar_layout()
        self._pomo_update_badge()
        self._pomo_start_loop()
        self._sync_panel_vars()
        self._save()

    def toggle_pomo_pause(self):
        if not self.cfg.get("pomo_enabled", False):
            return
        self.pomo_paused = not self.pomo_paused
        self._pomo_last_ts = time.monotonic()
        self._pomo_update_badge()

    def skip_pomo_phase(self):
        if not self.cfg.get("pomo_enabled", False):
            return
        next_phase = "break" if self.pomo_phase == "work" else "work"
        self._pomo_enter_phase(next_phase, flash=True)

    def reset_pomo(self):
        if not self.cfg.get("pomo_enabled", False):
            return
        self._pomo_enter_phase("work", flash=False)

    # ── 透明度 ───────────────────────────────────────────
    def _apply_alpha(self):
        try:
            op = float(self.cfg.get("opacity", 1.0))
        except Exception:
            op = 1.0
        if self._hover and self.cfg.get("hover_solid", True):
            op = 1.0
        try:
            self.root.attributes("-alpha", max(0.25, min(1.0, op)))
        except Exception:
            pass

    def on_enter(self, e=None):
        self._hover = True
        if self._hover_job:
            try:
                self.root.after_cancel(self._hover_job)
            except Exception:
                pass
            self._hover_job = None
        self._apply_alpha()
        if self.cfg.get("focus_on_hover", True):
            try:
                self.root.focus_force()
            except Exception:
                pass

    def toggle_focus_on_hover(self):
        self.cfg["focus_on_hover"] = not bool(self.cfg.get("focus_on_hover", True))
        self._sync_panel_vars()
        self._save()

    def on_leave(self, e=None):
        if self._hover_job:
            try:
                self.root.after_cancel(self._hover_job)
            except Exception:
                pass
        self._hover_job = self.root.after(80, self._check_leave)

    def _check_leave(self):
        self._hover_job = None
        try:
            px, py = self.root.winfo_pointerxy()
            wx, wy = self.root.winfo_rootx(), self.root.winfo_rooty()
            inside = (wx <= px < wx + self.root.winfo_width() and
                      wy <= py < wy + self.root.winfo_height())
        except Exception:
            inside = False
        if not inside:
            self._hover = False
            self._apply_alpha()

    def set_opacity(self, value):
        try:
            self.cfg["opacity"] = min(1.0, max(0.3, float(value)))
        except Exception:
            return
        self._apply_alpha()
        self._save()

    def toggle_hover_solid(self):
        self.cfg["hover_solid"] = not bool(self.cfg.get("hover_solid", True))
        self._apply_alpha()
        self._sync_panel_vars()
        self._save()

    # ── 根音池 ───────────────────────────────────────────
    def rebuild_roots(self):
        mode = self.cfg.get("root_mode", "all")
        acc = self.cfg.get("accidental", "sharp")
        names = FLAT if acc == "flat" else SHARP
        roots = []
        if mode == "custom":
            try:
                roots = parse_roots(self.cfg.get("root_list") or "") or []
            except SystemExit:
                roots = []
        if not roots:
            roots = [parse_note(n) for n in names]
        if mode == "white":
            roots = [r for r in roots if SHARP[r[2]] in WHITE_KEYS]
        elif mode == "black":
            roots = [r for r in roots if SHARP[r[2]] in BLACK_KEYS]
        if not roots:
            roots = [parse_note(n) for n in SHARP]
        self.roots = roots
        self.refill_bag()

    def _resolve_root_for_accidental(self, root, ctype=None):
        """按当前升降号模式解析黑键根音拼写（支持 mixed 与 practical 实战常用）。"""
        acc = self.cfg.get("accidental", "sharp")
        pc = root[2]
        if acc == "practical":
            if ctype in ("min", "m7", "m9", "m6", "m7b5", "dim", "dim7", "mMaj7"):
                tbl = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B")
            else:
                tbl = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
            return parse_note(tbl[pc])
        if acc != "mixed":
            return root
        if SHARP[pc] in BLACK_KEYS:
            return parse_note(random.choice((SHARP[pc], FLAT[pc])))
        return root

    # ── 和弦生成 ─────────────────────────────────────────
    def active_types(self):
        types = [t for t in self.cfg["types"] if t in CHORD_TYPES]
        return types or [next(iter(CHORD_TYPES))]

    def refill_bag(self):
        self.bag = [(r, t) for r in self.roots for t in self.active_types()]
        random.shuffle(self.bag)

    def _build(self, root, ctype):
        simple = self.cfg.get("spelling") == "simple"
        prefer_flat = (root[1] < 0) or (self.cfg.get("accidental") == "flat")
        return build_chord(root, ctype, self.cfg["octave"], simple, prefer_flat)

    def next_batch(self):
        """一次抽满所有行：严格保证同一批内不重复（即使中途触发重新洗牌）。"""
        n = max(1, len(self.rows))
        space = len(self.roots) * len(self.active_types())
        picks = []
        picked_keys = set()
        skipped = []
        refills = 0

        while len(picks) < n:
            if not self.bag:
                if skipped and len(picked_keys) >= space:
                    # 组合空间本身小于行数，只能允许重复
                    self.bag.extend(skipped)
                    skipped = []
                    random.shuffle(self.bag)
                else:
                    self.refill_bag()
                    refills += 1
                    if not self.bag or refills > 4:
                        break
            item = self.bag.pop()
            key = (item[0][2], item[1])
            if key in picked_keys and len(picked_keys) < space:
                skipped.append(item)
                continue
            picked_keys.add(key)
            picks.append((self._resolve_root_for_accidental(item[0], item[1]), item[1]))

        if skipped:
            self.bag.extend(skipped)
            random.shuffle(self.bag)

        self.done_rows.clear()
        self.current = picks
        self.show_batch([self._build(r, t) for r, t in picks])

    def refresh_current(self):
        if self.current:
            self.show_batch([self._build(r, t) for r, t in self.current])

    def flip(self):
        """立刻换一批（双击 / F5），并重新开始计时。"""
        self.next_batch()
        if not self.paused:
            self.schedule()

    def _paint_row(self, idx):
        self._redraw_canvas()

    def show_batch(self, chords):
        self.current_chords = list(chords)
        self.fit_font()
        if self.cfg.get("_title_debug"):
            names = " ".join(c["name"] for c in self.current_chords)
            flag = "|PAUSED" if self.paused else ""
            try:
                self.root.title(f"和弦小窗|{names}{flag}")
            except Exception:
                pass

    def toggle_row_done(self, idx):
        """单击某格打卡 / 取消打卡。"""
        if idx < 0 or idx >= len(self.current_chords):
            return
        if idx in self.done_rows:
            self.done_rows.remove(idx)
        else:
            self.done_rows.add(idx)
        self._redraw_canvas()

    def tick(self):
        if not self.paused:
            self.next_batch()
        self.schedule()

    def schedule(self):
        if self.timer:
            try:
                self.root.after_cancel(self.timer)
            except Exception:
                pass
            self.timer = None
        iv = float(self.cfg.get("interval", 0.0))
        if iv <= 0 or self.paused:
            self._next_tick_at = 0.0
            return
        delay = max(200, int(iv * 1000))
        self._next_tick_at = time.monotonic() + delay / 1000.0
        self.timer = self.root.after(delay, self.tick)

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            if self.timer:
                try:
                    self.root.after_cancel(self.timer)
                except Exception:
                    pass
                self.timer = None
        else:
            if float(self.cfg.get("interval", 0.0)) > 0:
                self.tick()
        self._update_progress_bar()

    # ── 字体自适应 ───────────────────────────────────────
    def show(self, chord):
        """兼容旧用法：显示单个和弦。"""
        self.show_batch([chord])

    def fit_font(self):
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw <= 2 or ch <= 2:
            cw = max(1, self.root.winfo_width())
            ch = max(1, self.root.winfo_height() - 2)
        (cx0, cy0, cx1, cy1), _ = self._layout_regions(cw, ch)
        box_w = max(1.0, cx1 - cx0)
        box_h = max(1.0, cy1 - cy0)

        cols, rows = self._grid_dims()
        cell_w = max(16.0, box_w / cols)
        cell_h = max(16.0, box_h / rows)

        show_notes = bool(self.cfg.get("show_notes", False))
        texts = [c["name"] for c in self.current_chords] or ["Cmaj7"]
        note_texts = [" ".join(c["notes"]) for c in self.current_chords] or ["C E G B"]

        max_w = cell_w * 0.92
        # 按英文字母真实字面高度（Cap Height ≈ 0.80 * px）撑满格子，消除雅黑中文行框虚胖
        max_px_by_h = int(cell_h * (0.66 if show_notes else 0.94) / 0.80)

        lo, hi = 10, max(12, min(max_px_by_h, int(cell_w * 1.4)))
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            self.font.configure(size=-mid)
            if all(self.font.measure(t) <= max_w for t in texts):
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        self.font.configure(size=-best)

        if show_notes:
            nmax_w = cell_w * 0.92
            nmax_px_by_h = int(cell_h * 0.25 / 0.80)
            nlo, nhi = 9, max(10, min(nmax_px_by_h, int(best * 0.36)))
            nbest = nlo
            while nlo <= nhi:
                nmid = (nlo + nhi) // 2
                self.notes_font.configure(size=-nmid)
                if all(self.notes_font.measure(t) <= nmax_w for t in note_texts):
                    nbest = nmid
                    nlo = nmid + 1
                else:
                    nhi = nmid - 1
            self.notes_font.configure(size=-nbest)

        self.font_size = best
        self._redraw_canvas()

    # ── 窗口拖动 / 缩放（四边 + 四角）────────────────────
    EDGE = 12  # 边缘可拖拽的像素宽度

    def _hit(self, e):
        wx, wy = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        lx, ly = e.x_root - wx, e.y_root - wy
        m = min(self.EDGE, max(5, min(w, h) // 5))
        return (lx <= m, lx >= w - m, ly <= m, ly >= h - m, lx, ly)

    def _pomo_hit(self, x_root, y_root):
        """判断屏幕坐标是否落在画布内置番茄条及其重置/跳过按钮上。"""
        if not self._pomo_rect:
            return False, False, False
        lx = x_root - self.canvas.winfo_rootx()
        ly = y_root - self.canvas.winfo_rooty()
        x0, y0, x1, y1 = self._pomo_rect
        if not (x0 <= lx <= x1 and y0 <= ly <= y1):
            return False, False, False
        if self._pomo_skip_rect:
            sx0, sy0, sx1, sy1 = self._pomo_skip_rect
            if sx0 <= lx <= sx1 and sy0 <= ly <= sy1:
                return True, False, True
        if self._pomo_reset_rect:
            rx0, ry0, rx1, ry1 = self._pomo_reset_rect
            if rx0 <= lx <= rx1 and ry0 <= ly <= ry1:
                return True, True, False
        return True, False, False

    def on_press(self, e):
        if self._panel is not None:
            self._close_panel()
        try:
            self.root.focus_force()
        except Exception:
            pass

        self._just_flipped = False
        in_pomo, in_reset, in_skip = self._pomo_hit(e.x_root, e.y_root)
        now = time.time()
        if (not in_pomo
                and now - self._last_press_t < 0.48
                and abs(e.x_root - self._last_press_x) <= 6
                and abs(e.y_root - self._last_press_y) <= 6):
            self._last_press_t = 0.0
            self._just_flipped = True
            self.flip()
            self._edge = None
            return
        self._last_press_t = 0.0 if in_pomo else now
        self._last_press_x, self._last_press_y = e.x_root, e.y_root

        left, right, top, bottom, _lx, _ly = self._hit(e)
        self._edge = (left, right, top, bottom) if (left or right or top or bottom) else None
        self._geo0 = (self.root.winfo_rootx(), self.root.winfo_rooty(),
                      self.root.winfo_width(), self.root.winfo_height())
        self._px, self._py = e.x_root, e.y_root
        self._press_in_pomo = (in_pomo and not self._edge)
        self._press_in_pomo_reset = (in_reset and not self._edge)
        self._press_in_pomo_skip = (in_skip and not self._edge)
        self._press_row = -1 if (self._edge or in_pomo) else self._row_index_at_pos(e.x_root, e.y_root)

    def on_double_click(self, e=None):
        """系统双击事件（Windows 走 WM_LBUTTONDBLCLK）；在番茄条上双击不触发换批。"""
        if e is not None:
            in_pomo, _, _ = self._pomo_hit(e.x_root, e.y_root)
            if in_pomo:
                return "break"
        self._last_press_t = 0.0
        self._just_flipped = True
        self.flip()
        return "break"

    def on_drag(self, e):
        x0, y0, w0, h0 = self._geo0
        x1, y1 = x0 + w0, y0 + h0
        n = max(1, len(self.rows))
        layout = self.cfg.get("layout", "vertical")
        pomo_on = bool(self.cfg.get("pomo_enabled", False))
        if layout == "horizontal":
            min_w = max(96 if pomo_on else 80, 36 * n + (44 if pomo_on else 0))
            min_h = 34
        elif layout == "grid" and n > 1:
            min_w = 96
            min_h = max(44, 22 * ((n + 1) // 2))
        else:
            min_w = 50
            min_h = max(44, 22 * n)

        if self._edge:
            left, right, top, bottom = self._edge
            if left:
                x0 = min(e.x_root, x1 - min_w)
            if right:
                x1 = max(e.x_root, x0 + min_w)
            if top:
                y0 = min(e.y_root, y1 - min_h)
            if bottom:
                y1 = max(e.y_root, y0 + min_h)
            self.root.geometry(f"{x1 - x0}x{y1 - y0}+{x0}+{y0}")
        else:
            self.root.geometry(f"+{x0 + (e.x_root - self._px)}+{y0 + (e.y_root - self._py)}")

    def on_release(self, e):
        was_edge = self._edge is not None
        moved = abs(e.x_root - self._px) > 4 or abs(e.y_root - self._py) > 4
        self._edge = None

        if not was_edge and not moved and not self._just_flipped:
            if self._press_in_pomo:
                if self._press_in_pomo_skip:
                    self.skip_pomo_phase()
                elif self._press_in_pomo_reset:
                    self.reset_pomo()
                else:
                    self.toggle_pomo_pause()
            elif self._press_row >= 0:
                self.toggle_row_done(self._press_row)
        self._press_row = -1
        self._press_in_pomo = False
        self._press_in_pomo_reset = False
        self._press_in_pomo_skip = False

        if moved or was_edge:
            self.cfg["width"] = self.root.winfo_width()
            self.cfg["height"] = self.root.winfo_height()
            self.cfg["x"] = self.root.winfo_x()
            self.cfg["y"] = self.root.winfo_y()
            self._save()

    def on_motion(self, e):
        left, right, top, bottom, _lx, _ly = self._hit(e)
        if (left and top) or (right and bottom):
            cur = "size_nw_se"
        elif (right and top) or (left and bottom):
            cur = "size_ne_sw"
        elif left or right:
            cur = "size_we"
        elif top or bottom:
            cur = "size_ns"
        else:
            cur = "hand2"
        try:
            self.root.configure(cursor=cur)
        except Exception:
            pass

    def on_configure(self, e):
        if e.widget is not self.root:
            return
        if self._fit_job:
            try:
                self.root.after_cancel(self._fit_job)
            except Exception:
                pass
        def _after_resize():
            self._fit_job = None
            self._pomo_update_badge()
            self.fit_font()
        self._fit_job = self.root.after(30, _after_resize)

    # ── 右键面板 ─────────────────────────────────────────
    @staticmethod
    def _fmt_interval(sec):
        sec = float(sec)
        if sec <= 0:
            return "手动"
        if sec < 60:
            return f"{sec:g} 秒"
        return f"{sec / 60:g} 分钟"

    def _refresh_panel_ui(self):
        for fn in list(self._panel_refreshers):
            try:
                fn()
            except Exception:
                pass

    def _open_panel(self, e=None):
        if self._panel is not None:
            self._close_panel()
            return
        tk = self.tk
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except Exception:
            pass
        top.configure(bg=PANEL_BG, bd=0, highlightthickness=1,
                      highlightbackground="#3d5165")
        self._panel = top
        self._panel_refreshers = []

        body = tk.Frame(top, bg=PANEL_BG, padx=13, pady=9)
        body.pack()
        fnt = (self.cfg["font"], 10)
        fnt_small = (self.cfg["font"], 9)

        def head(text):
            tk.Label(body, text=text, bg=PANEL_BG, fg="#7d8fa3",
                     font=fnt_small, anchor="w").pack(fill="x", pady=(8, 3))

        def row():
            f = tk.Frame(body, bg=PANEL_BG)
            f.pack(fill="x")
            return f

        def chk(parent, text, var, cmd):
            lbl = tk.Label(parent, bg=PANEL_BG, fg=PANEL_FG, font=fnt,
                           padx=3, pady=1, cursor="hand2")

            def paint():
                on = bool(var.get())
                lbl.configure(text=("☑  " if on else "☐  ") + text,
                              fg=PANEL_FG if on else "#8b98a9")

            def on_click(_e=None):
                var.set(not bool(var.get()))
                paint()
                cmd()

            lbl.bind("<Button-1>", on_click)
            paint()
            lbl.pack(side="left", padx=(0, 10))
            self._panel_refreshers.append(paint)
            return lbl

        def rad(parent, text, var, value, cmd):
            lbl = tk.Label(parent, bg=PANEL_BG, fg=PANEL_FG, font=fnt,
                           padx=3, pady=1, cursor="hand2")

            def paint():
                on = str(var.get()) == str(value)
                lbl.configure(text=("●  " if on else "○  ") + text,
                              fg=PANEL_FG if on else "#8b98a9")

            def on_click(_e=None):
                var.set(value)
                self._refresh_panel_ui()
                cmd()

            lbl.bind("<Button-1>", on_click)
            paint()
            lbl.pack(side="left", padx=(0, 10))
            self._panel_refreshers.append(paint)
            return lbl

        # 1. 和弦类型
        head("和弦类型（可多选，点选后不关闭）")
        for group_keys in (TRIAD_KEYS, SEVENTH_KEYS, EXT_KEYS):
            rr = row()
            for key in group_keys:
                spec = CHORD_TYPES[key]
                var = self._type_vars[key]
                var.set(key in self.cfg["types"])
                chk(rr, f"{spec['cn']} {key}", var, lambda k=key: self._on_type_check(k))

        rr = row()
        for text, kind in (("全部类型", "all"), ("只保留三和弦", "triad"),
                           ("只保留七和弦", "seventh"), ("只保留挂留/六/九", "ext")):
            tk.Button(rr, text=text, command=lambda k=kind: self.set_preset(k),
                      bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                      activeforeground="#ffffff", bd=0, highlightthickness=0,
                      font=fnt_small, padx=8, pady=2).pack(side="left", padx=(0, 6), pady=(3, 0))

        # 2. 根音范围、排列方向与显示数量
        head("根音范围 / 排列方向 / 显示数量")
        rr = row()
        var_rm = tk.StringVar(value=self.cfg.get("root_mode", "all"))
        rad(rr, "全 12 音", var_rm, "all", lambda: self.set_root_mode("all"))
        rad(rr, "仅白键", var_rm, "white", lambda: self.set_root_mode("white"))
        rad(rr, "仅黑键", var_rm, "black", lambda: self.set_root_mode("black"))
        var_layout = tk.StringVar(value=self.cfg.get("layout", "vertical"))
        rad(rr, "竖排", var_layout, "vertical", lambda: self.set_layout("vertical"))
        rad(rr, "双列", var_layout, "grid", lambda: self.set_layout("grid"))
        rad(rr, "横排长条", var_layout, "horizontal", lambda: self.set_layout("horizontal"))
        rr = row()
        var_count = tk.IntVar(value=max(1, len(self.rows)))
        for n in self.COUNTS:
            rad(rr, str(n), var_count, n, lambda: self.set_count(var_count.get()))

        # 3. 升降号 / 构成音显示
        head("升降号 / 构成音")
        rr = row()
        var_acc = tk.StringVar(value=self.cfg["accidental"])
        rad(rr, "实战常用", var_acc, "practical", lambda: self.set_accidental("practical"))
        rad(rr, "升号 C#", var_acc, "sharp", lambda: self.set_accidental("sharp"))
        rad(rr, "降号 Db", var_acc, "flat", lambda: self.set_accidental("flat"))
        rad(rr, "混合随机", var_acc, "mixed", lambda: self.set_accidental("mixed"))
        rr = row()
        var_notes = tk.BooleanVar(value=bool(self.cfg.get("show_notes", False)))
        var_sp = tk.StringVar(value=self.cfg["spelling"])
        chk(rr, "显示构成音", var_notes, lambda: self.toggle_show_notes())
        rad(rr, "理论拼写", var_sp, "auto", lambda: self.set_spelling("auto"))
        rad(rr, "简单等音", var_sp, "simple", lambda: self.set_spelling("simple"))

        # 4. 切换间隔（秒 / 分互斥滑块，全 0 = 手动）
        cur_iv = float(self.cfg["interval"])
        head("切换间隔（秒/分二选一，动一个另一个自动归零）")
        rr = row()
        iv_lbl = tk.Label(rr, text=f"当前：{self._fmt_interval(cur_iv)}",
                          bg=PANEL_BG, fg="#e3b341", font=fnt_small, anchor="w")
        iv_lbl.pack(side="left", padx=(0, 10))
        _syncing_iv = [False]
        init_sec = int(round(cur_iv)) if (0 < cur_iv < 60) else 0
        init_min = int(round(cur_iv / 60.0)) if (cur_iv >= 60) else 0
        var_iv_sec = tk.IntVar(value=min(59, init_sec))
        var_iv_min = tk.IntVar(value=min(60, init_min))

        def _apply_iv_slider(source, val):
            if _syncing_iv[0]:
                return
            _syncing_iv[0] = True
            try:
                v = int(float(val))
                if source == "sec":
                    if v > 0:
                        var_iv_min.set(0)
                        new_iv = float(v)
                    else:
                        new_iv = float(var_iv_min.get() * 60)
                else:
                    if v > 0:
                        var_iv_sec.set(0)
                        new_iv = float(v * 60)
                    else:
                        new_iv = float(var_iv_sec.get())
                self.set_interval(new_iv)
                iv_lbl.configure(text=f"当前：{self._fmt_interval(new_iv)}")
            finally:
                _syncing_iv[0] = False

        def _set_manual_iv():
            _syncing_iv[0] = True
            try:
                var_iv_sec.set(0)
                var_iv_min.set(0)
                self.set_interval(0.0)
                iv_lbl.configure(text="当前：手动")
            finally:
                _syncing_iv[0] = False

        tk.Button(rr, text="手动(0)", command=_set_manual_iv,
                  bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                  activeforeground="#ffffff", bd=0, highlightthickness=0,
                  font=fnt_small, padx=8, pady=1).pack(side="left")

        def make_slider(parent, label_text, var, lo, hi, cmd):
            tk.Label(parent, text=label_text, bg=PANEL_BG, fg="#9fb3c8",
                     font=fnt_small, width=6, anchor="w").pack(side="left")
            sc = tk.Scale(
                parent, from_=lo, to=hi, orient="horizontal", variable=var,
                command=cmd, showvalue=True, length=180, sliderlength=14, width=10,
                bg=PANEL_BG, fg=PANEL_FG, troughcolor="#0f141b",
                activebackground="#59c2ff", highlightthickness=0, bd=0,
                font=(self.cfg["font"], 8),
            )
            sc.pack(side="left", fill="x", expand=True, padx=(2, 6))
            return sc

        rr = row()
        make_slider(rr, "秒(0-59)", var_iv_sec, 0, 59, lambda v: _apply_iv_slider("sec", v))
        rr = row()
        make_slider(rr, "分(0-60)", var_iv_min, 0, 60, lambda v: _apply_iv_slider("min", v))

        # 5. 番茄计时（独立顶/底栏 · 静音 · 专注/休息循环）
        head("番茄计时（静音 · 点计时栏或按 T 暂停/继续）")
        rr = row()
        var_pomo = tk.BooleanVar(value=bool(self.cfg.get("pomo_enabled", False)))
        chk(rr, "开启番茄钟", var_pomo, lambda: self.toggle_pomo_enabled())
        var_pomo_pos = tk.StringVar(value=self.cfg.get("pomo_pos", "top"))
        horiz_now = (self.cfg.get("layout", "vertical") == "horizontal")
        rad(rr, "最左边" if horiz_now else "顶部", var_pomo_pos, "top", lambda: self.set_pomo_pos("top"))
        rad(rr, "最右边" if horiz_now else "底部", var_pomo_pos, "bottom", lambda: self.set_pomo_pos("bottom"))

        rr = row()
        var_pomo_work = tk.IntVar(value=int(self.cfg.get("pomo_work", 25)))
        var_pomo_break = tk.IntVar(value=int(self.cfg.get("pomo_break", 5)))
        for wm, bm in self.POMO_PRESETS:
            def _pick_preset(w=wm, b=bm):
                var_pomo_work.set(w)
                var_pomo_break.set(b)
                self.set_pomo_preset(w, b)
            tk.Button(rr, text=f"{wm}/{bm}分", command=_pick_preset,
                      bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                      activeforeground="#ffffff", bd=0, highlightthickness=0,
                      font=fnt_small, padx=7, pady=1).pack(side="left", padx=(0, 5), pady=(2, 2))
        tk.Button(rr, text="继续" if self.pomo_paused else "暂停",
                  command=self._panel_pomo_pause, bg="#22303f", fg=PANEL_FG,
                  activebackground="#2f4257", activeforeground="#ffffff", bd=0,
                  highlightthickness=0, font=fnt_small, padx=7, pady=1).pack(side="left", padx=(4, 5), pady=(2, 2))
        tk.Button(rr, text="跳过", command=self._panel_pomo_skip,
                  bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                  activeforeground="#ffffff", bd=0, highlightthickness=0,
                  font=fnt_small, padx=7, pady=1).pack(side="left", padx=(0, 5), pady=(2, 2))
        tk.Button(rr, text="重置", command=self._panel_pomo_reset,
                  bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                  activeforeground="#ffffff", bd=0, highlightthickness=0,
                  font=fnt_small, padx=7, pady=1).pack(side="left", pady=(2, 2))

        rr = row()
        make_slider(rr, "专注(分)", var_pomo_work, 1, 90, lambda v: self.set_pomo_work(int(float(v))))
        rr = row()
        make_slider(rr, "休息(分)", var_pomo_break, 1, 30, lambda v: self.set_pomo_break(int(float(v))))

        # 6. 窗口外观
        head("窗口外观")
        rr = row()
        var_op = tk.StringVar(value=f"{int(round(float(self.cfg.get('opacity', 1.0)) * 100))}")
        for pct in (100, 90, 85, 75, 60, 50):
            rad(rr, f"{pct}%", var_op, str(pct), lambda: self.set_opacity(float(var_op.get()) / 100))
        rr = row()
        var_hover = tk.BooleanVar(value=bool(self.cfg.get("hover_solid", True)))
        var_focus = tk.BooleanVar(value=bool(self.cfg.get("focus_on_hover", True)))
        var_prog = tk.BooleanVar(value=bool(self.cfg.get("show_progress", True)))
        var_top = tk.BooleanVar(value=bool(self.cfg.get("topmost", True)))
        self._panel_vars = {
            "hover": var_hover, "focus": var_focus, "top": var_top,
            "notes": var_notes, "prog": var_prog, "pomo": var_pomo,
        }
        chk(rr, "移入变清晰", var_hover, lambda: self.toggle_hover_solid())
        chk(rr, "移入激活", var_focus, lambda: self.toggle_focus_on_hover())
        chk(rr, "顶部进度条", var_prog, lambda: self.toggle_show_progress())
        chk(rr, "始终置顶", var_top, lambda: self.toggle_topmost())

        # 6. 快捷操作
        rr = row()
        tk.Button(rr, text="暂停" if not self.paused else "继续",
                  command=self._panel_pause, bg="#22303f", fg=PANEL_FG,
                  activebackground="#2f4257", activeforeground="#ffffff", bd=0,
                  highlightthickness=0, font=fnt_small, padx=12, pady=2).pack(side="left", padx=(0, 8), pady=(6, 0))
        tk.Button(rr, text="退出", command=self.quit, bg="#3a2229", fg="#ffb3b3",
                  activebackground="#4d2b33", activeforeground="#ffffff", bd=0,
                  highlightthickness=0, font=fnt_small, padx=12, pady=2).pack(side="left", pady=(6, 0))

        # 定位
        top.update_idletasks()
        pw, ph = top.winfo_reqwidth(), top.winfo_reqheight()
        vx0, vy0, vx1, vy1 = virtual_screen_bounds(self.root)
        if e is not None:
            px, py = e.x_root, e.y_root
        else:
            px = self.root.winfo_rootx() + self.root.winfo_width() - pw
            py = self.root.winfo_rooty() + self.root.winfo_height() + 4
        px = max(vx0 + 4, min(px, vx1 - pw - 4))
        py = max(vy0 + 4, min(py, vy1 - ph - 4))
        top.geometry(f"+{px}+{py}")

        top.bind("<Escape>", lambda ev: self._close_panel())
        top.bind("<FocusOut>", lambda ev: self._close_panel())
        try:
            top.focus_force()
        except Exception:
            pass

    def _panel_pause(self):
        self.toggle_pause()
        self._close_panel()
        self._open_panel()

    def _panel_pomo_pause(self):
        self.toggle_pomo_pause()
        self._close_panel()
        self._open_panel()

    def _panel_pomo_skip(self):
        self.skip_pomo_phase()
        self._close_panel()
        self._open_panel()

    def _panel_pomo_reset(self):
        self.reset_pomo()
        self._close_panel()
        self._open_panel()

    def _close_panel(self):
        if self._panel is not None:
            try:
                self._panel.destroy()
            except Exception:
                pass
            self._panel = None
            self._panel_vars = {}
            self._panel_refreshers = []

    def _sync_panel_vars(self):
        v = getattr(self, "_panel_vars", None)
        if not v:
            return
        try:
            if "hover" in v:
                v["hover"].set(bool(self.cfg.get("hover_solid", True)))
            if "focus" in v:
                v["focus"].set(bool(self.cfg.get("focus_on_hover", True)))
            if "top" in v:
                v["top"].set(bool(self.cfg.get("topmost", True)))
            if "notes" in v:
                v["notes"].set(bool(self.cfg.get("show_notes", False)))
            if "prog" in v:
                v["prog"].set(bool(self.cfg.get("show_progress", True)))
            if "pomo" in v:
                v["pomo"].set(bool(self.cfg.get("pomo_enabled", False)))
        except Exception:
            pass
        self._refresh_panel_ui()

    def _save(self):
        try:
            self.cfg["width"] = self.root.winfo_width()
            self.cfg["height"] = self.root.winfo_height()
            self.cfg["x"] = self.root.winfo_x()
            self.cfg["y"] = self.root.winfo_y()
        except Exception:
            pass
        save_config(self.cfg)

    def _on_type_check(self, key):
        var = self._type_vars.get(key)
        if var is None:
            return
        want = bool(var.get())
        types = [t for t in self.cfg["types"] if t in CHORD_TYPES]
        if want:
            if key not in types:
                types.append(key)
        else:
            if len(types) <= 1:
                var.set(True)   # 至少保留一种
                self._refresh_panel_ui()
                return
            types = [t for t in types if t != key]
        self.cfg["types"] = [t for t in CHORD_TYPES if t in types]
        self.refill_bag()
        self.next_batch()
        self._save()

    def toggle_type(self, key):
        var = self._type_vars.get(key)
        if var is not None:
            var.set(not bool(var.get()))
        self._on_type_check(key)

    def set_preset(self, kind):
        if kind == "triad":
            keys = list(TRIAD_KEYS)
        elif kind == "seventh":
            keys = list(SEVENTH_KEYS)
        elif kind == "ext":
            keys = list(EXT_KEYS)
        else:
            keys = list(CHORD_TYPES)
        self.cfg["types"] = keys
        for k, v in self._type_vars.items():
            v.set(k in keys)
        self._refresh_panel_ui()
        self.refill_bag()
        self.next_batch()
        self._save()

    def set_root_mode(self, mode):
        if mode not in ("all", "white", "black"):
            return
        self.cfg["root_mode"] = mode
        self.rebuild_roots()
        self.next_batch()
        self._save()

    def set_accidental(self, val):
        if val not in ("sharp", "flat", "mixed", "practical"):
            return
        self.cfg["accidental"] = val
        pcs = [r[2] for r, _t in self.current]
        self.rebuild_roots()
        if self.current:
            mapping = {r[2]: r for r in self.roots}
            self.current = [
                (self._resolve_root_for_accidental(mapping.get(pc, old), t), t)
                for (old, t), pc in zip(self.current, pcs)
            ]
        self.refresh_current()
        self._save()

    def set_spelling(self, val):
        if val not in ("auto", "simple"):
            return
        self.cfg["spelling"] = val
        self.refresh_current()
        self._save()

    def toggle_show_notes(self):
        self.cfg["show_notes"] = not bool(self.cfg.get("show_notes", False))
        self._build_rows(len(self.rows))
        self.refresh_current()
        self._sync_panel_vars()
        self._save()

    def toggle_show_progress(self):
        self.cfg["show_progress"] = not bool(self.cfg.get("show_progress", True))
        self._update_progress_bar()
        self._sync_panel_vars()
        self._save()

    def set_layout(self, layout):
        if layout not in ("vertical", "grid", "horizontal"):
            return
        if self.cfg.get("layout", "vertical") == layout:
            return
        self.cfg["layout"] = layout
        n = max(1, len(self.rows))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        cur_w = self.root.winfo_width() or self.cfg["width"]
        cur_h = self.root.winfo_height() or self.cfg["height"]
        if layout == "horizontal":
            new_w = max(cur_w, min(int(sw * 0.92), max(420, 140 * n)))
            new_h = min(cur_h, 96) if cur_h > 130 else max(48, cur_h)
        elif layout == "grid":
            rows = (n + 1) // 2
            new_w = max(160, min(cur_w, 380))
            new_h = max(80, min(int(sh * 0.85), max(120, 64 * rows)))
        else:
            new_w = min(cur_w, 240) if cur_w > 320 else max(72, cur_w)
            new_h = max(cur_h, min(int(sh * 0.88), max(120, 48 * n)))
        self.cfg["width"], self.cfg["height"] = new_w, new_h
        self._build_rows(n)
        self.root.geometry(f"{new_w}x{new_h}")
        self._apply_pomo_bar_layout()
        self.root.update_idletasks()
        self.refresh_current()
        self.fit_font()
        self._save()

    def set_count(self, n):
        try:
            n = max(1, min(12, int(n)))
        except Exception:
            return
        old = max(1, len(self.rows))
        if n == old:
            return
        self.cfg["count"] = n
        self._build_rows(n)
        self.refill_bag()
        self.next_batch()
        self.fit_font()
        self._save()

    def set_interval(self, v):
        self.cfg["interval"] = max(0.0, float(v))
        self.schedule()
        self._update_progress_bar()
        self._save()

    def set_size(self, w, h):
        self.root.geometry(f"{w}x{h}")
        self.cfg["width"], self.cfg["height"] = w, h
        self.fit_font()
        self._save()

    def toggle_topmost(self):
        val = not self.cfg.get("topmost", True)
        self.cfg["topmost"] = val
        try:
            self.root.attributes("-topmost", val)
        except Exception:
            pass
        self._sync_panel_vars()
        self._save()

    def quit(self):
        self.cfg["x"] = self.root.winfo_x()
        self.cfg["y"] = self.root.winfo_y()
        self.cfg["width"] = self.root.winfo_width()
        self.cfg["height"] = self.root.winfo_height()
        save_config(self.cfg)
        for job in (self.timer, self._fit_job, self._hover_job, self._prog_job,
                    self._pomo_job, self._pomo_flash_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
        self.timer = self._fit_job = self._hover_job = self._prog_job = None
        self._pomo_job = self._pomo_flash_job = None
        try:
            self._close_panel()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.mainloop()


def main(argv=None):
    p = argparse.ArgumentParser(description="桌面和弦小窗（静音）")
    p.add_argument("--interval", type=float, default=None,
                   help="换和弦间隔秒数，0 表示手动模式，默认 2；可写 300 表示 5 分钟")
    p.add_argument("--rows", "--count", dest="rows", type=int, default=None,
                   help="同时竖排显示的和弦个数 1-12，默认 1")
    p.add_argument("--types", default=None,
                   help="逗号分隔：" + ",".join(CHORD_TYPES))
    p.add_argument("--accidental", choices=("sharp", "flat", "mixed", "practical"), default=None,
                   help="升降号记法：sharp / flat / mixed")
    p.add_argument("--spelling", choices=("auto", "simple"), default=None,
                   help="auto 理论正确拼写（默认）/ simple 简单等音")
    p.add_argument("--root", default=None, help="限定根音，如 C,G,D")
    p.add_argument("--white", action="store_true", help="只用白键根音")
    p.add_argument("--black", action="store_true", help="只用黑键根音")
    p.add_argument("--notes", action="store_true", help="在和弦名下方显示构成音")
    p.add_argument("--octave", type=int, default=None, help="根音八度，默认 4")
    p.add_argument("--flat", action="store_true", help="等同 --accidental flat")
    p.add_argument("--simple", action="store_true", help="等同 --spelling simple")
    p.add_argument("--font", default=None, help=f"字体，默认 {DEFAULT_FONT}")
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--no-topmost", action="store_true", help="不要置顶")
    p.add_argument("--reset-config", action="store_true", help="忽略并重置保存的设置")
    p.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--title-debug", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    if not args.selftest and not acquire_single_instance():
        return 0

    if args.reset_config:
        try:
            os.remove(CONFIG_PATH)
        except Exception:
            pass

    cfg = load_config()

    if args.interval is not None:
        iv = float(args.interval)
        cfg["interval"] = 0.0 if iv <= 0 else max(0.2, iv)
    if args.rows is not None:
        cfg["count"] = max(1, min(12, args.rows))
    if args.types:
        keys = [t.strip().lower() for t in args.types.split(",") if t.strip()]
        bad = [k for k in keys if k not in CHORD_TYPES]
        if bad:
            raise SystemExit(
                f"不支持的和弦类型：{', '.join(bad)}（可选：{', '.join(CHORD_TYPES)}）")
        cfg["types"] = [k for k in CHORD_TYPES if k in keys]
    if args.accidental:
        cfg["accidental"] = args.accidental
    if args.flat:
        cfg["accidental"] = "flat"
    if args.spelling:
        cfg["spelling"] = args.spelling
    if args.simple:
        cfg["spelling"] = "simple"
    if args.notes:
        cfg["show_notes"] = True
    if args.octave is not None:
        cfg["octave"] = max(0, min(8, args.octave))
    if args.font:
        cfg["font"] = args.font
    if args.width:
        cfg["width"] = args.width
    if args.height:
        cfg["height"] = args.height
    if args.no_topmost:
        cfg["topmost"] = False
    if args.root:
        cfg["root_mode"] = "custom"
        cfg["root_list"] = args.root
    elif args.black:
        cfg["root_mode"] = "black"
    elif args.white:
        cfg["root_mode"] = "white"
    if args.title_debug:
        cfg["_title_debug"] = True
    if args.selftest:
        cfg["_selftest"] = True

    dpi_aware()
    ChordWindow(cfg, selftest=args.selftest).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
