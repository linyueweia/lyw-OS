#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""递归抓取 vendor 内核里板级 DTS 的完整 include 链（raw.githubusercontent，省掉 400MB 全仓）。

用法：
  python fetch_dts_chain.py <out_root> <board.dts>

产物（与内核树同构，供 cpp -I 直接使用）：
  <out_root>/arch/arm64/boot/dts/rockchip/*.dtsi
  <out_root>/include/dt-bindings/**/*.h
"""
import os
import re
import sys
import time
import urllib.request

BRANCH = "rk-6.1-rkr5.1"
REPO = "armbian/linux-rockchip"
BASE = "https://raw.githubusercontent.com/%s/%s/" % (REPO, BRANCH)
DTS_DIR = "arch/arm64/boot/dts/rockchip"
BINDINGS = "include/dt-bindings"

INC_LOCAL = re.compile(r'^\s*#\s*include\s+"([^"]+)"', re.M)
INC_ANGLE = re.compile(r'^\s*#\s*include\s+<([^>]+)>', re.M)

seen = set()
fail = []


def fetch(relpath, out_root, tries=4):
    """relpath 相对仓库根；下载到 out_root/relpath。"""
    if relpath in seen:
        return True
    seen.add(relpath)
    dst = os.path.join(out_root, relpath)
    if os.path.isfile(dst) and os.path.getsize(dst) > 0:
        return True
    for i in range(tries):
        try:
            with urllib.request.urlopen(BASE + relpath, timeout=45) as r:
                data = r.read()
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
            print("  + %-70s %6d B" % (relpath, len(data)))
            return True
        except Exception as e:
            if i == tries - 1:
                fail.append((relpath, str(e)))
                print("  ! %-70s %s" % (relpath, e))
                return False
            time.sleep(2 + i * 2)
    return False


def deref_symlink(relpath, out_root):
    """内核树里有 symlink（如 include/dt-bindings/input/linux-event-codes.h →
    ../../uapi/linux/input-event-codes.h）。raw 下载会拿到链接**文本本身**，
    cpp 解析时直接 syntax error。这里识别单行路径并把目标内容落到原路径。"""
    p = os.path.join(out_root, relpath)
    try:
        txt = open(p, "r", encoding="utf-8", errors="replace").read()
    except OSError:
        return
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    if len(lines) != 1:
        return
    c = lines[0]
    if c.startswith(("#", "/*", "//")) or " " in c or len(c) > 200:
        return
    if not ("/" in c or c.endswith(".h")):
        return
    tgt = os.path.normpath(os.path.join(os.path.dirname(relpath), c)).replace("\\", "/")
    if tgt.startswith(".."):
        return
    if fetch(tgt, out_root):
        data = open(os.path.join(out_root, tgt), "rb").read()
        open(p, "wb").write(data)
        print("  ~ %-70s -> %s (symlink)" % (relpath, tgt))


def walk(relpath, out_root):
    if not fetch(relpath, out_root):
        # 本地已有的文件（例如板级 dtsi 在仓库里，不在内核树）不算失败：
        # 只要 cpp 阶段能在 -I 路径里找到就行。
        local = os.path.join(out_root, relpath)
        if os.path.isfile(local):
            fail[:] = [f for f in fail if f[0] != relpath]
            return
        return
    deref_symlink(relpath, out_root)
    src = os.path.join(out_root, relpath)
    text = open(src, "r", encoding="utf-8", errors="replace").read()
    d = os.path.dirname(relpath)
    for inc in INC_LOCAL.findall(text):
        p = os.path.normpath(os.path.join(d, inc)).replace("\\", "/")
        if p.startswith(".."):
            print("  ? 越界 include %s（%s）" % (p, relpath))
            continue
        # `#include "dt-bindings/..."` 是 include/ 下的头，不是 rockchip/ 下的 ——
        # 按内核 include 顺序回退（当前目录 → include/ → include/dt-bindings 的父级）
        if not os.path.isfile(os.path.join(out_root, p)):
            cand = "include/" + inc
            if os.path.isfile(os.path.join(out_root, cand)) or inc.startswith("dt-bindings/"):
                p = cand
        walk(p, out_root)
    for inc in INC_ANGLE.findall(text):
        # 只抓 dt-bindings 下的头文件；其余（linux/、asm/）与 DTS 无关
        if inc.startswith("dt-bindings/"):
            walk("include/" + inc, out_root)


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    out_root, board = argv[1], argv[2]
    # 板级 DTS 用本地仓库那份（就是要验证的那一版），不取上游
    dst_board = os.path.join(out_root, DTS_DIR, os.path.basename(board))
    os.makedirs(os.path.dirname(dst_board), exist_ok=True)
    with open(board, "rb") as f:
        data = f.read()
    with open(dst_board, "wb") as f:
        f.write(data)
    print("  = 本地板级 DTS -> %s (%d B)" % (dst_board, len(data)))
    walk(DTS_DIR + "/" + os.path.basename(board), out_root)
    print("\n抓取 %d 个文件，失败 %d 个" % (len(seen), len(fail)))
    if fail:
        for p, e in fail:
            print("  ✗ %s: %s" % (p, e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
