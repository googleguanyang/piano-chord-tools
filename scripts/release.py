#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键自检与发版脚本（支持交互双击运行，也支持命令行自动调用）

用法：
  python scripts/release.py --check-only                  # 仅运行本地自检与版本号预览
  python scripts/release.py --bump patch -m "fix: ..."    # 自动自检、提交、打新补丁标签并推送触发云端打包
  python scripts/release.py                               # 交互式引导发版
"""

import argparse
import os
import re
import subprocess
import sys

if os.name == "nt":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    # 确保新安装的 Git / GitHub CLI 在 PATH 中可用
    extra_paths = [r"C:\Program Files\Git\cmd", r"C:\Program Files\GitHub CLI"]
    cur_path = os.environ.get("PATH", "")
    for p in extra_paths:
        if os.path.isdir(p) and p.lower() not in cur_path.lower():
            cur_path = p + os.pathsep + cur_path
    os.environ["PATH"] = cur_path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_cmd(cmd, capture=False, check=True):
    res = subprocess.run(
        cmd,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
    )
    if check and res.returncode != 0:
        if capture:
            sys.stderr.write(res.stdout + "\n" + res.stderr + "\n")
        raise SystemExit(f"[✗] 命令执行失败: {' '.join(cmd)}")
    return res


def get_latest_tag():
    res = run_cmd(["git", "tag", "--list", "v*", "--sort=-v:refname"], capture=True, check=False)
    for line in (res.stdout or "").splitlines():
        t = line.strip()
        if re.match(r"^v\d+\.\d+\.\d+$", t):
            return t
    return "v1.0.0"


def bump_semver(tag, part="patch"):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", tag.strip())
    if not m:
        raise ValueError(f"无效的版本标签格式: {tag}")
    maj, min_, pat = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if part == "major":
        maj, min_, pat = maj + 1, 0, 0
    elif part == "minor":
        min_, pat = min_ + 1, 0
    else:
        pat += 1
    ver = f"{maj}.{min_}.{pat}"
    vcode = maj * 10000 + min_ * 100 + pat
    return f"v{ver}", ver, vcode


def run_self_checks():
    print("[1/2] 正在运行前端和弦正反查、阿拉伯级数与 16 种洗牌引擎测试 (Node.js)...")
    web_dir = os.path.join(ROOT, "web").replace("\\", "/")
    js_test = (
        f"const assert=require('assert');"
        f"const CC=require('{web_dir}/chord-core.js');"
        f"const CD=require('{web_dir}/chord-drill.js');"
        f"assert.strictEqual(CC.identifyPcs(CC.parseNotes('D3 F#4 A4 C5'),CC.spellTable(0,'major')).results[0].name,'D7');"
        f"assert.strictEqual(CC.analyzeKey(2,'m7',0,'major').degreeHtml,'2m7');"
        f"assert.strictEqual(CC.analyzeKey(7,'7',0,'major').degreeHtml,'5<sup>7</sup>');"
        f"assert.strictEqual(CC.analyzeKey(4,'7',0,'major').degreeHtml,'5<sup>7</sup>/6m');"
        f"assert.strictEqual(CC.analyzeKey(8,'maj7',0,'major').degreeHtml,'♭6maj7');"
        f"for(let r=0;r<12;r++){{for(const m of ['major','minor']){{const a=CC.analyzeKey(r,'7',0,m);assert(!/[IV]/.test(a.degreeHtml||''),'Roman numeral leftover: '+a.degreeHtml);}}}}"
        f"for(const c of ['C7','D7','E7','F7','G7','A7','B7','Bb9','F6','D11','G13','C5']){{assert.strictEqual(CC.parseChordSymbol(c).name,c);}}"
        f"assert.strictEqual(CC.parseChordSymbol('Ebm7b5').name,'Ebm7b5');"
        f"assert.strictEqual(CC.parseChordSymbol('F/G').name,'F/G');"
        f"assert.strictEqual(CC.parseChordSymbol('G7b9').quality,'7b9');"
        f"assert.strictEqual(CC.parseChordSymbol('C6/9').quality,'6/9');"
        f"assert.strictEqual(CC.parseChordSymbol('C E G Bb'),null);"
        f"assert.strictEqual(CD.ALL_KEYS.length,16);"
        f"const deck=CD.createDeck();"
        f"for(let i=0;i<10;i++){{const b=deck.nextBatch({{count:12,types:['maj7','m7']}});assert.strictEqual(new Set(b.map(x=>x.key)).size,12);}}"
    )
    run_cmd(["node", "-e", js_test])
    print("      ✓ 前端核心测试通过（正反查、零罗马数字断言、无重复洗牌全部通过）")

    print("[2/2] 正在运行桌面和弦小窗无损自检 (Python)...")
    run_cmd([sys.executable, os.path.join(ROOT, "desktop-chordmini", "chord_mini.py"), "--selftest"])
    print("      ✓ 桌面小窗自检通过（个人配置完好未改动）")


def main():
    ap = argparse.ArgumentParser(description="钢琴和弦工具集 · 一键自检发版工具")
    ap.add_argument("--check-only", action="store_true", help="仅跑自检并预览下一版本号，不提交不推送")
    ap.add_argument("--bump", choices=["patch", "minor", "major"], default=None, help="自动递增版本级别")
    ap.add_argument("--tag", default=None, help="直接指定目标标签，如 v1.0.2")
    ap.add_argument("-m", "--message", default=None, help="Git 提交说明")
    args = ap.parse_args()

    run_self_checks()

    cur_tag = get_latest_tag()
    next_tag, next_ver, next_vcode = bump_semver(cur_tag, args.bump or "patch")
    if args.tag:
        m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", args.tag.strip())
        if not m:
            raise SystemExit("指定 --tag 格式必须如 v1.0.1")
        maj, min_, pat = int(m.group(1)), int(m.group(2)), int(m.group(3))
        next_ver = f"{maj}.{min_}.{pat}"
        next_tag = f"v{next_ver}"
        next_vcode = maj * 10000 + min_ * 100 + pat

    print(f"\n当前线上最新版本: {cur_tag}")
    print(f"下一目标发布版本: {next_tag} (Android versionCode -> {next_vcode})")

    if args.check_only:
        print("\n[✓] --check-only 检查完毕，一切就绪。")
        return 0

    interactive = (args.bump is None and args.tag is None and args.message is None)
    if interactive:
        inp_tag = input(f"\n请输入新版本号 [直接回车默认 {next_tag}]: ").strip()
        if inp_tag:
            m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", inp_tag)
            if not m:
                raise SystemExit("版本号格式应为 v1.0.1 或 1.0.1")
            next_ver = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
            next_tag = f"v{next_ver}"
        msg = input(f"请输入一句话更新说明 [直接回车默认 'release: {next_tag}']: ").strip()
        if not msg:
            msg = f"release: {next_tag}"
    else:
        msg = args.message or f"release: {next_tag}"

    status = run_cmd(["git", "status", "--porcelain"], capture=True).stdout.strip()
    if status:
        print("\n正在暂存并提交本地修改...")
        run_cmd(["git", "add", "-A"])
        run_cmd(["git", "commit", "-m", msg])
    else:
        print("\n工作区无未提交文件，直接基于当前提交打标发版...")

    print(f"正在创建标签 {next_tag} 并推送到 GitHub...")
    run_cmd(["git", "tag", next_tag])
    run_cmd(["git", "push", "origin", "main"])
    run_cmd(["git", "push", "origin", next_tag])

    print(f"\n🎉 已成功推送 {next_tag}！")
    print("GitHub 云端正在自动构建 Windows (.exe) 与 Android (.apk)，约 4 分钟后自动上架：")
    print("👉 查看构建进度: https://github.com/googleguanyang/piano-chord-tools/actions")
    print(f"👉 下载发布页面: https://github.com/googleguanyang/piano-chord-tools/releases/tag/{next_tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
