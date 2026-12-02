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

快捷键：空格 暂停/继续 · F5 立刻换一批 · Esc 退出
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
    if cfg.get("accidental") not in ("sharp", "flat", "mixed"):
        cfg["accidental"] = "sharp"
    if cfg.get("spelling") not in ("auto", "simple"):
        cfg["spelling"] = "auto"
    if cfg.get("root_mode") not in ("all", "white", "black", "custom"):
        cfg["root_mode"] = "all"
    try:
        cfg["count"] = max(1, min(12, int(cfg.get("count") or 1)))
    except Exception:
        cfg["count"] = 1
    cfg["width"] = max(160, int(cfg.get("width") or 420))
    cfg["height"] = max(90, int(cfg.get("height") or 180))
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
    SIZES = (("小", 220, 100), ("中", 420, 180), ("大", 720, 300))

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

        w, h = cfg["width"], cfg["height"]
        n_rows = max(1, int(cfg.get("count", 1)))
        if n_rows > 1 and h < 120 * n_rows:
            h = min(120 * n_rows, int(self.root.winfo_screenheight() * 0.92))
            cfg["height"] = h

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

        self.rows_box = tk.Frame(self.frame, bg=BG, bd=0, highlightthickness=0)
        self.rows_box.pack(side="top", fill="both", expand=True)

        self.font = tkfont.Font(family=cfg["font"], size=64)
        self.notes_font = tkfont.Font(family=cfg["font"], size=11)
        self._type_vars = {k: tk.BooleanVar(value=k in cfg["types"]) for k in CHORD_TYPES}
        self._build_rows(cfg.get("count", 1))
        self._apply_alpha()

        # 事件绑定（鼠标事件只绑在顶层窗口上；子控件会冒泡）
        self.root.bind("<Button-1>", self.on_press)
        self.root.bind("<B1-Motion>", self.on_drag)
        self.root.bind("<ButtonRelease-1>", self.on_release)
        self.root.bind("<Double-Button-1>", self.on_double_click)
        self.root.bind("<Button-3>", self._open_panel)
        self.root.bind("<Motion>", self.on_motion)
        self.root.bind("<Configure>", self.on_configure)
        self.root.bind("<Escape>", lambda e: self.quit())
        self.root.bind("<space>", lambda e: self.toggle_pause())
        self.root.bind("<F5>", lambda e: self.flip())
        self.root.bind("<Enter>", self.on_enter)
        self.root.bind("<Leave>", self.on_leave)

        if not self.roots:
            self.rebuild_roots()

        self.root.update_idletasks()
        self.fit_font()
        self.refill_bag()
        self.tick()
        self._start_progress_loop()
        try:
            self.root.focus_force()
        except Exception:
            pass

        if selftest:
            self.root.after(700, lambda: self.root.event_generate("<space>"))
            self.root.after(1200, lambda: self.root.event_generate("<space>"))
            self.root.after(1700, lambda: self.root.event_generate("<Escape>"))

    # ── 行 ───────────────────────────────────────────────
    @property
    def label(self):
        """兼容单行用法，返回第一行主标签。"""
        return self.rows[0][1] if self.rows else None

    def _bind_enter_leave(self, widget):
        widget.bind("<Enter>", self.on_enter)
        widget.bind("<Leave>", self.on_leave)

    def _build_rows(self, n):
        for box, _lb, _nlb in self.rows:
            box.destroy()
        self.rows = []
        show_notes = bool(self.cfg.get("show_notes", False))
        for _ in range(max(1, int(n))):
            box = self.tk.Frame(self.rows_box, bg=BG, bd=0, highlightthickness=0)
            box.pack(fill="both", expand=True)
            inner = self.tk.Frame(box, bg=BG, bd=0, highlightthickness=0)
            inner.place(relx=0.5, rely=0.5, anchor="center")
            lb = self.tk.Label(inner, text="", bg=BG, fg=DEFAULT_FG,
                               font=self.font, bd=0, highlightthickness=0)
            lb.pack(side="top")
            nlb = self.tk.Label(inner, text="", bg=BG, fg=NOTES_FG,
                                font=self.notes_font, bd=0, highlightthickness=0)
            if show_notes:
                nlb.pack(side="top")
            for w in (box, inner, lb, nlb):
                self._bind_enter_leave(w)
            self.rows.append((box, lb, nlb))

    def _row_index_at_y(self, y_root):
        """根据屏幕纵坐标判断点中了第几行。"""
        n = len(self.rows)
        if n <= 0:
            return -1
        top_y = self.rows_box.winfo_rooty()
        h = max(1, self.rows_box.winfo_height())
        rel = y_root - top_y
        if rel < 0 or rel >= h:
            return -1
        return min(n - 1, max(0, int(rel * n / h)))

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

    def _resolve_root_for_accidental(self, root):
        """在 mixed 模式下，黑键根音随机选升号或降号拼写。"""
        acc = self.cfg.get("accidental", "sharp")
        if acc != "mixed":
            return root
        pc = root[2]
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
            picks.append((self._resolve_root_for_accidental(item[0]), item[1]))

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
        if idx < 0 or idx >= len(self.rows):
            return
        _box, lb, nlb = self.rows[idx]
        if idx >= len(self.current_chords):
            lb.configure(text="", fg=DEFAULT_FG)
            nlb.configure(text="", fg=NOTES_FG)
            return
        c = self.current_chords[idx]
        done = idx in self.done_rows
        fg = DONE_FG if done else TYPE_COLORS.get(c["type"], DEFAULT_FG)
        nfg = DONE_FG if done else NOTES_FG
        lb.configure(text=c["name"], fg=fg)
        nlb.configure(text=" ".join(c["notes"]), fg=nfg)

    def show_batch(self, chords):
        self.current_chords = list(chords)
        for i in range(len(self.rows)):
            self._paint_row(i)
        self.fit_font()
        if self.cfg.get("_title_debug"):
            names = " ".join(lb.cget("text") for _b, lb, _n in self.rows)
            flag = "|PAUSED" if self.paused else ""
            try:
                self.root.title(f"和弦小窗|{names}{flag}")
            except Exception:
                pass

    def toggle_row_done(self, idx):
        """单击某行打卡 / 取消打卡。"""
        if idx < 0 or idx >= len(self.current_chords):
            return
        if idx in self.done_rows:
            self.done_rows.remove(idx)
        else:
            self.done_rows.add(idx)
        self._paint_row(idx)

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
        w = max(1, self.root.winfo_width())
        h = max(1, self.root.winfo_height() - 2)
        n = max(1, len(self.rows))
        row_h = h / n
        show_notes = bool(self.cfg.get("show_notes", False))
        texts = [lb.cget("text") or "Cmaj7" for _b, lb, _n in self.rows]
        note_texts = [nlb.cget("text") or "C E G B" for _b, _lb, nlb in self.rows]

        ratio = 0.50 if show_notes else 0.72
        size = max(10, int(row_h * ratio))
        while size > 9:
            self.font.configure(size=size)
            if all(self.font.measure(t) <= w * 0.86 for t in texts):
                break
            size -= 2
        self.font.configure(size=size)

        if show_notes:
            nsize = max(8, min(14, int(size * 0.34)))
            while nsize > 8:
                self.notes_font.configure(size=nsize)
                if all(self.notes_font.measure(t) <= w * 0.88 for t in note_texts):
                    break
                nsize -= 1
            self.notes_font.configure(size=nsize)

        for _b, lb, nlb in self.rows:
            lb.configure(font=self.font)
            nlb.configure(font=self.notes_font)
        self.font_size = size

    # ── 窗口拖动 / 缩放（四边 + 四角）────────────────────
    EDGE = 12  # 边缘可拖拽的像素宽度

    def _hit(self, e):
        wx, wy = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        lx, ly = e.x_root - wx, e.y_root - wy
        m = self.EDGE
        return (lx <= m, lx >= w - m, ly <= m, ly >= h - m, lx, ly)

    def on_press(self, e):
        if self._panel is not None:
            self._close_panel()
        try:
            self.root.focus_force()
        except Exception:
            pass

        self._just_flipped = False
        now = time.time()
        if (now - self._last_press_t < 0.48
                and abs(e.x_root - self._last_press_x) <= 6
                and abs(e.y_root - self._last_press_y) <= 6):
            self._last_press_t = 0.0
            self._just_flipped = True
            self.flip()
            self._edge = None
            return
        self._last_press_t = now
        self._last_press_x, self._last_press_y = e.x_root, e.y_root

        left, right, top, bottom, _lx, _ly = self._hit(e)
        self._edge = (left, right, top, bottom) if (left or right or top or bottom) else None
        self._geo0 = (self.root.winfo_rootx(), self.root.winfo_rooty(),
                      self.root.winfo_width(), self.root.winfo_height())
        self._px, self._py = e.x_root, e.y_root
        self._press_row = -1 if self._edge else self._row_index_at_y(e.y_root)

    def on_double_click(self, e=None):
        """系统双击事件（Windows 走 WM_LBUTTONDBLCLK）。"""
        self._last_press_t = 0.0
        self._just_flipped = True
        self.flip()
        return "break"

    def on_drag(self, e):
        x0, y0, w0, h0 = self._geo0
        x1, y1 = x0 + w0, y0 + h0
        min_w = 160
        min_h = 56 * max(1, len(self.rows))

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

        if not was_edge and not moved and not self._just_flipped and self._press_row >= 0:
            self.toggle_row_done(self._press_row)
        self._press_row = -1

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
        self._fit_job = self.root.after(40, self.fit_font)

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

        # 2. 根音范围与显示数量
        head("根音范围 / 显示数量")
        rr = row()
        var_rm = tk.StringVar(value=self.cfg.get("root_mode", "all"))
        rad(rr, "全 12 音", var_rm, "all", lambda: self.set_root_mode("all"))
        rad(rr, "仅白键", var_rm, "white", lambda: self.set_root_mode("white"))
        rad(rr, "仅黑键", var_rm, "black", lambda: self.set_root_mode("black"))
        rr = row()
        var_count = tk.IntVar(value=max(1, len(self.rows)))
        for n in self.COUNTS:
            rad(rr, str(n), var_count, n, lambda: self.set_count(var_count.get()))

        # 3. 升降号 / 构成音显示
        head("升降号 / 构成音")
        rr = row()
        var_acc = tk.StringVar(value=self.cfg["accidental"])
        rad(rr, "升号 C#", var_acc, "sharp", lambda: self.set_accidental("sharp"))
        rad(rr, "降号 Db", var_acc, "flat", lambda: self.set_accidental("flat"))
        rad(rr, "混合随机", var_acc, "mixed", lambda: self.set_accidental("mixed"))
        rr = row()
        var_notes = tk.BooleanVar(value=bool(self.cfg.get("show_notes", False)))
        var_sp = tk.StringVar(value=self.cfg["spelling"])
        chk(rr, "显示构成音", var_notes, lambda: self.toggle_show_notes())
        rad(rr, "理论拼写", var_sp, "auto", lambda: self.set_spelling("auto"))
        rad(rr, "简单等音", var_sp, "simple", lambda: self.set_spelling("simple"))

        # 4. 切换间隔
        head("切换间隔（选「手动」则仅双击 / F5 换批）")
        cur_iv = float(self.cfg["interval"])
        var_iv = tk.StringVar(value=f"{cur_iv:g}")
        if cur_iv > 0 and not any(abs(cur_iv - v) < 1e-6 for v in self.SECONDS + self.MINUTES):
            tk.Label(body, text=f"当前：{self._fmt_interval(cur_iv)}",
                     bg=PANEL_BG, fg="#e3b341", font=fnt_small, anchor="w").pack(fill="x")
        rr = row()
        rad(rr, "手动", var_iv, "0", lambda: self.set_interval(0.0))
        for v in self.SECONDS:
            rad(rr, f"{v:g} 秒", var_iv, f"{v:g}", lambda: self.set_interval(float(var_iv.get())))
        rr = row()
        for v in self.MINUTES:
            rad(rr, self._fmt_interval(v), var_iv, f"{v:g}",
                lambda: self.set_interval(float(var_iv.get())))

        # 5. 窗口外观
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
            "notes": var_notes, "prog": var_prog,
        }
        chk(rr, "移入变清晰", var_hover, lambda: self.toggle_hover_solid())
        chk(rr, "移入激活", var_focus, lambda: self.toggle_focus_on_hover())
        chk(rr, "顶部进度条", var_prog, lambda: self.toggle_show_progress())
        chk(rr, "始终置顶", var_top, lambda: self.toggle_topmost())

        # 6. 快捷操作
        rr = row()
        for name, w, h in self.SIZES:
            tk.Button(rr, text=f"尺寸:{name}", command=lambda w=w, h=h: self.set_size(w, h),
                      bg="#22303f", fg=PANEL_FG, activebackground="#2f4257",
                      activeforeground="#ffffff", bd=0, highlightthickness=0,
                      font=fnt_small, padx=8, pady=2).pack(side="left", padx=(0, 6), pady=(6, 0))
        tk.Button(rr, text="暂停" if not self.paused else "继续",
                  command=self._panel_pause, bg="#22303f", fg=PANEL_FG,
                  activebackground="#2f4257", activeforeground="#ffffff", bd=0,
                  highlightthickness=0, font=fnt_small, padx=10, pady=2).pack(side="left", padx=(4, 6), pady=(6, 0))
        tk.Button(rr, text="退出", command=self.quit, bg="#3a2229", fg="#ffb3b3",
                  activebackground="#4d2b33", activeforeground="#ffffff", bd=0,
                  highlightthickness=0, font=fnt_small, padx=10, pady=2).pack(side="left", pady=(6, 0))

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
        if val not in ("sharp", "flat", "mixed"):
            return
        self.cfg["accidental"] = val
        pcs = [r[2] for r, _t in self.current]
        self.rebuild_roots()
        if self.current:
            mapping = {r[2]: r for r in self.roots}
            self.current = [
                (self._resolve_root_for_accidental(mapping.get(pc, old)), t)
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

    def set_count(self, n):
        try:
            n = max(1, min(12, int(n)))
        except Exception:
            return
        old = max(1, len(self.rows))
        if n == old:
            return
        cur_h = self.root.winfo_height() or self.cfg["height"]
        per = cur_h / old
        sh = self.root.winfo_screenheight()
        new_h = int(round(per * n))
        new_h = max(56 * n, min(new_h, int(sh * 0.92)))
        self.cfg["count"] = n
        self.cfg["height"] = new_h
        self._build_rows(n)
        self.root.geometry(f"{self.root.winfo_width()}x{new_h}")
        self.root.update_idletasks()
        self.fit_font()
        self.refill_bag()
        self.next_batch()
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
        for job in (self.timer, self._fit_job, self._hover_job, self._prog_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
        self.timer = self._fit_job = self._hover_job = self._prog_job = None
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
    p.add_argument("--accidental", choices=("sharp", "flat", "mixed"), default=None,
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
