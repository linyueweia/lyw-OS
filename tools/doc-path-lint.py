#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doc-path-lint.py —— 文档里点名的仓内文件，必须真的在仓里

为什么要有这条判据：
  「整合完了」最容易出现的假象不是代码丢了，而是**文档还在指着已经不在的东西**。
  文件清单是对得上的（少的东西没人列），错的是文档与事实的落差；而人靠文档用仓，
  文档指错就是仓错。本仓合并 6 个兄弟仓之后，板级文档整体多了一层
  `boards/<id>/` 目录，`tools/verify-image.sh`、`tools/tests/*.sh`、
  `patch/kernel/.../rk3568-xxx.dts` 这类旧路径会成片失效。

判据（机器可判，不靠人工巡检）：
  正文里的行内代码（`` `…` ``）若形如仓内路径（含 `/`，且首段是**仓内真实存在的
  顶层目录**或板内目录），则它必须在下列任一基线下存在：
    ① 仓根           ② 该文档所在目录      ③ 该文档所属板目录 boards/<id>/
  找不到 → 红，并打印 doc:line 与那条基线。

  故意跳过的形态（都不是「仓内文件」）：
    · 含 < > { } $ * ? | 或空格的 —— 占位符 / glob / 命令行
    · 以 / 或 ~ 开头的 —— 镜像内绝对路径（如 /usr/local/sbin/x.sh）
    · 含 :// 的 —— URL
    · 以 ./ 或 ../ 开头的 —— 由 tools/link-audit.py 按文档相对位置管，不在这里重复判
    · 纯文件名（没有 /）—— 历史记录里常写旧仓的 `verify-image.sh`，那不指向本仓路径
    · 首段不是仓内顶层目录的 —— `drivers/mfd/rk808.c`、`config/sources/...`、
      `userpatches/extensions/...` 是内核树/armbian 构建树的路径，不是本仓路径。
      这条不是"放宽"，是**分清两个不同的文件系统**：拿内核树路径去要求仓里有，
      只会逼着人写 allowlist，把真问题一起淹掉。
    · `LEGACY-README.md` —— 迁移前旧仓 README 原文（未改写），路径必然指向旧布局；
      拿新仓布局判它等于要求改写历史，留档就失去"原文"的价值。

  允许例外：tools/doc-path-allowlist.txt，每行 `<路径>\t<理由>`。
  例外必须写理由 —— 没有理由的例外表，三个月后就是第二份真相。

用法：
  python3 tools/doc-path-lint.py             # 判全仓
  python3 tools/doc-path-lint.py --selftest  # 判据自测（假仓 8 例）
