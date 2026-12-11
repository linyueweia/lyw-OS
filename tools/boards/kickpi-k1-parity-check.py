#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KICKPI K1（RK3568 / 软路由）板级 DTB 判据。

只断言「本仓改过 / 覆写过 / 踩过坑」的项 + 硬件关键项；官方默认值不断言
（否则内核树一升版就成片假红，真的坑被噪声埋掉）。

路径写法：一律用 **label 语义**（/gmac0、/pcie3x2、/vcc3v3_pcie），由
tools/lib/fdtlib.py 的符号表归一到真实地址名。理由：vendor 6.1 树里
gmac0=fe2a0000 / gmac1=fe010000（不是直觉上的 fe0100 在前），写死地址
要么写错、要么换树即失效。

判据来源（每条都对应一次实机事故，别凭感觉改）：
  · gmac reset 引脚：K1 原值把第二口 reset 误挂 gpio3 PB3（应 gpio2 PD3）
    → "Cannot attach to PHY -19"，整口不可用；
  · phy-mode 必须 rgmii + 显式 tx/rx_delay（改成 rgmii-id 直接掉血：1400B 丢 90%）；
  · EEE 1000T 必须关（Maxio MAE0621A ↔ RTL8211F 协商进 LPI → 灯亮、收发不通）；
  · mdio 上必须先放一个 ethernet-phy@1 占位（stmmac_mdio_reset 缺补时钟，
    PHY ID 首帧读成 0xffff4411 → Maxio 驱动永不匹配）；
  · NVMe 槽 3.3V 受 gpio0 PD4 控制（写成"常开无 GPIO"→ pcie30 PHY lock failed
    → dw-pcie -ETIMEDOUT → rk_pcie_remove 空指针 Oops）；
  · pcie30phy 绝不能写 data-lanes（照抄 T68M 的分叉值 → phy init -110）；
  · 数据 SATA 口在 sata0(fc000000)，sata2(fc800000) 无物理口，开了等于没盘；
  · NPU 必须 disabled（okay 后 15.93s 必 panic：pm-domain 等不到 ack）；
  · SDIO WiFi 已放弃（mmc3 零应答，差异在内核不在 DT），sdmmc2 不得回开。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "lib"))
import paritykit as pk  # noqa: E402
from paritykit import _p32, _s, syms  # noqa: E402

BOARD = "kickpi-k1"

# Rockchip 全局引脚号（include/dt-bindings/pinctrl/rockchip.h）
PA4, PA5, PA6, PA7 = 4, 5, 6, 7
PB0, PB3 = 8, 11
PD3, PD4, PD5, PD6 = 27, 28, 29, 30

# GPIO_ACTIVE_HIGH=0 / LOW=1
AH, AL = 0, 1

GROUPS = []

# ── ① 身份与控制台 ────────────────────────────────────────────
GROUPS.append(("身份与控制台", [
    ("root.model = KICKPI K1", pk.r_str("/", "model", "KICKPI K1")),
    ("root.compatible 含 kickpi,k1", pk.r_str_any("/", "compatible", "kickpi,k1")),
    ("root.compatible 含 rockchip,rk3568", pk.r_str_any("/", "compatible", "rockchip,rk3568")),
    ("chosen 无 bootargs（不覆盖引导器 root=UUID）", pk.r_not_has("/chosen", "bootargs")),
    ("chosen.stdout-path = serial2:1500000n8（ttyS2 控制台）",
     pk.r_str("/chosen", "stdout-path", "serial2:1500000n8")),
    ("fiq-debugger 必须不存在或 disabled（一旦 okay 就独占 uart2，ttyS2 消失）",
     pk.r_off("/fiq-debugger", "本板 DTS 已整段删除该节点，禁止回开")),
    ("uart2 okay", pk.r_status("/uart2", "okay")),
]))

