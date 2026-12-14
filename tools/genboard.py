#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 boards/<id>/board.toml 生成板级配置文件与 roceos 扩展（声明式 → 实现）。

产物：
  boards/<id>/config/boards/<id>.<csc>   板级配置（框架 config/boards/）
  boards/<id>/extensions/<ext>.sh        roceos 扩展薄壳（逻辑在 common/roceos-standard.inc）
  .github/workflows/board-<id>.yml       **每板一个手动工作流**（Actions 侧栏点名字即选板）

用法：
  python3 tools/genboard.py                # 生成全部板
  python3 tools/genboard.py ai-733         # 只生成一块板
  python3 tools/genboard.py --check        # 只校验（不写盘），有漂移则退出码 1

为什么生成而不是手写：
  * 6 块板的板级配置有 90% 是同一段（RELEASE/NETWORKING_STACK/分区表/hold dtb/
    smartmontools/网口四文件），手写就是 6 份复制 —— 历史 7 仓已经证明会漂移
    （同一条注释不同步、同一个钩子某仓漏改）；
  * 分区表要「统一」，就必须有机器强制点：生成器只写 msdos，contract-gate 再验一遍；
  * roceos 扩展同理：6 份 165~251 行里公共骨架逐字相同，差异只是板名与两三段
    板级逻辑，而且已经漂移（G68 那份停在早期版本）。收敛成「公共实现 + 薄壳」后，
    薄壳也由生成器出，板级事实只活在 board.toml；
  * 每板工作流同理：6 份 200 行编排手写必漂。生成的镜像版由
    tools/workflow-plan-lint.py --parity 逐步骤对齐 build.yml（权威版），
    漏跟一步就红 —— 生成物不是「趁手就手改」的东西。
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = os.path.join(ROOT, "boards")
TMPL = os.path.join(ROOT, "templates", "board." + "c" + "sc.tmpl")
TMPL_ROCEOS = os.path.join(ROOT, "templates", "roceos-extension.sh.tmpl")
TMPL_WORKFLOW = os.path.join(ROOT, "templates", "workflow-board.yml.tmpl")
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
PIN_FILE = os.path.join(ROOT, "official-roceos.txt")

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


def payload_sha():
    """载荷指纹唯一真源 = official-roceos.txt。

    扩展里的常量从这里取，从结构上消灭「某块板的扩展抄了旧 sha」这种漂移
    （7 仓时代真实发生过：5 个仓的 pin 各不相同）。
    """
    for line in open(PIN_FILE, encoding="utf-8"):
        m = re.match(r"^payload_sha256:\s*([0-9a-f]{64})\s*$", line.strip())
        if m:
            return m.group(1)
    raise SystemExit("[gen] ✗ official-roceos.txt 缺 payload_sha256")


def wireless_kind(wl):
    """无线芯片 → roceos 扩展里的固件处置分支。"""
    if not wl.get("enabled"):
        return "none"
    chip = (wl.get("chip") or "").lower()
    table = {"ap6275p": "ap6275p", "aic8800": "aic8800",
             "ap6398s": "brcm", "mt7916": "mt7916"}
    if chip in table:
        return table[chip]
    raise SystemExit(
        f"[gen] ✗ 未知无线芯片 {chip!r}：请在 board.toml 的 [roceos] 里显式写 wireless_kind")


def render_roceos(bid, cfg):
    """渲染板级 roceos 扩展（薄壳）：只声明板级事实，逻辑全在公共层。"""
    ro = cfg.get("roceos")
    if not ro or not ro.get("extension"):
        return None, None
    b, wl = cfg["board"], cfg.get("wireless", {})
    ext = ro["extension"]
    label = ro.get("label") or b["name"]
    notes = (ro.get("note") or "").rstrip()
    note_txt = ("\n".join("# " + l if l.strip() else "#" for l in notes.splitlines())
                if notes else "# 本板无额外说明。")
    vals = {
        "@ID@": bid,
        "@BOARD_LABEL@": label,
        "@STUB_MAINTAINER@": ro.get("stub_maintainer") or f"iNextOS {label} <root@localhost>",
        "@FINAL_MOUNT@": ro.get("final_mount", "SDCARD"),
        "@USE_OVERLAY_AI@": "yes" if ro.get("use_overlay_ai") else "no",
        "@WIRELESS_KIND@": ro.get("wireless_kind") or wireless_kind(wl),
        "@STALE_PATHS@": " ".join(ro.get("stale_paths", [])),
        "@PAYLOAD_SHA@": payload_sha(),
        "@FN@": ext.replace("-", "_"),
        "@BOARD_NOTE@": note_txt,
    }
    out = open(TMPL_ROCEOS, encoding="utf-8").read()
    for k, v in vals.items():
        out = out.replace(k, str(v))
    left = re.findall(r"@[A-Z_]+@", out)
    if left:
        raise SystemExit(f"[gen] ✗ {bid}: roceos 模板占位符未替换 {left}")
    dst = os.path.join(BOARDS, bid, "extensions", ext + ".sh")
    return dst, out


