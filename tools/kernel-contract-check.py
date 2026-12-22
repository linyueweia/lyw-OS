#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kernel-contract-check.py —— 板级 DTS 的 6.1 跨内核契约静态检查（S4/S7 机器门）。

它守的是「新增板 DTS 必须符合目标内核树 6.1 契约」这一层，在编译前 1 秒内把
已知必错/必坑的写法挡住；不代替真实编译（verify-all --with-dtb）与四查法。

检查项（ERROR 即红）：
  KC01 chosen 写了 bootargs（会盖掉引导器生成的 root=UUID）
  KC02 include 了 *-linux.dtsi（dmc/fiq/ramoops 那套，早期拖死 DDR / 静默）
  KC03 fiq-debugger 为 okay（抢 uart2，console=ttyS2 静默）
  KC04 缺 SoC 基类 dtsi include（rk3568.dtsi / rk3588.dtsi）
  KC05 缺公共媒体层 include（rk3568-media-drm.dtsi / rk3588-media-drm.dtsi）
  KC06 include 了错误 SoC 的 dtsi
  KC08 跨内核属性名 fcs,*（不含标准 compatible 值 fcs,fusb302）/ arm,mali-valhall
  KC09 含 PCIe 的 reg-names 缺 config 段（rk_pcie_remove 空指针 Oops）
  KC10 原厂私有交换节点 rtlgsw（6.1 无驱动认领，应映射 DSA）
  KC11 combphy 标签名与 SoC 不符（跨内核线抄名）
  KC12 include 了 hdmi-display 却没把 hdptxphy0/1 都 disabled（抢寄存器窗）
  KC13 &dmc 被置为 okay（非参考板烧法会早期拖死 DDR）
  KC14 gmac 的 phy-mode 用了 rgmii-id（vendor 6.1 清延迟位 → 丢包）
  KC15 板级 dts 里写 /memreserve/ 或 memory 节点（WARN）

历史板豁免：`tools/kernel-contract-allowlist.toml`（每板逐条给理由）。
新增板不在白名单里 —— 必须 0 ERROR；白名单里的板逐条打印 ALLOW。

用法：
  python3 tools/kernel-contract-check.py boards/<id>/dts/<板>.dts [--soc rk3588] [--board <id>]
  python3 tools/kernel-contract-check.py --all [--json out.json]
  python3 tools/kernel-contract-check.py --selftest
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import re
import sys
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWLIST = os.path.join(ROOT, "tools", "kernel-contract-allowlist.toml")

_dl_spec = importlib.util.spec_from_file_location(
    "dtslint", os.path.join(ROOT, "tools", "dts-lint.py"))
_dl = importlib.util.module_from_spec(_dl_spec)
_dl_spec.loader.exec_module(_dl)
strip_comments = _dl.strip_comments

COMBPHY_ALLOWED = {
    "rk3568": {"combphy0_us", "combphy1_usq", "combphy2_psq"},
    "rk3588": {"combphy0_ps", "combphy1_ps", "combphy2_psu"},
}
BASE_DTSI = {
    "rk3568": ["rk3568.dtsi"],
    "rk3588": ["rk3588.dtsi"],
}
MEDIA_DTSI = {
    "rk3568": "rk3568-media-drm.dtsi",
    "rk3588": "rk3588-media-drm.dtsi",
}

RULES = {
    "KC01": "chosen 不得写 bootargs",
    "KC02": "不得 include *-linux.dtsi",
    "KC03": "fiq-debugger 必须 disabled",
    "KC04": "缺 SoC 基类 dtsi include",
    "KC05": "缺公共媒体 dtsi include",
    "KC06": "include 了错误 SoC 的 dtsi",
    "KC08": "跨内核属性名 fcs,*（不含标准 compatible 值 fcs,fusb302）或 arm,mali-valhall",
    "KC09": "PCIe reg-names 缺 config 段",
    "KC10": "原厂私有交换节点 rtlgsw",
    "KC11": "combphy 标签名与 SoC 不符",
    "KC12": "hdmi-display 未同时禁用 hdptxphy0/1",
    "KC13": "&dmc 被置 okay",
    "KC14": "gmac phy-mode 使用了 rgmii-id",
    "KC15": "板级 dts 内写 memory/memreserve（WARN）",
}
WARN_CODES = {"KC15"}


