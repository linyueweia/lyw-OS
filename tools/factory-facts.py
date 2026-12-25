#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""factory-facts.py —— 真值 DTB → 板级硬件事实表（S3 自动化提取）。

为什么需要它：
  S3 要从反编译树里逐项抄网口/灯/按键/风扇/电源轨/存储/WiFi/串口事实。人眼抄容易漏，
  而且 phandle 全是数字，不先解析成节点/标签就读不懂连接关系。本脚本按类别把
  phandle 解析成标签/路径，直接输出一张可复核的事实表（Markdown + JSON），
  并把"跨内核 6.1 一定会变"的旧写法列进迁移提示——原厂资料只提供硬件事实。

边界（必须遵守）：
  * 只**读取** DTB，不改任何文件、不生成板级 DTS；输出是事实表，不是可编译的 DTS。
  * 不替代 S2 真值判定：先用 dtb-extract.py 的推荐项，再用本板独有芯片节点确认。
  * 迁移提示只是静态模式识别，最终以目标内核树四查法（S4）为准。

用法：
  python3 tools/factory-facts.py truth/真值.dtb -o truth/facts.md --json truth/facts.json
  python3 tools/factory-facts.py --selftest

退出码：0=提取成功；1=解析失败；2=用法错误。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "tools", "lib", "fdtlib.py")
_spec = importlib.util.spec_from_file_location("fdtlib", LIB)
fdt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fdt)


def cstr(v: bytes) -> str:
    if not v:
        return ""
    return v.split(b"\x00")[0].decode("utf-8", "replace")


def strs(v: bytes):
    if not v:
        return []
    return [x.decode("utf-8", "replace") for x in v.split(b"\x00") if x]


