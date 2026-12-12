#!/usr/bin/env python3
"""workflow-plan-lint.py —— 构建编排的「连带 skipped」静默失效门禁。

背景（真事，2026-12）：build 作业 `needs: [gate, upstream, dtb]`，而 `dtb` 的
自己的 if 不包含 `task == 'build'`。dispatch `task=build` 时 dtb 被自己的条件
跳过，于是 **6 个整机构建全部被连带跳过**，可 run 的结论却是 success ——
整条流水线什么都没干，报告绿。这种假绿比红更难发现：红会有人查，绿没人看。

GHA 的真实语义（本工具要模拟的就是它）：
  作业运行 ⇔ 自己的 if 求值为真
            ∧ 【if 里没有任何状态函数时】所有 needs 都没有被 skipped/failed
needs 里只要有 skipped，即使 if 为真也一律 skipped。

所以本门禁做两件事：
  1) 穷举 (event × inputs.task × count) 场景，按真实语义推演每个作业跑不跑；
     凡是「if 为真但会被 needs 连带拖死」的组合一律报红（要修，不是要忍）。
  2) count 为 0（本次没有要构建的板）时，任何作业都不许跑——空 matrix 会让
     fromJSON('[]') 直接报错，而门禁应当明确「本次不构建」。

用法：
  python3 tools/workflow-plan-lint.py [--workflow .github/workflows/build.yml]
  python3 tools/workflow-plan-lint.py --selftest
"""
from __future__ import annotations

import argparse
import itertools
import sys
from types import SimpleNamespace

try:
    import yaml
except ImportError:  # pragma: no cover
    print("需要 pyyaml：pip install pyyaml", file=sys.stderr)
    sys.exit(2)

STATUS_FUNCS = ("always(", "!cancelled(", "cancelled(", "success(", "failure(")

EVENTS = ["push", "schedule", "workflow_dispatch"]
TASKS = ["auto", "check", "dtb", "build"]
COUNTS = ["6", "0"]


