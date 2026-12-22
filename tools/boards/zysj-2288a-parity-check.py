#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""众云世纪 ZYSJ2288A（RK3588）板级 DTB 判据。

只断言「本仓改过 / 覆写过 / 踩过坑」的项；官方默认值不断言。

本板形态（与兄弟板的关键差异，改判据前先看这里）：
  · 两个千兆口**全部是 PCIe 网卡**：pcie2x1l0 @fe170000（Gbps 口 1）与
    pcie2x1l1 @fe180000（Gbps 口 2，带 rtl8111_isolate pinctrl）；
    原生 gmac0/gmac1 出厂全 disabled（判据把这条钉死）；
  · SATA 只有 sata0 @fe210000 开（其余两路 disabled），combphy0/1/2 全开，
    SATA/PCIe 供电由 pcie_sata_pwr 常开（GPIO4_PC4 高有效，按原厂私有节点默认值语义）；system_5v0_en(GPIO1_PB1)/system_3v3_en(GPIO3_PD5) 同样常开高有效；
  · 显示：eDP0 @fdec0000（force-hpd + simple-panel 1920x1080@148.5MHz）+
    HDMI1 @fdea0000（enable GPIO4_PB7）；HDMI0 / DP0 出厂 disabled；
  · 面板背光 = pwm13 @febf0010（enable GPIO4_PA7，pwm-names="lvds"）；
  · 音频：RT5616（i2c8@0x1b）+ HDMI1 声卡 + HDMIIN 声卡（hdmirx_ctrler）；
  · RTC hym8563（i2c6@0x51）带 GPIO0_PB0 中断（低有效）与 wakeup-source，
    同时给 SDIO 作 32.768kHz 时钟（sdio-pwrseq clocks = hym8563）；
  · 板载 WiFi 为 SDIO 模组（原厂未标型号），vendor 侧暂按未启用登记；
  · USB3 host3_0 出厂 disabled；SoC wdt disabled；NPU 开、AV1D 保持 disabled；
  · 原厂 DTB 还启用：JPEGE/RGA3/RGA2/VEPU/AVSD、can1（can1m1）、
    hdmirx_ctrler + hdmiin-sound、wlan/bluetooth platdata、rockchip-suspend
    （sleep-mode-config=1，wakeup-config=0x100）。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "lib"))
import paritykit as pk  # noqa: E402
from paritykit import _p32, _s, syms  # noqa: E402

BOARD = "zysj-2288a"

# Rockchip 全局引脚号
PA0, PA2, PA7 = 0, 2,7
PB0, PB1, PB2, PB4, PB5, PB7 = 8, 9, 10, 12, 13, 15
PC1, PC2, PC3, PC4 = 17, 18, 19, 20
PD5 = 29

AH, AL = 0, 1


def ph_in(path, prop, target):
    """pinctrl-0 这类多 phandle 属性：断言列表里至少含 target。"""
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n[path].get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        got = [ph.get(c) for c in pk.cells(v)]
        if target not in got:
            return "%s %s 指向 %s，期望含 %s" % (path, prop, got, target)
        return None
    return rule


GROUPS = []

# ── ① 身份与控制台 ────────────────────────────────────────────
GROUPS.append(("身份与控制台", [
    ("root.model = Rockchip RK3588 ZYSJ 2288A V10 Board",
     pk.r_str("/", "model", "Rockchip RK3588 ZYSJ 2288A V10 Board")),
    ("root.compatible 含 rockchip,rk3588-ZYSJ-2288A-v10",
     pk.r_str_any("/", "compatible", "rockchip,rk3588-ZYSJ-2288A-v10")),
    ("root.compatible 含 rockchip,rk3588",
     pk.r_str_any("/", "compatible", "rockchip,rk3588")),
    ("chosen 无 bootargs（不覆盖引导器 root=UUID）",
     pk.r_not_has("/chosen", "bootargs")),
    ("chosen.stdout-path = serial2:1500000n8（ttyS2 控制台）",
     pk.r_str("/chosen", "stdout-path", "serial2:1500000n8")),
    ("fiq-debugger 必须不存在或 disabled（占住 uart2 就没有 ttyS2）",
     pk.r_off("/fiq-debugger", "fiq-debugger 一旦 okay 就独占 uart2")),
    ("uart2 okay", pk.r_status("/serial@feb50000", "okay")),
]))

# ── ② 网口：双口均在 PCIe，原生 GMAC 全关 ──────────────────────
GROUPS.append(("双千兆PCIe网口", [
    ("gmac0 必须 disabled（原生 MAC 不开）",
     pk.r_status("/ethernet@fe1b0000", "disabled")),
    ("gmac1 必须 disabled（原生 MAC 不开）",
     pk.r_status("/ethernet@fe1c0000", "disabled")),
    ("pcie2x1l0 okay（第一网口）", pk.r_status("/pcie@fe170000", "okay")),
    ("pcie2x1l0 max-link-speed=2", pk.r_cells("/pcie@fe170000", "max-link-speed", 2)),
    ("pcie2x1l0 num-lanes=1", pk.r_cells("/pcie@fe170000", "num-lanes", 1)),
    ("pcie2x1l0 domain=2", pk.r_cells("/pcie@fe170000", "linux,pci-domain", 2)),
    ("pcie2x1l0 bus-range = <0x20 0x2f>（eth 0002:21:00.0）",
     pk.r_cells_all("/pcie@fe170000", "bus-range", [0x20, 0x2f])),
    ("pcie2x1l0 phys → combphy1_ps（/phy@fee10000）",
     pk.r_ph("/pcie@fe170000", "phys", "/phy@fee10000")),
    ("pcie2x1l0 reset = GPIO1_PB4 高有效",
     pk.r_gpio("/pcie@fe170000", "reset-gpios", "gpio1", PB4, AH)),
    ("pcie2x1l0 pinctrl-0 含 pcie2x1l0-perstn（独立 GPIO 组）",
     ph_in("/pcie@fe170000", "pinctrl-0", "/pinctrl/pcie-perstn/pcie2x1l0-perstn")),
    ("pcie2x1l0 vpcie3v3-supply → pcie-sata-pwr",
     pk.r_ph("/pcie@fe170000", "vpcie3v3-supply", "/pcie-sata-pwr")),
    ("pcie2x1l1 okay（第二网口）", pk.r_status("/pcie@fe180000", "okay")),
    ("pcie2x1l1 num-lanes=1", pk.r_cells("/pcie@fe180000", "num-lanes", 1)),
    ("pcie2x1l1 domain=3", pk.r_cells("/pcie@fe180000", "linux,pci-domain", 3)),
    ("pcie2x1l1 bus-range = <0x30 0x3f>（eth 0003:31:00.0）",
     pk.r_cells_all("/pcie@fe180000", "bus-range", [0x30, 0x3f])),
    ("pcie2x1l1 phys → combphy2_psu（/phy@fee20000）",
     pk.r_ph("/pcie@fe180000", "phys", "/phy@fee20000")),
    ("pcie2x1l1 reset = GPIO4_PA2 高有效",
     pk.r_gpio("/pcie@fe180000", "reset-gpios", "gpio4", PA2, AH)),
    ("pcie2x1l1 max-link-speed=2", pk.r_cells("/pcie@fe180000", "max-link-speed", 2)),
    ("pcie2x1l1 pinctrl-0 含 rtl8111_isolate（隔离脚）",
     ph_in("/pcie@fe180000", "pinctrl-0", "/pinctrl/rtl8111/rtl8111-isolate")),
    ("pcie2x1l1 pinctrl-0 含 pcie2x1l1-perstn（独立 GPIO 组）",
     ph_in("/pcie@fe180000", "pinctrl-0", "/pinctrl/pcie-perstn/pcie2x1l1-perstn")),
    ("pcie2x1l1 vpcie3v3-supply → pcie-sata-pwr",
     pk.r_ph("/pcie@fe180000", "vpcie3v3-supply", "/pcie-sata-pwr")),
    ("pcie2x1l2 必须 disabled", pk.r_status("/pcie@fe190000", "disabled")),
    ("pcie3x4 必须 disabled", pk.r_status("/pcie@fe150000", "disabled")),
    ("pcie3x2 必须 disabled", pk.r_status("/pcie@fe160000", "disabled")),
]))