def u32s(v: bytes):
    return [int.from_bytes(v[i:i + 4], "big") for i in range(0, len(v) // 4 * 4, 4)]


def status_of(props: dict) -> str:
    return cstr(props.get("status", b"")) or "okay"


class Facts:
    def __init__(self, path: str):
        self.path = path
        self.nodes, self.phandles, _ = fdt.parse_fdt(path)
        # __symbols__: label -> path；反过来得到 path -> label
        self.symbols = {}
        self.labels = {}
        symnode = self.nodes.get("/__symbols__", {})
        for label, raw in symnode.items():
            p = cstr(raw)
            if p:
                self.symbols[label] = p
                self.labels.setdefault(p, label)
        self.warnings = []

    # ---------- 名称/引用解析 ----------
    def name(self, path: str) -> str:
        return self.labels.get(path) or path.rsplit("/", 1)[-1] or "/"

    def ref(self, raw: bytes, off: int = 0) -> str:
        cells = u32s(raw)
        if off >= len(cells):
            return "?"
        ph = cells[off]
        p = self.phandles.get(ph)
        if p is None:
            return "phandle=%d(未解析)" % ph
        return "%s (%s)" % (self.name(p), p)

    def gpio_fmt(self, raw: bytes) -> str:
        cells = u32s(raw)
        if not cells or len(cells) % 3 != 0:
            return " ".join(hex(x) for x in cells) or "-"
        parts = []
        for i in range(0, len(cells), 3):
            ph, pin, fl = cells[i], cells[i + 1], cells[i + 2]
            p = self.phandles.get(ph)
            gpio = self.name(p) if p else "gpio?%d" % ph
            pol = "低有效" if (fl & 1) else "高有效"
            parts.append("%s pin%d %s" % (gpio, pin & 0xff, pol))
        return "；".join(parts)

    def prop_cells(self, props: dict, key: str) -> str:
        if key not in props:
            return "-"
        vals = u32s(props[key])
        if vals and len(vals) == 1:
            return str(vals[0])
        return " ".join(str(x) for x in vals) or "-"

    # ---------- 事实收集 ----------
    def collect(self):
        out = {
            "source": os.path.abspath(self.path),
            "sha256": hashlib.sha256(open(self.path, "rb").read()).hexdigest(),
            "size": os.path.getsize(self.path),
            "node_count": len(self.nodes),
            "identity": {},
            "chosen": {},
            "network": {"ethernet": [], "phys": [], "switches": [], "pcie": [], "wifi": [],
                        "aliases": {}},
            "leds": [], "keys": [], "regulators": [], "storage": [], "audio": [],
            "usb": [], "pci_controllers": [], "fans": [], "misc": {},
        }
        root = self.nodes.get("/", {})
        ident = out["identity"]
        ident["model"] = cstr(root.get("model", b""))
        ident["compatible"] = " | ".join(strs(root.get("compatible", b"")))
        comp_all = ident["compatible"]
        m = re.search(r"rockchip,(rk\d{4})", comp_all)
        ident["soc"] = m.group(1) if m else "未知"

        # 启动链
        chosen = self.nodes.get("/chosen", {})
        out["chosen"] = {
            "stdout_path": cstr(chosen.get("stdout-path", b"")),
            "bootargs": cstr(chosen.get("bootargs", b"")),
            "fiq_debugger": status_of(self.nodes.get("/fiq-debugger", {})),
            "uart_nodes": sorted(
                (p, status_of(pr)) for p, pr in self.nodes.items()
                if re.match(r"^/serial@|^/uart", p)),
        }

        for pth, pr in sorted(self.nodes.items()):
            comp = " ".join(strs(pr.get("compatible", b"")))
            low_comp = comp.lower()
            base = pth.rsplit("/", 1)[-1]

            # 以太网控制器
            if pth.startswith("/") and ("ethernet@" in base or "gmac" in low_comp or "dwmac-rk" in low_comp):
                if pth != "/ethernet":
                    ph_raw = pr.get("phy-handle", b"")
                    phy_node = self.phandles.get(u32s(ph_raw)[0]) if ph_raw and u32s(ph_raw) else None
                    phy_desc = "-"
                    if phy_node and phy_node in self.nodes:
                        pn = self.nodes[phy_node]
                        phy_desc = "%s reg=%s compatible=%s" % (
                            phy_node, self.prop_cells(pn, "reg"),
                            " ".join(strs(pn.get("compatible", b""))))
                    fl = "-"
                    if "fixed-link" in pr:
                        fl = " ".join(str(x) for x in u32s(pr["fixed-link"])) or "有"
                    out["network"]["ethernet"].append({
                        "path": pth, "label": self.name(pth), "status": status_of(pr),
                        "compatible": comp, "phy_mode": cstr(pr.get("phy-mode", b"")),
                        "tx_delay": self.prop_cells(pr, "tx_delay"),
                        "rx_delay": self.prop_cells(pr, "rx_delay"),
                        "phy_handle": phy_desc,
                        "fixed_link": fl,
                        "reset": self.gpio_fmt(pr.get("snps,reset-gpios") or pr.get("snps,reset-gpio") or b""),
                        "reset_prop": ("snps,reset-gpios" if "snps,reset-gpios" in pr else
                                       ("snps,reset-gpio" if "snps,reset-gpio" in pr else "-")),
                        "reset_delays_us": self.prop_cells(pr, "snps,reset-delays-us"),
                        "eee_broken_1000t": "yes" if "eee-broken-1000t" in pr else "-",
                    })
                continue

            # PHY 节点（ethernet-phy@N 或 mdio 下的子节点带 reg）
            if pth.startswith("/") and (
                    "ethernet-phy" in low_comp or re.search(r"/mdio[^/]*/[^/]+$", pth) or
                    re.search(r"/ethernet-phy@", base)):
                out["network"]["phys"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "compatible": comp, "reg": self.prop_cells(pr, "reg"),
                    "eee_broken_1000t": "yes" if "eee-broken-1000t" in pr else "-",
                })
                continue

            # 交换芯片 / DSA
            if pth.startswith("/") and (
                    "rtl" in base or "rtlgsw" in base or "realtek," in low_comp or
                    "ethernet-switch" in base or "switch@" in base):
                out["network"]["switches"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "compatible": comp,
                    "children": len([k for k in self.nodes if k.startswith(pth + "/")]),
                })

            # PCIe 控制器
            if pth.startswith("/") and ("pcie@" in base or "pcie" in low_comp):
                if "pcie-phy" not in base and "phy" not in base:
                    reg_names = strs(pr.get("reg-names", b""))
                    out["network"]["pcie"].append({
                        "path": pth, "label": self.name(pth), "status": status_of(pr),
                        "compatible": comp, "bus_range": self.prop_cells(pr, "bus-range"),
                        "reg_names": ", ".join(reg_names) or "-",
                        "has_config_seg": ("config" in reg_names),
                        "reset": self.gpio_fmt(pr.get("reset-gpios") or b""),
                    })

            # WiFi 相关节点
            if pth.startswith("/") and ("wifi" in pth.lower() or "wlan" in pth.lower()
                                        or "wireless" in pth.lower() or "brcmf" in low_comp
                                        or "mt79" in low_comp):
                out["network"]["wifi"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "compatible": comp,
                })

            # LED
            if "gpio-leds" in low_comp:
                for child, cpr in sorted(self.nodes.items()):
                    if child.startswith(pth + "/"):
                        out["leds"].append({
                            "path": child, "label": cstr(cpr.get("label", b"")) or self.name(child),
                            "gpios": self.gpio_fmt(cpr.get("gpios") or cpr.get("gpio") or b""),
                            "trigger": cstr(cpr.get("linux,default-trigger", b"")) or "-",
                            "state": cstr(cpr.get("linux,default-state", b"")) or "-",
                        })

            # 按键
            if "gpio-keys" in low_comp or "adc-keys" in low_comp:
                kind = "gpio-keys" if "gpio-keys" in low_comp else "adc-keys"
                for child, cpr in sorted(self.nodes.items()):
                    if child.startswith(pth + "/"):
                        out["keys"].append({
                            "type": kind, "path": child,
                            "label": cstr(cpr.get("label", b"")) or self.name(child),
                            "linux_code": self.prop_cells(cpr, "linux,code"),
                            "gpios": self.gpio_fmt(cpr.get("gpios") or b""),
                            "io_channels": self.prop_cells(cpr, "io-channels"),
                            "press_threshold": self.prop_cells(cpr, "press-threshold-microvolt"),
                        })

            # 固定电源轨
            if "regulator-fixed" in low_comp:
                out["regulators"].append({
                    "path": pth,
                    "label": cstr(pr.get("regulator-name", b"")) or self.name(pth),
                    "status": status_of(pr),
                    "gpio": self.gpio_fmt(pr.get("gpio") or pr.get("enable-gpios") or b""),
                    "enable_active_high": "yes" if "enable-active-high" in pr else "-",
                    "always_on": "yes" if "regulator-always-on" in pr else "-",
                    "boot_on": "yes" if "regulator-boot-on" in pr else "-",
                })

            # 存储控制器
            if pth.startswith("/") and re.match(r"^(mmc|sdhci|sdmmc)@", base):
                out["storage"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "bus_width": self.prop_cells(pr, "bus-width"),
                    "non_removable": "yes" if "non-removable" in pr else "-",
                    "supports_emmc": "yes" if "supports-emmc" in pr else "-",
                    "no_sd": "yes" if "no-sd" in pr else "-",
                    "no_sdio": "yes" if "no-sdio" in pr else "-",
                    "no_mmc": "yes" if "no-mmc" in pr else "-",
                    "vmmc": self.ref(pr["vmmc-supply"]) if "vmmc-supply" in pr else "-",
                    "vqmmc": self.ref(pr["vqmmc-supply"]) if "vqmmc-supply" in pr else "-",
                    "cd_gpios": self.gpio_fmt(pr.get("cd-gpios") or b""),
                    "pwrseq": self.ref(pr["mmc-pwrseq"]) if "mmc-pwrseq" in pr else "-",
                })
            if pth.startswith("/") and re.match(r"^sata@", base):
                out["misc"].setdefault("sata", []).append(
                    {"path": pth, "status": status_of(pr), "compatible": comp})

            # 声卡 / 音频
            if pth.startswith("/") and ("sound" in base or "simple-audio-card" in low_comp
                                        or "rockchip,audio-codec" in low_comp):
                out["audio"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "compatible": comp,
                })

            # USB / 风扇
            if pth.startswith("/") and ("usbdrd" in base or "usbhost" in base or
                                        "dwc3" in low_comp or "usb@" in base):
                dr = cstr(pr.get("dr_mode", b"")) or "-"
                out["usb"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "dr_mode": dr, "compatible": comp,
                })
            if pth.startswith("/") and ("pwm-fan" in low_comp or "fan" in base.lower()):
                out["fans"].append({
                    "path": pth, "label": self.name(pth), "status": status_of(pr),
                    "compatible": comp,
                    "cooling_levels": self.prop_cells(pr, "cooling-levels"),
                    "pwms": self.prop_cells(pr, "pwms"),
                })

        # aliases
        al = self.nodes.get("/aliases", {})
        for k, v in sorted(al.items()):
            if k.startswith("ethernet"):
                out["network"]["aliases"][k] = cstr(v)
        # 板级 pinctrl 组数量（只给数，便于判断是否搬了整树）
        out["misc"]["pinctrl_groups"] = sum(
            1 for p in self.nodes if p.startswith("/pinctrl/"))
        out["misc"]["thermal_zones"] = sorted(
            p for p in self.nodes if p.startswith("/thermal-zones/") and p.count("/") == 2)

        self._warn(out)
        out["warnings"] = self.warnings
        return out

    def _warn(self, out):
        w = self.warnings
        if out["chosen"]["bootargs"]:
            w.append("chosen 写死了 bootargs（6.1 会盖掉引导器生成的 root=UUID）→ 板级 DTS 必须删掉")
        if out["chosen"]["fiq_debugger"] == "okay":
            w.append("fiq-debugger 为 okay（会抢 uart2，console=ttyS2 静默）→ 6.1 板级必须 disabled")
        if not out["chosen"]["stdout_path"]:
            w.append("chosen 缺 stdout-path（串口无输出）")
        for pth, pr in sorted(self.nodes.items()):
            comp = " ".join(strs(pr.get("compatible", b"")))
            if "fcs,suspend-voltage-selector" in pr:
                w.append("在 %s 发现 fcs,suspend-voltage-selector → 6.1 用 rockchip,suspend-voltage-selector" % pth)
            if "arm,mali-valhall" in comp:
                w.append("在 %s 发现 arm,mali-valhall → 6.1 基类已绑 arm,mali-bifrost，不写 compatible" % pth)
            if "rtlgsw" in pth:
                w.append("在 %s 发现原厂私有交换节点 rtlgsw → 6.1 应映射为 realtek,rtl8365mb DSA" % pth)
            rn = strs(pr.get("reg-names", b""))
            if rn and "pcie" in pth and "config" not in rn:
                w.append("在 %s 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）" % pth)
            if "rgmii-id" in cstr(pr.get("phy-mode", b"")):
                w.append("在 %s phy-mode 使用 rgmii-id（vendor 6.1 会清延迟位，改用 rgmii-rxid + MAC 延迟）" % pth)
        # 整树搬运警示：节点数过多 + 板级 pinctrl 组过多
        if len(self.nodes) > 900:
            w.append("节点数 %d（>900）：这是一整棵 SoC 树。板级 DTS 只写最小覆盖，绝不整棵搬" % len(self.nodes))


