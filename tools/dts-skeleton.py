#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dts-skeleton.py —— 生成「空白最小覆盖」板级 DTS 骨架（不继承母板硬件事实）。

为什么需要它：
  newboard.py 为了快速起骨架会复制母板 dts 再改板名 —— 里面仍是母板的硬件事实，
  逐项替换容易漏（漏一个就是你写了一颗母板才有的芯片）。本脚本从零生成一份只含
  「6.1 正确骨架」的 DTS：SoC 基类 + chosen（不写 bootargs）+ fiq-debugger disabled
  + 公共 media dtsi，其余全部留 TODO，并把事实表的关键摘要写成注释提醒。
  生成的骨架可直接过 dts-lint / kernel-contract-check / 编译，之后照事实表往里填。

用法：
  python3 tools/dts-skeleton.py --id my-board --name "Vendor Model" --soc rk3568
  python3 tools/dts-skeleton.py --id my-board --soc rk3588 \\
      --facts boards/my-board/truth/facts.json \\
      -o boards/my-board/dts/rk3588-my-board.dts [--force]
  python3 tools/dts-skeleton.py --selftest
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOC_BASE = {
    "rk3568": {"base": ["rk3568.dtsi"], "pmic": [], "media": "rk3568-media-drm.dtsi"},
    "rk3588": {"base": ["rk3588.dtsi", "rk3588-rk806-single.dtsi"], "pmic": ["rk3588-rk806-single.dtsi"],
               "media": "rk3588-media-drm.dtsi"},
}


def render(soc: str, bid: str, name: str, vendor: str = "vendor", facts: dict | None = None) -> str:
    if soc not in SOC_BASE:
        raise SystemExit("不支持的 SoC：%s（可选 %s）" % (soc, "/".join(SOC_BASE)))
    info = SOC_BASE[soc]
    L = []
    L.append("// SPDX-License-Identifier: (GPL-2.0+ OR MIT)")
    L.append("/*")
    L.append(" * %s（%s）— %s 最小覆盖设备树骨架（dts-skeleton.py 生成）" % (name, bid, soc))
    L.append(" *")
    L.append(" * 约束（照标准，不得违反）：")
    L.append(" *   1. 只写板级事实与差异；SoC 通用部分一律由 %s 打底，禁止整棵搬原厂树。" % " + ".join(info["base"]))
    L.append(" *   2. chosen 只留 stdout-path，不写 bootargs；fiq-debugger 保持 disabled。")
    L.append(" *   3. 本文只是骨架：每一处 TODO 必须对照 truth/facts.md（factory-facts.py 产出）填写。")
    L.append(" */")
    L.append("#include <dt-bindings/gpio/gpio.h>")
    L.append("#include <dt-bindings/pinctrl/rockchip.h>")
    for b in info["base"]:
        L.append('#include "%s"' % b)
    for b in info["pmic"]:
        pass  # 已随 base 输出
    L.append("")
    L.append("/ {")
    L.append('    model = "%s";' % name)
    L.append('    compatible = "%s,%s", "rockchip,%s";' % (vendor, bid, soc))
    L.append("")
    L.append("    chosen {")
    L.append('        stdout-path = "serial2:1500000n8";   /* 不写 bootargs：boot.scr 现场注入 root=UUID */')
    L.append("    };")
    L.append("")
    L.append("    /* TODO 固定电源轨（照 facts.md「固定电源轨」逐条写：gpio/always-on/status） */")
    L.append("    /* TODO 灯 / 按键 / 风扇（照 facts.md 写 gpio-leds / gpio-keys / pwm-fan） */")
    L.append("};")
    L.append("")
    L.append('&fiq-debugger { status = "disabled"; };   /* 必须 disabled：fiq 抢 uart2 会让 ttyS2 静默 */')
    L.append("")
    L.append("/* TODO 网络：&gmac0/1 只覆盖与 dtsi 不同的板级事实（phy-mode / 延迟 / reset / fixed-link） */")
    L.append("/* TODO PCIe / WiFi / 交换芯片 / 存储 / USB / 音频：按 facts.md 逐项搬运 6.1 契约写法 */")
    L.append("")
    if facts:
        net = facts.get("network", {})
        L.append("/* ===== 事实表摘要（由 factory-facts.py 提取，仅提示；具体值以 facts.md 为准） =====")
        L.append(" * SoC=%s  节点数=%s  model=%s" % (
            (facts.get("identity") or {}).get("soc", "-"), facts.get("node_count", "-"),
            (facts.get("identity") or {}).get("model", "-")))
        L.append(" * 以太网: %s" % ("；".join(
            "%s(%s,%s)" % (e.get("label"), e.get("status"), e.get("phy_mode") or "-")
            for e in net.get("ethernet", [])) or "无"))
        L.append(" * PCIe: %s" % ("；".join(
            "%s(%s)" % (p.get("label"), p.get("status")) for p in net.get("pcie", [])) or "无"))
        L.append(" * 电源轨 %d 条 / LED %d 个 / 按键 %d 个 / 存储 %d 个 / 风扇 %d 个" % (
            len(facts.get("regulators", [])), len(facts.get("leds", [])),
            len(facts.get("keys", [])), len(facts.get("storage", [])), len(facts.get("fans", []))))
        if facts.get("warnings"):
            L.append(" * 跨内核迁移提示 %d 条（已在 facts.md 列出，填 dts 时逐条按 6.1 契约处理）" % len(facts["warnings"]))
        L.append(" */")
        L.append("")
    L.append("/* 末尾统一接公共媒体/硬编/显示路由层：缺了 /dev/dri，FFmpeg rkmpp 会 SIGSEGV */")
    L.append('#include "%s"' % info["media"])
    L.append("")
    return "\n".join(L)


