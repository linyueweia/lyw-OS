#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hinlink H88K（RK3588 / 2.5GbE×2 + 千兆）板级 DTB 判据。

只断言「本仓改过 / 覆写过 / 踩过坑」的项；官方默认值不断言。

本板形态（与兄弟板的关键差异，改判据前先看这里）：
  · 三个网口**不同源**：2.5G 两口是 PCIe 上的 RTL8125（pcie2x1l0 / pcie2x1l1，
    对应 eth_order 的 0004:41:00.0 / 0003:31:00.0），千兆口才是 MAC（gmac0）；
  · gmac0 用 rgmii-rxid + 只补 tx_delay（K1 是 rgmii + 双向显式 delay，
    T68M 是 rgmii-id 无 delay —— 三块板三种写法，互相照抄必翻车）；
  · gmac0 的 PHY 在 mdio 上的**节点名是 phy@1、phy-handle 也指 reg=1**
    （非常规写法；照"PHY 一定在 reg 0"的直觉写判据会假红）；
  · NPU 在本板是**开启**的（K1 相反：K1 开 NPU 必 panic），
    但 RK3588 的 5.10 分核节点 npu@fdac/fdad 仍然禁止出现；
  · PCIe3.0 x4 槽给 NVMe，3.3V 由 vcc3v3_pcie30(GPIO3_PD5) 按需使能，
    不是常开轨（M.2 3V3 常开会在无卡时空耗并干扰 rescan）；
  · HDMI×2 各自的 enable 脚 = GPIO4_PB1 / GPIO4_PB2，缺则黑屏无输出。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "lib"))
import paritykit as pk  # noqa: E402
from paritykit import _p32, _s, syms  # noqa: E402

BOARD = "hinlink-h88k"

# Rockchip 全局引脚号
PA2, PA4, PA5 = 2, 4, 5
PB0, PB1, PB2, PB3, PB6 = 8, 9, 10, 11, 14
PD5 = 29

AH, AL = 0, 1

GROUPS = []

# ── ① 身份与控制台 ────────────────────────────────────────────
GROUPS.append(("身份与控制台", [
    ("root.model = HINLINK H88K", pk.r_str("/", "model", "HINLINK H88K")),
    ("root.compatible 含 hinlink,h88k", pk.r_str_any("/", "compatible", "hinlink,h88k")),
    ("root.compatible 含 rockchip,rk3588", pk.r_str_any("/", "compatible", "rockchip,rk3588")),
    ("chosen 无 bootargs（不覆盖引导器 root=UUID）", pk.r_not_has("/chosen", "bootargs")),
    ("chosen.stdout-path = serial2:1500000n8（ttyS2 控制台）",
     pk.r_str("/chosen", "stdout-path", "serial2:1500000n8")),
    ("fiq-debugger 必须不存在或 disabled（占住 uart2 就没有 ttyS2）",
     pk.r_off("/fiq-debugger", "厂商 DTS 里 fiq-debugger 一旦 okay 就独占 uart2")),
    ("uart2 okay", pk.r_status("/uart2", "okay")),
]))

# ── ② 千兆口（唯一的 MAC 口；另两口在 PCIe 上）──────────────────
GROUPS.append(("千兆口gmac0", [
    ("gmac0 okay", pk.r_status("/gmac0", "okay")),
    ("gmac0 phy-mode=rgmii-rxid（rx delay 在 PHY 侧，仅 MAC 侧补 tx delay）",
     pk.r_str("/gmac0", "phy-mode", "rgmii-rxid")),
    ("gmac0 clock_in_out=output", pk.r_str("/gmac0", "clock_in_out", "output")),
    ("gmac0 tx_delay=0x44（本板实机定值）", pk.r_cells("/gmac0", "tx_delay", 0x44)),
    ("gmac0 reset = GPIO4_PB3 低有效",
     pk.r_gpio("/gmac0", "snps,reset-gpio", "gpio4", PB3, AL)),
    ("gmac0 phy-handle → /mdio0 的 phy@1（本板 PHY 落在 reg 1，不是 0）",
     pk.r_ph("/gmac0", "phy-handle", "/mdio0/phy@1")),
    ("千兆口 PHY 带 eee-broken-1000t（不关 1000T EEE = 灯亮收不到包）",
     pk.r_has_bool("/mdio0/phy@1", "eee-broken-1000t")),
]))