def render_md(f: dict) -> str:
    L = []
    ident = f["identity"]
    L.append("# 原厂真值硬件事实表（自动提取）")
    L.append("")
    L.append("> 来源：`%s`（%d 节点，sha256 `%s`）。本表只记录硬件事实；"
             "属性名/节点路径是否可用，以目标内核树四查法（S4）为准。" % (
                 f["source"], f["node_count"], f["sha256"]))
    L.append("")
    L.append("## 1. 身份与启动链")
    L.append("")
    L.append("| 项 | 值 |")
    L.append("|---|---|")
    L.append("| model | %s |" % (ident["model"] or "-"))
    L.append("| compatible | %s |" % (ident["compatible"] or "-"))
    L.append("| SoC（推断） | %s |" % ident["soc"])
    L.append("| stdout-path | %s |" % (f["chosen"]["stdout_path"] or "-"))
    L.append("| bootargs | %s |" % (f["chosen"]["bootargs"] or "无（正确）"))
    L.append("| fiq-debugger | %s |" % f["chosen"]["fiq_debugger"])
    L.append("| 串口节点 | %s |" % ("；".join("%s=%s" % x for x in f["chosen"]["uart_nodes"]) or "-"))
    L.append("| 节点数 / pinctrl 组 / thermal-zones | %d / %d / %d |" % (
        f["node_count"], f["misc"].get("pinctrl_groups", 0), len(f["misc"].get("thermal_zones", []))))
    L.append("")

    def table(title, headers, rows):
        L.append("## " + title)
        L.append("")
        if not rows:
            L.append("（无）")
            L.append("")
            return
        L.append("| " + " | ".join(headers) + " |")
        L.append("|" + "---|" * len(headers))
        for r in rows:
            L.append("| " + " | ".join(str(x).replace("|", "/") or "-" for x in r) + " |")
        L.append("")

    net = f["network"]
    table("2. 以太网控制器",
          ["节点", "状态", "phy-mode", "tx/rx delay", "PHY / fixed-link", "reset", "EEE 1000T 关闭"],
          [[e["label"], e["status"], e["phy_mode"], "%s/%s" % (e["tx_delay"], e["rx_delay"]),
            ("fixed-link: " + e["fixed_link"]) if e["fixed_link"] != "-" else e["phy_handle"],
            e["reset"], e["eee_broken_1000t"]] for e in net["ethernet"]])
    table("3. PHY 与交换芯片",
          ["节点", "类别", "状态", "reg/端口数", "compatible"],
          [[p["label"], "PHY", p["status"], p["reg"], p["compatible"]] for p in net["phys"]] +
          [[s["label"], "switch", s["status"], s["children"], s["compatible"]] for s in net["switches"]])
    table("4. PCIe / WiFi / 网口别名",
          ["节点", "类别", "状态", "关键属性"],
          [[p["label"], "PCIe", p["status"],
            "bus-range=%s; reg-names=%s%s; reset=%s" % (
                p["bus_range"], p["reg_names"], "" if p["has_config_seg"] else "（缺 config！）", p["reset"])]
           for p in net["pcie"]] +
          [[w["label"], "WiFi", w["status"], w["compatible"]] for w in net["wifi"]] +
          [[k, "alias", "-", v] for k, v in net["aliases"].items()])
    table("5. 灯 / 按键 / 风扇",
          ["类别", "名称", "状态", "GPIO / 编码 / 触发"],
          [["LED", x["label"], x["state"], "gpios=%s; trigger=%s" % (x["gpios"], x["trigger"])] for x in f["leds"]] +
          [["按键(%s)" % x["type"], x["label"], "-",
            "code=%s; gpios=%s%s" % (x["linux_code"], x["gpios"],
                                     ("; io=%s" % x["io_channels"]) if x["io_channels"] != "-" else "")] for x in f["keys"]] +
          [["风扇", x["label"], x["status"], "cooling-levels=%s; pwms=%s" % (x["cooling_levels"], x["pwms"])]
           for x in f["fans"]])
    table("6. 固定电源轨",
          ["名称", "状态", "GPIO", "always-on", "高有效"],
          [[x["label"], x["status"], x["gpio"], x["always_on"], x["enable_active_high"]] for x in f["regulators"]])
    table("7. 存储",
          ["节点", "状态", "bus-width", "不可拔", "supports-emmc", "vmmc", "vqmmc", "CD", "pwrseq"],
          [[x["label"], x["status"], x["bus_width"], x["non_removable"], x["supports_emmc"],
            x["vmmc"], x["vqmmc"], x["cd_gpios"], x["pwrseq"]] for x in f["storage"]] +
          [["SATA " + x["path"], x["status"], "-", "-", "-", "-", "-", "-", "-"]
           for x in f["misc"].get("sata", [])])
    table("8. 音频 / USB",
          ["类别", "节点", "状态", "属性"],
          [["音频", x["label"], x["status"], x["compatible"]] for x in f["audio"]] +
          [["USB", x["label"], x["status"], "dr_mode=%s; %s" % (x["dr_mode"], x["compatible"])] for x in f["usb"]])

    L.append("## 9. 6.1 跨内核迁移提示（自动识别，最终以四查法为准）")
    L.append("")
    if f["warnings"]:
        for i, w in enumerate(f["warnings"], 1):
            L.append("%d. %s" % (i, w))
    else:
        L.append("未发现已知的跨内核旧写法。仍须按目标内核树逐项四查。")
    L.append("")
    return "\n".join(L)