"""
from __future__ import annotations

import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 板内目录名（板级文档常按板内相对写法列件）。仓根目录不写死 —— 从盘上取。
BOARD_DIRS = {"truth", "dts", "config", "extensions", "extras", "assets", "overlay"}
INLINE = re.compile(r"`([^`\n]+)`")
SKIP_CHARS = set("<>{} $*?|")
PATHLIKE = re.compile(r"^(\./)?[A-Za-z0-9_.\-]+(/[A-Za-z0-9_.\-]+)+/?$")


def top_dirs(root=ROOT):
    """仓内顶层目录 + 板内目录（从盘上取，不写死清单）。

    写死清单一定会漂（今天多一个 `legacy/`、明天少一个 `refs/`），而这条判据要抓的
    恰恰是"目录改名/件搬走"。从盘上取是它唯一稳的形态。
    """
    tops = {d for d in os.listdir(root)
            if os.path.isdir(os.path.join(root, d)) and not d.startswith(".git")}
    tops |= BOARD_DIRS
    bdir = os.path.join(root, "boards")
    if os.path.isdir(bdir):
        for b in os.listdir(bdir):
            bd = os.path.join(bdir, b)
            if os.path.isdir(bd):
                tops |= {d for d in os.listdir(bd) if os.path.isdir(os.path.join(bd, d))}
    return tops


def looks_like_span(s):
    if not s or len(s) > 160 or " " in s or "\t" in s:
        return False
    if any(c in SKIP_CHARS for c in s):
        return False
    # 省略号/占位符不是字面路径：`patch/kernel/...` 是「错布局」的反面示例，
    # `boards/<id>/...` 是形状说明。判它们等于判文档里的举例。
    # 另：Windows 会把结尾的 "..." 归一成空段（`patch/kernel/...` → `patch/kernel`），
    # 于是同一处在本机绿、在 Linux runner 红 —— 判据不许依赖这种平台语义差。
    if "..." in s or "…" in s:
        return False
    if s.startswith(("/", "~")) or "://" in s or "@" in s:
        return False
    if s.startswith("."):          # ./ ../ 由 link-audit 按文档位置管
        return False
    return True


def is_repo_path(s, tops):
    if not PATHLIKE.match(s) or "/" not in s.rstrip("/"):
        return False
    parts = [p for p in s.rstrip("/").split("/") if p]
    if not parts:
        return False
    return parts[0] in tops


def bases_for(doc, root=ROOT):
    """候选基线：仓根、文档所在目录、所属板目录（仓级文档再试每一块板）。"""
    out = [root, os.path.dirname(doc)]
    p = os.path.abspath(doc)
    segs = p.replace("\\", "/").split("/")
    if "boards" in segs:
        i = len(segs) - 1 - segs[::-1].index("boards")
        if i + 1 < len(segs):
            out.append("/".join(segs[: i + 2]))
    else:
        bdir = os.path.join(root, "boards")
        if os.path.isdir(bdir):
            out.extend(os.path.join(bdir, d) for d in sorted(os.listdir(bdir))
                       if os.path.isdir(os.path.join(bdir, d)))
    return out


def load_allowlist(root):
    p = os.path.join(root, "tools", "doc-path-allowlist.txt")
    allow = {}
    if not os.path.isfile(p):
        return allow
    for ln in io.open(p, encoding="utf-8-sig"):
        ln = ln.rstrip("\r\n")
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        bits = ln.split("\t")
        if len(bits) < 2 or not bits[1].strip():
            print("✗ allowlist 行缺理由（必须 <路径>\\t<理由>）：%r" % ln, file=sys.stderr)
            continue
        allow[bits[0].strip()] = bits[1].strip()
    return allow


def _rel(p, root):
    """relpath 的跨盘安全版：Windows 上仓在 D:、临时树在 C: 时 relpath 会抛 ValueError。"""
    try:
        return os.path.relpath(p, root).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def check(root=ROOT):
    errs = []
    allow = load_allowlist(root)
    tops = top_dirs(root)
    docs = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "out", "node_modules", "__pycache__")]
        for f in files:
            if f.endswith((".md", ".markdown")) and not f.endswith("LEGACY-README.md"):
                docs.append(os.path.join(dirpath, f))
    seen = 0
    for doc in sorted(docs):
        bases = bases_for(doc, root)
        for i, line in enumerate(io.open(doc, encoding="utf-8", errors="replace", newline=""), 1):
            for span in INLINE.findall(line):
                span = span.strip()
                if not looks_like_span(span) or not is_repo_path(span, tops):
                    continue
                rel = span.rstrip("/")
                if rel in allow:
                    continue
                if any(os.path.exists(os.path.join(b, rel)) for b in bases):
                    seen += 1
                    continue
                errs.append("%s:%d 指向 `%s`，但仓里找不到（试过基线：%s）"
                            % (_rel(doc, root), i, span,
                               " / ".join(_rel(b, root) or "." for b in bases)))
    return errs, seen


def selftest():
    import contextlib
    import io as _io
    import shutil
    import tempfile

    fails = []

    def mk(tree, p, body=""):
        full = os.path.join(tree, p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        io.open(full, "w", encoding="utf-8", newline="\n").write(body)

    def run(tree):
        e, _ = check(tree)
        return " | ".join(e)

    t = tempfile.mkdtemp(prefix="dpl-")
    try:
        mk(t, "docs/a.md", "见 `common/x.py`。\n")
        mk(t, "common/x.py")
        if run(t):
            fails.append("正例（路径存在）被误判：%s" % run(t))

        mk(t, "boards/b1/docs/b.md", "见 `truth/f.bin` 与 `extras/h.sh`。\n")
        mk(t, "boards/b1/truth/f.bin")
        mk(t, "boards/b1/extras/h.sh")
        if run(t):
            fails.append("板内相对路径（truth/ extras/）被误判：%s" % run(t))

        mk(t, "docs/c.md", "见 `common/nope.py`。\n")
        if "nope.py" not in run(t):
            fails.append("指向不存在的 common/nope.py：没抓到")
        os.remove(os.path.join(t, "docs", "c.md"))

        mk(t, "docs/d.md", "镜像内 `/usr/local/sbin/x.sh`；占位符 `boards/<id>/truth/x.bin`；"
                           "URL `https://github.com/a/b`；纯文件名 `verify-image.sh`；"
                           "相对引用 `../tools/x.py`；内核树 `drivers/mfd/rk808.c`。\n")
        e = run(t)
        if e:
            fails.append("镜像路径/占位符/URL/纯文件名/相对引用/内核树路径被误判：%s" % e)
        os.remove(os.path.join(t, "docs", "d.md"))

        mk(t, "docs/e.md", "见 `tools/gone.sh`。\n")
        mk(t, "tools/doc-path-allowlist.txt", "# 注释\ntools/gone.sh\t历史记录，故意保留旧路径\n")
        if run(t):
            fails.append("allowlist 里的历史路径被误判：%s" % run(t))
        os.remove(os.path.join(t, "docs", "e.md"))

        # 例外行必须带理由：只写路径的那行不算数（否则例外表会变成第二份真相）
        mk(t, "docs/f.md", "见 `tools/gone.sh`。\n")
        mk(t, "tools/doc-path-allowlist.txt", "tools/gone.sh\n")
        _err = _io.StringIO()
        with contextlib.redirect_stderr(_err):
            e = run(t)
        if "gone.sh" not in e:
            fails.append("allowlist 行缺理由时，该路径仍应被判红（不许静默放行）")
        if "缺理由" not in _err.getvalue():
            fails.append("allowlist 行缺理由时，必须把这件事打出来（否则等于静默忽略）")
        mk(t, "tools/doc-path-allowlist.txt", "")
        os.remove(os.path.join(t, "docs", "f.md"))

        # 仓级文档按板内相对写法列件：应能命中任一板目录
        mk(t, "docs/g.md", "见 `truth/f.bin`。\n")
        if run(t):
            fails.append("仓级文档按板内相对写法列件被误判：%s" % run(t))

        # 省略号/占位符不是字面路径：`patch/kernel/...` 是「错布局」的反面示例。
        # 这条是 CI 红检出的：Windows 把结尾的 "..." 归一成空段（`patch/kernel/...` → `patch/kernel`，
        # 存在）→ 本机绿；Linux 不归一 → 红。所以这里**直接测谓词**，不经过文件系统 ——
        # 拿 os.path.exists 测这件事，在 Windows 上永远绿，等于自测自己也是平台依赖的。
        if looks_like_span("patch/kernel/..."):
            fails.append("省略号占位符被当字面路径（looks_like_span 必须拒）")
        if looks_like_span("tools/…"):
            fails.append("全角省略号占位符被当字面路径（looks_like_span 必须拒）")
        if not looks_like_span("patch/kernel/real.patch"):
            fails.append("正常路径被 looks_like_span 误拒")

        # 历史留档不判：LEGACY-README.md 是旧仓原文，路径必然指向旧布局
        mk(t, "boards/b1/LEGACY-README.md", "见 `tools/verify-image.sh` 与 `tpl/u-boot.bin`。\n")
        if run(t):
            fails.append("LEGACY-README.md（历史原文）被误判：%s" % run(t))
    finally:
        shutil.rmtree(t, ignore_errors=True)

    for f in fails:
        print("✗ " + f, file=sys.stderr)
    if fails:
        return 1
    print("✓ doc-path-lint 自测通过（正例 3 / 负例 1 / 不误判 1 / allowlist 2 / 留档豁免 1 / 省略号谓词 3）")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    errs, seen = check()
    for e in errs:
        print("✗ " + e, file=sys.stderr)
    if errs:
        print("\n%d 处文档指向仓里没有的东西 —— 要么把它搬进来，要么改文档口径，"
              "要么写进 tools/doc-path-allowlist.txt 并给理由" % len(errs), file=sys.stderr)
        return 1
    print("✅ 文档点名的仓内路径全部在位（%d 处已核对）" % seen)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
