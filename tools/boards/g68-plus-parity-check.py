#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NSY G68 AX3000 Router DTB 板级自证（iNextOS / RK3568 / vendor 6.1）。

用法：
  python3 tools/boards/g68-plus-parity-check.py <dtb>        # 对产物 DTB 跑全部断言
  python3 tools/boards/g68-plus-parity-check.py --selftest   # 判据自身正/负例自测

════════════════════════════════════════════════════════════════════════════
判据唯一依据：原厂固件设备树（固件提取真值）
════════════════════════════════════════════════════════════════════════════
  NSY-G68.img @0x300800 的 dtb（114007 B / 734 节点）→ dtc 反编译 5193 行
  → boards/g68-plus/truth/rk3568-nsy-g68-plus.dts.factory-spi

  来源判定（不是靠 model 字符串，model 沿用 EVB1 是 Rockchip SDK 习惯）：
    · 全 SPI 6 份 FDT 中唯一 733+ 节点的完整 SoC 树；
    · compatible 含 mt7916（本机 WiFi 型号）；
    · 含 RTL8367S 交换芯片（本仓按 6.1 DSA 走 mdio0/switch@29 realtek,rtl8365mb）—— EVB1 硬件上根本没有这颗芯片。
  ⇒ 它是 ODM 在 EVB1 基础件上为 G68 改出来的产线件，即本板硬件真值。

════════════════════════════════════════════════════════════════════════════
路径口径：一律用【地址路径】（/ethernet@fe2a0000），不用 label
════════════════════════════════════════════════════════════════════════════
  原厂 dtb 由 dtc 反编译/重编产生，不含 /__symbols__，label（&gmac0）不存在。
  旧版判据按 label 语义写（/gmac0 /uart2 /sdhci），在本板上会整片假红
  ——「节点 /gmac0 不存在」曾掩盖了真正的拓扑错误。地址是硬件事实，label 只是别名。

════════════════════════════════════════════════════════════════════════════
本板关键硬件事实（全部摘自真值，勿凭记忆改）
════════════════════════════════════════════════════════════════════════════
  网口（面板 5 口全挂在 RTL8367S 上；gmac1 实机无 PHY，必须 disabled — 2026-12-14 实锤）：
    · gmac0 = ethernet@fe2a0000 → RGMII → FIXED-LINK → RTL8367S 交换芯片
              管理通道走自己的 mdio 子节点，RTL8367S 挂在这条总线上
              reset = gpio1 PB0 ACTIVE_LOW，tx_delay 0x3c / rx_delay 0x2f
              DSA 从口 lan1-4/wan 即面板 5 口；gmac0 是 conduit（eth0）不上面板。
    · gmac1 = ethernet@fe010000 → 原厂模板写 RGMII + 真 PHY，但本板 phy_id=0x0000ffff
              （mdio 地址 0 无人应答，无 PHY）⇒ DMA 软复位永远失败、eth1 永远 DOWN、
              roceos 还会把死口塞进 br-lan1。故本板 status="disabled"，且无 ethernet1 alias。
              原厂那套 phy-handle/tx_delay/rx_delay 只是未适配的模板位，不可照抄。
  WiFi：MT7916 走 PCIe 标准枚举。wireless-wlan 是 EVB1 给 AP6398S(SDIO) 留的模板，
        原厂 status="disabled" 且带 wifi_chip_type="ap6398s" —— 保持原样，不许启用。
        GPIO3_PD5 是 sdio-pwrseq 的复位脚，与 MT7916 无关。
  PCIe 三个控制器 bus-range 必须错开（0x00-0x0f / 0x10-0x1f / 0x20-0x2f）：
        写重叠会得到 "pci_bus 0000:01: can not insert [bus 01-ff] under [bus 00-0f]"。
        只有 3.0 的两个控制器带 rockchip,bifurcation；2.0 的 pcie2x1 没有。
  SD 卡槽(sdmmc0=fe2b0000)原厂 okay、本板保留；SDIO 通道(sdmmc2=fe000000)原厂模板写 okay，
        但本板 WiFi 走 PCIe、该通道无卡且 DTS 无 sdmmc2m0_* pinctrl 组
        （实机刷 "No normal/idle pinctrl state" 20+ 行/次）⇒ 本板 status="disabled"。
        第二路 USB2 PHY(fe8b0000) 也是 okay；i2c1 也是 okay。
  LED：两颗独立灯 —— 电源灯 led-power=gpio0 PC4(pin20)+default-state=on+pinctrl led-power-en
       （飞牛 6.18 同板 DTS 真值，实机 2026-12-14 逐脚验证 PC4 才是靠近 DC 的可控灯），
       工作灯 work=gpio0 PC0(pin16)+heartbeat（原厂 4.19 DTB）。PC0 拉高/拉低不影响电源灯。
  PMIC：rk809 @ i2c@fdd40000，system-power-controller。

