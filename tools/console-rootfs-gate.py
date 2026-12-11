#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DC_A588 控制台 / 挂根门禁（iNextOS / RK3588 / 6.1 vendor 线）。

用法：
  python3 tools/console-rootfs-gate.py <dtb>        # 对产物 DTB 跑门禁（三条全过才 0）
  python3 tools/console-rootfs-gate.py --selftest   # 判据自身正/负例自测（内存合成 + 真实负例）

为什么要有这道门 —— 2026-11-30 实机事故，两条独立故障叠在一起，现象都像"网络坏了"：

  ① 原厂 DTS 在 /chosen 里硬编码 bootargs：
       bootargs = "... console=ttyFIQ0 ... root=PARTUUID=614e0000-0000 rw rootwait"
     root=PARTUUID=614e0000-0000 是 RK Android SDK 的占位值（Android gpt 的 rootfs 分区
     UUID）；而本仓镜像是 MBR + armbianEnv 的 rootdev=UUID=<每次构建都变>。
     U-Boot 的 fdt fixup **只在 /chosen 没有 bootargs 时**才把环境变量里的 bootargs 写进去，
     所以这行会永久盖掉 boot.scr 拼好的 root= ⇒ 内核拿占位 PARTUUID 挂根 ⇒
       ALERT! PARTUUID=614e0000-0000 does not exist. Dropping to a shell!
     ⇒ 系统从未进 systemd ⇒ 两个网口零流量、192.168.100.1 后台打不开、串口无输出。
     实测就停在这里（HDMI 屏幕 (initramfs) 急救 shell）。

  ② fiq-debugger 仍 status="okay"，而内核 CONFIG_FIQ_DEBUGGER=y（镜像内
     /boot/config-6.1.115-vendor-rk35xx 可核实）⇒ 它按 rockchip,serial-id = <2> 独占
     uart2 并注册成 ttyFIQ0，ttyS2 根本不出现 ⇒ armbianEnv 的 console=ttyS2,1500000
     静默失效 ⇒ 内核接手之后的日志一个字都到不了串口，启动问题无从定位。

判据（三条全过才放行）：
  · /chosen 不得含 bootargs      —— 交给引导器按介质现场生成（主线 rk3588-evb 同款）；
  · /chosen 必须有 stdout-path   —— 且指向 uart2(0xfeb50000) @1500000；
  · /fiq-debugger 不得是 okay    —— 否则 uart2 被 FIQ 通道独占，ttyS2 消失。

口径（勿改回字符串比较）：属性存在性一律走 parse_fdt 的字节解析结果，不用 fdtget。
  · fdtget -t x 输出不带 0x 前缀；-t s 读非字符串属性直接失败（见 board-parity-check.py 文件头）；
  · 另：`fdtget -p` 是"列出节点的属性名"，不是"打印属性值"——本仓踩过一次，
    第三个参数被当成多余实参 → Usage 错误 → set -e 下整步失败（run #32 的 DTB 快验）。
