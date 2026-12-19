#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""adapt-board.py —— 新增板适配「一键体检 / 下一步导航」（S6→S11 流水线汇总）。

为什么需要它：
  九步流程（起骨架→填事实→提事实→写 dts→取证→判据→入口→门禁→实机）每一步都有
  自己的工具与门禁，新板做到一半时最容易不知道「现在还差哪一步、下一条命令敲什么」。
  本脚本把能机器判定的步骤串成一条流水线，一次跑完给出「就绪度 + 红项说明 + 下一步」；
  它不替代各道门禁，只做汇总与导航（门禁仍是唯一判据）。

检查步骤：
  1 骨架      五件套目录 / dts / docs/README.md / truth/README.md / 板级判据脚本是否存在
  2 事实源    contract-gate.py <id>（board.toml → 生成物一致 / 分区表 / 网口四文件 / 首启网络）
  3 生成物    genboard.py --check（手改生成物即红）
  4 DTS 语法  dts-lint.py
  5 6.1 契约  kernel-contract-check.py（跨内核静态规则 + 历史豁免台账）
  6 判据自测  tools/boards/<id>-parity-check.py --selftest（负例必须真红）
  7 官方偏离  official-parity-gate.py
  8 板级骨架  framework-lint.py（四份说明件 / 四事实 / 取证自洽）
  9 真编译    --with-dtb 时：抓内核 include 链 → cpp + dtc -@ → 通用/专属判据 + console 门禁
 10 全仓门禁  --full 时：bash tools/verify-all.sh --board <id>

用法：
  python3 tools/adapt-board.py <板id>                 # 离线体检（秒级）
  python3 tools/adapt-board.py <板id> --with-dtb      # 含真编译（需要网络抓内核头）
  python3 tools/adapt-board.py <板id> --full          # 再跑一遍全仓门禁（提交前）
  python3 tools/adapt-board.py <板id> --report out.md --json out.json
  python3 tools/adapt-board.py --selftest

退出码：0=全部必过项通过；1=还有红项；2=用法错误。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def sh(cmd, timeout=300, env=None):
    e = os.environ.copy()
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           timeout=timeout, env=e)
        return p.returncode, (p.stdout + p.stderr).strip()
    except Exception as ex:
        return 1, str(ex)


def tail(text, n=6):
    lines = [x for x in text.splitlines() if x.strip()]
    return "\n".join(lines[-n:])


def _read_toml(path):
    try:
        return tomllib.load(open(path, "rb"))
    except Exception:
        return {}


