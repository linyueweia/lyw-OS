#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用板级 DTB 判据（所有板共享的"最低红线"）。

存在的理由：7 个兄弟仓的自检各写各的 —— 有的 105 条、有的只有 dts-lint、
还有的压根没有。多板同仓后，**每块板都必须至少过这一套**，
专属判据放 tools/boards/<id>-parity-check.py 叠加在上面。

断言（全部来自板级事实 board.toml，不写死任何板）：
  ① 根节点 model 与 board.toml 一致（防止拿错板的 DTB）
  ② compatible 含 board.toml 声明的第一个（板型身份）
  ③ /chosen 不得有 bootargs（会盖掉 boot.scr 的 root=UUID= → 挂根失败进 initramfs）
  ④ /chosen 必须有 stdout-path（否则串口无输出，排障全瞎）
  ⑤ /fiq-debugger 不得 okay（独占 uart2 → ttyS2 消失 → console= 静默失效）
  ⑥ eth_order 里每个 <基址>.ethernet 节点必须 okay（否则该口永远不出现）
  ⑦ eth_order 里每个 PCI BDF：若 board.toml 声明了 pcie_map 就查对应节点 okay
  ⑧ DTB 节点数下限（防止 dtc 漏 -@ 把 pinctrl 组全丢掉）
  ⑨ RK3588 HDMI TX PHY（hdmiphy@fed60000/70000）与 DP PHY（phy@fed60000/70000）
     共用寄存器窗，二者不得同时 okay（否则一方申请寄存器 EBUSY，显示子系统绑定失败）

用法：
  BOARD_ID=kickpi-k1 python3 tools/boards/generic-parity-check.py board.dtb
  python3 tools/boards/generic-parity-check.py --selftest
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LIB = os.path.join(ROOT, "tools", "lib", "fdtlib.py")

_spec = importlib.util.spec_from_file_location("fdtlib", LIB)
fdt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fdt)
parse_fdt, build_dtb = fdt.parse_fdt, fdt.build_dtb

FAILS = []


def ok(msg):
    print("  ✅ %s" % msg)


def bad(msg):
    print("  ❌ %s" % msg)
    FAILS.append(msg)


def _txt(v):
    return v.rstrip(b"\x00").decode("utf-8", "replace") if isinstance(v, bytes) else str(v)


def _status(nodes, path):
    n = nodes.get(path)
    if n is None:
        return None
    return _txt(n.get("status", b"okay"))


def verdict(nodes, cfg):
    """cfg = board.toml 内容；返回失败条数。"""
    root = nodes.get("/", {})
    want_model = cfg["board"]["model"]
    got = _txt(root.get("model", b""))
    if got != want_model:
        bad("model=%r，board.toml 要求 %r（拿错板的 DTB？）" % (got, want_model))
    else:
        ok("model = %s" % got)

    comp = _txt(root.get("compatible", b""))
    want_c = cfg["board"]["compatible"][0]
    if want_c not in comp:
        bad("compatible=%r 不含 %r" % (comp, want_c))
    else:
        ok("compatible 含 %s" % want_c)

    chosen = nodes.get("/chosen")
    if chosen is None:
        bad("缺 /chosen")
    else:
        if "bootargs" in chosen:
            bad("/chosen 有 bootargs（会盖掉引导器 root=）: %s" % _txt(chosen["bootargs"]))
        else:
            ok("/chosen 无 bootargs")
        if "stdout-path" not in chosen:
            bad("/chosen 缺 stdout-path（串口无输出）")
        else:
            ok("stdout-path = %s" % _txt(chosen["stdout-path"]))

    st = _status(nodes, "/fiq-debugger")
    if st is not None and st != "disabled":
        bad('/fiq-debugger status="%s"（会独占 uart2，ttyS2 消失）' % st)
    else:
        ok("fiq-debugger 未占用 uart2")

    # RK3588 HDMI TX PHY 与 DP PHY 互斥（同一寄存器窗，节点仅 RK3588 存在）
    for _base in ("fed60000", "fed70000"):
        _hdmi = _status(nodes, "/hdmiphy@" + _base)
        _dp = _status(nodes, "/phy@" + _base)
        if _hdmi == "okay" and _dp == "okay":
            bad("@%s: hdmiphy 与 phy 同时 okay（共用寄存器窗，必有一方 EBUSY）" % _base)
    if not any("同时 okay" in f for f in FAILS):
        ok("HDMI TX PHY / DP PHY 无寄存器窗冲突")

    # 网口：<基址>.ethernet 必须 okay
    pmap = cfg.get("network", {}).get("pcie_map", {})
    for dev in cfg["network"]["order"]:
        if dev.endswith(".ethernet"):
            path = "/ethernet@" + dev[:-len(".ethernet")]
            st = _status(nodes, path)
            if st is None:
                bad("口 %s 对应节点 %s 不存在" % (dev, path))
            elif st != "okay":
                bad("口 %s 的 %s status=%s（该口不会出现）" % (dev, path, st))
            else:
                ok("口 %s → %s okay" % (dev, path))
        else:
            node = pmap.get(dev)
            if not node:
                print("  ⚠️  口 %s（PCI BDF）未在 board.toml 声明 pcie_map，跳过节点状态断言" % dev)
                continue
            st = _status(nodes, node)
            if st != "okay":
                bad("口 %s → %s status=%s" % (dev, node, st))
            else:
                ok("口 %s → %s okay" % (dev, node))

    n = len(nodes)
    floor = int(cfg["gates"].get("min_nodes", 1000))
    if n < floor:
        bad("节点数 %d < 下限 %d（dtc 漏了 -@？pinctrl 组会被整段丢掉）" % (n, floor))
    else:
        ok("节点数 %d ≥ %d" % (n, floor))
    return len(FAILS)