def render(bid, cfg):
    b, build, net = cfg["board"], cfg["build"], cfg["network"]
    wl = cfg.get("wireless", {})
    extras = cfg.get("extras", {})

    # 板级附加钩子：**内联**进板级配置（不 source），保证它自包含 ——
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
        # static（默认）= 构建期把管理地址写进 /etc/network/interfaces；
        # delegate      = 只留 lo，网络身份全部交给 iNextOS/roceos（DSA 多口板首选，
        #                 见 common/board-standard.inc ②：桥名不可猜、CPU 口收不到帧）。
        "@ADMIN_MODE@": net.get("admin_mode", "static"),
        # DSA 板：管理地址只能落桥（CPU 口收不到物理口的帧）。空值 = 传统单口板。
        "@LAN_BRIDGE@": net.get("lan_bridge", ""),
        "@LAN_BRIDGE_PORTS@": bash_array(net.get("lan_bridge_ports", [])),
        "@LAN_DHCP_RANGE@": net.get("lan_dhcp_range", ""),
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


def render_workflow(bid, cfg):
    """渲染每板手动工作流：板级事实只替换 id / 名字，编排逻辑镜像 build.yml。

    这里刻意不从 board.toml 推任何「跑什么」：跑什么由 build.yml 与板级判据决定，
    本文件只回答「谁来点它」。多推一个字段，就多一处和权威版走散的机会。
    """
    vals = {
        "@WF_BOARD@": bid,
        "@WF_BOARD_NAME@": cfg["board"]["name"],
    }
    out = open(TMPL_WORKFLOW, encoding="utf-8").read()
    for k, v in vals.items():
        out = out.replace(k, str(v))
    left = re.findall(r"@WF_[A-Z_]+@", out)
    if left:
        raise SystemExit(f"[gen] ✗ {bid}: 工作流模板占位符未替换 {left}")
    return os.path.join(WORKFLOWS, f"board-{bid}.yml"), out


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
    # 合法取值 = eth0..ethN，或（DSA 板）声明的桥名：管理地址只能落桥，
    # 落 CPU 口(eth0) 就是"网口灯亮、后台永远超时"那类故障。
    br_name = net.get("lan_bridge", "")
    ok_ifaces = [f"eth{i}" for i in range(len(order))] + ([br_name] if br_name else [])
    if net["default_interface"] not in ok_ifaces:
        errs.append(f"network.default_interface={net['default_interface']!r} 既不在口序范围内也不是桥名 {br_name!r}")
    if net["admin_interface"] not in ok_ifaces:
        errs.append(f"network.admin_interface={net['admin_interface']!r} 既不在口序范围内也不是桥名 {br_name!r}")
    br_ports = net.get("lan_bridge_ports") or []
    if br_name:
        if not br_ports:
            errs.append("network.lan_bridge 已声明但 lan_bridge_ports 为空（桥没有成员口）")
        for p in br_ports:
            if not re.match(r"^[a-z][a-z0-9]*$", p):
                errs.append(f"network.lan_bridge_ports 元素非法（要内核接口名）: {p!r}")
        if net["admin_interface"] != br_name:
            errs.append(f"network.lan_bridge={br_name!r} 时 admin_interface 必须是桥名（不是 CPU 口）")
    elif br_ports:
        errs.append("network.lan_bridge_ports 已声明但 lan_bridge 为空")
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
        if os.path.splitext(os.path.basename(f))[0] not in build["boot_fdt_file"]:
            errs.append(f"dts.files {f} 与 boot_fdt_file {build['boot_fdt_file']} 不对应")
    # roceos 扩展：声明了就必须能被正确推导（无线芯片未登记时早报，别等渲染）
    ro = cfg.get("roceos")
    if ro and ro.get("extension"):
        if ro["extension"] not in build.get("extensions", []):
            errs.append(f"roceos.extension={ro['extension']!r} 不在 build.extensions 里")
        if ro.get("wireless_kind") and ro["wireless_kind"] not in (
                "ap6275p", "aic8800", "brcm", "mt7916", "none"):
            errs.append(f"roceos.wireless_kind={ro['wireless_kind']!r} 非法")
        if ro.get("final_mount") not in (None, "SDCARD", "MOUNT"):
            errs.append(f"roceos.final_mount={ro['final_mount']!r} 非法（SDCARD|MOUNT）")
    return errs


def emit(dst, text, check, tag):
    """写盘或校验单个产物；返回 True 表示一致。"""
    old = open(dst, encoding="utf-8").read() if os.path.exists(dst) else None
    if old == text:
        print(f"[gen] = {tag} 无变化")
        return True
    if check:
        print(f"[gen] ✗ {tag} 与 board.toml 不一致（跑 genboard.py 后提交）", file=sys.stderr)
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "w", encoding="utf-8", newline="\n").write(text)
    os.chmod(dst, 0o755) if dst.endswith(".sh") else None
    print(f"[gen] ✓ {tag} -> {os.path.relpath(dst, ROOT)}")
    return True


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
        cfg_dst = os.path.join(BOARDS, bid, "config", "boards", f"{bid}.{chr(99) + chr(115) + chr(99)}")
        if not emit(cfg_dst, render(bid, cfg), check, bid):
            bad |= 1
        try:
            rdst, rout = render_roceos(bid, cfg)
        except SystemExit as e:
            bad |= fail(str(e))
            continue
        if rdst is not None:
            if not emit(rdst, rout, check, f"{bid} roceos 扩展"):
                bad |= 1
        wdst, wout = render_workflow(bid, cfg)
        if not emit(wdst, wout, check, f"{bid} 工作流"):
            bad |= 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
