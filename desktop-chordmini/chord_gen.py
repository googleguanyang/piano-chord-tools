#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
随机和弦生成器
支持三和弦（大三/小三/减三/增三）与七和弦（大七/小七/属七/半减七/减七），
单次生成数量可选，音名按根音字母正确拼写。

用法示例：
    python chord_gen.py                    # 随机 8 个，默认大七/小七
    python chord_gen.py -n 4               # 生成 4 个
    python chord_gen.py -n 6 -t maj7        # 只生成大七和弦
    python chord_gen.py -n 6 -t m7          # 只生成小七和弦
    python chord_gen.py -n 10 -t maj7,m7    # 两种混合
    python chord_gen.py -n 8 -t min,7       # 小三和弦 + 属七和弦
    python chord_gen.py -n 8 --weights maj7=1,m7=3   # 小七占 3/4
    python chord_gen.py -n 8 --root C,G,D   # 限制根音池
    python chord_gen.py -n 8 --white        # 只用白键根音
    python chord_gen.py -n 8 --unique       # 不重复
    python chord_gen.py -n 5 --flat         # 强制降号等音记法
    python chord_gen.py -n 5 --json         # JSON 输出
    python chord_gen.py -n 5 --seed 42      # 固定随机种子，可复现
"""

import argparse
import json
import os
import random
import sys

# Windows 控制台统一用 UTF-8 输出，避免中文乱码
if os.name == "nt":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# ── 音名基础 ──────────────────────────────────────────────
LETTERS = "CDEFGAB"                 # 字母顺序（含 E-F、B-C 半音）
NAT_PC = [0, 2, 4, 5, 7, 9, 11]     # 各字母的自然音高（C D E F G A B）
SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
WHITE_KEYS = {"C", "D", "E", "F", "G", "A", "B"}
BLACK_KEYS = {"C#", "D#", "F#", "G#", "A#"}

# 和弦类型：音程（半音）、度数（字母跨几度）、分组（triad / seventh / ext）
TRIPLET_LETTERS = (0, 2, 4)
SEVENTH_LETTERS = (0, 2, 4, 6)
NINTH_LETTERS = (0, 2, 4, 6, 1)

CHORD_TYPES = {
    # ── 三和弦 ──
    "maj": {
        "cn": "大三和弦",
        "symbol": "",
        "intervals": (0, 4, 7),
        "degree": ("1", "3", "5"),
        "letters": TRIPLET_LETTERS,
        "group": "triad",
    },
    "min": {
        "cn": "小三和弦",
        "symbol": "m",
        "intervals": (0, 3, 7),
        "degree": ("1", "b3", "5"),
        "letters": TRIPLET_LETTERS,
        "group": "triad",
    },
    "dim": {
        "cn": "减三和弦",
        "symbol": "dim",
        "intervals": (0, 3, 6),
        "degree": ("1", "b3", "b5"),
        "letters": TRIPLET_LETTERS,
        "group": "triad",
    },
    "aug": {
        "cn": "增三和弦",
        "symbol": "aug",
        "intervals": (0, 4, 8),
        "degree": ("1", "3", "#5"),
        "letters": TRIPLET_LETTERS,
        "group": "triad",
    },
    # ── 七和弦 ──
    "maj7": {
        "cn": "大七和弦",
        "symbol": "maj7",
        "intervals": (0, 4, 7, 11),
        "degree": ("1", "3", "5", "7"),
        "letters": SEVENTH_LETTERS,
        "group": "seventh",
    },
    "m7": {
        "cn": "小七和弦",
        "symbol": "m7",
        "intervals": (0, 3, 7, 10),
        "degree": ("1", "b3", "5", "b7"),
        "letters": SEVENTH_LETTERS,
        "group": "seventh",
    },
    "7": {
        "cn": "属七和弦",
        "symbol": "7",
        "intervals": (0, 4, 7, 10),
        "degree": ("1", "3", "5", "b7"),
        "letters": SEVENTH_LETTERS,
        "group": "seventh",
    },
    "m7b5": {
        "cn": "半减七和弦",
        "symbol": "m7b5",
        "intervals": (0, 3, 6, 10),
        "degree": ("1", "b3", "b5", "b7"),
        "letters": SEVENTH_LETTERS,
        "group": "seventh",
    },
    "dim7": {
        "cn": "减七和弦",
        "symbol": "dim7",
        "intervals": (0, 3, 6, 9),
        "degree": ("1", "b3", "b5", "bb7"),
        "letters": SEVENTH_LETTERS,
        "group": "seventh",
    },
    # ── 挂留 / 六 / 九和弦 ──
    "sus4": {
        "cn": "挂四和弦",
        "symbol": "sus4",
        "intervals": (0, 5, 7),
        "degree": ("1", "4", "5"),
        "letters": (0, 3, 4),
        "group": "ext",
    },
    "7sus4": {
        "cn": "属七挂四",
        "symbol": "7sus4",
        "intervals": (0, 5, 7, 10),
        "degree": ("1", "4", "5", "b7"),
        "letters": (0, 3, 4, 6),
        "group": "ext",
    },
    "6": {
        "cn": "大六和弦",
        "symbol": "6",
        "intervals": (0, 4, 7, 9),
        "degree": ("1", "3", "5", "6"),
        "letters": (0, 2, 4, 5),
        "group": "ext",
    },
    "m6": {
        "cn": "小六和弦",
        "symbol": "m6",
        "intervals": (0, 3, 7, 9),
        "degree": ("1", "b3", "5", "6"),
        "letters": (0, 2, 4, 5),
        "group": "ext",
    },
    "9": {
        "cn": "属九和弦",
        "symbol": "9",
        "intervals": (0, 4, 7, 10, 14),
        "degree": ("1", "3", "5", "b7", "9"),
        "letters": NINTH_LETTERS,
        "group": "ext",
    },
    "maj9": {
        "cn": "大九和弦",
        "symbol": "maj9",
        "intervals": (0, 4, 7, 11, 14),
        "degree": ("1", "3", "5", "7", "9"),
        "letters": NINTH_LETTERS,
        "group": "ext",
    },
    "m9": {
        "cn": "小九和弦",
        "symbol": "m9",
        "intervals": (0, 3, 7, 10, 14),
        "degree": ("1", "b3", "5", "b7", "9"),
        "letters": NINTH_LETTERS,
        "group": "ext",
    },
}

TRIAD_KEYS = [k for k, v in CHORD_TYPES.items() if v["group"] == "triad"]
SEVENTH_KEYS = [k for k, v in CHORD_TYPES.items() if v["group"] == "seventh"]
EXT_KEYS = [k for k, v in CHORD_TYPES.items() if v["group"] == "ext"]



def spell(letter_idx, pc, prefer_flat=False):
    """把音高 pc 写成以 LETTERS[letter_idx] 为字母的音名（自动加 #/b）。"""
    letter_idx %= 7
    base = NAT_PC[letter_idx]
    diff = (pc - base) % 12
    if diff > 6:
        diff -= 12
    if diff > 2 or diff < -2:           # 极端等音，退回等音拼法
        return (FLAT if prefer_flat else SHARP)[pc % 12]
    sign = "#" if diff > 0 else "b"
    return LETTERS[letter_idx] + sign * abs(diff)