def run_board(board: str, with_dtb: bool = False, full: bool = False):
    steps = []

    def add(key, name, status, detail="", advice=""):
        steps.append({"key": key, "name": name, "status": status, "detail": detail, "advice": advice})

    bdir = os.path.join(ROOT, "boards", board)
    toml_path = os.path.join(bdir, "board.toml")
    if not os.path.isfile(toml_path):
        add("skeleton", "骨架", "fail", "boards/%s/board.toml 不存在" % board,
            "先起骨架：python3 tools/newboard.py %s --from <母板> --name \"厂商 型号\"" % board)
        return {"board": board, "ok": False, "steps": steps, "ready": 0}

    cfg = _read_toml(toml_path)

    # 1 骨架
    dts_files = []
    if os.path.isdir(os.path.join(bdir, "dts")):
        dts_files = sorted(f for f in os.listdir(os.path.join(bdir, "dts")) if f.endswith(".dts"))
    parity = os.path.join(ROOT, "tools", "boards", "%s-parity-check.py" % board)
    missing = []
    if not dts_files:
        missing.append("dts/*.dts")
    for rel in ("docs/README.md", "truth/README.md"):
        if not os.path.isfile(os.path.join(bdir, rel)):
            missing.append(rel)
    if not os.path.isfile(parity):
        missing.append("tools/boards/%s-parity-check.py" % board)
    if missing:
        add("skeleton", "骨架", "fail", "缺：" + "、".join(missing),
            "补齐缺失件；入口文档写四事实，判据脚本带 --selftest")
    else:
        add("skeleton", "骨架", "pass", "dts=%s；docs/truth/判据齐全" % dts_files[0])
    dts = os.path.join(bdir, "dts", dts_files[0]) if dts_files else None

    # 2 事实源（契约）
    rc, out = sh([PY, "tools/contract-gate.py", board])
    add("contract", "事实源（contract-gate）", "pass" if rc == 0 else "fail",
        tail(out) if rc else "0 条红",
        "按 contract-gate 输出逐条改 board.toml，然后 python3 tools/genboard.py %s" % board if rc else "")

    # 3 生成物
    rc, out = sh([PY, "tools/genboard.py", "--check"])
    add("genboard", "生成物（genboard --check）", "pass" if rc == 0 else "fail", tail(out) if rc else "无漂移",
        "不要手改生成物：python3 tools/genboard.py %s" % board if rc else "")

    # 4 DTS 语法
    if dts:
        rc, out = sh([PY, "tools/dts-lint.py", dts])
        add("dts_lint", "DTS 语法", "pass" if rc == 0 else "fail", tail(out) if rc else "通过",
            "修 dts 语法后重跑 dts-lint" if rc else "")
    else:
        add("dts_lint", "DTS 语法", "skip", "没有 dts 文件")

    # 5 6.1 契约静态检查
    if dts:
        rc, out = sh([PY, "tools/kernel-contract-check.py", dts, "--board", board])
        add("kernel_contract", "6.1 契约（静态）", "pass" if rc == 0 else "fail",
            tail(out, 10) if rc else "0 条 ERROR",
            "按 KCxx 规则改 dts（历史板才允许登记 kernel-contract-allowlist.toml）" if rc else "")
    else:
        add("kernel_contract", "6.1 契约（静态）", "skip", "没有 dts 文件")

    # 6 判据自测
    if os.path.isfile(parity):
        rc, out = sh([PY, parity, "--selftest"])
        add("parity_selftest", "板级判据自测", "pass" if rc == 0 else "fail", tail(out) if rc else "正负例通过",
            "修 tools/boards/%s-parity-check.py，确保 --selftest 通过且负例真红" % board if rc else "")
    else:
        add("parity_selftest", "板级判据自测", "fail", "缺判据脚本",
            "写 tools/boards/%s-parity-check.py（只断言板级事实 + 踩过的坑，带 --selftest）" % board)

    # 7 官方偏离登记
    rc, out = sh([PY, "tools/official-parity-gate.py"])
    add("official_deviation", "官方偏离登记", "pass" if rc == 0 else "fail", tail(out) if rc else "台账自洽",
        "登记新引入的扩展/钩子/补丁/overlay 到 official-deviations.toml（含 evidence）" if rc else "")

    # 8 标准板骨架
    rc, out = sh([PY, "tools/framework-lint.py"])
    add("framework", "标准板骨架", "pass" if rc == 0 else "fail", tail(out) if rc else "八条通过",
        "按 framework-lint 输出补 docs/README.md 四事实 / truth / 判据自证" if rc else "")

    # 9 取证状态（提示，不判红）
    truth = (cfg.get("truth") or {})
    if truth.get("kind", "none") == "none":
        add("truth", "取证基线", "warn", "truth.kind=none（无基线，README 须写明原因）",
            "拿到原厂真值 DTB 后：dtb-extract.py 拆 → factory-facts.py 提事实 → 归档 truth/ 并回填 board.toml")
    else:
        add("truth", "取证基线", "pass", "truth.kind=%s" % truth.get("kind"))

    # 10 真编译
    if with_dtb and dts:
        td = tempfile.mkdtemp(prefix="adapt-%s-" % board)
        try:
            kd = os.path.join(td, "kern")
            rock = os.path.join(kd, "arch", "arm64", "boot", "dts", "rockchip")
            os.makedirs(rock, exist_ok=True)
            for f in os.listdir(os.path.join(bdir, "dts")):
                if f.endswith((".dts", ".dtsi")):
                    shutil.copy2(os.path.join(bdir, "dts", f), os.path.join(rock, f))
            cdir = os.path.join(ROOT, "common", "dts")
            if os.path.isdir(cdir):
                for f in os.listdir(cdir):
                    if f.endswith(".dtsi"):
                        shutil.copy2(os.path.join(cdir, f), os.path.join(rock, f))
            base = os.path.basename(dts)
            rc, out = sh([PY, "tools/fetch_dts_chain.py", kd, dts], timeout=600)
            if rc != 0:
                add("compile", "真编译（cpp + dtc -@ + 判据）", "fail", "include 链抓取失败：" + tail(out),
                    "检查网络 / 确认 dts include 的内核树文件名存在（rk-6.1-rkr5.1）")
            else:
                p = subprocess.run(
                    ["cpp", "-nostdinc", "-undef", "-D__DTS__", "-x", "assembler-with-cpp",
                     "-I", "scripts/dtc/include-prefixes",
                     "-I", "arch/arm64/boot/dts/rockchip",
                     "-I", "include/dt-bindings", "-I", "include",
                     "arch/arm64/boot/dts/rockchip/" + base, "-o", "board.prev"],
                    cwd=kd, capture_output=True, text=True)
                if p.returncode != 0:
                    add("compile", "真编译（cpp + dtc -@ + 判据）", "fail", "cpp 失败：" + tail(p.stdout + p.stderr),
                        "修 dts include 或头文件引用")
                else:
                    p2 = subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", "board.dtb", "board.prev"],
                                        cwd=kd, capture_output=True, text=True)
                    if p2.returncode != 0:
                        add("compile", "真编译（cpp + dtc -@ + 判据）", "fail",
                            "dtc 失败：" + tail(p2.stdout + p2.stderr), "修 dts 语法/结构")
                    else:
                        dtb_path = os.path.join(kd, "board.dtb")
                        fails = []
                        rc, out = sh([PY, "tools/boards/generic-parity-check.py", dtb_path],
                                     env={"BOARD_ID": board})
                        if rc != 0:
                            fails.append("generic-parity: " + tail(out, 4))
                        if os.path.isfile(parity):
                            rc, out = sh([PY, parity, dtb_path])
                            if rc != 0:
                                fails.append("board-parity: " + tail(out, 4))
                        rc, out = sh([PY, "tools/console-rootfs-gate.py", dtb_path])
                        if rc != 0:
                            fails.append("console-rootfs: " + tail(out, 4))
                        if fails:
                            add("compile", "真编译（cpp + dtc -@ + 判据）", "fail", "\n".join(fails),
                                "按判据报红项修 dts 后重跑 --with-dtb")
                        else:
                            add("compile", "真编译（cpp + dtc -@ + 判据）", "pass", "dtc 0 error，通用/专属/console 判据通过")
        finally:
            shutil.rmtree(td, ignore_errors=True)
    else:
        add("compile", "真编译（cpp + dtc -@ + 判据）", "skip",
            "未加 --with-dtb", "提交前：python3 tools/adapt-board.py %s --with-dtb" % board)

    # 11 全仓门禁
    if full:
        rc, out = sh(["bash", "tools/verify-all.sh", "--board", board], timeout=900)
        add("verify_all", "全仓门禁（verify-all --board）", "pass" if rc == 0 else "fail",
            tail(out, 8) if rc else "全绿", "按 verify-all 输出逐条修" if rc else "")
    else:
        add("verify_all", "全仓门禁（verify-all --board）", "skip", "未加 --full",
            "提交前：bash tools/verify-all.sh --board %s" % board)

    hard = [s for s in steps if s["status"] in ("pass", "fail")]
    passed = sum(1 for s in hard if s["status"] == "pass")
    readiness = int(round(100.0 * passed / len(hard))) if hard else 0
    ok = all(s["status"] != "fail" for s in steps)
    return {"board": board, "ok": ok, "steps": steps, "ready": readiness}