# ── ③ 存储：SATA0 + eMMC + SD + SDIO ──────────────────────────
GROUPS.append(("存储与SATA", [
    ("sata0 okay（唯一 SATA 口）", pk.r_status("/sata@fe210000", "okay")),
    ("sata0 compatible 含 rockchip,rk-ahci",
     pk.r_str_any("/sata@fe210000", "compatible", "rockchip,rk-ahci")),
    ("sata0 phys → combphy0_ps（/phy@fee00000，PHY_TYPE_SATA）",
     pk.r_ph("/sata@fe210000", "phys", "/phy@fee00000")),
    ("sata0 phy-names = sata-phy", pk.r_str("/sata@fe210000", "phy-names", "sata-phy")),
    ("sata0 ports-implemented=1（AHCI 单口）",
     pk.r_cells("/sata@fe210000", "ports-implemented", 1)),
    ("sata1 必须 disabled", pk.r_status("/sata@fe220000", "disabled")),
    ("sata2 必须 disabled", pk.r_status("/sata@fe230000", "disabled")),
    ("combphy0_ps okay（sata0 / pcie2x1l2 共用）", pk.r_status("/phy@fee00000", "okay")),
    ("combphy1_ps okay（pcie2x1l0）", pk.r_status("/phy@fee10000", "okay")),
    ("combphy2_psu okay（pcie2x1l1 / usbhost3）", pk.r_status("/phy@fee20000", "okay")),
    ("eMMC(sdhci) okay", pk.r_status("/mmc@fe2e0000", "okay")),
    ("eMMC bus-width=8", pk.r_cells("/mmc@fe2e0000", "bus-width", 8)),
    ("eMMC HS400 1.8V", pk.r_has_bool("/mmc@fe2e0000", "mmc-hs400-1_8v")),
    ("eMMC HS400 enhanced-strobe", pk.r_has_bool("/mmc@fe2e0000", "mmc-hs400-enhanced-strobe")),
    ("SDIO(sdio) okay", pk.r_status("/mmc@fe2d0000", "okay")),
    ("sdio bus-width=4", pk.r_cells("/mmc@fe2d0000", "bus-width", 4)),
    ("sdio non-removable", pk.r_has_bool("/mmc@fe2d0000", "non-removable")),
    ("sdio no-sd（SDIO 专用）", pk.r_has_bool("/mmc@fe2d0000", "no-sd")),
    ("sdio no-mmc", pk.r_has_bool("/mmc@fe2d0000", "no-mmc")),
    ("sdio supports-SDIO", pk.r_has_bool("/mmc@fe2d0000", "supports-SDIO")),
    ("sdio sd-uhs-sdr104", pk.r_has_bool("/mmc@fe2d0000", "sd-uhs-sdr104")),
    ("sdio mmc-pwrseq → sdio_pwrseq", pk.r_ph("/mmc@fe2d0000", "mmc-pwrseq", "/sdio-pwrseq")),
    ("SD 槽(sdmmc) okay", pk.r_status("/mmc@fe2c0000", "okay")),
    ("SD 槽 bus-width=4", pk.r_cells("/mmc@fe2c0000", "bus-width", 4)),
    ("SD 槽 no-sdio", pk.r_has_bool("/mmc@fe2c0000", "no-sdio")),
    ("SD 槽 no-mmc", pk.r_has_bool("/mmc@fe2c0000", "no-mmc")),
]))