def parse_note(text):
    """'C#' / 'Db' / 'F##' → (letter_idx, accidental, pc)。"""
    t = text.strip().replace("♯", "#").replace("♭", "b")
    if not t:
        raise ValueError("空音名")
    letter = t[0].upper()
    if letter not in LETTERS:
        raise ValueError(f"无法识别的音名：{text}")
    li = LETTERS.index(letter)
    acc = 0
    for ch in t[1:]:
        if ch == "#":
            acc += 1
        elif ch == "b":
            acc -= 1
        else:
            raise ValueError(f"无法识别的音名：{text}")
    return li, acc, (NAT_PC[li] + acc) % 12


def parse_roots(expr):
    """解析根音池表达式 'C,G,D' / 'C#/Db' / 'Bb Eb'。"""
    if not expr:
        return None
    tokens = [x for x in expr.replace("/", ",").replace("，", ",").replace(" ", ",").split(",") if x]
    roots = []
    for tok in tokens:
        try:
            roots.append(parse_note(tok))
        except ValueError as e:
            raise SystemExit(f"{e}（可用：C C# Db D Eb E F F# Gb G Ab A Bb B）")
    return roots


def build_chord(root, ctype_key, octave=4, simple=False, prefer_flat=False):
    """root = (letter_idx, acc, pc)。simple=True 时全部改用 12 音等音记法。"""
    li, acc, pc = root
    spec = CHORD_TYPES[ctype_key]

    root_name = LETTERS[li] + ("#" if acc > 0 else "b") * abs(acc)

    notes, midis, octs = [], [], []
    for iv, deg_letter in zip(spec["intervals"], spec["letters"]):
        target_pc = (pc + iv) % 12
        midi = (octave + 1) * 12 + pc + iv
        if iv == 0:
            name = root_name
        elif simple:
            name = (FLAT if prefer_flat else SHARP)[target_pc]
        else:
            name = spell(li + deg_letter, target_pc, prefer_flat)
        notes.append(name)
        midis.append(midi)
        octs.append(midi // 12 - 1)

    name = root_name + spec["symbol"]
    return {
        "name": name,
        "type": ctype_key,
        "type_cn": spec["cn"],
        "root": root_name,
        "root_pc": pc,
        "degree": list(spec["degree"]),
        "notes": notes,
        "midi": midis,
        "octave": octs,
        "display": f"{name:<8} {' '.join(n.ljust(3) for n in notes)}",
    }


def pick_type(weights, rng):
    keys = list(weights)
    total = sum(weights.values())
    r = rng.uniform(0, total)
    acc = 0.0
    for k in keys:
        acc += weights[k]
        if r <= acc:
            return k
    return keys[-1]


def main(argv=None):
    p = argparse.ArgumentParser(
        description="随机和弦生成器（三和弦 / 七和弦）",
    )
    p.add_argument("-n", "--count", type=int, default=8, help="生成个数，默认 8，范围 1-500")
    p.add_argument("-t", "--types", default="maj7,m7",
                   help="和弦类型，逗号分隔：maj（大三）/ min（小三）/ dim（减三）/ aug（增三）/ "
                        "maj7（大七）/ m7（小七）/ 7（属七）/ m7b5（半减七）/ dim7（减七），默认 maj7,m7")
    p.add_argument("--weights", default=None, help="类型权重，例如 maj7=1,m7=3")
    p.add_argument("--root", default=None, help="限定根音池，例如 C,G,D 或 C#,F#,Bb")
    p.add_argument("--white", action="store_true", help="只用白键根音（C D E F G A B）")
    p.add_argument("-o", "--octave", type=int, default=4, help="根音八度，默认 4")
    p.add_argument("--flat", action="store_true", help="根音池使用降号命名（Db Eb Gb Ab Bb）")
    p.add_argument("--sharp", action="store_true", help="根音池使用升号命名（C# D# F# G# A#），默认")
    p.add_argument("--simple", action="store_true",
                   help="全部音名改用 12 音等音记法（避免 F## / Cb 这类双重升降）")
    p.add_argument("--unique", action="store_true", help="（默认已去重，保留此参数兼容旧命令）")
    p.add_argument("--allow-duplicate", action="store_true",
                   help="允许重复（默认去重，组合用尽后也会自动允许重复）")
    p.add_argument("--seed", type=int, default=None, help="随机种子，便于复现")
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    p.add_argument("--midi", action="store_true", help="附带输出 MIDI 音高编号")
    p.add_argument("--plain", action="store_true", help="只输出和弦名，一行一个")
    args = p.parse_args(argv)

    if args.count < 1:
        raise SystemExit("生成个数至少为 1")
    if args.count > 500:
        raise SystemExit("单次最多 500 个")
    if args.flat and args.sharp:
        raise SystemExit("--flat 与 --sharp 只能选一个")

    force_spelling = "flat" if args.flat else ("sharp" if args.sharp else None)
    prefer_flat = force_spelling == "flat"
    rng = random.Random(args.seed)

    # 类型池与权重
    type_keys = [t.strip().lower() for t in args.types.split(",") if t.strip()]
    for k in type_keys:
        if k not in CHORD_TYPES:
            raise SystemExit(f"不支持的和弦类型：{k}（可选：{' / '.join(CHORD_TYPES)}）")
    if args.weights:
        weights = {}
        for part in args.weights.split(","):
            if "=" not in part:
                raise SystemExit("--weights 格式应为 maj7=1,m7=3")
            k, v = part.split("=", 1)
            k = k.strip().lower()
            if k not in CHORD_TYPES:
                raise SystemExit(f"不支持的和弦类型：{k}")
            weights[k] = max(0.0, float(v))
        if not any(weights.values()):
            raise SystemExit("--weights 权重不能全为 0")
    else:
        weights = {k: 1.0 for k in type_keys}

    # 根音池
    roots = parse_roots(args.root) if args.root else None
    if roots is None:
        names = FLAT if args.flat else SHARP
        roots = [parse_note(n) for n in names]
    if args.white:
        roots = [r for r in roots if SHARP[r[2]] in WHITE_KEYS]
    if not roots:
        raise SystemExit("根音池为空")

    type_pool = list(weights) if args.weights else type_keys
    space = len(roots) * len(type_pool)
    # 默认去重：先把所有组合铺满，再允许重复
    dup_allowed = args.allow_duplicate
    relaxed = False

    results, seen, guard = [], set(), 0
    while len(results) < args.count:
        guard += 1
        if guard > 50000:
            raise SystemExit("生成失败：组合空间不足，请减少数量或添加根音")
        root = rng.choice(roots)
        ctype = pick_type(weights, rng)
        key = (root[2], root[0], ctype)
        if not dup_allowed and key in seen:
            continue
        seen.add(key)
        results.append(build_chord(root, ctype, args.octave, args.simple, prefer_flat))
        if not dup_allowed and len(seen) >= space and len(results) < args.count:
            dup_allowed = True
            relaxed = True

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if args.plain:
        for c in results:
            print(c["name"])
        return 0

    type_desc = "、".join(f"{CHORD_TYPES[k]['cn']}({k})" for k in type_pool)
    width = 56 if args.midi else 34
    print(f"随机和弦  |  数量 {len(results)}  |  类型 {type_desc}")
    print("-" * width)
    for i, c in enumerate(results, 1):
        line = f"{i:>3}. [{c['type_cn']}] {c['display']}"
        if args.midi:
            line += "  MIDI " + ",".join(str(m) for m in c["midi"])
        print(line)
    print("-" * width)
    if relaxed:
        print(f"⚠ 不重复组合只有 {space} 个，其余 {len(results) - space} 个已允许重复")
    print("参数：-t " + "|".join(CHORD_TYPES) + "  -n 数量  --allow-duplicate 允许重复  --seed 复现  --simple 等音")
    return 0


if __name__ == "__main__":
    sys.exit(main())