# ── ② 双千兆 MAC（本板最贵的一课都在这一组）─────────────────────
GROUPS.append(("双千兆MAC", [
    ("gmac0 okay", pk.r_status("/gmac0", "okay")),
    ("gmac0 phy-mode=rgmii（必须是 rgmii + MAC 侧显式 delay，rgmii-id 会丢包）",
     pk.r_str("/gmac0", "phy-mode", "rgmii")),
    ("gmac0 clock_in_out=output", pk.r_str("/gmac0", "clock_in_out", "output")),
    ("gmac0 tx_delay=0x21（实机定值，动错丢包）", pk.r_cells("/gmac0", "tx_delay", 0x21)),
    ("gmac0 rx_delay=0x3c（实机定值）", pk.r_cells("/gmac0", "rx_delay", 0x3c)),
    ("gmac0 reset = GPIO2_PD3 低有效（历史 bug：误挂 gpio3 PB3 → 第二口 -19）",
     pk.r_gpio("/gmac0", "snps,reset-gpio", "gpio2", PD3, AL)),
    ("gmac0 reset 绝不可指向 gpio3（那是第一口的脚）",
     pk.r_gpio_not("/gmac0", "snps,reset-gpio", "gpio3",
                   "gpio3 PA7 是第一口(ethernet@fe010000)的 reset，挂错第二口就不出网")),
    ("gmac0 phy-handle → /mdio0 的 ethernet-phy@0",
     pk.r_ph("/gmac0", "phy-handle", "/mdio0/ethernet-phy@0")),
    ("gmac1 okay", pk.r_status("/gmac1", "okay")),
    ("gmac1 phy-mode=rgmii", pk.r_str("/gmac1", "phy-mode", "rgmii")),
    ("gmac1 tx_delay=0x2f", pk.r_cells("/gmac1", "tx_delay", 0x2f)),
    ("gmac1 rx_delay=0x39", pk.r_cells("/gmac1", "rx_delay", 0x39)),
    ("gmac1 reset = GPIO3_PA7 低有效（厂商实机原值）",
     pk.r_gpio("/gmac1", "snps,reset-gpio", "gpio3", PA7, AL)),
    ("gmac1 phy-handle → /mdio1 的 ethernet-phy@0",
     pk.r_ph("/gmac1", "phy-handle", "/mdio1/ethernet-phy@0")),
]))

# ── ③ PHY / EEE ───────────────────────────────────────────────
GROUPS.append(("PHY与EEE", [
    ("两口 PHY 都带 eee-broken-1000t（不关 1000T EEE = 灯亮却收不到包）",
     pk.r_has_bool("/mdio0/ethernet-phy@0", "eee-broken-1000t")),
    ("第二口 PHY 也带 eee-broken-1000t",
     pk.r_has_bool("/mdio1/ethernet-phy@0", "eee-broken-1000t")),
    ("mdio0 保留 ethernet-phy@1 占位（让 MDIO 先走一帧，否则 Maxio ID 读成 0xffff4411）",
     pk.r_cells("/mdio0/ethernet-phy@1", "reg", 1)),
    ("mdio1 保留 ethernet-phy@1 占位（同上，RTL8211F 侧同样受益）",
     pk.r_cells("/mdio1/ethernet-phy@1", "reg", 1)),
]))

# ── ④ NVMe / PCIe（M.2 固态）───────────────────────────────────
GROUPS.append(("NVMe与PCIe", [
    ("pcie30phy okay", pk.r_status("/pcie30phy", "okay")),
    ("pcie30phy 绝不可写 data-lanes（照抄 T68M 分叉值 → phy init -110）",
     pk.r_not_has("/pcie30phy", "data-lanes",
                  "本板是 x2 聚合，SNPS 驱动不读该属性但 u-boot 路径会因此初始化失败")),
    ("pcie3x2 okay（NVMe 槽）", pk.r_status("/pcie3x2", "okay")),
    ("pcie3x2 num-lanes=2（x2 聚合，单盘不需要 bifurcation）",
     pk.r_cells("/pcie3x2", "num-lanes", 2)),
    ("pcie3x2 reset = GPIO2_PD6 高有效",
     pk.r_gpio("/pcie3x2", "reset-gpios", "gpio2", PD6, AH)),
    ("pcie3x2 vpcie3v3-supply → vcc3v3_pcie", pk.r_ph("/pcie3x2", "vpcie3v3-supply", "/vcc3v3_pcie")),
    ("vcc3v3_pcie 槽电源 = GPIO0_PD4 高有效（写成常开无 GPIO → PHY lock failed → Oops）",
     pk.r_gpio("/vcc3v3_pcie", "gpio", "gpio0", PD4, AH)),
    ("vcc3v3_pcie 常开（boot 期就要有电，等不到用户态）",
     pk.r_has_bool("/vcc3v3_pcie", "regulator-always-on")),
]))

# ── ⑤ SATA（数据口在 fc000000）────────────────────────────────
GROUPS.append(("SATA", [
    ("sata0 okay（物理 SATA 口就在这里，飞牛实机 ata1 取证）", pk.r_status("/sata0", "okay")),
    ("sata2 必须 disabled（fc800000 上没有任何物理口，开了等于数据口不工作）",
     pk.r_status("/sata2", "disabled")),
]))

