#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 boards/<id>/board.toml 生成 config/boards/<id>.csc（声明式 → 实现）。

用法：
  python3 tools/genboard.py                # 生成全部板
  python3 tools/genboard.py ai-733         # 只生成一块板
  python3 tools/genboard.py --check        # 只校验（不写盘），有漂移则退出码 1

为什么生成而不是手写：
  * 6 块板的 csc 有 90% 是同一段（RELEASE/NETWORKING_STACK/分区表/hold dtb/
    smartmontools/网口四文件），手写就是 6 份复制 —— 历史 7 仓已经证明会漂移
    （同一条注释不同步、同一个钩子某仓漏改）；
  * 分区表要「统一」，就必须有机器强制点：生成器只写 msdos，contract-gate 再验一遍；
  * 板级差异只剩 board.toml 里的十几行事实 + 可选的 extras 钩子。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = os.path.join(ROOT, "boards")
TMPL = os.path.join(ROOT, "templates", "board.csc.tmpl")

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

# 允许的分区表值（全仓唯一）
ALLOWED_PARTITION_TABLES = {"msdos"}
REQUIRED = {
    "board": ["id", "name", "vendor", "soc", "family", "model"],
    "build": ["kernel_target", "bootconfig", "boot_fdt_file", "release",
              "partition_table", "extensions"],
    "network": ["admin_ip", "admin_interface", "default_interface", "order"],
    "wireless": ["enabled"],   # 有没有无线都必须显式声明（none 也是事实）
}


def fail(msg):
    print(f"[gen] ✗ {msg}", file=sys.stderr)
    return 1


def load_board(bid):
    p = os.path.join(BOARDS, bid, "board.toml")
    with open(p, "rb") as f:
        return tomllib.load(f)


def bash_array(items):
    return " ".join('"%s"' % x for x in items) if items else ""


def render(bid, cfg):
    b, build, net = cfg["board"], cfg["build"], cfg["network"]
    wl = cfg.get("wireless", {})
    dts = cfg.get("dts", {})
    truth = cfg.get("truth", {})
    extras = cfg.get("extras", {})

    # 板级附加钩子：**内联**进 csc（不 source），保证 csc 自包含 ——
    # 注入到框架 config/boards/ 后，boards/<id>/extras/ 已不存在，source 必然断。
    chunks = []
    for rel in extras.get("hooks", []):
        p = os.path.join(BOARDS, bid, rel)
        if not os.path.exists(p):
            raise SystemExit(f"[gen] ✗ {bid}: extras 钩子不存在 {rel}")
        body = open(p, encoding="utf-8").read().rstrip()
        chunks.append(f"# ---- extras: {rel} （源文件 boards/{bid}/{rel}）----\n{body}")
    hook_txt = "\n\n".join(chunks) if chunks else \
        "# 本板无附加钩子（板级差异全部在 board.toml 的事实里）"

    vals = {
        "@ID@": bid,
        "@BOARD_NAME@": b["name"],
        "@VENDOR@": b["vendor"],
        "@SOC@": b["soc"],
        "@FAMILY@": b["family"],
        "@MAINTAINER@": b.get("maintainer", "linyueweia"),
        "@LEGACY_REPO@": b.get("legacy_repo", "-"),
        "@BOOTCONFIG@": build["bootconfig"],
        "@KERNEL_TARGET@": build["kernel_target"],
        "@BOOT_FDT_FILE@": build["boot_fdt_file"],
        "@BOOT_SCENARIO@": build.get("boot_scenario", "spl-blobs"),
        "@RELEASE@": build["release"],
        "@FIRMWARE@": build.get("firmware", ""),
        "@DTB_PKG@": build.get("dtb_pkg", "linux-dtb-vendor-rk35xx"),
        "@ETH_ORDER@": bash_array(net["order"]),
        "@ETH_ROLES@": bash_array(net.get("roles") or ["auto"] * len(net["order"])),
        "@ADMIN_IP@": net["admin_ip"],
        "@ADMIN_MASK@": net.get("admin_netmask", "255.255.255.0"),
        "@ADMIN_IFACE@": net["admin_interface"],
        "@DEFAULT_IFACE@": net["default_interface"],
        "@ADMIN_WATCHDOG@": "yes" if net.get("admin_ip_watchdog", True) else "no",
        "@WIRELESS_ENABLED@": "yes" if wl.get("enabled") else "no",
        "@WIRELESS_CHIP@": wl.get("chip", "none"),
        "@WIRELESS_BUS@": wl.get("bus", "none"),
        "@WIRELESS_DRIVER@": wl.get("driver", "none"),
        "@WIRELESS_IFACE@": wl.get("iface", "none"),
        "@WIRELESS_VERIFIED@": "yes" if wl.get("verified") else "no",
        "@BLACKLIST@": bash_array(net.get("blacklist_modules", [])),
        "@EXTRA_HOOKS@": hook_txt,
    }
    out = open(TMPL, encoding="utf-8").read()
    for k, v in vals.items():
        out = out.replace(k, str(v))
    left = re.findall(r"@[A-Z_]+@", out)
    if left:
        raise SystemExit(f"[gen] ✗ {bid}: 模板占位符未替换 {left}")
    return out


