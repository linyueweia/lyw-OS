#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""决定本次要构建哪些板（CI matrix 的输入）。

规则：
  * workflow_dispatch + board=all|<id>  → 显式指定（all = 全部板）
  * push                                → 只看本次改动涉及的 boards/<id>/ 目录
                                          （公共层 common/ tools/ templates/ 改动 = 全部板）
  * schedule / 其它                      → 全部板

输出（写 $GITHUB_OUTPUT 用）：一行 JSON 数组，如 ["ai-733","dc-a588"]
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def all_boards():
    b = os.path.join(ROOT, "boards")
    return sorted(d for d in os.listdir(b) if os.path.isfile(os.path.join(b, d, "board.toml")))


def main():
    event = os.environ.get("GITHUB_EVENT_NAME", "local")
    want = os.environ.get("INPUT_BOARD", "all").strip()
    boards = all_boards()

    if event == "workflow_dispatch":
        sel = boards if want in ("all", "", "*") else [b for b in boards if b == want]
        if not sel:
            print(f"::error::未知板 {want!r}；可选：{boards}", file=sys.stderr)
            return 2
        return emit(sel)

    if event == "push":
        before = os.environ.get("GITHUB_BEFORE", "")
        sha = os.environ.get("GITHUB_SHA", "HEAD")
        if not before or set(before) == {"0"}:
            return emit(boards)          # 新分支/首次推送：全量
        try:
            out = subprocess.run(["git", "diff", "--name-only", before, sha],
                                 cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except Exception as e:
            print(f"::warning::git diff 失败（{e}），按全量处理", file=sys.stderr)
            return emit(boards)
        changed = [l.strip() for l in out.splitlines() if l.strip()]
        hit = set()
        shared = False
        for p in changed:
            parts = p.split("/")
            if parts[0] == "boards" and len(parts) > 1 and parts[1] in boards:
                hit.add(parts[1])
            elif parts[0] in ("common", "templates", "tools", ".github"):
                shared = True
        sel = boards if shared or not hit else sorted(hit)
        if not sel:
            print("::notice::本次改动只涉及文档/其它目录，跳过板级构建")
        return emit(sel)

    return emit(boards)              # schedule / 手动兜底


def emit(sel):
    print(json.dumps(sel))
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write("boards=" + json.dumps(sel) + "\n")
            f.write("count=" + str(len(sel)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