# ── ⑥ 存储 ────────────────────────────────────────────────────
GROUPS.append(("存储", [
    ("eMMC(sdhci) okay", pk.r_status("/sdhci", "okay")),
    ("eMMC bus-width=8", pk.r_cells("/sdhci", "bus-width", 8)),
    ("eMMC max-frequency=200MHz", pk.r_cells("/sdhci", "max-frequency", 200000000)),
    ("eMMC non-removable", pk.r_has_bool("/sdhci", "non-removable")),
    ("microSD(sdmmc0) okay", pk.r_status("/sdmmc0", "okay")),
    ("microSD bus-width=4", pk.r_cells("/sdmmc0", "bus-width", 4)),
    ("microSD 卡检测 = GPIO0_PA4 低有效",
     pk.r_gpio("/sdmmc0", "cd-gpios", "gpio0", PA4, AL)),
    ("sdmmc2 必须 disabled（SDIO WiFi 已放弃：mmc3 对任何命令零应答，差异在内核不在 DT）",
     pk.r_status("/sdmmc2", "disabled")),
]))

# ── ⑦ USB ─────────────────────────────────────────────────────
GROUPS.append(("USB", [
    ("usbdrd(USB3 glue) okay（父节点关着整棵 dwc3 子树不实例化）", pk.r_status("/usbdrd30", "okay")),
    ("usbhost(USB3 host glue) okay", pk.r_status("/usbhost30", "okay")),
    ("usbdrd_dwc3 okay", pk.r_status("/usbdrd_dwc3", "okay")),
    ("usbhost_dwc3 okay", pk.r_status("/usbhost_dwc3", "okay")),
    ("usb2phy0_host phy-supply → vcc5v0_usb_host",
     pk.r_ph("/usb2phy0_host", "phy-supply", "/vcc5v0_usb_host")),
    ("usb2phy0_otg phy-supply → vcc5v0_usb_otg",
     pk.r_ph("/usb2phy0_otg", "phy-supply", "/vcc5v0_usb_otg")),
]))

# ── ⑧ 加速器（能开的一律开，NPU 一律关）──────────────────────────
GROUPS.append(("加速器", [
    ("真 VPU(video-codec@fdea0400) okay（硬解命门，漏了 CI 后处理必挂）",
     pk.r_status("/vpu", "okay")),
    ("vdpu 占位节点 okay", pk.r_status("/vdpu", "okay")),
    ("vepu okay", pk.r_status("/vepu", "okay")),
    ("rkvdec okay", pk.r_status("/rkvdec", "okay")),
    ("rkvenc okay", pk.r_status("/rkvenc", "okay")),
    ("rk_rga okay", pk.r_status("/rk_rga", "okay")),
    ("mpp_srv okay（/dev/mpp_service）", pk.r_status("/mpp_srv", "okay")),
    ("rng okay", pk.r_status("/rng", "okay")),
    ("NPU 必须 disabled（okay 后 15.93s 必 panic：pm-domain 等不到 ack）",
     pk.r_status("/rknpu", "disabled")),
    ("NPU IOMMU 必须 disabled", pk.r_status("/rknpu_mmu", "disabled")),
    ("NPU bus 必须 disabled", pk.r_status("/bus_npu", "disabled")),
]))

# ── ⑨ PMIC / LED ──────────────────────────────────────────────
GROUPS.append(("PMIC与LED", [
    ("PMIC = rk809", pk.r_str("/i2c0/pmic@20", "compatible", "rockchip,rk809")),
    ("PMIC 持有 system-power-controller（关机走 RK809，缺了只能硬断）",
     pk.r_has_bool("/i2c0/pmic@20", "rockchip,system-power-controller")),
    ("vdd_cpu = fan53555（T68M 同位置是 tcs4525，属板级差异）",
     pk.r_str("/i2c0/regulator@1c", "compatible", "fan53555-reg")),
    ("工作灯 = GPIO0_PD5 heartbeat",
     pk.r_gpio("/gpio-leds/led-work", "gpios", "gpio0", PD5, AH)),
    ("工作灯默认触发 heartbeat", pk.r_str("/gpio-leds/led-work", "linux,default-trigger", "heartbeat")),
    ("风扇 = GPIO0_PD6 直驱常转",
     pk.r_gpio("/gpio-leds/led-fan", "gpios", "gpio0", PD6, AH)),
]))