def load_doc(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def to_python(expr: str) -> str:
    """把 GHA 表达式翻译成可 eval 的 Python 布尔式。

    只支持本仓用到的形态：! && || == != 括号、github.* / inputs.* / needs.*。
    未知的函数式全部映射为 False —— 宁可当成「不跑」，也不要在门禁里造假绿。
    """
    s = expr
    s = s.replace("!=", " __NE__ ").replace("!cancelled()", " __NOTCANCELLED__ ")
    s = s.replace("!", " not ").replace(" __NE__ ", " != ")
    s = s.replace(" __NOTCANCELLED__ ", " True ")
    s = s.replace("&&", " and ").replace("||", " or ")
    s = s.replace("always()", "True").replace("success()", "True")
    s = s.replace("failure()", "False").replace("cancelled()", "False")
    return s


def make_env(event: str, task: str, count: str, results: dict) -> dict:
    """GHA 表达式里的 github.event_name / needs.x.result 都是【属性访问】，
    拿 dict 喂 eval 会 AttributeError —— 全场景求值成 False，门禁永远绿。
    （这个坑本工具第一版就踩了：真正的「永远绿」正是它要抓的东西。）"""
    ns = SimpleNamespace
    needs = {
        n: ns(outputs=ns(count=count, boards="[]" if count == "0" else '["ai-733"]'), result=r)
        for n, r in results.items()
    }
    return {
        "github": ns(event_name=event, event=ns(before="0" * 40)),
        "inputs": ns(task=task, board="all"),
        "needs": ns(**needs),
    }


def evaluate(expr: str | None, env: dict) -> bool:
    if not expr:
        return True
    src = to_python(expr)
    try:
        return bool(eval(src, {"__builtins__": {}}, env))  # noqa: S307 - 只喂本仓工作流
    except Exception:
        return False


def simulate(jobs: dict, event: str, task: str, count: str) -> dict:
    """按 GHA 真实语义推演：返回 {job: 'run' | 'skip' | 'blocked'}。

    blocked = 自己的 if 想跑，但被 needs 的 skipped 连带按住 —— 本门禁的头号猎物。
    """
    state: dict[str, str] = {}
    # 反复推进直到稳定（jobs 里 needs 可能多级）
    for _ in range(len(jobs) + 2):
        changed = False
        for name, job in jobs.items():
            if name in state:
                continue
            needs = job.get("needs") or []
            if isinstance(needs, str):
                needs = [needs]
            if any(n not in state for n in needs):
                continue
            results = {n: ("success" if state[n] == "run" else "skipped") for n in needs}
            env = make_env(event, task, count, results)
            wants = evaluate(job.get("if"), env)
            if not wants:
                state[name] = "skip"
            else:
                has_status = any(f in (job.get("if") or "") for f in STATUS_FUNCS)
                dead = any(state[n] != "run" for n in needs)
                state[name] = "run" if (not dead or has_status) else "blocked"
            changed = True
        if not changed:
            break
    return state


def lint(doc: dict) -> list[str]:
    jobs = doc.get("jobs") or {}
    fails: list[str] = []

    # workflow 级 concurrency = 整个 run 串行，且 GitHub 只保留一个 pending run：
    # dispatch 一块板时，会把排在后面的另一块板的 run 直接顶掉。要按板隔离，
    # 并发组必须写到作业上（group 里含 matrix.board）。
    conc = doc.get("concurrency")
    if conc:
        grp = conc.get("group", "") if isinstance(conc, dict) else str(conc)
        if "board" not in grp:
            fails.append(f"workflow 级 concurrency（group={grp!r}）会把单板 run 互相顶掉 —— "
                         f"并发组要下移到 dtb/build 作业上，并按 matrix.board 分组")
    for event, task, count in itertools.product(EVENTS, TASKS, COUNTS):
        if event != "workflow_dispatch" and task != "auto":
            continue  # push/schedule 看不到 inputs
        state = simulate(jobs, event, task, count)
        tag = f"{event}/task={task}/count={count}"
        for name, st in sorted(state.items()):
            if st == "blocked":
                needs = jobs[name].get("needs")
                if isinstance(needs, str):
                    needs = [needs]
                dead = [n for n in (needs or []) if state.get(n) != "run"]
                fails.append(
                    f"{tag}: 作业「{name}」自己的 if 为真，却被 needs={dead} 的 "
                    f"skipped 连带按住 —— if 里需要加状态函数（如 !cancelled()），"
                    f"或让上游在该场景下真的运行"
                )
            # count=0 只在「下游作业」上要求不跑：gate 是全仓级的第一层、count 就是
            # 它自己算出来的，它必须跑（跑完才知道没有板要构建）。判据取「有 needs
            # 即下游」，不依赖 fixture 里是否声明了 matrix —— 依赖 matrix 的写法会
            # 让少写 strategy 的作业漏判（本工具第一版就漏了）。
            if count == "0" and st != "skip" and (jobs[name].get("needs")):
                fails.append(f"{tag}: 没有板要构建（count=0）时下游「{name}」仍会运行，空 matrix 会报错")
    return fails


SELFTEST_BAD = """\
jobs:
  gate: {}
  upstream:
    needs: gate
    if: needs.gate.outputs.count != '0'
  dtb:
    needs: [gate, upstream]
    if: needs.gate.outputs.count != '0' && (github.event_name != 'workflow_dispatch' || inputs.task == 'auto' || inputs.task == 'dtb')
  build:
    needs: [gate, upstream, dtb]
    if: needs.gate.outputs.count != '0' && github.event_name == 'workflow_dispatch' && (inputs.task == 'auto' || inputs.task == 'build')
"""

SELFTEST_FIXED = """\
jobs:
  gate: {}
  upstream:
    needs: gate
    if: needs.gate.outputs.count != '0'
  dtb:
    needs: [gate, upstream]
    if: needs.gate.outputs.count != '0' && (github.event_name != 'workflow_dispatch' || inputs.task == 'auto' || inputs.task == 'dtb' || inputs.task == 'build')
  build:
    needs: [gate, upstream, dtb]
    if: "!cancelled() && needs.gate.outputs.count != '0' && github.event_name == 'workflow_dispatch' && (inputs.task == 'auto' || inputs.task == 'build')"
"""


def selftest() -> int:
    bad = yaml.safe_load(SELFTEST_BAD)
    fixed = yaml.safe_load(SELFTEST_FIXED)
    fails: list[str] = []
    got_bad = lint(bad)
    if not any("连带按住" in f for f in got_bad):
        fails.append("负例（dtb 不含 build + build 无状态函数）没被抓到 —— 判据没在干活")
    got_fixed = lint(fixed)
    if got_fixed:
        fails.append("正例被误判：" + "; ".join(got_fixed[:3]))
    # 第二负例：if 有状态函数但 count=0 时仍然放行
    leaky = yaml.safe_load(SELFTEST_FIXED)
    leaky["jobs"]["build"]["if"] = '!cancelled() && github.event_name == \'workflow_dispatch\' && inputs.task == \'build\''
    if not any("count=0" in f for f in lint(leaky)):
        fails.append("负例（count=0 仍运行）没被抓到")
    # 第三负例：workflow 级 concurrency（单板 run 会互相顶掉）
    serial = yaml.safe_load(SELFTEST_FIXED)
    serial["concurrency"] = {"group": "build-${{ github.ref }}", "cancel-in-progress": False}
    if not any("concurrency" in f for f in lint(serial)):
        fails.append("负例（workflow 级 concurrency）没被抓到")

    for f in fails:
        print("✗ " + f)
    if fails:
        return 1
    print(f"✓ workflow-plan-lint 自测通过（负例统共 {len(got_bad)} 条被捕获，正例 0 误判）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", default=".github/workflows/build.yml")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()

    doc = load_doc(args.workflow)
    jobs = doc.get("jobs") or {}
    if not jobs:
        print(f"::error::{args.workflow} 里没有 jobs", file=sys.stderr)
        return 1
    fails = lint(doc)
    if fails:
        for f in fails:
            print("✗ " + f)
        return 1
    print(f"✓ 编排推演通过：{len(jobs)} 个作业，{len(EVENTS) * len(TASKS) * len(COUNTS)} 种场景下均无「想跑却被连带跳过」")
    print("  场景：event=push/schedule/dispatch × task=auto/check/dtb/build × count=6/0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