"""

import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD_CHECK = os.path.join(HERE, "lib", "fdtlib.py")


def _load_board_check():
    """复用同一份 FDT 解析器/序列化器，避免第二份实现走样。"""
    spec = importlib.util.spec_from_file_location("_board_parity_check", BOARD_CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_bc = _load_board_check()
parse_fdt, build_dtb = _bc.parse_fdt, _bc.build_dtb

STDOUT_NODE_ADDR = b"feb50000"
STDOUT_BAUD = b"1500000"
# uart2 的基址随 SoC 变：RK3588 是 0xfeb50000，RK3568/RK3566 是 0xfe660000。
# 写死 RK3588 的地址会把三块 RK3568 板全部误杀（6 板同仓后立刻暴露）。
UART2_ADDR_BY_SOC = {
    "rk3588": b"feb50000",
    "rk3588s": b"feb50000",
    "rk3568": b"fe660000",
    "rk3566": b"fe660000",
}


def _uart2_addr(nodes):
    """从根 compatible 推断 SoC，返回该 SoC 的 uart2 基址字节串。"""
    root = nodes.get("/", {})
    comp = _txt(root.get("compatible", b"")).lower()
    for soc, addr in UART2_ADDR_BY_SOC.items():
        if soc in comp:
            return addr
    return STDOUT_NODE_ADDR


def _txt(val):
    return val.rstrip(b"\x00").decode("utf-8", "replace")


def _resolve_stdout(nodes, spt):
    """把 stdout-path 解析成 (节点路径, 波特率段)。

    两种写法都必须认：
      /serial@feb50000:1500000n8       直接写节点路径（dc-a588 / RK 公版写法）
      serial2:1500000n8                写 aliases 名（ai-733 / 多数 vendor 树写法）
    只认前者会误杀后者 —— 多板同仓后必然踩到。
    """
    node_part, _, tail = spt.partition(":")
    if node_part.startswith("/"):
        return node_part, tail
    aliases = nodes.get("/aliases", {})
    tgt = aliases.get(node_part)
    if tgt is not None:
        return _txt(tgt), tail
    return node_part, tail


def verdict(nodes):
    """返回失败原因列表；空列表 = 放行。"""
    fails = []

    chosen = nodes.get("/chosen")
    if chosen is None:
        fails.append("根下没有 /chosen 节点")
    else:
        if "bootargs" in chosen:
            fails.append("/chosen 仍有 bootargs（会盖掉 boot.scr 的 root=UUID=）: %s"
                         % _txt(chosen["bootargs"]))
        sp = chosen.get("stdout-path")
        if sp is None:
            fails.append("/chosen 缺 stdout-path")
        else:
            spt = _txt(sp)
            node, baud = _resolve_stdout(nodes, spt)
            want_addr = _uart2_addr(nodes)
            if want_addr.decode() not in node:
                fails.append("/chosen/stdout-path 没指向 uart2(0x%s): %s（解析为 %s）"
                             % (want_addr.decode(), spt, node))
            elif STDOUT_BAUD.decode() not in baud:
                fails.append("/chosen/stdout-path 波特率不是 1500000: %s" % spt)

    fiq = nodes.get("/fiq-debugger")
    if fiq is not None:
        # 无 status 属性 = 使能（DeviceTree 语义），同样要拦
        st = _txt(fiq.get("status", b"okay"))
        if st != "disabled":
            fails.append('/fiq-debugger status="%s"，未 disabled —— 会独占 uart2、'
                         'ttyS2 不出现，console=ttyS2 静默失效' % st)
    return fails


def check(path):
    nodes, _ph, _off = parse_fdt(path)
    return verdict(nodes)


def _report(title, fails, want_pass):
    ok = (not fails) if want_pass else bool(fails)
    print("  %s %s" % ("✅" if ok else "❌", title))
    for f in fails:
        print("       · %s" % f)
    return ok


def selftest():
    """三例：内存合成正例、内存合成负例、仓库内真实负例（定昌出厂 DTB）。

    真实负例就是这次事故的原件 —— 判据若拦不住它，等于没在干活。
    """
    print("[selftest] console-rootfs-gate")
    ok = True

    pos_tree = {
        "/": {"compatible": b"rockchip,rk3588\x00"},
        "/chosen": {"stdout-path": b"/serial@feb50000:1500000n8\x00"},
        "/fiq-debugger": {"status": b"disabled\x00"},
    }
    # RK3568 的 uart2 在 0xfe660000：同一道门必须按 SoC 判，不能写死 RK3588 地址
    pos3568 = {
        "/": {"compatible": b"rockchip,rk3568\x00"},
        "/aliases": {"serial2": b"/serial@fe660000\x00"},
        "/chosen": {"stdout-path": b"serial2:1500000n8\x00"},
        "/fiq-debugger": {"status": b"disabled\x00"},
    }
    neg_tree = {
        "/": {},
        "/chosen": {"bootargs": b"console=ttyFIQ0 root=PARTUUID=614e0000-0000 rw rootwait\x00"},
        "/fiq-debugger": {"status": b"okay\x00"},
    }

    tmp = []
    try:
        for name, tree in (("pos", pos_tree), ("pos3568", pos3568), ("neg", neg_tree)):
            fd, p = tempfile.mkstemp(suffix=".dtb")
            with os.fdopen(fd, "wb") as f:
                f.write(build_dtb(tree))
            tmp.append(p)
            fails = check(p)
            if name == "pos":
                ok &= _report("正例（RK3588：stdout-path + fiq disabled）应放行", fails, True)
            elif name == "pos3568":
                ok &= _report("正例（RK3568：uart2=0xfe660000，aliases 写法）应放行", fails, True)
            else:
                ok &= _report("负例（原厂形态：bootargs 写死 PARTUUID + fiq okay）应拦下",
                              fails, False)
    finally:
        for p in tmp:
            try:
                os.unlink(p)
            except OSError:
                pass

    # 正例 B：aliases 写法（serial2 = &uart2）—— ai-733 等 vendor 树就是这么写的，
    # 只认 "/serial@..." 会把整块板误杀。
    alias_tree = {
        "/": {},
        "/aliases": {"serial2": b"/serial@feb50000\x00"},
        "/chosen": {"stdout-path": b"serial2:1500000n8\x00"},
        "/fiq-debugger": {"status": b"disabled\x00"},
    }
    fd, p = tempfile.mkstemp(suffix=".dtb")
    with os.fdopen(fd, "wb") as f:
        f.write(build_dtb(alias_tree))
    tmp.append(p)
    ok &= _report("正例（aliases 写法 serial2:1500000n8）应放行", check(p), True)

    # 真实负例：仓库内某板的取证基线件（含原厂 bootargs / fiq okay 的那份）
    factory = None
    for cand in (
        os.path.join(HERE, "..", "boards", "dc-a588", "truth", "rk3588-dc-a588.dtb"),
        os.path.join(HERE, "..", "factory", "rk3588-dc-a588.dtb"),
    ):
        if os.path.exists(cand):
            factory = cand
            break
    if factory:
        ok &= _report("负例（真实字节：%s）应拦下" % os.path.basename(factory),
                      check(factory), False)
    else:
        print("  ⚠️  跳过真实负例：找不到定昌出厂 DTB")

    print("[selftest] %s" % ("通过" if ok else "失败"))
    return 0 if ok else 1


def main(argv):
    if "--selftest" in argv[1:]:
        return selftest()
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__)
        return 2
    fails = check(argv[1])
    if fails:
        print("[gate] ❌ 控制台/挂根门禁未通过（%d 条）" % len(fails))
        for f in fails:
            print("  · %s" % f)
        print("\n处置：/chosen 只留 stdout-path，bootargs 交给引导器；fiq-debugger 置 "
              "status = \"disabled\"。依据见本文件文件头与 README §10.10。")
        return 1
    print("[gate] ✅ 通过：/chosen 无 bootargs、stdout-path 指向 uart2@1500000、"
          "fiq-debugger 未占用 uart2")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