# ── ④ 板级供电轨 ──────────────────────────────────────────────
GROUPS.append(("板级供电", [
    ("pcie-sata-pwr 常开（SATA/PCIe 3.3V）",
     pk.r_has_bool("/pcie-sata-pwr", "regulator-always-on")),
    ("pcie-sata-pwr boot-on", pk.r_has_bool("/pcie-sata-pwr", "regulator-boot-on")),
    ("pcie-sata-pwr enable-active-high（原厂私有节点默认值 1=高=开）",
     pk.r_has_bool("/pcie-sata-pwr", "enable-active-high")),
    ("pcie-sata-pwr 使能 = GPIO4_PC4 高有效",
     pk.r_gpio("/pcie-sata-pwr", "gpio", "gpio4", PC4, AH)),
    ("pcie-sata-pwr pinctrl-0 → pcie-sata-pwr-en",
     pk.r_ph("/pcie-sata-pwr", "pinctrl-0", "/pinctrl/pcie-sata-pwr/pcie-sata-pwr-en")),
    ("pcie-sata-pwr vin → vcc12v-dcin",
     pk.r_ph("/pcie-sata-pwr", "vin-supply", "/vcc12v-dcin")),
    ("system-5v0-en 常开（原厂 system_5v0_en）",
     pk.r_has_bool("/system-5v0-en", "regulator-always-on")),
    ("system-5v0-en boot-on", pk.r_has_bool("/system-5v0-en", "regulator-boot-on")),
    ("system-5v0-en enable-active-high",
     pk.r_has_bool("/system-5v0-en", "enable-active-high")),
    ("system-5v0-en 使能 = GPIO1_PB1 高有效",
     pk.r_gpio("/system-5v0-en", "gpio", "gpio1", PB1, AH)),
    ("system-5v0-en pinctrl-0 → system-5v0-en-pin",
     pk.r_ph("/system-5v0-en", "pinctrl-0", "/pinctrl/system-power/system-5v0-en-pin")),
    ("system-5v0-en vin → vcc12v-dcin",
     pk.r_ph("/system-5v0-en", "vin-supply", "/vcc12v-dcin")),
    ("system-3v3-en 常开（原厂 system_3v3_en）",
     pk.r_has_bool("/system-3v3-en", "regulator-always-on")),
    ("system-3v3-en boot-on", pk.r_has_bool("/system-3v3-en", "regulator-boot-on")),
    ("system-3v3-en enable-active-high",
     pk.r_has_bool("/system-3v3-en", "enable-active-high")),
    ("system-3v3-en 使能 = GPIO3_PD5 高有效",
     pk.r_gpio("/system-3v3-en", "gpio", "gpio3", PD5, AH)),
    ("system-3v3-en pinctrl-0 → system-3v3-en-pin",
     pk.r_ph("/system-3v3-en", "pinctrl-0", "/pinctrl/system-power/system-3v3-en-pin")),
    ("system-3v3-en vin → vcc12v-dcin",
     pk.r_ph("/system-3v3-en", "vin-supply", "/vcc12v-dcin")),
    ("vcc12v-dcin 常开（网口/SATA 供电上游）",
     pk.r_has_bool("/vcc12v-dcin", "regulator-always-on")),
    ("vcc5v0-host 常开（USB host 5V）",
     pk.r_has_bool("/vcc5v0-host", "regulator-always-on")),
    ("vcc5v0-host 使能 = GPIO4_PC3 高有效",
     pk.r_gpio("/vcc5v0-host", "gpio", "gpio4", PC3, AH)),
    ("vcc5v0-otg enable-active-high",
     pk.r_has_bool("/vcc5v0-otg", "enable-active-high")),
    ("vcc5v0-otg 使能 = GPIO4_PC1 高有效",
     pk.r_gpio("/vcc5v0-otg", "gpio", "gpio4", PC1, AH)),
    ("vcc3v3-lcd-edp0 boot-on", pk.r_has_bool("/vcc3v3-lcd-edp0", "regulator-boot-on")),
    ("vcc3v3-lcd-edp0 使能 = GPIO2_PC4 高有效",
     pk.r_gpio("/vcc3v3-lcd-edp0", "gpio", "gpio2", PC4, AH)),
    ("sdio-pwrseq compatible = mmc-pwrseq-simple",
     pk.r_str("/sdio-pwrseq", "compatible", "mmc-pwrseq-simple")),
    ("sdio-pwrseq 复位 = GPIO0_PC4 低有效",
     pk.r_gpio("/sdio-pwrseq", "reset-gpios", "gpio0", PC4, AL)),
    ("sdio-pwrseq 时钟 → hym8563",
     pk.r_ph("/sdio-pwrseq", "clocks", "/i2c@fec80000/hym8563@51")),
    ("sdio-pwrseq 上电延迟 = 200ms",
     pk.r_cells("/sdio-pwrseq", "post-power-on-delay-ms", 200)),
]))

# ── ⑤ 面板 LED / 风扇 / 背光 / eDP 面板 ──────────────────────
GROUPS.append(("LED与面板", [
    ("work LED = GPIO3_PB7 高有效",
     pk.r_gpio("/leds/work", "gpios", "gpio3", PB7, AH)),
    ("work LED trigger=heartbeat",
     pk.r_str("/leds/work", "linux,default-trigger", "heartbeat")),
    ("pwm-fan compatible = pwm-fan", pk.r_str("/pwm-fan", "compatible", "pwm-fan")),
    ("pwm-fan okay", pk.r_status("/pwm-fan", "okay")),
    ("pwm-fan pwms → pwm2", pk.r_ph("/pwm-fan", "pwms", "/pwm@fd8b0020")),
    ("pwm2 okay（风扇 PWM）", pk.r_status("/pwm@fd8b0020", "okay")),
    ("pwm13 okay（背光 PWM）", pk.r_status("/pwm@febf0010", "okay")),
    ("backlight compatible = pwm-backlight",
     pk.r_str("/backlight", "compatible", "pwm-backlight")),
    ("backlight okay", pk.r_status("/backlight", "okay")),
    ("backlight enable = GPIO4_PA7 高有效",
     pk.r_gpio("/backlight", "enable-gpios", "gpio4", PA7, AH)),
    ("backlight pwm-names = lvds", pk.r_str("/backlight", "pwm-names", "lvds")),
    ("backlight pwms → pwm13", pk.r_ph("/backlight", "pwms", "/pwm@febf0010")),
    ("backlight power-supply → vcc3v3-lcd-edp0",
     pk.r_ph("/backlight", "power-supply", "/vcc3v3-lcd-edp0")),
    ("backlight default-brightness-level = 200",
     pk.r_cells("/backlight", "default-brightness-level", 200)),
    ("panel-edp0 compatible = simple-panel",
     pk.r_str("/panel-edp0", "compatible", "simple-panel")),
    ("panel-edp0 okay", pk.r_status("/panel-edp0", "okay")),
    ("panel-edp0 backlight → /backlight",
     pk.r_ph("/panel-edp0", "backlight", "/backlight")),
    ("panel-edp0 power-supply → vcc3v3-lcd-edp0",
     pk.r_ph("/panel-edp0", "power-supply", "/vcc3v3-lcd-edp0")),
    ("panel-edp0 width-mm = 129", pk.r_cells("/panel-edp0", "width-mm", 129)),
    ("panel-edp0 height-mm = 171", pk.r_cells("/panel-edp0", "height-mm", 171)),
    ("panel-edp0 接入 eDP0 port@1（remote-endpoint 双向绑定）",
     pk.r_ph("/panel-edp0/port/endpoint", "remote-endpoint",
             "/edp@fdec0000/ports/port@1/endpoint")),
    ("eDP0 port@1 endpoint 回指 panel-edp0",
     pk.r_ph("/edp@fdec0000/ports/port@1/endpoint", "remote-endpoint",
             "/panel-edp0/port/endpoint")),
]))

# ── ⑥ eDP 面板时序（1920x1080@148.5MHz）──────────────────────
GROUPS.append(("eDP时序", [
    ("clock-frequency = 148500000",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "clock-frequency", 148500000)),
    ("hactive = 1920",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "hactive", 1920)),
    ("vactive = 1080",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "vactive", 1080)),
    ("hfront-porch = 118",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "hfront-porch", 118)),
    ("hsync-len = 70",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "hsync-len", 70)),
    ("hback-porch = 78",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "hback-porch", 78)),
    ("vfront-porch = 10",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "vfront-porch", 10)),
    ("vsync-len = 10",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "vsync-len", 10)),
    ("vback-porch = 25",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "vback-porch", 25)),
    ("hsync-active = 0（低有效）",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "hsync-active", 0)),
    ("vsync-active = 0（低有效）",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "vsync-active", 0)),
    ("de-active = 0（低有效）",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "de-active", 0)),
    ("pixelclk-active = 0",
     pk.r_cells("/panel-edp0/display-timings/edp-timing0", "pixelclk-active", 0)),
]))