def synth_tree():
    """合成"已知正确"的 K1 树：路径照真机（fe2a0000=gmac0 / fe010000=gmac1）。

    只在内存里构造，不依赖任何外部文件；负例由 paritykit 自动篡改生成。
    """
    SY = {
        "gmac0": "/ethernet@fe2a0000", "gmac1": "/ethernet@fe010000",
        "mdio0": "/ethernet@fe2a0000/mdio", "mdio1": "/ethernet@fe010000/mdio",
        "sdhci": "/mmc@fe310000", "sdmmc0": "/mmc@fe2b0000", "sdmmc2": "/mmc@fe000000",
        "pcie30phy": "/phy@fe8c0000", "pcie3x2": "/pcie@fe280000",
        "sata0": "/sata@fc000000", "sata2": "/sata@fc800000",
        "uart2": "/serial@fe660000", "i2c0": "/i2c@fdd40000",
        "vpu": "/video-codec@fdea0400", "vdpu": "/vdpu@fdea0400", "vepu": "/vepu@fde60000",
        "rkvdec": "/rkvdec@fdeb1000", "rkvenc": "/rkvenc@fdb50000",
        "rk_rga": "/rga@fdeb0000", "mpp_srv": "/mpp-srv", "rng": "/rng@fe388000",
        "rknpu": "/npu@fde40000", "rknpu_mmu": "/iommu@fde4b000", "bus_npu": "/bus-npu",
        "gpio0": "/pinctrl/gpio@fdd60000", "gpio2": "/pinctrl/gpio@fe750000",
        "gpio3": "/pinctrl/gpio@fe760000",
        "vcc3v3_pcie": "/vcc3v3-pcie-regulator",
        "vcc5v0_usb_host": "/vcc5v0-usb-host-regulator",
        "vcc5v0_usb_otg": "/vcc5v0-usb-otg-regulator",
        "usbdrd30": "/usbdrd", "usbhost30": "/usbhost",
        "usbdrd_dwc3": "/usbdrd/usb@fcc00000", "usbhost_dwc3": "/usbhost/usb@fd000000",
        "usb2phy0_host": "/usb2-phy@fe8a0000/host-port",
        "usb2phy0_otg": "/usb2-phy@fe8a0000/otg-port",
    }
    # phandle 分配（合成树内部自洽即可，不与真机数值绑）。
    # ⚠ 键必须是**真实路径**：写成 label 路径（/mdio0/...）会在 build_dtb 里凭空
    # 多造一个节点，phandle 挂错地方，正例直接假红（第一次写就踩了）。
    ph = {
        "/pinctrl/gpio@fdd60000": 0x11, "/pinctrl/gpio@fe750000": 0x12,
        "/pinctrl/gpio@fe760000": 0x13,
        "/ethernet@fe2a0000/mdio/ethernet-phy@0": 0x21,
        "/ethernet@fe010000/mdio/ethernet-phy@0": 0x22,
        "/vcc3v3-pcie-regulator": 0x31,
        "/vcc5v0-usb-host-regulator": 0x32, "/vcc5v0-usb-otg-regulator": 0x33,
    }
    t = {
        "/": {"model": _s("KICKPI K1"),
              "compatible": _s("kickpi,k1") + _s("rockchip,rk3568")},
        "/__symbols__": syms(SY),
        "/chosen": {"stdout-path": _s("serial2:1500000n8")},
        "/serial@fe660000": {"status": _s("okay")},
        "/ethernet@fe2a0000": {
            "status": _s("okay"), "phy-mode": _s("rgmii"), "clock_in_out": _s("output"),
            "tx_delay": _p32(0x21), "rx_delay": _p32(0x3c),
            "snps,reset-gpio": _p32(0x12, PD3, AL),
            "snps,reset-active-low": b"", "snps,reset-delays-us": _p32(0, 20000, 100000),
            "phy-handle": _p32(0x21),
        },
        "/ethernet@fe2a0000/mdio/ethernet-phy@0": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(0),
            "eee-broken-1000t": b"", "phandle": _p32(0x21),
        },
        "/ethernet@fe2a0000/mdio/ethernet-phy@1": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(1),
        },
        "/ethernet@fe010000": {
            "status": _s("okay"), "phy-mode": _s("rgmii"), "clock_in_out": _s("output"),
            "tx_delay": _p32(0x2f), "rx_delay": _p32(0x39),
            "snps,reset-gpio": _p32(0x13, PA7, AL),
            "snps,reset-active-low": b"", "snps,reset-delays-us": _p32(0, 20000, 100000),
            "phy-handle": _p32(0x22),
        },
        "/ethernet@fe010000/mdio/ethernet-phy@0": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(0),
            "eee-broken-1000t": b"", "phandle": _p32(0x22),
        },
        "/ethernet@fe010000/mdio/ethernet-phy@1": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(1),
        },
        "/phy@fe8c0000": {"status": _s("okay")},
        "/pcie@fe280000": {
            "status": _s("okay"), "num-lanes": _p32(2),
            "reset-gpios": _p32(0x12, PD6, AH), "vpcie3v3-supply": _p32(0x31),
        },
        "/vcc3v3-pcie-regulator": {
            "compatible": _s("regulator-fixed"), "enable-active-high": b"",
            "regulator-always-on": b"", "gpio": _p32(0x11, PD4, AH), "phandle": _p32(0x31),
        },
        "/sata@fc000000": {"status": _s("okay")},
        "/sata@fc800000": {"status": _s("disabled")},
        "/mmc@fe310000": {"status": _s("okay"), "bus-width": _p32(8),
                          "max-frequency": _p32(200000000), "non-removable": b""},
        "/mmc@fe2b0000": {"status": _s("okay"), "bus-width": _p32(4),
                          "cd-gpios": _p32(0x11, PA4, AL)},
        "/mmc@fe000000": {"status": _s("disabled")},
        "/usbdrd": {"status": _s("okay")}, "/usbhost": {"status": _s("okay")},
        "/usbdrd/usb@fcc00000": {"status": _s("okay")},
        "/usbhost/usb@fd000000": {"status": _s("okay")},
        "/usb2-phy@fe8a0000/host-port": {"status": _s("okay"), "phy-supply": _p32(0x32)},
        "/usb2-phy@fe8a0000/otg-port": {"status": _s("okay"), "phy-supply": _p32(0x33)},
        "/vcc5v0-usb-host-regulator": {"compatible": _s("regulator-fixed"), "phandle": _p32(0x32)},
        "/vcc5v0-usb-otg-regulator": {"compatible": _s("regulator-fixed"), "phandle": _p32(0x33)},
        "/video-codec@fdea0400": {"status": _s("okay")},
        "/vdpu@fdea0400": {"status": _s("okay")},
        "/vepu@fde60000": {"status": _s("okay")},
        "/rkvdec@fdeb1000": {"status": _s("okay")},
        "/rkvenc@fdb50000": {"status": _s("okay")},
        "/rga@fdeb0000": {"status": _s("okay")},
        "/mpp-srv": {"status": _s("okay")},
        "/rng@fe388000": {"status": _s("okay")},
        "/npu@fde40000": {"status": _s("disabled")},
        "/iommu@fde4b000": {"status": _s("disabled")},
        "/bus-npu": {"status": _s("disabled")},
        "/i2c@fdd40000": {"status": _s("okay")},
        "/i2c@fdd40000/pmic@20": {
            "compatible": _s("rockchip,rk809"),
            "rockchip,system-power-controller": b"",
        },
        "/i2c@fdd40000/regulator@1c": {"compatible": _s("fan53555-reg")},
        "/gpio-leds/led-work": {
            "gpios": _p32(0x11, PD5, AH), "default-state": _s("on"),
            "linux,default-trigger": _s("heartbeat"),
        },
        "/gpio-leds/led-fan": {"gpios": _p32(0x11, PD6, AH), "default-state": _s("on")},
    }
    for path, handle in ph.items():
        t.setdefault(path, {})["phandle"] = _p32(handle)
    return t


def extra_variants():
    """自动生成不了的负例（值翻错型 / 节点凭空出现型）。"""
    base = synth_tree()

    def add(path, props):
        t = {k: dict(v) for k, v in base.items()}
        t[path] = props
        return t

    def flip(path, prop, val):
        t = {k: dict(v) for k, v in base.items()}
        t[path][prop] = val
        return t

    return [
        # gmac0 的 reset 被判据禁止指向 gpio3 —— 必须真的把它改成 gpio3 才能证明判据有效
        ("gmac0 reset 改指 gpio3（历史 bug 形态）",
         flip("/ethernet@fe2a0000", "snps,reset-gpio", _p32(0x13, PB3, AL))),
        # /fiq-debugger 在本板是"不存在"，r_off 只能被"凭空加回来且 okay"打红
        ("把 /fiq-debugger 加回来并开成 okay（旧形态）",
         add("/fiq-debugger", {"status": _s("okay")})),
    ]


if __name__ == "__main__":
    sys.exit(pk.main(sys.argv, BOARD, GROUPS, synth_tree, extra_variants()))
