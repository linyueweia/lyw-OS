#!/usr/bin/env python3
"""对 tools/ 下每个脚本做「能加载」检查（verify-all 与 CI gate 都会跑）。

为什么需要：合仓时脚本被移动/改名，最容易留下 import 断链、顶层相对路径断链。
这类错只有在 CI 真跑那一步才暴露 —— 而那时已经烧了几分钟。

判据用 import 而不是 --help：exec_module 时 __name__ 是模块名而不是 "__main__"，
不会触发 main() 的副作用。注意本脚本自身必须把主体放在 main() 里，
否则探针加载它时会递归执行整个检查流程（第一次写就是这么挂的）。
"""
import glob
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')

LOADER = r'''
import importlib.util, sys
p = sys.argv[1]
spec = importlib.util.spec_from_file_location("_probe", p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
print("OK")
'''


def main():
    pys = sorted(glob.glob(os.path.join(TOOLS, '**', '*.py'), recursive=True))
    pys = [p for p in pys if os.path.abspath(p) != os.path.abspath(__file__)]
    shs = sorted(glob.glob(os.path.join(TOOLS, '*.sh')))

    bad = []
    for p in pys:
        rel = os.path.relpath(p, ROOT).replace('\\', '/')
        r = subprocess.run([sys.executable, '-c', LOADER, p],
                           capture_output=True, text=True, cwd=ROOT, timeout=120)
        if r.returncode != 0 or 'OK' not in (r.stdout or ''):
            tail = ((r.stderr or r.stdout).strip().splitlines() or [''])[-1]
            bad.append((rel, tail[:170]))

    for p in shs:
        rel = os.path.relpath(p, ROOT).replace('\\', '/')
        r = subprocess.run(['bash', '-n', p], capture_output=True, text=True, cwd=ROOT)
        if r.returncode != 0:
            bad.append((rel, (r.stderr or '').strip()[:170]))

    print('python %d 个，shell %d 个，加载失败 %d' % (len(pys), len(shs), len(bad)))
    for b in bad:
        print('  ✗ %-46s %s' % b)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