# ── ⑦ 显示控制 ────────────────────────────────────────────────
GROUPS.append(("显示", [
    ("edp0 okay", pk.r_status("/edp@fdec0000", "okay")),
    ("edp0 force-hpd（eDP 面板无 HPD 脚）",
     pk.r_has_bool("/edp@fdec0000", "force-hpd")),
    ("edp0 phys → hdptxphy0", pk.r_ph("/edp@fdec0000", "phys", "/phy@fed60000")),
    ("hdptxphy0 okay", pk.r_status("/phy@fed60000", "okay")),
    ("hdmi1 okay", pk.r_status("/hdmi@fdea0000", "okay")),
    ("hdmi1 enable = GPIO4_PB7 高有效",
     pk.r_gpio("/hdmi@fdea0000", "enable-gpios", "gpio4", PB7, AH)),
    ("hdmi1 pinctrl-0 首个 = hdmim2_tx1_cec",
     pk.r_ph("/hdmi@fdea0000", "pinctrl-0", "/pinctrl/hdmi/hdmim2-tx1-cec")),
    ("hdmi1 phys → hdptxphy_hdmi1", pk.r_ph("/hdmi@fdea0000", "phys", "/hdmiphy@fed70000")),
    ("hdmiphy@fed70000 okay", pk.r_status("/hdmiphy@fed70000", "okay")),
    ("hdmiphy@fed60000 必须 disabled（eDP 用 usbdp phy）",
     pk.r_status("/hdmiphy@fed60000", "disabled")),
    ("hdptxphy1 必须 disabled", pk.r_status("/phy@fed70000", "disabled")),
    ("hdmi0 必须 disabled", pk.r_status("/hdmi@fde80000", "disabled")),
    ("dp0 必须 disabled", pk.r_status("/dp@fde50000", "disabled")),
    ("route_edp0 okay", pk.r_status("/display-subsystem/route/route-edp0", "okay")),
    ("route_hdmi1 okay", pk.r_status("/display-subsystem/route/route-hdmi1", "okay")),
    ("route_hdmi0 必须 disabled", pk.r_status("/display-subsystem/route/route-hdmi0", "disabled")),
    ("route_dp0 必须 disabled", pk.r_status("/display-subsystem/route/route-dp0", "disabled")),
]))

# ── ⑧ 音频（RT5616 + HDMI1）──────────────────────────────────
GROUPS.append(("音频", [
    ("rt5616-sound compatible = simple-audio-card",
     pk.r_str("/rt5616-sound", "compatible", "simple-audio-card")),
    ("rt5616-sound 卡名 = realtek,rt5616-codec",
     pk.r_str("/rt5616-sound", "simple-audio-card,name", "realtek,rt5616-codec")),
    ("rt5616 hp-det = GPIO2_PB5 高有效",
     pk.r_gpio("/rt5616-sound", "simple-audio-card,hp-det-gpios", "gpio2", PB5, AH)),
    ("rt5616 mclk-fs = 512",
     pk.r_cells("/rt5616-sound", "simple-audio-card,mclk-fs", 512)),
    ("i2c8 okay（RT5616 总线）", pk.r_status("/i2c@feca0000", "okay")),
    ("RT5616 codec = realtek,rt5616（i2c8@0x1b）",
     pk.r_str("/i2c@feca0000/audio-codec@1b", "compatible", "realtek,rt5616")),
    ("RT5616 reg = 0x1b", pk.r_cells("/i2c@feca0000/audio-codec@1b", "reg", 0x1b)),
    ("hdmi1-sound okay", pk.r_status("/hdmi1-sound", "okay")),
    ("hdmi1-sound compatible = rockchip,hdmi",
     pk.r_str("/hdmi1-sound", "compatible", "rockchip,hdmi")),
    ("hdmi1-sound mclk-fs = 128",
     pk.r_cells("/hdmi1-sound", "rockchip,mclk-fs", 128)),
    ("hdmi1-sound 卡名 = rockchip-hdmi1",
     pk.r_str("/hdmi1-sound", "rockchip,card-name", "rockchip-hdmi1")),
]))

# ── ⑨ RTC / USB / 加速器 / 看门狗 ─────────────────────────────
GROUPS.append(("RTC与USB", [
    ("RTC = haoyu,hym8563（i2c6@0x51）",
     pk.r_str("/i2c@fec80000/hym8563@51", "compatible", "haoyu,hym8563")),
    ("RTC wakeup-source", pk.r_has_bool("/i2c@fec80000/hym8563@51", "wakeup-source")),
    ("RTC pinctrl-0 → hym8563_int",
     pk.r_ph("/i2c@fec80000/hym8563@51", "pinctrl-0", "/pinctrl/hym8563/hym8563-int")),
    ("RTC 中断父节点 = gpio0",
     pk.r_ph("/i2c@fec80000/hym8563@51", "interrupt-parent", "gpio0")),
    ("RTC 中断 = GPIO0_PB0 低有效",
     pk.r_cells_all("/i2c@fec80000/hym8563@51", "interrupts", [PB0, 8])),
    ("u2phy0_otg vbus-supply → vcc5v0-otg",
     pk.r_ph("/syscon@fd5d0000/usb2-phy@0/otg-port", "vbus-supply", "/vcc5v0-otg")),
    ("u2phy1_otg phy-supply → vcc5v0-host",
     pk.r_ph("/syscon@fd5d4000/usb2-phy@4000/otg-port", "phy-supply", "/vcc5v0-host")),
    ("u2phy2_host phy-supply → vcc5v0-host",
     pk.r_ph("/syscon@fd5d8000/usb2-phy@8000/host-port", "phy-supply", "/vcc5v0-host")),
    ("u2phy3_host phy-supply → vcc5v0-host",
     pk.r_ph("/syscon@fd5dc000/usb2-phy@c000/host-port", "phy-supply", "/vcc5v0-host")),
    ("usbdrd3_0(otg) okay", pk.r_status("/usbdrd3_0/usb@fc000000", "okay")),
    ("usbdrd3_0 dr_mode=otg",
     pk.r_str("/usbdrd3_0/usb@fc000000", "dr_mode", "otg")),
    ("usbdrd3_1(host) okay", pk.r_status("/usbdrd3_1/usb@fc400000", "okay")),
    ("usbdrd3_1 dr_mode=host",
     pk.r_str("/usbdrd3_1/usb@fc400000", "dr_mode", "host")),
    ("usbhost3_0 必须 disabled（combphy2 给 pcie2x1l1）",
     pk.r_status("/usbhost3_0", "disabled")),
]))