def selftest():
    """正例放行、负例逐条精确报红。合成树，不依赖外部文件。"""
    print("[selftest] generic-parity-check")
    base = {
        "/": {"model": b"KICKPI K1\x00", "compatible": b"kickpi,k1\x00rockchip,rk3568\x00"},
        "/chosen": {"stdout-path": b"serial2:1500000n8\x00"},
        "/fiq-debugger": {"status": b"disabled\x00"},
        "/ethernet@fe010000": {"status": b"okay\x00"},
        "/ethernet@fe2a0000": {"status": b"okay\x00"},
    }
    for i in range(1000):
        base["/n%04d" % i] = {}
    cfg = {
        "board": {"model": "KICKPI K1", "compatible": ["kickpi,k1", "rockchip,rk3568"]},
        "network": {"order": ["fe010000.ethernet", "fe2a0000.ethernet"]},
        "gates": {"min_nodes": 1000},
    }
    good = 0
    FAILS.clear()
    verdict(base, cfg)
    if not FAILS:
        good += 1
        print("  ✅ 正例放行")
    else:
        print("  ✗ 正例被误杀：%s" % FAILS)

    cases = [
        ("model 不对（拿错板）", lambda t: t["/"].update(model=b"Other Board\x00"), "model="),
        ("有 bootargs", lambda t: t["/chosen"].update(bootargs=b"root=PARTUUID=1\x00"), "bootargs"),
        ("缺 stdout-path", lambda t: t["/chosen"].pop("stdout-path"), "stdout-path"),
        ("fiq 未关", lambda t: t["/fiq-debugger"].update(status=b"okay\x00"), "fiq-debugger"),
        ("口没 okay", lambda t: t["/ethernet@fe2a0000"].update(status=b"disabled\x00"), "status=disabled"),
        ("节点数骤降", lambda t: [t.pop(k) for k in [k for k in t if k.startswith("/n")]], "节点数"),
        ("HDMI/DP PHY 抢同寄存器窗",
         lambda t: t.update({"/hdmiphy@fed60000": {"status": b"okay\x00"},
                             "/phy@fed60000": {"status": b"okay\x00"}}), "同时 okay"),
    ]
    for name, mut, expect in cases:
        import copy
        tree = copy.deepcopy(base)
        mut(tree)
        FAILS.clear()
        verdict(tree, cfg)
        if any(expect in f for f in FAILS):
            good += 1
            print("  ✅ 负例拦下：%s" % name)
        else:
            print("  ✗ 负例未拦：%s（实际 %s）" % (name, FAILS))
    FAILS.clear()
    print("[selftest] %s（%d/%d）" % ("通过" if good == len(cases) + 1 else "失败",
                                     good, len(cases) + 1))
    return 0 if good == len(cases) + 1 else 1


def load_cfg(bid):
    import tomllib
    p = os.path.join(ROOT, "boards", bid, "board.toml")
    return tomllib.load(open(p, "rb"))


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if len(argv) < 2:
        print(__doc__)
        return 2
    dtb = argv[1]
    bid = os.environ.get("BOARD_ID") or (argv[argv.index("--board") + 1]
                                         if "--board" in argv else "")
    if not bid:
        print("需要 BOARD_ID 环境变量或 --board <id>", file=sys.stderr)
        return 2
    cfg = load_cfg(bid)
    nodes, _, _ = parse_fdt(dtb)
    n = verdict(nodes, cfg)
    if n:
        print("\n[gate] ❌ %s 通用判据未通过（%d 条）" % (bid, n))
        return 1
    print("\n[gate] ✅ %s 通用判据通过" % bid)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