# ── ③ 2.5G 双口（PCIe RTL8125）────────────────────────────────
GROUPS.append(("2.5G双口PCIe", [
    ("pcie2x1l0 okay（2.5G 第一口）", pk.r_status("/pcie2x1l0", "okay")),
    ("pcie2x1l0 num-lanes=1", pk.r_cells("/pcie2x1l0", "num-lanes", 1)),
    ("pcie2x1l0 reset = GPIO0_PB0 高有效",
     pk.r_gpio("/pcie2x1l0", "reset-gpios", "gpio0", PB0, AH)),
    ("pcie2x1l1 okay（2.5G 第二口）", pk.r_status("/pcie2x1l1", "okay")),
    ("pcie2x1l1 reset = GPIO4_PA2 高有效",
     pk.r_gpio("/pcie2x1l1", "reset-gpios", "gpio4", PA2, AH)),
    ("pcie2x1l2 okay（第三槽，M.2/扩展）", pk.r_status("/pcie2x1l2", "okay")),
    ("pcie2x1l2 reset = GPIO4_PA5 高有效",
     pk.r_gpio("/pcie2x1l2", "reset-gpios", "gpio4", PA5, AH)),
]))

# ── ④ NVMe（PCIe3.0 x4 槽）────────────────────────────────────
GROUPS.append(("NVMe", [
    ("pcie3x4 okay（NVMe 槽）", pk.r_status("/pcie3x4", "okay")),
    ("pcie3x4 num-lanes=4", pk.r_cells("/pcie3x4", "num-lanes", 4)),
    ("pcie3x4 reset = GPIO4_PB6 高有效",
     pk.r_gpio("/pcie3x4", "reset-gpios", "gpio4", PB6, AH)),
    ("pcie3x4 vpcie3v3-supply → vcc3v3_pcie30", pk.r_ph("/pcie3x4", "vpcie3v3-supply", "/vcc3v3_pcie30")),
    ("vcc3v3_pcie30 槽电源 = GPIO3_PD5 高有效",
     pk.r_gpio("/vcc3v3_pcie30", "gpios", "gpio3", PD5, AH)),
    ("vcc3v3_pcie30 不得常开（M.2 3V3 由 PCIe 核心按需上电，常开会在无卡时空耗）",
     pk.r_not_has("/vcc3v3_pcie30", "regulator-always-on",
                  "出厂件即按需使能；改成常开会与 hotplug/rescan 打架")),
    ("vcc3v3_m2_sata 常开（M.2/SATA 复合位 3V3）",
     pk.r_has_bool("/vcc3v3_m2_sata", "regulator-always-on")),
    ("vcc3v3_m2_sata 使能脚 = GPIO4_PA4 高有效",
     pk.r_gpio("/vcc3v3_m2_sata", "gpios", "gpio4", PA4, AH)),
]))

# ── ⑤ 存储 ────────────────────────────────────────────────────
GROUPS.append(("存储", [
    ("eMMC(sdhci) okay", pk.r_status("/sdhci", "okay")),
    ("eMMC bus-width=8", pk.r_cells("/sdhci", "bus-width", 8)),
    ("eMMC non-removable", pk.r_has_bool("/sdhci", "non-removable")),
    ("eMMC HS400 1.8V", pk.r_has_bool("/sdhci", "mmc-hs400-1_8v")),
    ("SD 槽(sdmmc) bus-width=4", pk.r_cells("/sdmmc", "bus-width", 4)),
    ("SD 槽 no-mmc（这槽只认 SD，不是 eMMC）", pk.r_has_bool("/sdmmc", "no-mmc")),
]))

# ── ⑥ 显示 / 采集 ─────────────────────────────────────────────
GROUPS.append(("显示", [
    ("hdmi0 okay", pk.r_status("/hdmi0", "okay")),
    ("hdmi0 enable = GPIO4_PB1 高有效", pk.r_gpio("/hdmi0", "enable-gpios", "gpio4", PB1, AH)),
    ("hdmi1 okay", pk.r_status("/hdmi1", "okay")),
    ("hdmi1 enable = GPIO4_PB2 高有效", pk.r_gpio("/hdmi1", "enable-gpios", "gpio4", PB2, AH)),
    ("hdmirx_ctrler okay（HDMI IN 采集）", pk.r_status("/hdmirx_ctrler", "okay")),
]))