GROUPS.append(("加速器与看门狗", [
    ("gpu okay", pk.r_status("/gpu@fb000000", "okay")),
    ("gpu compatible 含 arm,mali-bifrost（kbase 只认这一串）",
     pk.r_str_any("/gpu@fb000000", "compatible", "arm,mali-bifrost")),
    ("NPU okay", pk.r_status("/npu@fdab0000", "okay")),
    ("NPU compatible = rockchip,rk3588-rknpu",
     pk.r_str("/npu@fdab0000", "compatible", "rockchip,rk3588-rknpu")),
    ("NPU IOMMU okay", pk.r_status("/iommu@fdab9000", "okay")),
    ("av1d 保持原厂 disabled（不擅自打开）",
     pk.r_status("/av1d@fdc70000", "disabled")),
    ("av1d_mmu okay", pk.r_status("/iommu@fdca0000", "okay")),
    ("不得出现 5.10 分核 npu@fdac0000", pk.r_absent("/npu@fdac0000", "vendor 6.1 = 单节点三核")),
    ("不得出现 5.10 分核 npu@fdad0000", pk.r_absent("/npu@fdad0000", "vendor 6.1 = 单节点三核")),
    ("SoC 看门狗必须 disabled（原厂 disabled）",
     pk.r_status("/watchdog@feaf0000", "disabled")),
]))


# ── ⑩ 原厂启用的媒体 / CAN / HDMI IN / 无线 / 休眠 ────────────
GROUPS.append(("媒体CANHDMIIN无线休眠", [
    ("jpege_ccu okay（原厂 JPEGE 编解码）", pk.r_status("/jpege-ccu", "okay")),
    ("jpege0 okay", pk.r_status("/jpege-core@fdba0000", "okay")),
    ("jpege1 okay", pk.r_status("/jpege-core@fdba4000", "okay")),
    ("jpege2 okay", pk.r_status("/jpege-core@fdba8000", "okay")),
    ("jpege3 okay", pk.r_status("/jpege-core@fdbac000", "okay")),
    ("rga3_core0 okay", pk.r_status("/rga@fdb60000", "okay")),
    ("rga3_core1 okay", pk.r_status("/rga@fdb70000", "okay")),
    ("rga2 okay", pk.r_status("/rga@fdb80000", "okay")),
    ("vepu okay（原厂启用）", pk.r_status("/vepu@fdb50000", "okay")),
    ("avsd_plus okay（原厂启用）", pk.r_status("/avsd-plus@fdb51000", "okay")),
    ("can0 必须 disabled（原厂）", pk.r_status("/can@fea50000", "disabled")),
    ("can1 okay（原厂唯一启用的 CAN）", pk.r_status("/can@fea60000", "okay")),
    ("can1 pinctrl-0 → can1m1-pins",
     pk.r_ph("/can@fea60000", "pinctrl-0", "/pinctrl/can1/can1m1-pins")),
    ("can2 必须 disabled（原厂）", pk.r_status("/can@fea70000", "disabled")),
    ("hdmirx_ctrler okay", pk.r_status("/hdmirx-controller@fdee0000", "okay")),
    ("hdmirx_ctrler #sound-dai-cells=1",
     pk.r_cells("/hdmirx-controller@fdee0000", "#sound-dai-cells", 1)),
    ("hdmirx_ctrler hpd-trigger-level=1",
     pk.r_cells("/hdmirx-controller@fdee0000", "hpd-trigger-level", 1)),
    ("hdmirx det = GPIO1_PD5 低有效",
     pk.r_gpio("/hdmirx-controller@fdee0000", "hdmirx-det-gpios", "gpio1", PD5, AL)),
    ("hdmirx pinctrl-0 含 hdmim1-rx",
     ph_in("/hdmirx-controller@fdee0000", "pinctrl-0", "/pinctrl/hdmi/hdmim1-rx")),
    ("hdmirx pinctrl-0 含 hdmirx-det",
     ph_in("/hdmirx-controller@fdee0000", "pinctrl-0", "/pinctrl/hdmirx/hdmirx-det")),
    ("hdmiin-sound okay", pk.r_status("/hdmiin-sound", "okay")),
    ("hdmiin-sound compatible = rockchip,hdmi",
     pk.r_str("/hdmiin-sound", "compatible", "rockchip,hdmi")),
    ("hdmiin-sound mclk-fs=128",
     pk.r_cells("/hdmiin-sound", "rockchip,mclk-fs", 128)),
    ("hdmiin-sound cpu → i2s7_8ch",
     pk.r_ph("/hdmiin-sound", "rockchip,cpu", "/i2s@fddf8000")),
    ("hdmiin-sound codec → hdmirx_ctrler",
     pk.r_ph("/hdmiin-sound", "rockchip,codec", "/hdmirx-controller@fdee0000")),
    ("hdmiin-sound bitclock-master → hdmirx_ctrler",
     pk.r_ph("/hdmiin-sound", "rockchip,bitclock-master", "/hdmirx-controller@fdee0000")),
    ("hdmiin-sound frame-master → hdmirx_ctrler",
     pk.r_ph("/hdmiin-sound", "rockchip,frame-master", "/hdmirx-controller@fdee0000")),
    ("hdmiin-sound 卡名 = rockchip,hdmiin",
     pk.r_str("/hdmiin-sound", "rockchip,card-name", "rockchip,hdmiin")),
    ("wireless-wlan compatible = wlan-platdata",
     pk.r_str("/wireless-wlan", "compatible", "wlan-platdata")),
    ("wireless-wlan host_wake_irq = GPIO0_PB2 高有效",
     pk.r_gpio("/wireless-wlan", "WIFI,host_wake_irq", "gpio0", PB2, AH)),
    ("wireless-wlan poweren_gpio = GPIO0_PC4 高有效",
     pk.r_gpio("/wireless-wlan", "WIFI,poweren_gpio", "gpio0", PC4, AH)),
    ("wireless-wlan pinctrl-0 含 wifi-host-wake-irq",
     ph_in("/wireless-wlan", "pinctrl-0", "/pinctrl/wireless-wlan/wifi-host-wake-irq")),
    ("wireless-wlan pinctrl-0 含 wifi-poweren-gpio",
     ph_in("/wireless-wlan", "pinctrl-0", "/pinctrl/wireless-wlan/wifi-poweren-gpio")),
    ("wireless-bluetooth compatible = bluetooth-platdata",
     pk.r_str("/wireless-bluetooth", "compatible", "bluetooth-platdata")),
    ("BT reset = GPIO3_PB1 高有效",
     pk.r_gpio("/wireless-bluetooth", "BT,reset_gpio", "gpio3", PB1, AH)),
    ("BT wake = GPIO0_PA0 高有效",
     pk.r_gpio("/wireless-bluetooth", "BT,wake_gpio", "gpio0", PA0, AH)),
    ("BT wake_host_irq = GPIO3_PB4 高有效",
     pk.r_gpio("/wireless-bluetooth", "BT,wake_host_irq", "gpio3", PB4, AH)),
    ("BT uart_rts = GPIO3_PC2 低有效",
     pk.r_gpio("/wireless-bluetooth", "uart_rts_gpios", "gpio3", PC2, AL)),
    ("BT clocks → hym8563",
     pk.r_ph("/wireless-bluetooth", "clocks", "/i2c@fec80000/hym8563@51")),
    ("BT pinctrl-0 含 uart7m1-rtsn",
     ph_in("/wireless-bluetooth", "pinctrl-0", "/pinctrl/uart7/uart7m1-rtsn")),
    ("BT pinctrl-0 含 bt-reset-gpio",
     ph_in("/wireless-bluetooth", "pinctrl-0", "/pinctrl/wireless-bluetooth/bt-reset-gpio")),
    ("BT pinctrl-0 含 bt-wake-gpio",
     ph_in("/wireless-bluetooth", "pinctrl-0", "/pinctrl/wireless-bluetooth/bt-wake-gpio")),
    ("BT pinctrl-0 含 bt-irq-gpio",
     ph_in("/wireless-bluetooth", "pinctrl-0", "/pinctrl/wireless-bluetooth/bt-irq-gpio")),
    ("rockchip-suspend okay（原厂）", pk.r_status("/rockchip-suspend", "okay")),
    ("sleep-mode-config=1（仅 ARMPD，原厂值）",
     pk.r_cells("/rockchip-suspend", "rockchip,sleep-mode-config", 1)),
    ("wakeup-config=0x100（仅 GPIO，原厂值）",
     pk.r_cells("/rockchip-suspend", "rockchip,wakeup-config", 0x100)),
]))