def render_text(res) -> str:
    icon = {"pass": "✅", "fail": "❌", "skip": "–", "warn": "⚠️"}
    L = ["=== %s 适配就绪度：%d%%（%s）===" % (
        res["board"], res["ready"], "可进入下一阶段" if res["ok"] else "仍有红项")]
    for s in res["steps"]:
        L.append("  %s %-22s %s" % (icon[s["status"]], s["name"], s["detail"].splitlines()[0] if s["detail"] else ""))
        if s["status"] == "fail" and s["detail"]:
            for line in s["detail"].splitlines()[1:][:5]:
                L.append("       " + line)
    todo = [s for s in res["steps"] if s["status"] == "fail"]
    L.append("")
    if todo:
        L.append("下一步（按顺序处理红项）：")
        for i, s in enumerate(todo, 1):
            L.append("  %d. %s → %s" % (i, s["name"], s["advice"]))
    else:
        L.append("✅ 离线必过项全部通过。提交前再跑：")
        L.append("   python3 tools/adapt-board.py %s --with-dtb --full" % res["board"])
        L.append("   然后上板实机验收（串口到 multi-user / 口序 / 首启网络 / 灯键扇 / WiFi / 硬编 / 电源）")
    for s in res["steps"]:
        if s["status"] == "warn":
            L.append("提示：%s — %s" % (s["name"], s["detail"]))
            if s.get("advice"):
                L.append("      → %s" % s["advice"])
    return "\n".join(L)


