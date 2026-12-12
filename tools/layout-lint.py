#!/usr/bin/env python3
"""布局消费者门禁：workflow 里引用的 build/userpatches/<路径>，必须真的被铺出来。

2026-12 真事（run 48919078517）：`stage.py` 把落盘根从 `userpatches/patch/kernel/<dir>`
改成框架真正读的 `userpatches/kernel/<dir>`，但 workflow 里一行**只为打印**的
`find build/userpatches/patch -type f` 还指着旧路径。`set -e` 下 find 返回 1，
六块板在 9 秒内全部按失败终止 —— 一块都没编，日志里连编译器都没出现。

教训：**任何读了某个路径的东西都是消费者**，包括只是为了打印给人看的那一行。
改动布局时，`stage.py` 验自己的临时目录全绿，并不能说明合并后的树是对的。

本门禁做两件事：
  1) 禁用词：活代码里出现 `userpatches/patch` —— 多一层 patch/ 是框架完全不读的
     位置，从来没有正确过；
  2) 消费者核对：把六块板**真铺**到临时树，再逐个核对 workflow 里出现的
     `build/userpatches/<路径>` 在树里存在。写死不存在的路径、或布局改了没同步，
     都在这里红，而不是等到 90 分钟的整机构建、甚至六板一起空转。
"""

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NL = chr(10)

# 只在"活代码"里查。legacy/ 与 LEGACY-*.md 是旧单板仓的存档，里面描述的就是当年的
# 旧布局，改它等于篡改历史；docs/pitfalls 里出现是为了记录这个坑本身。
#
# 只扫 workflow 与 shell：Python 里拼路径的写法由 stage.py --selftest 的
# 「旧布局」负例兜底（那才是真正干活的地方），在这里再扫一遍只会把注释和
# docstring 里"别写 userpatches/patch"的告诫当成违规 —— 判据自己制造噪声，
# 人就学会无视它了。
SCAN_GLOBS = [
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    "tools/*.sh",
    "boards/*/extensions/*.sh",
    "templates/*.sh",
]

FORBIDDEN = re.compile(r"userpatches/patch(/|\b)")
# workflow 里对合并树的路径引用：build/userpatches/<token>
REF = re.compile(r"build/userpatches/([A-Za-z0-9._/+-]+)")

# 构建期才产生的路径：由 CI 后续步骤下载（载荷几十 MB，不进仓也不在铺盘产物里），
# 它由发布件的 sha256 断言把关，不归本门禁管。
BUILD_TIME_PATHS = {
    "overlay/roceos-payload.tar.gz",
}


def code_only(text):
    """把整行注释抹成空行 —— 注释里提到旧路径是"说明"，不是"使用"。
    只处理整行注释：行尾注释可能是字符串内容的一部分，误伤代价更大。
    """
    return NL.join("" if ln.lstrip().startswith("#") else ln
                   for ln in text.splitlines())



def staged_tree(dest, stage_root):
    """用真仓的 stage.py 把六块板铺进 dest —— 消费者核对必须对着真产物。"""
    p = subprocess.run([sys.executable, os.path.join(stage_root, "tools", "stage.py"),
                        "--all", "--dest", dest],
                       capture_output=True, text=True, cwd=stage_root)
    if p.returncode != 0:
        print((p.stdout or "")[-1200:], file=sys.stderr)
        return False
    return True