# ── ⑦ 加速器 / NPU（本板开 NPU，但禁止 5.10 分核节点）─────────────
GROUPS.append(("加速器与NPU", [
    ("gpu okay", pk.r_status("/gpu", "okay")),
    ("gpu compatible 含 arm,mali-bifrost（kbase 只认这一串）",
     pk.r_str_any("/gpu", "compatible", "arm,mali-bifrost")),
    ("vdpu okay", pk.r_status("/vdpu", "okay")),
    ("av1d okay（RK3588 有 AV1 解码）", pk.r_status("/av1d", "okay")),
    ("av1d_mmu okay", pk.r_status("/av1d_mmu", "okay")),
    ("avsd okay", pk.r_status("/avsd", "okay")),
    ("NPU okay（本板开 NPU，与 K1 相反）", pk.r_status("/rknpu", "okay")),
    ("NPU IOMMU okay", pk.r_status("/rknpu_mmu", "okay")),
    ("NPU iommus 在位（rknn 靠它做 DMA 映射）", pk.r_has("/rknpu", "iommus")),
    ("不得出现 npu@fdac0000（5.10 分核形态，6.1 树里出现即重复注册）",
     pk.r_absent("/npu@fdac0000", "vendor 6.1 = 单节点三核")),
    ("不得出现 npu@fdad0000（同上）",
     pk.r_absent("/npu@fdad0000", "vendor 6.1 = 单节点三核")),
]))

# ── ⑧ 板载外设 ────────────────────────────────────────────────
GROUPS.append(("板载外设", [
    ("WiFi 上电脚 wifi_regon = GPIO3_PB1 高有效 + 常开",
     pk.r_gpio("/wifi_regon", "gpio", "gpio3", PB1, AH)),
    ("wifi_regon 常开（模组 reload 期间也不能掉电）",
     pk.r_has_bool("/wifi_regon", "regulator-always-on")),
    ("USB-C PD = hynetek,husb311（i2c6@0x4e）",
     pk.r_str("/i2c6/husb311@4e", "compatible", "hynetek,husb311")),
    ("RTC = haoyu,hym8563（i2c2@0x51）",
     pk.r_str("/i2c2/hym8563@51", "compatible", "haoyu,hym8563")),
    ("音频 codec = everest,es8388（i2c7@0x11）",
     pk.r_str("/i2c7/es8388@11", "compatible", "everest,es8388")),
]))