判据绑语义不绑字面量：phandle 解析成节点路径再比、数值按 cell 比、多串 compatible 拆开比。
自测：正例全绿 + 每条判据存在一处篡改能精确报红（负例有效）。
"""
import struct
import sys

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


# ---------------------------------------------------------------- FDT 解析
def parse_fdt(path):
    """返回 (nodes, phandles, offsets, symbols)。"""
    with open(path, "rb") as f:
        d = f.read()
    if len(d) < 40:
        raise ValueError("文件太短，不是 DTB")
    (magic, totalsize, off_struct, off_strings, off_rsv,
     version, last_comp, boot_cpu, size_strings, size_struct) = struct.unpack(">10I", d[:40])
    if magic != FDT_MAGIC:
        raise ValueError("魔数不是 DTB（0x%08x）" % magic)
    if off_struct + size_struct > len(d) or off_strings + size_strings > len(d):
        raise ValueError("DTB 头里的结构块/字符串块越界（文件被截断？）")

    nodes, stack, offsets, p = {}, [], {}, off_struct
    while True:
        if p + 4 > len(d):
            raise ValueError("结构块意外结束（缺 FDT_END）")
        tok = struct.unpack(">I", d[p:p + 4])[0]
        p += 4
        if tok == FDT_BEGIN_NODE:
            end = d.index(b"\x00", p)
            name = d[p:end].decode("utf-8", "replace")
            p = (end + 4) & ~3
            cur = "/" if not stack else stack[-1].rstrip("/") + "/" + name
            stack.append(cur)
            nodes[cur] = {}
        elif tok == FDT_END_NODE:
            if not stack:
                raise ValueError("END_NODE 多于 BEGIN_NODE")
            stack.pop()
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack(">II", d[p:p + 8])
            p += 8
            val = d[p:p + ln]
            nend = d.index(b"\x00", off_strings + nameoff)
            nm = d[off_strings + nameoff:nend].decode()
            nodes[stack[-1]][nm] = val
            offsets[(stack[-1], nm)] = p
            p = (p + ln + 3) & ~3
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
        else:
            raise ValueError("未知 token %d @ %d" % (tok, p - 4))

    phandles = {}
    for pth, props in nodes.items():
        for key in ("phandle", "linux,phandle"):
            if key in props:
                phandles[struct.unpack(">I", props[key][:4])[0]] = pth
    symbols = {}
    for label, val in nodes.get("/__symbols__", {}).items():
        symbols[label] = as_str(val)
    return nodes, phandles, offsets, symbols


def cells(val):
    return [struct.unpack(">I", val[i:i + 4])[0] for i in range(0, len(val) // 4 * 4, 4)]


def as_str(val):
    return val.split(b"\x00")[0].decode("utf-8", "replace")


def hx(n):
    return "0x%x" % n


# ---------------------------------------------------------------- 最小 DTB 序列化（自测用）
def build_dtb(tree):
    strings, stroff = bytearray(), {}
    struct_items = bytearray()

    def add_str(s):
        if s not in stroff:
            stroff[s] = len(strings)
            strings.extend(s.encode() + b"\x00")
        return stroff[s]

    def pad4(buf):
        return buf + b"\x00" * ((4 - len(buf) % 4) % 4)

    root_props, root_children = {}, {}
    for path in tree:
        if path == "/":
            root_props = tree[path]
            continue
        parts = [p for p in path.strip("/").split("/") if p]
        cur = root_children
        for i, part in enumerate(parts):
            if part not in cur:
                cur[part] = ({}, {})
            node = cur[part]
            if i == len(parts) - 1:
                node[0].update(tree[path])
            cur = node[1]

    def emit(children, props):
        buf = bytearray()
        for pname in sorted(props):
            val = props[pname]
            buf += struct.pack(">III", FDT_PROP, len(val), add_str(pname)) + pad4(val)
        for name in sorted(children):
            cprops, cchildren = children[name]
            buf += struct.pack(">I", FDT_BEGIN_NODE) + pad4(name.encode() + b"\x00")
            buf += emit(cchildren, cprops)
            buf += struct.pack(">I", FDT_END_NODE)
        return bytes(buf)

    struct_items += struct.pack(">I", FDT_BEGIN_NODE) + b"\x00"
    struct_items += b"\x00" * ((4 - len(struct_items) % 4) % 4)
    struct_items += emit(root_children, root_props)
    struct_items += struct.pack(">I", FDT_END_NODE)
    struct_items += struct.pack(">I", FDT_END)

    total = 40 + len(struct_items) + len(strings)
    hdr = struct.pack(">10I", FDT_MAGIC, total, 40, 40 + len(struct_items), 0,
                      17, 16, 0, len(strings), len(struct_items))
    return hdr + bytes(struct_items) + bytes(strings)


def _p32(*v):
    return b"".join(struct.pack(">I", x) for x in v)


def _s(x):
    return x.encode() + b"\x00"


# ---------------------------------------------------------------- 判据工厂
def r_status(path, want="okay"):
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n[path].get("status")
        if v is None:
            return "缺 status 属性（应为 %r）" % want
        got = as_str(v)
        return None if got == want else "status=%r，期望 %r" % (got, want)
    return rule


def r_cells(path, prop, want, why=""):
    def rule(n, ph):
        v = n.get(path, {}).get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        c = cells(v)
        if not c:
            return "%s %s 为空" % (path, prop)
        return None if c[0] == want else "%s %s=%s，期望 %s%s" % (
            path, prop, hx(c[0]), hx(want), ("（%s）" % why) if why else "")
    return rule


def r_cells_all(path, prop, want, why=""):
    def rule(n, ph):
        v = n.get(path, {}).get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        got = [hx(x) for x in cells(v)]
        exp = [hx(x) for x in want]
        return None if got == exp else "%s %s=%s，期望 %s%s" % (
            path, prop, got, exp, ("（%s）" % why) if why else "")
    return rule


def r_str(path, prop, want):
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n[path].get(prop)
        if v is None:
            return "%s 缺属性 %s（该节点有: %s）" % (
                path, prop, ", ".join(sorted(n[path])[:8]))
        got = as_str(v)
        return None if got == want else "%s %s=%r，期望 %r" % (path, prop, got, want)
    return rule


def r_strs(path, prop, want):
    """多串属性（\\0 分隔）**全列表**相等。r_str 只看首串，管不了 reg-names。"""
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n[path].get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        got = [x.decode("utf-8", "replace") for x in v.split(b"\x00") if x]
        return None if got == want else "%s %s=%s，期望 %s" % (path, prop, got, want)
    return rule


def r_gpio(path, prop, bank, pin, flags):
    def rule(n, ph):
        v = n.get(path, {}).get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        c = cells(v)
        if len(c) < 3:
            return "%s %s 只有 %d 个 cell（应为 <phandle pin flags>）" % (path, prop, len(c))
        target = ph.get(c[0])
        if target != bank:
            return "%s %s 第1格 phandle %s 指向 %r，期望 %s" % (
                path, prop, hx(c[0]), target, bank)
        if c[1] != pin:
            return "%s %s 引脚 cell=%s，期望 %s" % (path, prop, hx(c[1]), hx(pin))
        if c[2] != flags:
            return "%s %s flags cell=%s，期望 %s" % (path, prop, hx(c[2]), hx(flags))
        return None
    return rule


def r_ph(path, prop, target, why=""):
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n.get(path, {}).get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        c = cells(v)
        if not c:
            return "%s %s 为空" % (path, prop)
        got = ph.get(c[0])
        return None if got == target else "%s %s 指向 %r，期望 %s%s" % (
            path, prop, got, target, ("（%s）" % why) if why else "")
    return rule


def r_has(path, prop, why=""):
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        return None if prop in n[path] else "%s 缺 %s%s" % (
            path, prop, ("（%s）" % why) if why else "")
    return rule


def r_not_has(path, prop, why=""):
    def rule(n, ph):
        return None if prop not in n.get(path, {}) else "%s 仍带 %s%s" % (
            path, prop, ("（%s）" % why) if why else "")
    return rule


def r_str_any(path, prop, want, why=""):
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n[path].get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        got = [x.decode("utf-8", "replace") for x in v.split(b"\x00") if x]
        return None if want in got else "%s %s=%s，不含 %r%s" % (
            path, prop, got, want, ("（%s）" % why) if why else "")
    return rule


def r_off(path, why=""):
    def rule(n, ph):
        if path not in n:
            return None
        v = n[path].get("status")
        if v is None:
            return "%s 存在且无 status（默认 okay）%s" % (
                path, ("（%s）" % why) if why else "")
        got = as_str(v)
        return None if got == "disabled" else "%s status=%r，期望 disabled%s" % (
            path, got, ("（%s）" % why) if why else "")
    return rule


def r_absent(path, why=""):
    def rule(n, ph):
        return None if path not in n else "节点 %s 存在%s" % (
            path, ("（%s）" % why) if why else "")
    return rule


# ============================================================================
# 硬件事实常量（全部来自原厂真值，见文件头）
# ============================================================================
GMAC0 = "/ethernet@fe2a0000"
GMAC1 = "/ethernet@fe010000"
MDIO0 = GMAC0 + "/mdio"
MDIO1_PHY0 = GMAC1 + "/mdio/phy@0"

# GPIO bank 路径：原厂（vendor 6.1 BSP）把 bank 挂在 /pinctrl/ 下，且带 bank 号。
# 旧判据写 /pinctrl/gpio@fdd60000（无 bank 号）→ 每条 gpio 判据都假红。
GPIO0 = "/pinctrl/gpio@fdd60000"
GPIO1 = "/pinctrl/gpio@fe740000"
GPIO2 = "/pinctrl/gpio@fe750000"
GPIO3 = "/pinctrl/gpio@fe760000"
GPIO4 = "/pinctrl/gpio@fe770000"

# 全局引脚号（include/dt-bindings/pinctrl/rockchip.h）：PA0=0 PB0=8 PC0=16 PD0=24
PA5, PA6 = 5, 6
PB0, PB1 = 8, 9
PC0, PC1, PC3, PC4, PC6 = 16, 17, 19, 20, 22
PD4, PD5 = 28, 29

AH, AL = 0, 1        # GPIO_ACTIVE_HIGH / LOW

V3V3 = "/vcc3v3-sys"
V5SYS = "/vcc5v0-sys"
V5USB = "/vcc5v0-usb"
V5HOST = "/vcc5v0-host-regulator"
V5OTG = "/vcc5v0-otg-regulator"
VPCIE = "/vcc3v3-pcie"

GROUPS = []

# ── ① 根节点身份（iNextOS 胶水层：这 6 条是本仓唯一允许偏离原厂的地方）──
GROUPS.append(("根节点身份", [
    ("model = NSY-G68 AX3000 Router",
     r_str("/", "model", "NSY-G68 AX3000 Router")),
    ("compatible 含 nsy,g68-plus", r_str_any("/", "compatible", "nsy,g68-plus")),
    ("compatible 含 rockchip,rk3568",
     r_str_any("/", "compatible", "rockchip,rk3568")),
    ("compatible 保留原厂 EVB1 串（硬件真值可溯源）",
     r_str_any("/", "compatible",
               "rockchip,rk3568-evb1-ddr4-v10-linux-mt7916-spi-nor")),
    ("eth_order 只列 gmac0（gmac1 无 PHY 已 disabled，多写会枚举出死口 eth1）",
     r_str("/", "eth_order", "fe2a0000.ethernet")),
    ("无 ethernet1 alias（gmac1 disabled，alias 会让它被多算一个口）",
     r_not_has("/aliases", "ethernet1")),
    ("chosen 无 bootargs（否则盖掉 boot.scr 的 root=UUID）",
     r_not_has("/chosen", "bootargs")),
    ("chosen.stdout-path 指向 uart2@1500000",
     r_str("/chosen", "stdout-path", "/serial@fe660000:1500000n8")),
]))

# ── ② 调试串口（fiq 让出 uart2，ttyS2 才存在）──
GROUPS.append(("调试串口", [
    ("fiq-debugger disabled（否则独占 uart2，ttyS2 消失）",
     r_status("/fiq-debugger", "disabled")),
    ("serial@fe660000 okay（iNextOS 串口控制台）",
     r_status("/serial@fe660000", "okay")),
]))

# ── ③ 电源轨 ───────────────────────────────────────────────────
GROUPS.append(("电源轨", [
    ("dc-12v always-on", r_has("/dc-12v", "regulator-always-on")),
    ("vcc3v3-sys always-on", r_has(V3V3, "regulator-always-on")),
    ("vcc5v0-sys always-on", r_has(V5SYS, "regulator-always-on")),
    ("vcc5v0-usb always-on", r_has(V5USB, "regulator-always-on")),
    ("vcc5v0-host always-on", r_has(V5HOST, "regulator-always-on")),
    ("vcc5v0-host 使能脚 GPIO0 PA6 ACTIVE_HIGH",
     r_gpio(V5HOST, "gpio", GPIO0, PA6, AH)),
    # 原厂 OTG 轨【不】常开：它是按需供电，旧判据要求 always-on 是错的。
    ("vcc5v0-otg 不常开（原厂按需供电，勿加 regulator-always-on）",
     r_not_has(V5OTG, "regulator-always-on")),
    ("vcc5v0-otg 使能脚 GPIO0 PA5 ACTIVE_HIGH",
     r_gpio(V5OTG, "gpio", GPIO0, PA5, AH)),
    ("vcc3v3-pcie always-on（NVMe/WiFi 共用）",
     r_has(VPCIE, "regulator-always-on")),
    ("vcc3v3-pcie 使能脚 GPIO0 PD4 ACTIVE_HIGH",
     r_gpio(VPCIE, "gpio", GPIO0, PD4, AH)),
    ("vdd-cpu 为 pwm-regulator（不是 PMIC DCDC 直供）",
     r_str("/vdd-cpu", "compatible", "pwm-regulator")),
]))

# ── ④ 双网口 + RTL8367S（本板最容易写错的一组）────────────────
GROUPS.append(("网口 gmac0 (LAN 侧)", [
    ("gmac0 okay", r_status(GMAC0, "okay")),
    ("gmac0 phy-mode=rgmii", r_str(GMAC0, "phy-mode", "rgmii")),
    ("gmac0 clock_in_out=output", r_str(GMAC0, "clock_in_out", "output")),
    ("gmac0 走 FIXED-LINK（直连交换芯片，无独立 PHY）",
     r_has(GMAC0 + "/fixed-link", "speed")),
    ("gmac0 无 phy-handle（有它会去找不存在的 PHY）",
     r_not_has(GMAC0, "phy-handle")),
    ("gmac0 复位脚 GPIO1 PB0 ACTIVE_LOW",
     r_gpio(GMAC0, "snps,reset-gpio", GPIO1, PB0, AL)),
    ("gmac0 tx_delay=0x3c", r_cells(GMAC0, "tx_delay", 0x3c)),
    ("gmac0 rx_delay=0x2f", r_cells(GMAC0, "rx_delay", 0x2f)),
    ("gmac0 mdio 子节点存在（RTL8367S 挂这条总线）",
     r_has(MDIO0, "compatible")),
]))

GROUPS.append(("网口 gmac1 (WAN 侧)", [
    # 本板实锤（2026-12-14）：gmac1 无 PHY（phy_id=0xffff），保留 okay 会刷
    # "Failed to reset the dma" 且多一个永远 DOWN 的 eth1。必须 disabled，
    # 原厂那套 RGMII+真 PHY 的模板属性一律不得残留（残留也起不来，只是噪音）。
    ("gmac1 disabled（本板无 PHY，phy_id=0xffff）", r_off(GMAC1)),
    ("gmac1 无 phy-handle 残留",
     r_not_has(GMAC1, "phy-handle")),
    ("gmac1 无 rockchip,xpcs 残留",
     r_not_has(GMAC1, "rockchip,xpcs")),
]))

# 交换芯片 RTL8367S：6.1 vendor 树无 realtek,rtl8367s 驱动（realtek-smi/mdio.c
# 的 of_match 只认 rtl8366rb/rtl8365mb；realtek.yaml binding 明列 RTL8367S 归 rtl8365mb）。
# 故按 6.1 binding 示例 + 飞牛 6.18 同板结构走标准 DSA switch@29：
# 5 用户口(lan1-4/wan)各带 PHY + port@7 CPU 口接 gmac0 → Linux 识别 5 口、可配 VLAN。
SW = MDIO0 + "/switch@29"
GROUPS.append(("交换芯片 RTL8367S (DSA 五口)", [
    ("switch@29 compatible=realtek,rtl8365mb（6.1 覆盖 RTL8367S，原厂私有 rtl8367s 在 6.1 无驱动）",
     r_str(SW, "compatible", "realtek,rtl8365mb")),
    ("switch@29 reg=<29>（挂 gmac0 mdio 的地址）",
     r_cells(SW, "reg", 29)),
    ("port@0 label=lan1", r_str(SW + "/ports/port@0", "label", "lan1")),
    ("port@1 label=lan2", r_str(SW + "/ports/port@1", "label", "lan2")),
    ("port@2 label=lan3", r_str(SW + "/ports/port@2", "label", "lan3")),
    ("port@3 label=lan4", r_str(SW + "/ports/port@3", "label", "lan4")),
    ("port@4 label=wan", r_str(SW + "/ports/port@4", "label", "wan")),
    ("port@7 CPU 口 ethernet 指回 gmac0（DSA master）",
     r_ph(SW + "/ports/port@7", "ethernet", GMAC0)),
    ("port@7 phy-mode=rgmii",
     r_str(SW + "/ports/port@7", "phy-mode", "rgmii")),
    ("port@7 fixed-link speed=1000",
     r_cells(SW + "/ports/port@7/fixed-link", "speed", 1000)),
    ("port@0 phy-handle 指向 switch 内 mdio 的 PHY",
     r_ph(SW + "/ports/port@0", "phy-handle", SW + "/mdio/ethernet-phy@0")),
    ("port@4 phy-handle 指向 switch 内 mdio 的 PHY",
     r_ph(SW + "/ports/port@4", "phy-handle", SW + "/mdio/ethernet-phy@4")),
]))

# ── ⑤ PCIe（bus-range 错开是防 "can not insert bus" 的关键）──────
# 另外三组 reg/reg-names 判据是本轮新增的**实测证据**：原厂件用 Rockchip 4.19
# 私有约定 reg-names="pcie-dbi","pcie-apb" 两段；mainline 6.1 的 dw-rockchip 要
# "dbi","apb","config" 三段，缺 config 直接报
#   "Missing *config* reg space" → "failed to initialize host" → probe 失败，
#   随后 rk_pcie_remove+0x98 解引用未初始化指针 → NULL deref Oops（三控制器各一次）。
# config 段取值照本板官方 iNextOS/fnOS 设备树（rk3568-nsy-g68-plus.dtb）。
GROUPS.append(("PCIe 控制器", [
    ("pcie3-phy@fe8c0000 okay", r_status("/phy@fe8c0000", "okay")),
    ("pcie3-phy data-lanes=<1 2>",
     r_cells_all("/phy@fe8c0000", "data-lanes", [1, 2])),

    ("pcie@fe260000 (2.0 x1) okay", r_status("/pcie@fe260000", "okay")),
    ("pcie@fe260000 bus-range=0x00-0x0f",
     r_cells_all("/pcie@fe260000", "bus-range", [0x00, 0x0f])),
    ("pcie@fe260000 无 bifurcation（只有 3.0 控制器才拆）",
     r_not_has("/pcie@fe260000", "rockchip,bifurcation")),
    ("pcie@fe260000 复位脚 GPIO3 PC1 ACTIVE_HIGH",
     r_gpio("/pcie@fe260000", "reset-gpios", GPIO3, PC1, AH)),
    ("pcie@fe260000 reg-names 三段 dbi/apb/config（4.19 两段名会让 6.1 报 Missing *config*）",
     r_strs("/pcie@fe260000", "reg-names", ["pcie-dbi", "pcie-apb", "config"])),
    ("pcie@fe260000 reg 含 config 段 @0xf4000000/0x100000（原厂缺这段）",
     r_cells_all("/pcie@fe260000", "reg",
                 [0x03, 0xc0000000, 0x00, 0x400000,
                  0x00, 0xfe260000, 0x00, 0x10000,
                  0x00, 0xf4000000, 0x00, 0x100000])),

    ("pcie@fe270000 (3.0 x1) okay", r_status("/pcie@fe270000", "okay")),
    ("pcie@fe270000 bus-range=0x10-0x1f（必须与 fe260000 错开）",
     r_cells_all("/pcie@fe270000", "bus-range", [0x10, 0x1f])),
    ("pcie@fe270000 bifurcation", r_has("/pcie@fe270000", "rockchip,bifurcation")),
    ("pcie@fe270000 复位脚 GPIO0 PC3 ACTIVE_HIGH",
     r_gpio("/pcie@fe270000", "reset-gpios", GPIO0, PC3, AH)),
    ("pcie@fe270000 reg-names 三段 dbi/apb/config",
     r_strs("/pcie@fe270000", "reg-names", ["pcie-dbi", "pcie-apb", "config"])),
    ("pcie@fe270000 reg 含 config 段 @0xf2000000/0x100000",
     r_cells_all("/pcie@fe270000", "reg",
                 [0x03, 0xc0400000, 0x00, 0x400000,
                  0x00, 0xfe270000, 0x00, 0x10000,
                  0x00, 0xf2000000, 0x00, 0x100000])),

    ("pcie@fe280000 (3.0 x1) okay", r_status("/pcie@fe280000", "okay")),
    ("pcie@fe280000 bus-range=0x20-0x2f（必须与上两个错开）",
     r_cells_all("/pcie@fe280000", "bus-range", [0x20, 0x2f])),
    ("pcie@fe280000 bifurcation", r_has("/pcie@fe280000", "rockchip,bifurcation")),
    ("pcie@fe280000 复位脚 GPIO0 PC6 ACTIVE_HIGH",
     r_gpio("/pcie@fe280000", "reset-gpios", GPIO0, PC6, AH)),
    ("pcie@fe280000 reg-names 三段 dbi/apb/config",
     r_strs("/pcie@fe280000", "reg-names", ["pcie-dbi", "pcie-apb", "config"])),
    ("pcie@fe280000 reg 含 config 段 @0xf0000000/0x100000",
     r_cells_all("/pcie@fe280000", "reg",
                 [0x03, 0xc0800000, 0x00, 0x400000,
                  0x00, 0xfe280000, 0x00, 0x10000,
                  0x00, 0xf0000000, 0x00, 0x100000])),
]))

# ── ⑥ USB（本板两路 USB2 PHY 都启用）──────────────────────────
GROUPS.append(("USB", [
    ("usbdrd okay", r_status("/usbdrd", "okay")),
    ("usbdrd/dwc3@fcc00000 okay", r_status("/usbdrd/usb@fcc00000", "okay")),
    ("usbdrd/dwc3@fcc00000 dr_mode=host",
     r_str("/usbdrd/usb@fcc00000", "dr_mode", "host")),
    ("usbhost okay", r_status("/usbhost", "okay")),
    ("usbhost/dwc3@fd000000 okay", r_status("/usbhost/usb@fd000000", "okay")),
    ("usbhost/dwc3@fd000000 dr_mode=host",
     r_str("/usbhost/usb@fd000000", "dr_mode", "host")),
    ("usb2-phy@fe8a0000 okay", r_status("/usb2-phy@fe8a0000", "okay")),
    ("usb2-phy@fe8b0000 okay（第二路 PHY，原厂启用，勿关）",
     r_status("/usb2-phy@fe8b0000", "okay")),
    ("usb@fd800000 (EHCI) okay", r_status("/usb@fd800000", "okay")),
]))

# ── ⑦ 存储 ─────────────────────────────────────────────────────
GROUPS.append(("存储", [
    ("eMMC sdhci@fe310000 okay", r_status("/mmc@fe310000", "okay")),
    ("eMMC bus-width=8", r_cells("/mmc@fe310000", "bus-width", 8)),
    ("eMMC supports-emmc", r_has("/mmc@fe310000", "supports-emmc")),
    ("eMMC mmc-hs200-1_8v", r_has("/mmc@fe310000", "mmc-hs200-1_8v")),
    ("eMMC non-removable", r_has("/mmc@fe310000", "non-removable")),
    ("SD 卡槽 dwmmc@fe2b0000 okay（原厂启用，勿关）",
     r_status("/mmc@fe2b0000", "okay")),
    ("SDIO 通道 dwmmc@fe000000 disabled（本板 WiFi 走 PCIe，无 SDIO 卡且缺 pinctrl）",
     r_off("/mmc@fe000000")),
    ("dwmmc@fe2c0000 disabled（无卡槽）", r_off("/mmc@fe2c0000")),
    ("SPI NOR spi@fe300000 okay", r_status("/spi@fe300000", "okay")),
    ("NAND 控制器 nandc@fe330000 disabled",
     r_off("/nandc@fe330000")),
]))

# ── ⑧ 加速器（vendor 6.1 全开）────────────────────────────────
GROUPS.append(("加速器", [
    ("GPU gpu@fde60000 okay", r_status("/gpu@fde60000", "okay")),
    ("NPU npu@fde40000 okay", r_status("/npu@fde40000", "okay")),
    ("NPU IOMMU iommu@fde4b000 okay", r_status("/iommu@fde4b000", "okay")),
    ("NPU 总线 bus-npu okay", r_status("/bus-npu", "okay")),
    ("vdpu@fdea0400 okay", r_status("/vdpu@fdea0400", "okay")),
    ("vepu@fdee0000 okay", r_status("/vepu@fdee0000", "okay")),
    ("rkvdec@fdf80200 okay", r_status("/rkvdec@fdf80200", "okay")),
    ("rkvenc@fdf40000 okay", r_status("/rkvenc@fdf40000", "okay")),
    ("rk_rga@fdeb0000 okay", r_status("/rk_rga@fdeb0000", "okay")),
    ("mpp-srv okay（/dev/mpp_service）", r_status("/mpp-srv", "okay")),
    ("rng@fe388000 okay", r_status("/rng@fe388000", "okay")),
]))

# ── ⑨ WiFi / LED / PMIC ────────────────────────────────────────
GROUPS.append(("WiFi (MT7916 走 PCIe)", [
    # 原厂把 EVB1 的 AP6398S(SDIO) 模板留着并禁用了。启用它会去抢 SDIO 总线。
    ("wireless-wlan disabled（EVB1 的 AP6398S 模板，MT7916 不走它）",
     r_status("/wireless-wlan", "disabled")),
    ("wireless-wlan wifi_chip_type=ap6398s（原厂遗留值，保持原样）",
     r_str("/wireless-wlan", "wifi_chip_type", "ap6398s")),
    ("wireless-wlan 无 keep_wifi_power_on（旧判据凭空加的）",
     r_not_has("/wireless-wlan", "keep_wifi_power_on")),
    ("sdio-pwrseq 复位脚 GPIO3 PD5 ACTIVE_LOW（与 MT7916 无关）",
     r_gpio("/sdio-pwrseq", "reset-gpios", GPIO3, PD5, AL)),
]))

GROUPS.append(("LED", [
    ("/leds compatible=gpio-leds",
     r_str("/leds", "compatible", "gpio-leds")),
    # 工作灯：原厂 4.19 DTB 真值。heartbeat 是"内核活着"的可见证据，
    # 写 default-state=on 会变常亮、卡死也看不出 —— AI733 踩过（pitfall 04 §4.6）。
    ("LED 有 work 工作灯", r_has("/leds/work", "gpios")),
    ("work 灯 GPIO0 PC0(pin16) ACTIVE_HIGH",
     r_gpio("/leds/work", "gpios", GPIO0, PC0, AH)),
    ("work 灯 default-trigger=heartbeat",
     r_str("/leds/work", "linux,default-trigger", "heartbeat")),
    ("work 灯不写 default-state（常亮会掩盖卡死）",
     r_not_has("/leds/work", "default-state")),
    # 电源灯：飞牛 6.18 同板 DTS 真值，实机逐脚验证靠近 DC 的可控灯 = PC4。
    ("LED 有 led-power 电源灯", r_has("/leds/led-power", "gpios")),
    ("电源灯 GPIO0 PC4(pin20) ACTIVE_HIGH",
     r_gpio("/leds/led-power", "gpios", GPIO0, PC4, AH)),
    ("电源灯 default-state=on（上电常亮）",
     r_str("/leds/led-power", "default-state", "on")),
]))

GROUPS.append(("PMIC", [
    ("PMIC pmic@20 compatible=rockchip,rk809",
     r_str("/i2c@fdd40000/pmic@20", "compatible", "rockchip,rk809")),
    ("PMIC system-power-controller",
     r_has("/i2c@fdd40000/pmic@20", "rockchip,system-power-controller")),
]))

# ── ⑪ 不做项 ───────────────────────────────────────────────────
GROUPS.append(("不做项", [
    ("sata@fc000000 disabled", r_off("/sata@fc000000")),
    ("sata@fc400000 disabled", r_off("/sata@fc400000")),
    ("uart8 serial@fe6d0000 disabled（BT 不做）",
     r_off("/serial@fe6d0000")),
    ("i2c1 i2c@fe5a0000 okay（原厂启用，勿关）",
     r_status("/i2c@fe5a0000", "okay")),
]))

RULES = [(name, rule) for _, items in GROUPS for name, rule in items]


# ============================================================================
# 合成 DTB 夹具：一棵"已知正确"的 G68 树（正例）
# ============================================================================
def synth_tree():
    t = {
        "/": {
            "model": _s("NSY-G68 AX3000 Router"),
            "compatible": _s("nsy,g68-plus") + _s(
                "rockchip,rk3568-evb1-ddr4-v10-linux-mt7916-spi-nor") + _s("rockchip,rk3568"),
            "eth_order": _s("fe2a0000.ethernet"),
        },
        "/aliases": {"ethernet0": _p32(0)},  # 只列 gmac0；ethernet1 属死口，不许出现
        "/chosen": {"stdout-path": _s("/serial@fe660000:1500000n8")},
        "/fiq-debugger": {"status": _s("disabled")},
        "/serial@fe660000": {"status": _s("okay")},

        # 电源
        "/dc-12v": {"regulator-always-on": b""},
        V3V3: {"regulator-always-on": b""},
        V5SYS: {"regulator-always-on": b""},
        V5USB: {"regulator-always-on": b""},
        V5HOST: {"regulator-always-on": b"", "gpio": _p32(1, PA6, AH)},
        V5OTG: {"gpio": _p32(1, PA5, AH)},
        VPCIE: {"regulator-always-on": b"", "gpio": _p32(1, PD4, AH)},
        "/vdd-cpu": {"compatible": _s("pwm-regulator")},

        # GPIO bank
        GPIO0: {"phandle": _p32(1)},
        GPIO1: {"phandle": _p32(2)},
        GPIO2: {"phandle": _p32(3)},
        GPIO3: {"phandle": _p32(4)},
        GPIO4: {"phandle": _p32(5)},

        # 网口
        GMAC0: {"status": _s("okay"), "phy-mode": _s("rgmii"),
                "clock_in_out": _s("output"), "phandle": _p32(30),
                "snps,reset-gpio": _p32(2, PB0, AL),
                "tx_delay": _p32(0x3c), "rx_delay": _p32(0x2f)},
        GMAC0 + "/fixed-link": {"speed": _p32(1000)},
        MDIO0: {"compatible": _s("snps,dwmac-mdio"), "phandle": _p32(20)},

        # RTL8367S DSA 五口（6.1 rtl8365mb binding）
        SW: {"compatible": _s("realtek,rtl8365mb"), "reg": _p32(29)},
        SW + "/ports": {},
        SW + "/ports/port@0": {"reg": _p32(0), "label": _s("lan1"),
                               "phy-handle": _p32(31)},
        SW + "/ports/port@1": {"reg": _p32(1), "label": _s("lan2")},
        SW + "/ports/port@2": {"reg": _p32(2), "label": _s("lan3")},
        SW + "/ports/port@3": {"reg": _p32(3), "label": _s("lan4")},
        SW + "/ports/port@4": {"reg": _p32(4), "label": _s("wan"),
                               "phy-handle": _p32(35)},
        SW + "/ports/port@7": {"reg": _p32(7), "ethernet": _p32(30),
                               "phy-mode": _s("rgmii")},
        SW + "/ports/port@7/fixed-link": {"speed": _p32(1000)},
        SW + "/mdio": {},
        SW + "/mdio/ethernet-phy@0": {"reg": _p32(0), "phandle": _p32(31)},
        SW + "/mdio/ethernet-phy@1": {"reg": _p32(1), "phandle": _p32(32)},
        SW + "/mdio/ethernet-phy@2": {"reg": _p32(2), "phandle": _p32(33)},
        SW + "/mdio/ethernet-phy@3": {"reg": _p32(3), "phandle": _p32(34)},
        SW + "/mdio/ethernet-phy@4": {"reg": _p32(4), "phandle": _p32(35)},
        # 本板 gmac1 无 PHY：正例必须是 disabled 且无 PHY 模板属性
        GMAC1: {"status": _s("disabled")},

        # PCIe（reg/reg-names 三段是 6.1 驱动硬要求，缺 config 会 NULL deref Oops）
        "/phy@fe8c0000": {"status": _s("okay"), "data-lanes": _p32(1, 2)},
        "/pcie@fe260000": {"status": _s("okay"),
                           "bus-range": _p32(0x00, 0x0f),
                           "reset-gpios": _p32(4, PC1, AH),
                           "reg-names": _s("pcie-dbi") + _s("pcie-apb") + _s("config"),
                           "reg": _p32(0x03, 0xc0000000, 0x00, 0x400000,
                                       0x00, 0xfe260000, 0x00, 0x10000,
                                       0x00, 0xf4000000, 0x00, 0x100000)},
        "/pcie@fe270000": {"status": _s("okay"), "rockchip,bifurcation": b"",
                           "bus-range": _p32(0x10, 0x1f),
                           "reset-gpios": _p32(1, PC3, AH),
                           "reg-names": _s("pcie-dbi") + _s("pcie-apb") + _s("config"),
                           "reg": _p32(0x03, 0xc0400000, 0x00, 0x400000,
                                       0x00, 0xfe270000, 0x00, 0x10000,
                                       0x00, 0xf2000000, 0x00, 0x100000)},
        "/pcie@fe280000": {"status": _s("okay"), "rockchip,bifurcation": b"",
                           "bus-range": _p32(0x20, 0x2f),
                           "reset-gpios": _p32(1, PC6, AH),
                           "reg-names": _s("pcie-dbi") + _s("pcie-apb") + _s("config"),
                           "reg": _p32(0x03, 0xc0800000, 0x00, 0x400000,
                                       0x00, 0xfe280000, 0x00, 0x10000,
                                       0x00, 0xf0000000, 0x00, 0x100000)},

        # USB
        "/usbdrd": {"status": _s("okay")},
        "/usbdrd/usb@fcc00000": {"status": _s("okay"), "dr_mode": _s("host")},
        "/usbhost": {"status": _s("okay")},
        "/usbhost/usb@fd000000": {"status": _s("okay"), "dr_mode": _s("host")},
        "/usb2-phy@fe8a0000": {"status": _s("okay")},
        "/usb2-phy@fe8b0000": {"status": _s("okay")},
        "/usb@fd800000": {"status": _s("okay")},

        # 存储
        "/mmc@fe310000": {"status": _s("okay"), "bus-width": _p32(8),
                            "supports-emmc": b"", "mmc-hs200-1_8v": b"",
                            "non-removable": b""},
        "/mmc@fe2b0000": {"status": _s("okay")},
        "/mmc@fe000000": {"status": _s("disabled")},
        "/mmc@fe2c0000": {"status": _s("disabled")},
        "/spi@fe300000": {"status": _s("okay")},
        "/nandc@fe330000": {"status": _s("disabled")},

        # 加速器
        "/gpu@fde60000": {"status": _s("okay")},
        "/npu@fde40000": {"status": _s("okay")},
        "/iommu@fde4b000": {"status": _s("okay")},
        "/bus-npu": {"status": _s("okay")},
        "/vdpu@fdea0400": {"status": _s("okay")},
        "/vepu@fdee0000": {"status": _s("okay")},
        "/rkvdec@fdf80200": {"status": _s("okay")},
        "/rkvenc@fdf40000": {"status": _s("okay")},
        "/rk_rga@fdeb0000": {"status": _s("okay")},
        "/mpp-srv": {"status": _s("okay")},
        "/rng@fe388000": {"status": _s("okay")},

        # WiFi / LED / PMIC
        "/wireless-wlan": {"status": _s("disabled"),
                           "wifi_chip_type": _s("ap6398s")},
        "/sdio-pwrseq": {"reset-gpios": _p32(4, PD5, AL)},
        "/leds": {"compatible": _s("gpio-leds")},
        "/leds/work": {"gpios": _p32(1, PC0, AH),
                       "linux,default-trigger": _s("heartbeat")},
        "/leds/led-power": {"gpios": _p32(1, PC4, AH),
                            "default-state": _s("on")},
        "/i2c@fdd40000/pmic@20": {
            "compatible": _s("rockchip,rk809"),
            "rockchip,system-power-controller": b""},

        # 不做项
        "/sata@fc000000": {"status": _s("disabled")},
        "/sata@fc400000": {"status": _s("disabled")},
        "/serial@fe6d0000": {"status": _s("disabled")},
        "/i2c@fe5a0000": {"status": _s("okay")},
    }
    return t


def selftest():
    import os
    import tempfile

    base = synth_tree()

    def parse_tree(tree):
        fd, path = tempfile.mkstemp(suffix=".dtb")
        os.write(fd, build_dtb(tree))
        os.close(fd)
        try:
            return parse_fdt(path)
        finally:
            os.unlink(path)

    nodes, ph, _, _ = parse_tree(base)
    res = run_rules(nodes, ph, verbose=False)
    bad = [(g, n, e) for g, n, e in res if e]
    if bad:
        print("[selftest] 正例未全绿，判据/夹具不一致：")
        for g, n, e in bad:
            print("   [RED] %s :: %s -> %s" % (g, n, e))
        return 1

    variants = []

    def add_prop(t, path, prop, val=b""):
        out = {k: dict(v) for k, v in t.items()}
        out.setdefault(path, {})[prop] = val
        return out

    # 否定型判据（r_not_has / r_absent）必须用"添加型"负例才会报红
    variants.append(("加 chosen:bootargs",
                     parse_tree(add_prop(base, "/chosen", "bootargs", _s("root=/dev/x")))))
    variants.append(("加 gmac0:phy-handle",
                     parse_tree(add_prop(base, GMAC0, "phy-handle", _p32(21)))))
    variants.append(("把 gmac1 设回 okay（无 PHY 却启用，应报红）",
                     parse_tree(add_prop(base, GMAC1, "status", _s("okay")))))
    variants.append(("给 gmac1 加 phy-handle 残留（应报红）",
                     parse_tree(add_prop(base, GMAC1, "phy-handle", _p32(21)))))
    variants.append(("给 gmac1 加 rockchip,xpcs 残留（应报红）",
                     parse_tree(add_prop(base, GMAC1, "rockchip,xpcs", _p32(90)))))
    variants.append(("加 ethernet1 alias（死口不该被枚举，应报红）",
                     parse_tree(add_prop(base, "/aliases", "ethernet1", _p32(1)))))
    variants.append(("加 vcc5v0-otg:regulator-always-on",
                     parse_tree(add_prop(base, V5OTG, "regulator-always-on", b""))))
    variants.append(("加 wireless-wlan:keep_wifi_power_on",
                     parse_tree(add_prop(base, "/wireless-wlan",
                                         "keep_wifi_power_on", b""))))
    variants.append(("加 pcie@fe260000:bifurcation",
                     parse_tree(add_prop(base, "/pcie@fe260000",
                                         "rockchip,bifurcation", b""))))
    # default-state=on 会把 heartbeat 变成常亮（卡死看不出来）—— 否定型判据的负例
    variants.append(("加 leds/work:default-state",
                     parse_tree(add_prop(base, "/leds/work",
                                         "default-state", _s("on")))))

    for p in list(base):
        # 整节点删除变体：对 fixed-link 也照做 —— 删掉 gmac0 的 fixed-link 后
        # "gmac0 走 FIXED-LINK" 判据必须报红。先前这里 continue 把整块跳过，
        # 连带它的属性删除变体也没生成，导致该判据没有负例（selftest 报失效）。
        t2 = {k: dict(v) for k, v in base.items() if k != p}
        variants.append(("删节点 %s" % p, parse_tree(t2)))
        for prop in list(base[p]):
            t3 = {k: dict(v) for k, v in base.items()}
            del t3[p][prop]
            variants.append(("删属性 %s:%s" % (p, prop), parse_tree(t3)))

    total, passed = 0, 0
    for gname, items in GROUPS:
        for name, rule in items:
            total += 1
            red_by = None
            for desc, (nv, pv, _, _) in variants:
                if rule(nv, pv) is not None:
                    red_by = desc
                    break
            if red_by:
                passed += 1
            else:
                print("  [selftest负例无效] %s :: %s（任何单处篡改都仍绿，判据失效）"
                      % (gname, name))
    print("[selftest] %d/%d 负例有效（判据 %d 条，变体 %d 个）"
          % (passed, total, len(RULES), len(variants)))
    return 0 if passed == total else 1


def apply_symbols(nodes, symbols):
    for label, real in symbols.items():
        if real in nodes:
            alias = "/" + label
            if alias not in nodes:
                nodes[alias] = nodes[real]
        prefix = real.rstrip("/") + "/"
        for pth in list(nodes):
            if pth.startswith(prefix):
                alias = "/" + label + pth[len(real):]
                if alias not in nodes:
                    nodes[alias] = nodes[pth]


def run_rules(nodes, phandles, verbose=True, groups=None, symbols=None):
    if symbols:
        apply_symbols(nodes, symbols)
    results = []
    selected = groups if groups is not None else GROUPS
    for gname, items in selected:
        for name, rule in items:
            err = rule(nodes, phandles)
            results.append((gname, name, err))
            if verbose and err:
                print("  [RED] %s :: %s -> %s" % (gname, name, err))
    return results


def main(argv):
    if "--selftest" in argv[1:]:
        return selftest()
    if len(argv) != 2:
        print("用法: python3 tools/boards/g68-plus-parity-check.py <dtb> | --selftest",
              file=sys.stderr)
        return 2
    try:
        nodes, ph, _, symbols = parse_fdt(argv[1])
    except Exception as e:
        print("DTB 解析失败: %s" % e, file=sys.stderr)
        return 3
    res = run_rules(nodes, ph, symbols=symbols)
    red = [(g, n, e) for g, n, e in res if e]
    print("=== G68 DTB 板级判据：%d 条，红 %d 条 ===" % (len(res), len(red)))
    if red:
        for g, n, e in red:
            print("  [RED] %s :: %s -> %s" % (g, n, e))
        return 1
    print("全部通过（%d/%d）" % (len(res), len(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