def synth_tree():
    """合成"已知正确"的 ZYSJ-2288A 树（路径照真机；phandle 内部自洽）。"""
    SY = {
        "gpio0": "/pinctrl/gpio@fd8a0000", "gpio1": "/pinctrl/gpio@fec20000",
        "gpio2": "/pinctrl/gpio@fec30000", "gpio3": "/pinctrl/gpio@fec40000",
        "gpio4": "/pinctrl/gpio@fec50000",
        "pwm2": "/pwm@fd8b0020", "pwm13": "/pwm@febf0010",
        "hym8563": "/i2c@fec80000/hym8563@51",
        "hdmirx_ctrler": "/hdmirx-controller@fdee0000",
        "i2s7_8ch": "/i2s@fddf8000",
    }
    G0, G1, G2, G3, G4 = 0x101, 0x102, 0x103, 0x104, 0x105
    PWM2, PWM13, HYMP, HYMINT, EDPEND = 0x106, 0x107, 0x108, 0x109, 0x10a
    PANEND, V33, BLB, SDIOPWR = 0x10b, 0x10c, 0x10d, 0x10e
    HDMICEC, RTLISO, HMIPHY1, USBPHY0, V5OTG, V5HOST = 0x10f, 0x110, 0x111, 0x112, 0x113, 0x114
    CAN1PIN, HDMRX, HDMRX_DET, HDMIIN_SND, HDMIM1RX = 0x130, 0x131, 0x132, 0x133, 0x134
    WLAN_PIN, WLAN_PW, BT_RTS, BT_RST, BT_WK, BT_IRQ = 0x135, 0x136, 0x137, 0x138, 0x139, 0x13a
    I2S7, HYMCLK = 0x13b, 0x13c
    PCISATA_PIN, SYS5V_PIN, SYS3V3_PIN = 0x13d, 0x13e, 0x13f
    PERST0, PERST1, PCISATA_NODE, PHY0 = 0x143, 0x144, 0x145, 0x146

    t = {
        "/": {"model": _s("Rockchip RK3588 ZYSJ 2288A V10 Board"),
              "compatible": (_s("rockchip,rk3588-ZYSJ-2288A-v10") +
                             _s("rockchip,rk3588-evb1-lp4-v10") +
                             _s("rockchip,rk3588"))},
        "/__symbols__": syms(SY),
        "/chosen": {"stdout-path": _s("serial2:1500000n8")},
        "/serial@feb50000": {"status": _s("okay")},
        "/ethernet@fe1b0000": {"status": _s("disabled")},
        "/ethernet@fe1c0000": {"status": _s("disabled")},
        "/pcie@fe170000": {
            "status": _s("okay"), "max-link-speed": _p32(2),
            "num-lanes": _p32(1), "linux,pci-domain": _p32(2),
            "bus-range": _p32(0x20, 0x2f),
            "phys": _p32(0x140, 2),
            "reset-gpios": _p32(G1, PB4, AH),
            "pinctrl-0": _p32(PERST0),
            "vpcie3v3-supply": _p32(PCISATA_NODE),
        },
        "/pcie@fe180000": {
            "status": _s("okay"), "max-link-speed": _p32(2),
            "num-lanes": _p32(1),
            "linux,pci-domain": _p32(3),
            "bus-range": _p32(0x30, 0x3f),
            "phys": _p32(0x141, 2),
            "reset-gpios": _p32(G4, PA2, AH),
            "pinctrl-0": _p32(PERST1, RTLISO),
            "vpcie3v3-supply": _p32(PCISATA_NODE),
        },

        "/pcie@fe190000": {"status": _s("disabled")},
        "/pcie@fe150000": {"status": _s("disabled")},
        "/pcie@fe160000": {"status": _s("disabled")},
        "/sata@fe210000": {
            "status": _s("okay"),
            "compatible": _s("rockchip,rk-ahci") + _s("snps,dwc-ahci"),
            "phys": _p32(PHY0, 1), "phy-names": _s("sata-phy"),
            "ports-implemented": _p32(1),
        },
        "/sata@fe220000": {"status": _s("disabled")},
        "/sata@fe230000": {"status": _s("disabled")},
        "/phy@fee00000": {"status": _s("okay"), "phandle": _p32(PHY0)},
        "/phy@fee10000": {"status": _s("okay"), "phandle": _p32(0x140)},
        "/phy@fee20000": {"status": _s("okay"), "phandle": _p32(0x141)},
        "/mmc@fe2e0000": {"status": _s("okay"), "bus-width": _p32(8),
                          "mmc-hs400-1_8v": b"",
                          "mmc-hs400-enhanced-strobe": b""},
        "/mmc@fe2d0000": {
            "status": _s("okay"), "bus-width": _p32(4), "non-removable": b"",
            "no-sd": b"", "no-mmc": b"", "supports-SDIO": b"",
            "sd-uhs-sdr104": b"", "mmc-pwrseq": _p32(SDIOPWR),
        },
        "/mmc@fe2c0000": {"status": _s("okay"), "bus-width": _p32(4),
                          "no-sdio": b"", "no-mmc": b""},
        "/pcie-sata-pwr": {
            "compatible": _s("regulator-fixed"),
            "regulator-always-on": b"", "regulator-boot-on": b"",
            "enable-active-high": b"",
            "gpio": _p32(G4, PC4, AH), "vin-supply": _p32(0x142),
            "pinctrl-0": _p32(PCISATA_PIN),
            "phandle": _p32(PCISATA_NODE),
        },
        "/system-5v0-en": {
            "compatible": _s("regulator-fixed"),
            "regulator-always-on": b"", "regulator-boot-on": b"",
            "enable-active-high": b"",
            "gpio": _p32(G1, PB1, AH), "vin-supply": _p32(0x142),
            "pinctrl-0": _p32(SYS5V_PIN),
        },
        "/system-3v3-en": {
            "compatible": _s("regulator-fixed"),
            "regulator-always-on": b"", "regulator-boot-on": b"",
            "enable-active-high": b"",
            "gpio": _p32(G3, PD5, AH), "vin-supply": _p32(0x142),
            "pinctrl-0": _p32(SYS3V3_PIN),
        },
        "/vcc12v-dcin": {
            "compatible": _s("regulator-fixed"),
            "regulator-always-on": b"", "regulator-boot-on": b"",
            "phandle": _p32(0x142),
        },
        "/vcc5v0-host": {
            "compatible": _s("regulator-fixed"), "regulator-always-on": b"",
            "gpio": _p32(G4, PC3, AH),
        },
        "/vcc5v0-otg": {
            "compatible": _s("regulator-fixed"), "enable-active-high": b"",
            "gpio": _p32(G4, PC1, AH),
        },
        "/vcc3v3-lcd-edp0": {
            "compatible": _s("regulator-fixed"), "regulator-boot-on": b"",
            "gpio": _p32(G2, PC4, AH), "phandle": _p32(V33),
        },
        "/sdio-pwrseq": {
            "compatible": _s("mmc-pwrseq-simple"),
            "reset-gpios": _p32(G0, PC4, AL),
            "clocks": _p32(HYMP),
            "post-power-on-delay-ms": _p32(200),
            "phandle": _p32(SDIOPWR),
        },
        "/leds/work": {
            "gpios": _p32(G3, PB7, AH),
            "linux,default-trigger": _s("heartbeat"),
        },
        "/pwm-fan": {"compatible": _s("pwm-fan"), "status": _s("okay"),
                     "pwms": _p32(PWM2, 0, 50000, 0)},
        "/pwm@fd8b0020": {"status": _s("okay"), "phandle": _p32(PWM2)},
        "/pwm@febf0010": {"status": _s("okay"), "phandle": _p32(PWM13)},
        "/backlight": {
            "compatible": _s("pwm-backlight"), "status": _s("okay"),
            "enable-gpios": _p32(G4, PA7, AH),
            "pwm-names": _s("lvds"),
            "pwms": _p32(PWM13, 0, 25000, 0),
            "power-supply": _p32(V33),
            "default-brightness-level": _p32(200),
            "phandle": _p32(BLB),
        },
        "/panel-edp0": {
            "compatible": _s("simple-panel"), "status": _s("okay"),
            "backlight": _p32(BLB), "power-supply": _p32(V33),
            "width-mm": _p32(129), "height-mm": _p32(171),
        },
        "/panel-edp0/port/endpoint": {
            "remote-endpoint": _p32(EDPEND), "phandle": _p32(PANEND),
        },
        "/edp@fdec0000/ports/port@1/endpoint": {
            "remote-endpoint": _p32(PANEND), "phandle": _p32(EDPEND),
        },
        "/panel-edp0/display-timings/edp-timing0": {
            "clock-frequency": _p32(148500000),
            "hactive": _p32(1920), "vactive": _p32(1080),
            "hfront-porch": _p32(118), "hsync-len": _p32(70),
            "hback-porch": _p32(78),
            "vfront-porch": _p32(10), "vsync-len": _p32(10),
            "vback-porch": _p32(25),
            "hsync-active": _p32(0), "vsync-active": _p32(0),
            "de-active": _p32(0), "pixelclk-active": _p32(0),
        },
        "/edp@fdec0000": {
            "status": _s("okay"), "force-hpd": b"",
            "phys": _p32(USBPHY0),
        },
        "/phy@fed60000": {"status": _s("okay"), "phandle": _p32(USBPHY0)},
        "/hdmi@fdea0000": {
            "status": _s("okay"), "enable-gpios": _p32(G4, PB7, AH),
            "pinctrl-0": _p32(HDMICEC), "phys": _p32(HMIPHY1),
        },
        "/hdmiphy@fed70000": {"status": _s("okay"), "phandle": _p32(HMIPHY1)},
        "/hdmiphy@fed60000": {"status": _s("disabled")},
        "/phy@fed70000": {"status": _s("disabled")},
        "/hdmi@fde80000": {"status": _s("disabled")},
        "/dp@fde50000": {"status": _s("disabled")},
        "/display-subsystem/route/route-edp0": {"status": _s("okay")},
        "/display-subsystem/route/route-hdmi1": {"status": _s("okay")},
        "/display-subsystem/route/route-hdmi0": {"status": _s("disabled")},
        "/display-subsystem/route/route-dp0": {"status": _s("disabled")},
        "/rt5616-sound": {
            "compatible": _s("simple-audio-card"),
            "simple-audio-card,name": _s("realtek,rt5616-codec"),
            "simple-audio-card,hp-det-gpios": _p32(G2, PB5, AH),
            "simple-audio-card,mclk-fs": _p32(512),
        },
        "/i2c@feca0000": {"status": _s("okay")},
        "/i2c@feca0000/audio-codec@1b": {
            "compatible": _s("realtek,rt5616"), "reg": _p32(0x1b),
        },
        "/hdmi1-sound": {
            "status": _s("okay"), "compatible": _s("rockchip,hdmi"),
            "rockchip,mclk-fs": _p32(128),
            "rockchip,card-name": _s("rockchip-hdmi1"),
        },
        "/i2c@fec80000/hym8563@51": {
            "compatible": _s("haoyu,hym8563"), "reg": _p32(0x51),
            "wakeup-source": b"",
            "pinctrl-0": _p32(HYMINT),
            "interrupt-parent": _p32(G0),
            "interrupts": _p32(PB0, 8),
            "phandle": _p32(HYMP),
        },
        "/syscon@fd5d0000/usb2-phy@0/otg-port": {"vbus-supply": _p32(V5OTG)},
        "/syscon@fd5d4000/usb2-phy@4000/otg-port": {"phy-supply": _p32(V5HOST)},
        "/syscon@fd5d8000/usb2-phy@8000/host-port": {"phy-supply": _p32(V5HOST)},
        "/syscon@fd5dc000/usb2-phy@c000/host-port": {"phy-supply": _p32(V5HOST)},
        "/vcc5v0-otg": {
            "compatible": _s("regulator-fixed"), "enable-active-high": b"",
            "gpio": _p32(G4, PC1, AH), "phandle": _p32(V5OTG),
        },
        "/vcc5v0-host": {
            "compatible": _s("regulator-fixed"), "regulator-always-on": b"",
            "gpio": _p32(G4, PC3, AH), "phandle": _p32(V5HOST),
        },
        "/usbdrd3_0/usb@fc000000": {"status": _s("okay"), "dr_mode": _s("otg")},
        "/usbdrd3_1/usb@fc400000": {"status": _s("okay"), "dr_mode": _s("host")},
        "/usbhost3_0": {"status": _s("disabled")},
        "/gpu@fb000000": {"status": _s("okay"),
                          "compatible": _s("arm,mali-bifrost")},
        "/npu@fdab0000": {"status": _s("okay"),
                          "compatible": _s("rockchip,rk3588-rknpu")},
        "/iommu@fdab9000": {"status": _s("okay")},
        "/av1d@fdc70000": {"status": _s("disabled")},
        "/iommu@fdca0000": {"status": _s("okay")},
        "/watchdog@feaf0000": {"status": _s("disabled")},
        "/pinctrl/rtl8111/rtl8111-isolate": {"phandle": _p32(RTLISO)},
        "/pinctrl/pcie-perstn/pcie2x1l0-perstn": {"phandle": _p32(PERST0)},
        "/pinctrl/pcie-perstn/pcie2x1l1-perstn": {"phandle": _p32(PERST1)},
        "/pinctrl/pcie-sata-pwr/pcie-sata-pwr-en": {"phandle": _p32(PCISATA_PIN)},
        "/pinctrl/system-power/system-5v0-en-pin": {"phandle": _p32(SYS5V_PIN)},
        "/pinctrl/system-power/system-3v3-en-pin": {"phandle": _p32(SYS3V3_PIN)},
        "/pinctrl/hym8563/hym8563-int": {"phandle": _p32(HYMINT)},
        "/pinctrl/hdmi/hdmim2-tx1-cec": {"phandle": _p32(HDMICEC)},
        "/pinctrl/gpio@fd8a0000": {"phandle": _p32(G0)},
        "/pinctrl/gpio@fec20000": {"phandle": _p32(G1)},
        "/pinctrl/gpio@fec30000": {"phandle": _p32(G2)},
        "/pinctrl/gpio@fec40000": {"phandle": _p32(G3)},
        "/pinctrl/gpio@fec50000": {"phandle": _p32(G4)},
        "/jpege-ccu": {"status": _s("okay")},
        "/jpege-core@fdba0000": {"status": _s("okay")},
        "/jpege-core@fdba4000": {"status": _s("okay")},
        "/jpege-core@fdba8000": {"status": _s("okay")},
        "/jpege-core@fdbac000": {"status": _s("okay")},
        "/rga@fdb60000": {"status": _s("okay")},
        "/rga@fdb70000": {"status": _s("okay")},
        "/rga@fdb80000": {"status": _s("okay")},
        "/vepu@fdb50000": {"status": _s("okay")},
        "/avsd-plus@fdb51000": {"status": _s("okay")},
        "/can@fea50000": {"status": _s("disabled")},
        "/can@fea60000": {"status": _s("okay"), "pinctrl-0": _p32(CAN1PIN)},
        "/can@fea70000": {"status": _s("disabled")},
        "/pinctrl/can1/can1m1-pins": {"phandle": _p32(CAN1PIN)},
        "/hdmirx-controller@fdee0000": {
            "status": _s("okay"), "#sound-dai-cells": _p32(1),
            "hpd-trigger-level": _p32(1),
            "hdmirx-det-gpios": _p32(G1, PD5, AL),
            "pinctrl-0": _p32(HDMIM1RX, HDMRX_DET),
            "phandle": _p32(HDMRX),
        },
        "/pinctrl/hdmi/hdmim1-rx": {"phandle": _p32(HDMIM1RX)},
        "/pinctrl/hdmirx/hdmirx-det": {"phandle": _p32(HDMRX_DET)},
        "/hdmiin-sound": {
            "status": _s("okay"), "compatible": _s("rockchip,hdmi"),
            "rockchip,mclk-fs": _p32(128),
            "rockchip,cpu": _p32(I2S7),
            "rockchip,codec": _p32(HDMRX, 0),
            "rockchip,bitclock-master": _p32(HDMRX),
            "rockchip,frame-master": _p32(HDMRX),
            "rockchip,card-name": _s("rockchip,hdmiin"),
        },
        "/i2s@fddf8000": {"phandle": _p32(I2S7)},
        "/wireless-wlan": {
            "compatible": _s("wlan-platdata"), "status": _s("okay"),
            "pinctrl-0": _p32(WLAN_PIN, WLAN_PW),
            "WIFI,host_wake_irq": _p32(G0, PB2, AH),
            "WIFI,poweren_gpio": _p32(G0, PC4, AH),
        },
        "/pinctrl/wireless-wlan/wifi-host-wake-irq": {"phandle": _p32(WLAN_PIN)},
        "/pinctrl/wireless-wlan/wifi-poweren-gpio": {"phandle": _p32(WLAN_PW)},
        "/wireless-bluetooth": {
            "compatible": _s("bluetooth-platdata"), "status": _s("okay"),
            "clocks": _p32(HYMP), "clock-names": _s("ext_clock"),
            "uart_rts_gpios": _p32(G3, PC2, AL),
            "pinctrl-0": _p32(BT_RTS, BT_RST, BT_WK, BT_IRQ),
            "BT,reset_gpio": _p32(G3, PB1, AH),
            "BT,wake_gpio": _p32(G0, PA0, AH),
            "BT,wake_host_irq": _p32(G3, PB4, AH),
        },
        "/pinctrl/uart7/uart7m1-rtsn": {"phandle": _p32(BT_RTS)},
        "/pinctrl/wireless-bluetooth/bt-reset-gpio": {"phandle": _p32(BT_RST)},
        "/pinctrl/wireless-bluetooth/bt-wake-gpio": {"phandle": _p32(BT_WK)},
        "/pinctrl/wireless-bluetooth/bt-irq-gpio": {"phandle": _p32(BT_IRQ)},
        "/rockchip-suspend": {
            "status": _s("okay"), "rockchip,sleep-debug-en": _p32(1),
            "rockchip,sleep-mode-config": _p32(1),
            "rockchip,wakeup-config": _p32(0x100),
        },
    }
    return t


def extra_variants():
    """自动生成不了的负例（节点凭空出现型）。"""
    base = synth_tree()

    def add(path, props):
        t = {k: dict(v) for k, v in base.items()}
        t[path] = props
        return t

    return [
        ("加 /npu@fdac0000（5.10 分核形态）",
         add("/npu@fdac0000", {"status": _s("okay")})),
        ("加 /npu@fdad0000（5.10 分核形态）",
         add("/npu@fdad0000", {"status": _s("okay")})),
        ("把 /fiq-debugger 加回来并开成 okay",
         add("/fiq-debugger", {"status": _s("okay")})),
    ]


if __name__ == "__main__":
    sys.exit(pk.main(sys.argv, BOARD, GROUPS, synth_tree, extra_variants()))