def render_md(res) -> str:
    icon = {"pass": "✅", "fail": "❌", "skip": "–", "warn": "⚠️"}
    L = ["# %s 适配就绪报告" % res["board"], "",
         "就绪度：**%d%%**（%s）" % (res["ready"], "通过" if res["ok"] else "仍有红项"), "",
         "| 状态 | 步骤 | 说明 |", "|---|---|---|"]
    for s in res["steps"]:
        L.append("| %s | %s | %s |" % (icon[s["status"]], s["name"],
                                          s["detail"].replace("\n", " / ").replace("|", "/")[:200]))
    L.append("")
    fails = [s for s in res["steps"] if s["status"] == "fail"]
    if fails:
        L.append("## 下一步")
        L.append("")
        for i, s in enumerate(fails, 1):
            L.append("%d. **%s** → %s" % (i, s["name"], s["advice"]))
    else:
        L.append("离线必过项已全绿；提交前跑 `--with-dtb --full`，随后上板实机验收。")
    L.append("")
    return "\n".join(L)


def selftest() -> int:
    fails = []
    # 正例：现有板应全绿（离线）
    r = run_board("g68-plus", with_dtb=False, full=False)
    if not r["ok"]:
        bad = [s["name"] for s in r["steps"] if s["status"] == "fail"]
        fails.append("现有板 g68-plus 离线体检不应红：%s" % bad)
    keys = {s["key"] for s in r["steps"]}
    for k in ("skeleton", "contract", "genboard", "dts_lint", "kernel_contract",
              "parity_selftest", "official_deviation", "framework"):
        if k not in keys:
            fails.append("报告缺少步骤 %s" % k)
    if "下一步" not in render_text(r) and "提交前" not in render_text(r):
        fails.append("报告缺少下一步/提交提示")
    # 负例：不存在的板必须判不 ok 并给出 newboard 建议
    r2 = run_board("zz-not-a-board", with_dtb=False, full=False)
    if r2["ok"]:
        fails.append("不存在的板不应通过")
    if "newboard.py" not in r2["steps"][0]["advice"]:
        fails.append("缺板建议未指向 newboard.py")
    # 渲染 md 不崩
    if "zz-not-a-board" not in render_md(r2):
        fails.append("md 报告渲染失败")
    for f in fails:
        print("✗ " + f)
    if not fails:
        print("✓ adapt-board 自测通过：现有板离线全绿 / 缺板负例 / 报告渲染")
        return 0
    print("adapt-board 自测失败")
    return 1


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("board", nargs="?")
    ap.add_argument("--with-dtb", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--report")
    ap.add_argument("-h", "--help", action="store_true")
    a = ap.parse_args(argv[1:])
    if a.help or not a.board:
        print(__doc__)
        return 2
    if not os.path.isdir(os.path.join(ROOT, "boards", a.board)):
        print("找不到板：boards/%s" % a.board, file=sys.stderr)
        return 2
    res = run_board(a.board, with_dtb=a.with_dtb, full=a.full)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render_text(res))
    if a.report:
        os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(render_md(res))
        print("报告已写出：%s" % a.report)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