def _line_no(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _blocks(text: str, label: str):
    """抽取 `&label { ... }` 或 `/label { ... }` 块体（花括号配平），返回 [(行号, body)]。"""
    out = []
    pat = re.compile(r"(?:&" + re.escape(label) + r"|/" + re.escape(label) + r")\s*\{")
    for m in pat.finditer(text):
        start = m.end() - 1
        depth, i = 0, start
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    out.append((_line_no(text, m.start()), text[start + 1:i]))
                    break
            i += 1
    return out


def _block_disabled(body: str) -> bool:
    return bool(re.search(r'status\s*=\s*"(?:disabled|fail)"', body))


def _block_okay(body: str) -> bool:
    return bool(re.search(r'status\s*=\s*"(?:okay|ok)"', body)) or (
        not re.search(r'status\s*=', body) and "disabled" not in body)


def check_text(raw: str, soc: str | None = None):
    """返回 (soc, findings)。findings: [{'code','line','msg','severity'}]"""
    text = strip_comments(raw)
    findings = []

    def add(code, pos_or_line, detail="", is_line=False):
        line = pos_or_line if is_line else _line_no(text, pos_or_line)
        sev = "WARN" if code in WARN_CODES else "ERROR"
        msg = RULES[code] + (("：" + detail) if detail else "")
        findings.append({"code": code, "line": line, "severity": sev, "msg": msg})

    includes = re.findall(r'^\s*#\s*include\s+"([^"]+)"', text, re.M)
    inc_base = [os.path.basename(x) for x in includes]

    if soc is None:
        if any(x.startswith("rk3588") for x in inc_base) or "rockchip,rk3588" in text:
            soc = "rk3588"
        elif any(x.startswith("rk3568") for x in inc_base) or "rockchip,rk3568" in text:
            soc = "rk3568"
    if soc not in COMBPHY_ALLOWED:
        soc = soc or "unknown"

    # KC01 bootargs assignment（跳过 /delete-property/ 行）
    for m in re.finditer(r'\bbootargs\s*=', text):
        ls = text.rfind("\n", 0, m.start()) + 1
        line = text[ls:text.find("\n", m.start()) if "\n" in text[m.start():] else len(text)]
        if "/delete-property/" in line or line.lstrip().startswith("//"):
            continue
        add("KC01", m.start())

    # KC02 / KC04 / KC05 / KC06
    for x in inc_base:
        if re.match(r"^rk\d{4}.*-linux\.dtsi$", x):
            add("KC02", text.find('"%s"' % x), x)
    if soc in COMBPHY_ALLOWED:
        if not any(x in inc_base for x in BASE_DTSI[soc]):
            add("KC04", 1, "缺 %s" % " / ".join(BASE_DTSI[soc]))
        if MEDIA_DTSI[soc] not in inc_base:
            add("KC05", 1, "缺 %s" % MEDIA_DTSI[soc])
        other = "rk3568" if soc == "rk3588" else "rk3588"
        for x in inc_base:
            if x in BASE_DTSI[other] or x.startswith(other + "-"):
                add("KC06", text.find('"%s"' % x), x)
    else:
        add("KC04", 1, "无法判定 SoC（加 --soc）")

    # KC03 fiq-debugger okay
    for ln, body in _blocks(text, "fiq-debugger"):
        if _block_okay(body):
            add("KC03", ln, is_line=True)
    for m in re.finditer(r'(?:^|\n)\s*/fiq-debugger\s*\{', text):
        pass  # 上面 _blocks 已覆盖 /fiq-debugger

    # KC08 跨内核属性名（只拦属性名赋值 fcs,xxx = ...，不拦 compatible 字符串值
    # 如上游标准 "fcs,fusb302"；6.1 的 rk860 仍只认 rockchip, 前缀）
    for m in re.finditer(r'\bfcs,[A-Za-z0-9,_-]+\s*=(?!=)', text):
        add("KC08", m.start(), m.group(0).rstrip())
    for m in re.finditer(r'arm,mali-valhall', text):
        add("KC08", m.start(), "arm,mali-valhall")
    # KC09 PCIe reg-names 缺 config
    for m in re.finditer(r'reg-names\s*=\s*([^;]+);', text):
        val = m.group(1)
        if "pcie" in val and '"config"' not in val and "config" not in val:
            add("KC09", m.start())
    # KC10 rtlgsw
    for m in re.finditer(r'\brtlgsw[@A-Za-z0-9_-]*', text):
        add("KC10", m.start(), m.group(0))
    # KC11 combphy label
    if soc in COMBPHY_ALLOWED:
        allowed = COMBPHY_ALLOWED[soc]
        for m in re.finditer(r'&(combphy[A-Za-z0-9_]+)', text):
            if m.group(1) not in allowed:
                add("KC11", m.start(), "%s 不是 %s 的 6.1 标签" % (m.group(1), soc))
    # KC12 hdmi-display
    if "rk3588-hdmi-display.dtsi" in inc_base:
        for phy in ("hdptxphy0", "hdptxphy1"):
            blks = _blocks(text, phy)
            if not blks or not all(_block_disabled(b) for _, b in blks):
                add("KC12", blks[0][0] if blks else 1, "缺 &%s disabled" % phy, is_line=True)
    # KC13 dmc okay
    for ln, body in _blocks(text, "dmc"):
        if _block_okay(body):
            add("KC13", ln, is_line=True)
    # KC14 rgmii-id
    for m in re.finditer(r'phy-mode\s*=\s*"rgmii-id"', text):
        add("KC14", m.start())
    # KC15 memory/memreserve（WARN）
    for m in re.finditer(r'/memreserve/', text):
        add("KC15", m.start(), "/memreserve/")
    for m in re.finditer(r'\bmemory(?:@[0-9a-fA-F]+)?\s*\{', text):
        add("KC15", m.start(), "memory 节点")

    findings.sort(key=lambda x: (x["line"], x["code"]))
    return soc, findings


def load_allowlist():
    if not os.path.isfile(ALLOWLIST):
        return {}
    try:
        data = tomllib.load(open(ALLOWLIST, "rb"))
    except Exception as e:
        print("⚠ 白名单解析失败（按空表处理）：%s" % e, file=sys.stderr)
        return {}
    return data.get("boards", {})


def evaluate(board: str | None, dts: str, soc: str | None, allow: dict):
    raw = open(dts, encoding="utf-8").read()
    soc, findings = check_text(raw, soc)
    board_allow = allow.get(board, {}) if board else {}
    errs = 0
    for f in findings:
        if f["code"] in board_allow:
            f["allowed"] = board_allow[f["code"]]
            f["severity"] = "ALLOW"
        elif f["severity"] == "ERROR":
            errs += 1
    return {"board": board, "dts": dts, "soc": soc, "findings": findings, "errors": errs}


def cmd_one(dts: str, soc: str | None, board: str | None, as_json: bool) -> int:
    allow = load_allowlist()
    res = evaluate(board, dts, soc, allow)
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("检查 %s（SoC=%s%s）" % (dts, res["soc"], "，板=%s" % board if board else ""))
        if not res["findings"]:
            print("  ✅ 0 条契约问题")
        for f in res["findings"]:
            icon = {"ERROR": "❌", "WARN": "🟡", "ALLOW": "⚪"}[f["severity"]]
            extra = "（历史豁免：%s）" % f["allowed"] if f["severity"] == "ALLOW" else ""
            print("  %s L%-4d [%s] %s%s" % (icon, f["line"], f["code"], f["msg"], extra))
        print("结果：%d ERROR（红）" % res["errors"])
    return 0 if res["errors"] == 0 else 1


def cmd_all(as_json: bool) -> int:
    allow = load_allowlist()
    results = []
    for dts in sorted(glob.glob(os.path.join(ROOT, "boards", "*", "dts", "*.dts"))):
        board = os.path.basename(os.path.dirname(os.path.dirname(dts)))
        results.append(evaluate(board, dts, None, allow))
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print("%-16s %-8s %s" % ("板", "SoC", "结果"))
        for r in results:
            if r["errors"]:
                st = "❌ %d ERROR" % r["errors"]
            else:
                n_allow = sum(1 for f in r["findings"] if f["severity"] == "ALLOW")
                n_warn = sum(1 for f in r["findings"] if f["severity"] == "WARN")
                st = "✅ 通过" + ("（豁免 %d）" % n_allow if n_allow else "") + ("（WARN %d）" % n_warn if n_warn else "")
            print("%-16s %-8s %s" % (r["board"], r["soc"], st))
            for f in r["findings"]:
                if f["severity"] in ("ERROR", "WARN"):
                    print("    L%d [%s] %s" % (f["line"], f["code"], f["msg"]))
    return 0 if all(r["errors"] == 0 for r in results) else 1


GOOD = '''#include <dt-bindings/gpio/gpio.h>
#include "rk3588.dtsi"
#include "rk3588-rk806-single.dtsi"
/ {
    model = "Test Board";
    compatible = "vendor,test", "rockchip,rk3588";
    chosen { stdout-path = "serial2:1500000n8"; };
};
&fiq-debugger { status = "disabled"; };
&gmac0 { status = "okay"; phy-mode = "rgmii-rxid"; };
&pcie2x1l0 { status = "okay"; reg-names = "dbi", "apb", "config"; };
&combphy0_ps { status = "okay"; };
&hdptxphy0 { status = "disabled"; };
&hdptxphy1 { status = "disabled"; };
&dmc { status = "disabled"; };
#include "rk3588-media-drm.dtsi"
#include "rk3588-hdmi-display.dtsi"
'''


def selftest() -> int:
    fails = []

    def expect(name, text, code, soc="rk3588"):
        _, fs = check_text(text, soc)
        if not any(f["code"] == code for f in fs):
            fails.append("%s：未触发 %s（实得 %s）" % (name, code, [f["code"] for f in fs]))
        # 确保 ERROR 类规则真的被标成 ERROR
        for f in fs:
            if f["code"] == code and f["severity"] not in ("ERROR", "WARN"):
                fails.append("%s：%s 严重级别不对" % (name, code))

    # 正例：必须 0 finding
    soc, fs = check_text(GOOD, None)
    if soc != "rk3588":
        fails.append("SoC 自动识别失败：%s" % soc)
    if [f for f in fs if f["severity"] == "ERROR"]:
        fails.append("正例误报：%s" % fs)

    expect("KC01 bootargs", GOOD.replace('chosen { stdout-path', 'chosen { bootargs = "root=/dev/mmcblk0p2"; stdout-path'), "KC01")
    expect("KC02 linux.dtsi", GOOD.replace('#include "rk3588.dtsi"', '#include "rk3588-linux.dtsi"\n#include "rk3588.dtsi"'), "KC02")
    expect("KC03 fiq okay", GOOD.replace('&fiq-debugger { status = "disabled"; };', '&fiq-debugger { status = "okay"; };'), "KC03")
    expect("KC04 缺基类", GOOD.replace('#include "rk3588.dtsi"\n', ''), "KC04")
    expect("KC05 缺媒体层", GOOD.replace('#include "rk3588-media-drm.dtsi"\n', ''), "KC05")
    expect("KC06 错 SoC dtsi", GOOD.replace('#include "rk3588.dtsi"', '#include "rk3588.dtsi"\n#include "rk3568.dtsi"'), "KC06")
    expect("KC08 fcs 前缀", GOOD.replace('chosen { stdout-path', 'chosen { stdout-path = "serial2:1500000n8"; };\n&i2c0 { regulator { fcs,suspend-voltage-selector = <1>; }; };\n/ { chosen2 { stdout-path'), "KC08")
    expect("KC08 mali-valhall", GOOD.replace('compatible = "vendor,test"', 'compatible = "vendor,test"\n', 1) if False else GOOD + '\n&gpu { compatible = "arm,mali-valhall"; };\n', "KC08")
    # 正例：上游标准 compatible "fcs,fusb302" 不是属性名，不得误报 KC08
    _, fs_compat = check_text(GOOD + '\n&i2c0 { fusb302@22 { compatible = "fcs,fusb302"; reg = <0x22>; }; };\n', "rk3588")
    if [f for f in fs_compat if f["code"] == "KC08"]:
        fails.append("KC08 误伤 compatible=\"fcs,fusb302\"：%s" % fs_compat)
    expect("KC09 pcie 缺 config", GOOD.replace('reg-names = "dbi", "apb", "config"', 'reg-names = "pcie-dbi", "pcie-apb"'), "KC09")
    expect("KC10 rtlgsw", GOOD + '\n/ { switch@0 { compatible = "realtek,rtl8367s"; }; rtlgsw@0 { status = "okay"; }; };\n', "KC10")
    expect("KC11 错 combphy", GOOD.replace('&combphy0_ps', '&combphy0_us'), "KC11")
    expect("KC12 hdmi 未关 DP PHY", GOOD.replace('&hdptxphy0 { status = "disabled"; };', '&hdptxphy0 { status = "okay"; };'), "KC12")
    expect("KC13 dmc okay", GOOD.replace('&dmc { status = "disabled"; };', '&dmc { status = "okay"; };'), "KC13")
    expect("KC14 rgmii-id", GOOD.replace('phy-mode = "rgmii-rxid"', 'phy-mode = "rgmii-id"'), "KC14")
    expect("KC15 memory WARN", GOOD + '\n/ { memory@0 { reg = <0 0>; }; };\n', "KC15")
    # 注释中的旧写法不得误报（现有板注释里大量提到 rk3588-linux.dtsi / rgmii-id）
    commented = GOOD + '\n/* 不 include "rk3588-linux.dtsi"；不要用 "rgmii-id"；旧属性 fcs,x */\n// snps,reset-gpio\n'
    _, fs2 = check_text(commented, "rk3588")
    if [f for f in fs2 if f["severity"] == "ERROR"]:
        fails.append("注释内旧写法被误报：%s" % fs2)
    # /delete-property/ bootargs 不误报
    _, fs3 = check_text(GOOD.replace('chosen { stdout-path', 'chosen { /delete-property/ bootargs; stdout-path'), "rk3588")
    if [f for f in fs3 if f["code"] == "KC01"]:
        fails.append("delete-property bootargs 被误报 KC01")
    # 白名单语义：命中即 ALLOW 且不计 ERROR
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "x.dts")
        open(p, "w").write(GOOD.replace('phy-mode = "rgmii-rxid"', 'phy-mode = "rgmii-id"'))
        allow = {"x": {"KC14": "历史板，已实机验证"}}
        r = evaluate("x", p, None, allow)
        if r["errors"] != 0 or not any(f["severity"] == "ALLOW" for f in r["findings"]):
            fails.append("白名单豁免语义不对：%r" % r)
        r2 = evaluate("y", p, None, allow)
        if r2["errors"] == 0:
            fails.append("未在白名单的新板不得被豁免")

    for x in fails:
        print("✗ " + x)
    if not fails:
        print("✓ kernel-contract-check 自测通过：14 条规则正/负例 + 注释误报 + 白名单语义")
        return 0
    print("kernel-contract-check 自测失败")
    return 1


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()
    args = argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    if args[0] == "--all":
        return cmd_all("--json" in args)
    dts = args[0]
    soc = board = None
    as_json = "--json" in args
    i = 1
    while i < len(args):
        if args[i] == "--soc" and i + 1 < len(args):
            soc = args[i + 1]; i += 2
        elif args[i] == "--board" and i + 1 < len(args):
            board = args[i + 1]; i += 2
        elif args[i] == "--json":
            i += 1
        else:
            print("未知参数：%s" % args[i], file=sys.stderr)
            return 2
    if not os.path.isfile(dts):
        print("找不到文件：%s" % dts, file=sys.stderr)
        return 2
    return cmd_one(dts, soc, board, as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