def lint(scan_root=None, forbidden_only=False, stage_root=None):
    """scan_root：扫哪个根的活代码。自测时必须指临时仓 —— 否则自测扫的是真仓，
    负例根本没被读过、门禁永远绿（这正是本门禁要防的那类假绿）。
    stage_root：用哪个仓的 stage.py 铺树，自测里也要真铺才验得存在性。
    """
    scan_root = scan_root or ROOT
    stage_root = stage_root or ROOT
    fails = []

    files = []
    for g in SCAN_GLOBS:
        files += glob.glob(os.path.join(scan_root, g), recursive=True)
    for f in sorted(set(files)):
        try:
            s = code_only(open(f, encoding="utf-8", errors="replace").read())
        except OSError:
            continue
        rel_f = os.path.relpath(f, scan_root).replace(os.sep, "/")
        for m in FORBIDDEN.finditer(s):
            line = s[:m.start()].count(NL) + 1
            fails.append("%s:%d 出现 userpatches/patch —— 框架只读 userpatches/kernel，"
                         "多一层 patch/ 等于没铺" % (rel_f, line))

    if forbidden_only:
        return fails

    tmp = tempfile.mkdtemp(prefix="layout-lint-")
    try:
        if not staged_tree(tmp, stage_root):
            return fails + ["铺盘失败，无法核对消费者（stage.py --all 非零退出）"]
        refs = {}
        for wf in sorted(glob.glob(os.path.join(scan_root, ".github", "workflows", "*.y*ml"))):
            s = code_only(open(wf, encoding="utf-8", errors="replace").read())
            for m in REF.finditer(s):
                tok = m.group(1).rstrip(".,;:)}'\"")
                if not tok or tok.startswith("$") or "*" in tok or "{" in tok:
                    continue
                refs.setdefault(tok, set()).add(
                    os.path.relpath(wf, scan_root).replace(os.sep, "/"))
        for tok, where in sorted(refs.items()):
            # 树里真有的就通过（这是主判据）；只有"树里没有"时才看是否属于
            # 构建期才产生的路径，避免把下载件的豁免当成永久免检。
            if os.path.exists(os.path.join(tmp, tok)):
                continue
            if tok in BUILD_TIME_PATHS:
                continue
            fails.append("%s 引用的 build/userpatches/%s 在铺好的树里不存在 —— "
                         "布局改了没同步，或路径写错（消费者:%s）"
                         % (sorted(where)[0], tok, ",".join(sorted(where))))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return fails


# ────────────────────────────────────────────── 负例自测
SELFTEST_WF = """name: probe
jobs:
  x:
    steps:
      - run: |
          set -e
          find build/userpatches/patch -type f
"""


def selftest():
    cases = []
    tmp = tempfile.mkdtemp(prefix="layout-lint-sel-")
    wfdir = os.path.join(tmp, ".github", "workflows")
    os.makedirs(wfdir, exist_ok=True)
    try:
        bad = os.path.join(wfdir, "probe.yml")
        open(bad, "w", encoding="utf-8", newline=NL).write(SELFTEST_WF)

        hits = [f for f in lint(scan_root=tmp, forbidden_only=True)
                if "userpatches/patch" in f]
        cases.append((bool(hits), "工作流里写 userpatches/patch（框架不读）",
                      hits[0][:90] if hits else "没报"))

        refs = [f for f in lint(scan_root=tmp)
                if "build/userpatches/patch 在铺好的树里不存在" in f]
        cases.append((bool(refs), "引用树里不存在的 build/userpatches/... 路径",
                      refs[0][:90] if refs else "没报"))

        open(bad, "w", encoding="utf-8", newline=NL).write(
            SELFTEST_WF.replace("build/userpatches/patch", "build/userpatches/kernel"))
        quiet = [f for f in lint(scan_root=tmp) if "probe.yml" in f]
        cases.append((not quiet, "改成 kernel/<dir> 后不再报（不误杀）",
                      quiet[0][:90] if quiet else "OK"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("布局消费者门禁自测")
    bad_n = 0
    for ok, name, detail in cases:
        print("  %s %-42s %s" % ("✓" if ok else "✗", name, detail))
        bad_n += 0 if ok else 1
    print("  %d/%d 符合预期" % (len(cases) - bad_n, len(cases)))
    return 0 if bad_n == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--forbidden-only", action="store_true",
                    help="只查禁用词（不铺树，快速自检用）")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    fails = lint(forbidden_only=a.forbidden_only)
    for f in fails:
        print("✗ " + f)
    print("布局消费者：%s" % ("全绿" if not fails else "红 %d 项" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