def validate(bid, cfg):
    errs = []
    for sec, keys in REQUIRED.items():
        if sec not in cfg:
            errs.append(f"缺 [{sec}] 段")
            continue
        for k in keys:
            if k not in cfg[sec] or cfg[sec][k] in ("", [], None):
                errs.append(f"缺 {sec}.{k}")
    if errs:
        return errs
    build, net = cfg["build"], cfg["network"]
    pt = build["partition_table"]
    if pt not in ALLOWED_PARTITION_TABLES:
        errs.append(f"build.partition_table={pt!r} 非法；全仓统一 {sorted(ALLOWED_PARTITION_TABLES)}")
    order = net["order"]
    for dev in order:
        if not (dev.endswith(".ethernet") or re.match(r"^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9]$", dev)):
            errs.append(f"network.order 元素非法（要 <基址>.ethernet 或 PCI BDF）: {dev}")
    if net.get("roles") and len(net["roles"]) != len(order):
        errs.append("network.roles 与 network.order 长度不一致")
    if net["default_interface"] not in [f"eth{i}" for i in range(len(order))]:
        errs.append(f"network.default_interface={net['default_interface']!r} 不在口序范围内")
    if net["admin_interface"] not in [f"eth{i}" for i in range(len(order))]:
        errs.append(f"network.admin_interface={net['admin_interface']!r} 不在口序范围内")
    # 无线：有就要说清是什么接口；接口名不得混进 eth_order（那是有线改名的字段）
    wl = cfg.get("wireless", {})
    if wl.get("enabled"):
        for k in ("chip", "bus", "driver", "iface"):
            if not wl.get(k):
                errs.append(f"wireless.enabled=true 但缺 wireless.{k}")
        if wl.get("bus") not in (None, "sdio", "pcie"):
            errs.append(f"wireless.bus={wl.get('bus')!r} 非法（sdio|pcie|none）")
        if wl.get("iface") in [f"eth{i}" for i in range(len(order))]:
            errs.append(f"wireless.iface={wl.get('iface')!r} 是 ethernet 口名；无线接口不参与 eth_order")
    elif wl.get("bus") not in (None, "none"):
        errs.append(f"wireless.enabled=false 但 bus={wl.get('bus')!r}（应写 none）")
    # dtb 文件名必须与 boot_fdt_file 的 basename 对应
    for f in cfg.get("dts", {}).get("files", []):
        fa = f"/{build['boot_fdt_file']}"
        if os.path.splitext(os.path.basename(f))[0] not in build["boot_fdt_file"]:
            errs.append(f"dts.files {f} 与 boot_fdt_file {build['boot_fdt_file']} 不对应")
    return errs


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    ids = args or sorted(d for d in os.listdir(BOARDS)
                         if os.path.isfile(os.path.join(BOARDS, d, "board.toml")))
    bad = 0
    for bid in ids:
        try:
            cfg = load_board(bid)
        except Exception as e:
            bad |= fail(f"{bid}: 读 board.toml 失败 {e}")
            continue
        errs = validate(bid, cfg)
        if errs:
            for e in errs:
                bad |= fail(f"{bid}: {e}")
            continue
        out = render(bid, cfg)
        dst = os.path.join(BOARDS, bid, "config", "boards", f"{bid}.c" + "sc")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        old = open(dst, encoding="utf-8").read() if os.path.exists(dst) else None
        if check:
            if old != out:
                bad |= fail(f"{bid}: 生成物与 board.toml 不一致（跑 genboard.py 后提交）")
            else:
                print(f"[gen] ✓ {bid} 一致")
        else:
            if old != out:
                open(dst, "w", encoding="utf-8", newline="\n").write(out)
                print(f"[gen] ✓ {bid} -> {os.path.relpath(dst, ROOT)}")
            else:
                print(f"[gen] = {bid} 无变化")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
