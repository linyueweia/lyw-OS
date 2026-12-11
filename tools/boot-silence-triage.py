#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
boot-silence-triage.py —— "Starting kernel ... 之后零输出" 的层级判定（板级通用）

为什么需要它：
  这类症状最容易被"顺手归因"到某个显眼节点（dmc / DDR / console），
  但内核启动有严格时序，错误的根因经不起 initcall 级别推敲，结果就是
  "改一版、刷一次、还是黑屏"，来回烧时间。

  本脚本只做一件事：把 DTB / 内核 config / armbianEnv 里**在 console 之前
  就能生效**的项逐条摆出来，并明确区分"能造成零字节"与"只能造成有日志后挂死"。

用法：
  python3 boot-silence-triage.py --dtb board.dtb \
      [--config linux-rk35xx-vendor.config] [--env armbianEnv.txt] [--json]

退出码：
  0 = 已找到可解释零输出的 DTS/引导参数项（按 RISK 逐条清）
  2 = DTS/引导参数层全清，零输出不在这一层 → 转 Image / 加载地址 / 内存
  1 = 用法错误或 DTB 无法解析
"""
import argparse
import json
import re
import shutil
import subprocess
import sys

RISK, NOTE, OK = "RISK", "NOTE", "OK"
items = []


def add(level, key, msg, why=""):
    items.append({"level": level, "key": key, "msg": msg, "why": why})


def dtb_to_dts(path):
    dtc = shutil.which("dtc")
    if not dtc:
        return None
    p = subprocess.run([dtc, "-I", "dtb", "-O", "dts", "-q", path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        return None
    return p.stdout


def node_block(dts, name):
    """取节点块文本（按花括号配对），name 用 'fiq-debugger' / 'dmc' 等。"""
    m = re.search(r"^\s*[\w@,\-\.]*" + re.escape(name) + r"[\w@,\-\.]*\s*\{", dts, re.M)
    if not m:
        return None
    i = dts.find("{", m.start())
    depth = 0
    for j in range(i, len(dts)):
        if dts[j] == "{":
            depth += 1
        elif dts[j] == "}":
            depth -= 1
            if depth == 0:
                return dts[m.start():j + 1]
    return None


def status_of(block):
    if not block:
        return "absent"
    m = re.search(r'status\s*=\s*"([^"]+)"', block)
    return m.group(1) if m else "okay"   # DT 默认 okay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dtb", required=True)
    ap.add_argument("--config")
    ap.add_argument("--env")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    dts = dtb_to_dts(a.dtb)
    if dts is None:
        print("无法解析 DTB（缺 dtc 或文件损坏）", file=sys.stderr)
        return 1

    # ── 1) /chosen：bootargs 是 console 之前就生效的，优先级最高 ──────────
    chosen = node_block(dts, "chosen") or ""
    m = re.search(r'bootargs\s*=\s*"([^"]*)"', chosen)
    bootargs = m.group(1) if m else ""
    if "ttyFIQ0" in bootargs:
        add(RISK, "chosen.bootargs", "/chosen/bootargs 含 console=ttyFIQ0",
            "ttyFIQ0 由 fiq-debugger 提供；若 U-Boot 覆盖失效，console 就是哑设备 → 零输出"
            + "；即使被覆盖，也说明树里带了不该有的 bootargs")
    if re.search(r"PARTUUID=614e0000", bootargs):
        add(RISK, "chosen.bootargs", "/chosen/bootargs 含 root=PARTUUID=614e0000-0000",
            "Android 占位值；U-Boot 覆盖失效时直接挂错根（覆盖成功也只是侥幸）")
    if bootargs:
        add(NOTE, "chosen.bootargs", "/chosen/bootargs 存在（会与 U-Boot/armbianEnv 抢口径）",
            "U-Boot fdt_chosen 通常会覆盖，但不要依赖这一点；板级 DTS 不应自带 bootargs")

    # ── 2) earlycon 通路：唯一能在 console_init 之前出字的通道 ────────────
    stdout_path = re.search(r'stdout-path\s*=\s*"([^"]+)"', chosen)
    has_earlycon = "earlycon" in bootargs
    env_early = False
    if a.env:
        try:
            txt = open(a.env, encoding="utf-8", errors="ignore").read()
            env_early = re.search(r"^\s*earlycon\s*=\s*on\s*$", txt, re.M) is not None
        except OSError:
            pass
    if not stdout_path and not has_earlycon and not env_early:
        add(RISK, "earlycon", "既无 /chosen/stdout-path，也无 earlycon 参数",
            "裸 earlycon 无法选口；内核早期崩溃时没有任何输出通道")
    elif not stdout_path and env_early:
        add(RISK, "earlycon", "armbianEnv 让 earlycon=on，但 DTB 没有 stdout-path",
            "earlycon 无参数时靠 stdout-path 找串口；缺它等于没开")
    else:
        add(OK, "earlycon", "earlycon 选口通路存在（stdout-path 或显式 earlycon）")

    # ── 3) fiq-debugger：console 阶段抢 uart 的唯一合法嫌疑 ────────────────
    fiq = node_block(dts, "fiq-debugger")
    st = status_of(fiq)
    if fiq and st == "okay":
        sid = re.search(r'rockchip,serial-id\s*=\s*<\s*(\d+)\s*>', fiq)
        add(RISK, "fiq-debugger", "fiq-debugger 节点 okay%s" %
            ("（serial-id=%s）" % sid.group(1) if sid else ""),
            "它会在 console 阶段注册 ttyFIQ 并接管同一路 uart；内核 config 的 "
            "FIQ_DEBUGGER_CONSOLE_DEFAULT_ENABLE=y 时默认启用 → 8250 console 被压掉，表现为静默")
    elif fiq:
        add(OK, "fiq-debugger", "fiq-debugger 存在但 status=%s" % st)
    else:
        add(OK, "fiq-debugger", "DTB 无 fiq-debugger 节点（8250 可独占 uart）")

    # ── 4) dmc / dfi：驱动层，绝不可能是零字节的原因 ──────────────────────
    for n in ("dmc", "dfi"):
        b = node_block(dts, n)
        stx = status_of(b)
        if stx == "okay":
            add(NOTE, n, "%s = okay（DDR 调频已开）" % n,
                "驱动是 module_platform_driver → device_initcall，排在 console_init 之后；"
                "OTP/nvmem 不匹配只会让它在有日志之后 hang/panic，不能解释零输出。"
                "仍建议 disabled：它是稳定性隐患，不是本次静默的根因")
        else:
            add(OK, n, "%s = %s" % (n, stx))

    # ── 5) reserved-memory：只在覆盖内核加载区时才会早期致命 ──────────────
    rm = node_block(dts, "reserved-memory") or ""
    for name in ("ramoops", "drm-logo", "cma"):
        blk = node_block(rm, name) if rm else None
        if blk:
            add(NOTE, "reserved-memory/" + name, "存在 %s 保留区" % name,
                "仅当 reg 与 Image/initrd 加载地址重叠才会早期踩内存；"
                "核对 boot.scr 的 kernel_addr_r/ramdisk_addr_r 后再判定")

    # ── 6) 引导参数与内核 config 的静音/驱动条件 ─────────────────────────
    if a.env:
        try:
            txt = open(a.env, encoding="utf-8", errors="ignore").read()
            mv = re.search(r"^\s*verbosity\s*=\s*(\d+)\s*$", txt, re.M)
            v = int(mv.group(1)) if mv else 1
            if v < 7:
                add(RISK, "armbianEnv.verbosity", "verbosity=%d（<7）" % v,
                    "armbian boot.cmd 会把它变成 loglevel=%d，INFO 级内核消息全部不打印；"
                    "看起来就像内核没起来" % v)
            else:
                add(OK, "armbianEnv.verbosity", "verbosity=%d" % v)
        except OSError:
            pass

    if a.config:
        try:
            cfg = open(a.config, encoding="utf-8", errors="ignore").read()
            if re.search(r"^CONFIG_FIQ_DEBUGGER_CONSOLE_DEFAULT_ENABLE=y", cfg, re.M):
                add(NOTE, "config.FIQ_DEBUGGER", "FIQ_DEBUGGER_CONSOLE_DEFAULT_ENABLE=y",
                    "仅当 DTB 存在 okay 的 fiq-debugger 节点时才致命（默认接管 console）；"
                    "节点不存在则不会 probe，本条只是放大器")
            if not re.search(r"^CONFIG_SERIAL_8250_CONSOLE=y", cfg, re.M):
                add(RISK, "config.SERIAL_8250", "缺 CONFIG_SERIAL_8250_CONSOLE=y",
                    "没有 8250 console 驱动，console=ttyS2 不会产生任何输出")
            if re.search(r"^CONFIG_CMDLINE_FORCE=y", cfg, re.M):
                add(RISK, "config.CMDLINE_FORCE", "CONFIG_CMDLINE_FORCE=y",
                    "内核内置 cmdline 会覆盖 U-Boot/armbianEnv，DTS 与 env 的 console 全部失效")
            if re.search(r"^CONFIG_FIQ_DEBUGGER=y", cfg, re.M):
                add(NOTE, "config.FIQ_DEBUGGER", "CONFIG_FIQ_DEBUGGER=y",
                    "只是编进内核；没有 DT 节点不会 probe")
        except OSError:
            pass

    # ── 结论 ────────────────────────────────────────────────────────────
    risks = [i for i in items if i["level"] == RISK]
    if a.json:
        print(json.dumps({"risks": len(risks), "items": items}, ensure_ascii=False, indent=2))
    else:
        for i in items:
            mark = {"RISK": "✗", "NOTE": "!", "OK": "✓"}[i["level"]]
            print("%s [%s] %s" % (mark, i["key"], i["msg"]))
            if i["why"]:
                print("      %s" % i["why"])
        print()
        if risks:
            print("结论：DTS/引导参数层有 %d 项 RISK（可致零输出或挂根）—— 先全部清掉再刷机。" % len(risks))
        else:
            print("结论：DTS/引导参数层已清 —— 若仍零输出，问题不在这层，"
                  "转 Image 格式/加载地址/内存布局（U-Boot 的 kernel_addr_r 与 reserved-memory 是否重叠）。")
    return 0 if risks else 2


if __name__ == "__main__":
    sys.exit(main())