def synth_tree():
    """合成"已知正确"的 H88K 树（路径照真机；phandle 内部自洽）。"""
    SY = {
        "gmac0": "/ethernet@fe1b0000", "mdio0": "/ethernet@fe1b0000/mdio",
        "pcie2x1l0": "/pcie@fe170000", "pcie2x1l1": "/pcie@fe180000",
        "pcie2x1l2": "/pcie@fe190000", "pcie3x4": "/pcie@fe150000",
        "sdhci": "/mmc@fe2e0000", "sdmmc": "/mmc@fe2c0000",
        "hdmi0": "/hdmi@fde80000", "hdmi1": "/hdmi@fdea0000",
        "hdmirx_ctrler": "/hdmirx-controller@fdee0000",
        "gpu": "/gpu@fb000000", "vdpu": "/vdpu@fdb50400",
        "av1d": "/av1d@fdc70000", "av1d_mmu": "/iommu@fdca0000",
        "avsd": "/avsd-plus@fdb51000",
        "rknpu": "/npu@fdab0000", "rknpu_mmu": "/iommu@fdab9000",
        "gpio0": "/pinctrl/gpio@fd8a0000", "gpio3": "/pinctrl/gpio@fec40000",
        "gpio4": "/pinctrl/gpio@fec50000",
        "uart2": "/serial@feb50000",
        "vcc3v3_pcie30": "/vcc3v3-pcie30", "vcc3v3_m2_sata": "/vcc3v3-m2-sata",
        "wifi_regon": "/wifi-regon",
        "i2c2": "/i2c@feaa0000", "i2c6": "/i2c@fec80000", "i2c7": "/i2c@fec90000",
    }
    # ⚠ phandle 键必须是真实路径（写 label 路径会凭空多造节点，正例直接假红）
    ph = {
        "/pinctrl/gpio@fd8a0000": 0x11, "/pinctrl/gpio@fec40000": 0x13,
        "/pinctrl/gpio@fec50000": 0x14,
        "/ethernet@fe1b0000/mdio/phy@1": 0x21,
        "/vcc3v3-pcie30": 0x31,
    }
    t = {
        "/": {"model": _s("HINLINK H88K"),
              "compatible": _s("hinlink,h88k") + _s("rockchip,rk3588")},
        "/__symbols__": syms(SY),
        "/chosen": {"stdout-path": _s("serial2:1500000n8")},
        "/serial@feb50000": {"status": _s("okay")},
        "/ethernet@fe1b0000": {
            "status": _s("okay"), "phy-mode": _s("rgmii-rxid"),
            "clock_in_out": _s("output"), "tx_delay": _p32(0x44),
            "snps,reset-gpio": _p32(0x14, PB3, AL), "snps,reset-active-low": b"",
            "snps,reset-delays-us": _p32(0, 20000, 100000),
            "phy-handle": _p32(0x21),
        },
        "/ethernet@fe1b0000/mdio/phy@1": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(1),
            "eee-broken-1000t": b"", "phandle": _p32(0x21),
        },
        "/pcie@fe170000": {"status": _s("okay"), "num-lanes": _p32(1),
                           "reset-gpios": _p32(0x11, PB0, AH)},
        "/pcie@fe180000": {"status": _s("okay"), "reset-gpios": _p32(0x14, PA2, AH)},
        "/pcie@fe190000": {"status": _s("okay"), "reset-gpios": _p32(0x14, PA5, AH)},
        "/pcie@fe150000": {"status": _s("okay"), "num-lanes": _p32(4),
                           "reset-gpios": _p32(0x14, PB6, AH),
                           "vpcie3v3-supply": _p32(0x31)},
        "/vcc3v3-pcie30": {"compatible": _s("regulator-fixed"), "enable-active-high": b"",
                           "gpios": _p32(0x13, PD5, AH), "phandle": _p32(0x31)},
        "/vcc3v3-m2-sata": {"compatible": _s("regulator-fixed"), "enable-active-high": b"",
                            "regulator-always-on": b"", "gpios": _p32(0x14, PA4, AH)},
        "/mmc@fe2e0000": {"status": _s("okay"), "bus-width": _p32(8),
                          "non-removable": b"", "mmc-hs400-1_8v": b""},
        "/mmc@fe2c0000": {"bus-width": _p32(4), "no-mmc": b""},
        "/hdmi@fde80000": {"status": _s("okay"), "enable-gpios": _p32(0x14, PB1, AH)},
        "/hdmi@fdea0000": {"status": _s("okay"), "enable-gpios": _p32(0x14, PB2, AH)},
        "/hdmirx-controller@fdee0000": {"status": _s("okay")},
        "/gpu@fb000000": {"status": _s("okay"),
                          "compatible": _s("arm,mali-bifrost")},
        "/vdpu@fdb50400": {"status": _s("okay")},
        "/av1d@fdc70000": {"status": _s("okay"), "compatible": _s("rockchip,av1-decoder")},
        "/iommu@fdca0000": {"status": _s("okay")},
        "/avsd-plus@fdb51000": {"status": _s("okay")},
        "/npu@fdab0000": {"status": _s("okay"), "iommus": _p32(0x41, 0x80),
                          "compatible": _s("rockchip,rk3588-rknpu")},
        "/iommu@fdab9000": {"status": _s("okay")},
        "/wifi-regon": {"compatible": _s("regulator-fixed"), "enable-active-high": b"",
                        "regulator-always-on": b"", "gpio": _p32(0x13, PB1, AH)},
        "/i2c@fec80000/husb311@4e": {"compatible": _s("hynetek,husb311"), "reg": _p32(0x4e)},
        "/i2c@feaa0000/hym8563@51": {"compatible": _s("haoyu,hym8563"), "reg": _p32(0x51)},
        "/i2c@fec90000/es8388@11": {
            "compatible": _s("everest,es8388") + _s("everest,es8323"),
            "reg": _p32(0x11),
        },
    }
    for path, handle in ph.items():
        t.setdefault(path, {})["phandle"] = _p32(handle)
    return t


def extra_variants():
    """自动生成不了的负例（节点凭空出现型）。"""
    base = synth_tree()

    def add(path, props):
        t = {k: dict(v) for k, v in base.items()}
        t[path] = props
        return t

    return [
        ("加 /npu@fdac0000（5.10 分核形态）", add("/npu@fdac0000", {"status": _s("okay")})),
        ("加 /npu@fdad0000（5.10 分核形态）", add("/npu@fdad0000", {"status": _s("okay")})),
        # r_off 型判据（本板 DTS 里没有该节点）只能被"加回来且 okay"打红
        ("把 /fiq-debugger 加回来并开成 okay", add("/fiq-debugger", {"status": _s("okay")})),
    ]


if __name__ == "__main__":
    sys.exit(pk.main(sys.argv, BOARD, GROUPS, synth_tree, extra_variants()))