def selftest() -> int:
    fails = []
    spec = importlib.util.spec_from_file_location(
        "kcc", os.path.join(ROOT, "tools", "kernel-contract-check.py"))
    kcc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kcc)

    for soc in ("rk3568", "rk3588"):
        text = render(soc, "zz-test", "ZZ Test", facts={
            "identity": {"soc": soc, "model": "ZZ Test"},
            "node_count": 123,
            "network": {"ethernet": [{"label": "gmac0", "status": "okay", "phy_mode": "rgmii-rxid"}],
                        "pcie": []},
            "regulators": [{}], "leds": [], "keys": [], "storage": [], "fans": [], "warnings": ["w"],
        })
        _, findings = kcc.check_text(text, soc)
        errs = [f for f in findings if f["severity"] == "ERROR"]
        if errs:
            fails.append("%s 骨架未过 kernel-contract-check：%s" % (soc, errs))
        if 'stdout-path = "serial2:1500000n8"' not in text or "bootargs =" in text:
            fails.append("%s 骨架 chosen 写法不对" % soc)
        if SOC_BASE[soc]["media"] not in text:
            fails.append("%s 缺 media dtsi include" % soc)
        if 'model = "ZZ Test"' not in text:
            fails.append("%s model 未落盘" % soc)
        if "事实表摘要" not in text or "gmac0" not in text:
            fails.append("%s 事实摘要未写入注释" % soc)
    # 不支持 SoC 必须报错退出
    try:
        render("rk9999", "x", "x")
        fails.append("不支持的 SoC 应报错")
    except SystemExit:
        pass
    # 写文件 + 不覆盖语义
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "sub", "x.dts")
        os.makedirs(os.path.dirname(out))
        open(out, "w").write("old")
        rc = main(["dts-skeleton.py", "--id", "zz", "--name", "ZZ", "--soc", "rk3568", "-o", out])
        if rc == 0 or open(out).read() != "old":
            fails.append("默认不应覆盖已有 dts")
        rc = main(["dts-skeleton.py", "--id", "zz", "--name", "ZZ", "--soc", "rk3568", "-o", out, "--force"])
        if rc != 0 or "rk3568-media-drm.dtsi" not in open(out).read():
            fails.append("--force 未写出骨架")
    for f in fails:
        print("✗ " + f)
    if not fails:
        print("✓ dts-skeleton 自测通过：双 SoC 骨架过契约检查 / 摘要 / 不覆盖与 --force")
        return 0
    print("dts-skeleton 自测失败")
    return 1


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--soc", required=True, choices=sorted(SOC_BASE))
    ap.add_argument("--vendor", default="vendor")
    ap.add_argument("--facts")
    ap.add_argument("-o", "--out")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv[1:])
    facts = None
    if a.facts:
        if not os.path.isfile(a.facts):
            print("找不到事实表：%s" % a.facts, file=sys.stderr)
            return 2
        facts = json.load(open(a.facts, encoding="utf-8"))
    text = render(a.soc, a.id, a.name, a.vendor, facts)
    if not a.out:
        print(text)
        return 0
    if os.path.exists(a.out) and not a.force:
        print("✗ %s 已存在；确认要覆盖加 --force" % a.out, file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("✓ 已生成骨架：%s" % a.out)
    print("下一步：按 truth/facts.md 填 TODO → python3 tools/dts-lint.py %s → python3 tools/kernel-contract-check.py %s --soc %s" % (
        a.out, a.out, a.soc))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