def run(path: str, out_md: str | None, out_json: str | None) -> int:
    try:
        facts = Facts(path).collect()
    except Exception as e:
        print("✗ 解析失败：%s" % e, file=sys.stderr)
        return 1
    md = render_md(facts)
    if out_md:
        os.makedirs(os.path.dirname(os.path.abspath(out_md)), exist_ok=True)
        with open(out_md, "w", encoding="utf-8") as fp:
            fp.write(md)
        print("✓ 事实表已写出：%s" % out_md)
    else:
        print(md)
    if out_json:
        os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as fp:
            json.dump(facts, fp, ensure_ascii=False, indent=2)
        print("✓ JSON 已写出：%s" % out_json)
    print("提示：%d 条跨内核迁移提示；现有 %d 个以太网口、%d 个 PCIe、%d 个 LED、%d 条电源轨" % (
        len(facts["warnings"]), len(facts["network"]["ethernet"]), len(facts["network"]["pcie"]),
        len(facts["leds"]), len(facts["regulators"])))
    return 0


def selftest() -> int:
    import tempfile
    fails = []
    p32 = lambda *v: b"".join(x.to_bytes(4, "big") for x in v)
    s = lambda x: x.encode() + b"\x00"
    tree = {
        "/": {"model": s("RK3568 EVB1"), "compatible": s("vendor,test") + s("rockchip,rk3568")},
        "/chosen": {"stdout-path": s("serial2:1500000n8"), "bootargs": s("root=PARTUUID=bad")},
        "/fiq-debugger": {"status": s("okay")},
        "/gpio@fdd60000": {"phandle": p32(1)},
        "/gpio@fe770000": {"phandle": p32(2)},
        "/ethernet@fe2a0000": {
            "compatible": s("rockchip,rk3568-gmac"), "status": s("okay"),
            "phy-mode": s("rgmii-id"), "tx_delay": p32(0x30), "rx_delay": p32(0x10),
            "phy-handle": p32(3), "snps,reset-gpio": p32(2, 14, 1), "phandle": p32(10),
        },
        "/mdio/ethernet-phy@1": {"compatible": s("ethernet-phy-ieee802.3-c22"), "reg": p32(1),
                                 "phandle": p32(3), "eee-broken-1000t": b""},
        "/leds": {"compatible": s("gpio-leds")},
        "/leds/work": {"gpios": p32(1, 8, 0), "linux,default-trigger": s("heartbeat"), "label": s("work")},
        "/keys": {"compatible": s("gpio-keys")},
        "/keys/power": {"gpios": p32(1, 9, 1), "linux,code": p32(116), "label": s("power")},
        "/vcc-3v3": {"compatible": s("regulator-fixed"), "regulator-name": s("vcc-3v3"),
                     "gpio": p32(2, 5, 0), "enable-active-high": b"", "regulator-always-on": b"",
                     "phandle": p32(20)},
        "/mmc@fe310000": {"status": s("okay"), "bus-width": p32(8), "non-removable": b"",
                          "supports-emmc": b"", "vmmc-supply": p32(20), "phandle": p32(21)},
        "/pcie@fe260000": {"compatible": s("rockchip,rk3568-pcie"), "status": s("okay"),
                           "reg-names": s("pcie-dbi") + s("pcie-apb"), "bus-range": p32(0, 0xf),
                           "reset-gpios": p32(2, 3, 0), "phandle": p32(22)},
        "/switch@0": {"compatible": s("realtek,rtl8367s"), "status": s("okay")},
        "/sound": {"compatible": s("simple-audio-card")},
        "/usbdrd30/usb@fcc00000": {"status": s("okay"), "dr_mode": s("otg"),
                                   "compatible": s("snps,dwc3")},
        "/pwm-fan": {"compatible": s("pwm-fan"), "cooling-levels": p32(0, 64, 128, 255),
                     "pwms": p32(1, 0, 50000, 0)},
        "/__symbols__": {
            "gpio0": s("/gpio@fdd60000"), "gpio1": s("/gpio@fe770000"),
            "gmac0": s("/ethernet@fe2a0000"), "vcc_3v3": s("/vcc-3v3"),
        },
    }
    with tempfile.TemporaryDirectory() as td:
        dtb = os.path.join(td, "truth.dtb")
        open(dtb, "wb").write(fdt.build_dtb(tree))
        md_out = os.path.join(td, "facts.md")
        js_out = os.path.join(td, "facts.json")
        rc = run(dtb, md_out, js_out)
        if rc != 0:
            fails.append("提取返回 %d" % rc)
        md = open(md_out, encoding="utf-8").read()
        js = json.load(open(js_out, encoding="utf-8"))
        checks = [
            ("以太网事实", "gmac0" in md and "rgmii-id" in md),
            ("PHY 事实", "ethernet-phy@1" in md),
            ("LED 事实", "heartbeat" in md),
            ("按键事实", "code=116" in md),
            ("电源轨事实", "vcc-3v3" in md),
            ("存储事实", "mmc@fe310000" in md and "vcc_3v3" in md),
            ("supports-emmc 事实", js["storage"][0]["supports_emmc"] == "yes"
             and "supports-emmc" in md),
            ("PCIe 缺 config 提示", any("config" in w for w in js["warnings"])),
            ("bootargs 提示", any("bootargs" in w for w in js["warnings"])),
            ("fiq 提示", any("fiq-debugger" in w for w in js["warnings"])),
            ("rgmii-id 提示", any("rgmii-id" in w for w in js["warnings"])),
            ("风扇事实", "pwm-fan" in md),
            ("SoC 推断", js["identity"]["soc"] == "rk3568"),
            ("JSON 结构", js["node_count"] >= 15 and len(js["network"]["ethernet"]) == 1),
        ]
        for n, okv in checks:
            if not okv:
                fails.append(n)
    for x in fails:
        print("✗ " + x)
    if not fails:
        print("✓ factory-facts 自测通过：事实分类 / phandle 解析 / 6.1 迁移提示 / JSON 全过")
        return 0
    print("factory-facts 自测失败")
    return 1


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()
    args = argv[1:]
    if not args or args[0].startswith("-"):
        print(__doc__)
        return 2
    src = args[0]
    out_md = out_json = None
    i = 1
    while i < len(args):
        if args[i] in ("-o", "--out") and i + 1 < len(args):
            out_md = args[i + 1]; i += 2
        elif args[i] == "--json" and i + 1 < len(args):
            out_json = args[i + 1]; i += 2
        else:
            print("未知参数：%s" % args[i], file=sys.stderr)
            return 2
    if not os.path.isfile(src):
        print("找不到文件：%s" % src, file=sys.stderr)
        return 2
    return run(src, out_md, out_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
