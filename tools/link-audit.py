#!/usr/bin/env python3
"""扫 markdown 里的相对链接 / 相对路径引用，验证整合后是否还有断链。

合并进单仓后所有板级文档多了一层目录（boards/<id>/），
原本 `../tools/` 之类的引用会指向 boards/tools/ 而失效。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MD_LINK = re.compile(r'\[[^\]]*\]\(([^)]+)\)')
# 反引号里的路径：`../tools/xxx.py` `../../.github/workflows/build.yml`
CODE_REF = re.compile(r'`(\.{1,2}/[^`\s]+)`')

bad = []


def check(src, ref):
    if ref.startswith(("http://", "https://", "mailto:", "#")):
        return
    ref = ref.split("#")[0].strip()
    if not ref or "<" in ref:
        return
    tgt = os.path.normpath(os.path.join(os.path.dirname(src), ref))
    if not os.path.exists(tgt):
        bad.append((os.path.relpath(src, ROOT), ref))


for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".git", "tmp", "legacy", "__pycache__")]
    for fn in filenames:
        if not fn.endswith(".md"):
            continue
        p = os.path.join(dirpath, fn)
        try:
            body = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        for m in MD_LINK.finditer(body):
            check(p, m.group(1))
        for m in CODE_REF.finditer(body):
            check(p, m.group(1).rstrip(".,;)"))

if bad:
    print(f"✗ 断链 {len(bad)} 处：")
    for f, r in bad:
        print(f"  {f}  ->  {r}")
    sys.exit(1)
print("✓ markdown 相对链接全部有效")
