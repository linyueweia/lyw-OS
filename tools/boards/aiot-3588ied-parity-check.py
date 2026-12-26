#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视美泰 AIoT-3588IED（RK3588J）板级 DTB 判据。

只断言「本仓改过 / 覆写过 / 踩过坑」的项；官方默认值不断言。

本板形态（与兄弟板的关键差异，改判据前先看这里）：
  · 有线口**只有 1 个原生 MAC**（gmac1 @fe1c0000，RGMII-RXID，PHY@1），
    gmac0 @fe1b0000 出厂 disabled；第二个网口是 PCIe3.0 x4 上的 4 口网卡
    （pcie3x4 @fe150000，总线 0004:41:00.0），不是板载 MAC；
  · 板载 WiFi 是 AP6275P，挂 pcie2x1l0 @fe170000（复位 GPIO3_PC6），
    3.3V 由 wireless-wlan 的 WIFI,poweren_gpio（GPIO1_PA5，rfkill-wlan 驱动）上电；
    原厂无 wifi_wl_reg_on / vpcie3v3-supply / keep_wifi_power_on（蓝本 dc-a588 同），
    不得自造；PCIe2x1l1 @fe180000 出厂 disabled；
  · 4 颗面板 LED 全部在 nca9555 扩展 IO（i2c6@0x20）上，**不是** SoC GPIO；
  · 显示只走主板 HDMI1 @fdea0000（enable GPIO1_PC6）；HDMI0 / eDP0 / Type-C DP0
    均关闭（DP0 属副板 DP Alt-Mode 功能）；
  · 板载 MCU（i2c6@0x62，smdtmcu,STM8S00K3）承担看门狗，SoC wdt 关闭；
  · 音频仅主板 HDMI1 声卡（hdmi1-sound + i2s6_8ch）；Type-C PD 保留 fusb302
    （i2c6@0x22）只做 USB 角色/方向切换；
  · 主板范围对齐 lyw-fn：只适配主板功能，副板/非主板功能不配置并关闭 ——
    蓝牙（wireless-bluetooth / uart9）、ES8388 模拟音频（i2c7@0x11 / i2s0 /
    i2s7 / hp-det）、Type-C DP Alt-Mode（dp0 / usbdp_phy0 DP 端点）、
    adc-keys（saradc）以及未用总线（i2c3 / i2c8 / uart0/1/4/7）全部
    disabled 或不存在；
  · SATA 三路出厂全 disabled；NPU 开、AV1D 启用、i2s5_8ch disabled；
  · 原厂 DTB 还启用：JPEGE/RGA3/RGA2/VEPU、rockchip-suspend（sleep-mode-config=5，
    wakeup-config=0x100）；i2s5_8ch 原厂 disabled；
  · CAN 三路全 disabled：OS 看到的 can0=fea50000（DTS &can0）、can1=fea70000（DTS &can2）均为无用接口关闭，
    DTS &can1=fea60000 原厂已 disabled。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "lib"))
import paritykit as pk  # noqa: E402
from paritykit import _p32, _s, syms  # noqa: E402

BOARD = "aiot-3588ied"

# Rockchip 全局引脚号
PA5 = 5
PB1, PB2, PB4, PB7 = 9, 10, 12, 15
PC1, PC2, PC4, PC6 = 17, 18, 20, 22
PD1, PD3 = 25, 27

AH, AL = 0, 1


def r_ph_list(path, prop, targets, why=""):
    """有序 phandle 列表精确匹配（pinctrl-0 多组引用等场景）。"""
    def rule(n, ph):
        if path not in n:
            return "节点 %s 不存在" % path
        v = n.get(path, {}).get(prop)
        if v is None:
            return "%s 缺属性 %s" % (path, prop)
        got = [ph.get(c) for c in pk.cells(v)]
        if got != list(targets):
            return "%s %s 指向 %r，期望 %r%s" % (
                path, prop, got, list(targets), ("（%s）" % why) if why else "")
        return None
    return rule


GROUPS = []

# ── ① 身份与控制台 ────────────────────────────────────────────
GROUPS.append(("身份与控制台", [
    ("root.model = Rockchip RK3588IE 5.10  Board（原厂两空格原名）",
     pk.r_str("/", "model", "Rockchip RK3588IE 5.10  Board")),
    ("root.compatible 含 rockchip,rk3588-evb7-lp4-v10",
     pk.r_str_any("/", "compatible", "rockchip,rk3588-evb7-lp4-v10")),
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

# ── ② 有线网口 ────────────────────────────────────────────────
GROUPS.append(("千兆口gmac1", [
    ("gmac1 okay（本板唯一原生 MAC）", pk.r_status("/ethernet@fe1c0000", "okay")),
    ("gmac1 phy-mode=rgmii-rxid", pk.r_str("/ethernet@fe1c0000", "phy-mode", "rgmii-rxid")),
    ("gmac1 clock_in_out=output", pk.r_str("/ethernet@fe1c0000", "clock_in_out", "output")),
    ("gmac1 tx_delay=0x43", pk.r_cells("/ethernet@fe1c0000", "tx_delay", 0x43)),
    ("gmac1 reset = GPIO3_PB7 低有效",
     pk.r_gpio("/ethernet@fe1c0000", "snps,reset-gpio", "gpio3", PB7, AL)),
    ("gmac1 reset-delays-us = <0 20000 100000>",
     pk.r_cells_all("/ethernet@fe1c0000", "snps,reset-delays-us", [0, 20000, 100000])),
    ("gmac1 phy-handle → /mdio1 的 phy@1（PHY 落在 reg 1）",
     pk.r_ph("/ethernet@fe1c0000", "phy-handle", "/mdio1/phy@1")),
    ("PHY compatible = ethernet-phy-ieee802.3-c22",
     pk.r_str("/ethernet@fe1c0000/mdio/phy@1", "compatible", "ethernet-phy-ieee802.3-c22")),
    ("PHY reg = 1", pk.r_cells("/ethernet@fe1c0000/mdio/phy@1", "reg", 1)),
    ("PHY 带 eee-broken-1000t（不关 1000T EEE = 灯亮收不到包）",
     pk.r_has_bool("/ethernet@fe1c0000/mdio/phy@1", "eee-broken-1000t")),
    ("gmac0 必须 disabled（原厂 disabled，别照抄双 GMAC 板）",
     pk.r_status("/ethernet@fe1b0000", "disabled")),
]))

# ── ③ PCIe 拓扑 ───────────────────────────────────────────────
GROUPS.append(("PCIe", [
    ("pcie3x4 okay（PCIe 网卡槽）", pk.r_status("/pcie@fe150000", "okay")),
    ("pcie3x4 compatible 含 rockchip,rk3588-pcie（rk-pcie 唯一绑定）",
     pk.r_str_any("/pcie@fe150000", "compatible", "rockchip,rk3588-pcie")),
    ("pcie3x4 compatible 不得含 snps,dw-pcie（防通用 dw-pcie 误绑 invalid resource）",
     pk.r_str_none("/pcie@fe150000", "compatible", ("snps,dw-pcie",),
                   "6.1 通用 dw-pcie 只认 reg-names dbi，RK3588 是 pcie-dbi → -EINVAL")),
    ("pcie3x4 num-lanes=4", pk.r_cells("/pcie@fe150000", "num-lanes", 4)),
    ("pcie3x4 max-link-speed=3", pk.r_cells("/pcie@fe150000", "max-link-speed", 3)),
    ("pcie3x4 reset = nca9555 pin15 高有效",
     pk.r_gpio("/pcie@fe150000", "reset-gpios", "nca9555", 15, AH)),
    ("pcie3x4 vpcie3v3-supply → vcc3v3_pcie30",
     pk.r_ph("/pcie@fe150000", "vpcie3v3-supply", "/vcc3v3-pcie30")),
    ("pcie2x1l0 okay（AP6275P 宿主）", pk.r_status("/pcie@fe170000", "okay")),
    ("pcie2x1l0 compatible 含 rockchip,rk3588-pcie",
     pk.r_str_any("/pcie@fe170000", "compatible", "rockchip,rk3588-pcie")),
    ("pcie2x1l0 compatible 不得含 snps,dw-pcie（防 dw-pcie 误绑）",
     pk.r_str_none("/pcie@fe170000", "compatible", ("snps,dw-pcie",),
                   "iNextOS 6.1 日志 invalid resource ×2")),
    ("pcie2x1l0 max-link-speed=2", pk.r_cells("/pcie@fe170000", "max-link-speed", 2)),
    ("pcie2x1l0 reset = GPIO3_PC6 高有效",
     pk.r_gpio("/pcie@fe170000", "reset-gpios", "gpio3", PC6, AH)),
    ("pcie2x1l0 不得自造 vpcie3v3-supply（原厂与蓝本均无）",
     pk.r_not_has("/pcie@fe170000", "vpcie3v3-supply", "原厂 5.10 DTB 无此属性")),
    ("不得自造 wifi-wl-reg-on 节点（原厂无此 regulator）",
     pk.r_absent("/wifi-wl-reg-on", "原厂 5.10 DTB 无此节点，供电由 rfkill-wlan 管")),
    ("pcie2x1l0 perst-inactive-ms=1000",
     pk.r_cells("/pcie@fe170000", "rockchip,perst-inactive-ms", 1000)),
    ("pcie2x1l0 pinctrl-0 → wifi-poweren-gpio（truth pcie@fe170000 pinctrl-0=0x1ac）",
     pk.r_ph("/pcie@fe170000", "pinctrl-0", "/pinctrl/wireless-wlan/wifi-poweren-gpio")),
    ("pcie2x1l1 必须 disabled（原厂 disabled）",
     pk.r_status("/pcie@fe180000", "disabled")),
    ("pcie2x1l2 okay（第三槽）", pk.r_status("/pcie@fe190000", "okay")),
    ("pcie2x1l2 compatible 含 rockchip,rk3588-pcie",
     pk.r_str_any("/pcie@fe190000", "compatible", "rockchip,rk3588-pcie")),
    ("pcie2x1l2 compatible 不得含 snps,dw-pcie（防 dw-pcie 误绑）",
     pk.r_str_none("/pcie@fe190000", "compatible", ("snps,dw-pcie",),
                   "iNextOS 6.1 日志 invalid resource ×2")),
    ("pcie2x1l2 reset = GPIO1_PB4 高有效",
     pk.r_gpio("/pcie@fe190000", "reset-gpios", "gpio1", PB4, AH)),
]))

# ── ④ 存储（eMMC / SD / SDIO，SATA 全关）─────────────────────
GROUPS.append(("存储", [
    ("sata0 必须 disabled（原厂全关）", pk.r_status("/sata@fe210000", "disabled")),
    ("sata1 必须 disabled（原厂全关）", pk.r_status("/sata@fe220000", "disabled")),
    ("sata2 必须 disabled（原厂全关）", pk.r_status("/sata@fe230000", "disabled")),
    ("eMMC(sdhci) okay", pk.r_status("/mmc@fe2e0000", "okay")),
    ("eMMC bus-width=8", pk.r_cells("/mmc@fe2e0000", "bus-width", 8)),
    ("eMMC non-removable", pk.r_has_bool("/mmc@fe2e0000", "non-removable")),
    ("eMMC HS400 1.8V", pk.r_has_bool("/mmc@fe2e0000", "mmc-hs400-1_8v")),
    ("eMMC HS400 enhanced-strobe", pk.r_has_bool("/mmc@fe2e0000", "mmc-hs400-enhanced-strobe")),
    ("第二 eMMC(sdio) okay（实板双 eMMC：sdhci + sdio）",
     pk.r_status("/mmc@fe2d0000", "okay")),
    ("sdio bus-width=4", pk.r_cells("/mmc@fe2d0000", "bus-width", 4)),
    ("sdio non-removable（板载第二 eMMC）", pk.r_has_bool("/mmc@fe2d0000", "non-removable")),
    ("sdio supports-emmc", pk.r_has_bool("/mmc@fe2d0000", "supports-emmc")),
    ("sdio keep-power-in-suspend（truth mmc@fe2d0000 有）",
     pk.r_has_bool("/mmc@fe2d0000", "keep-power-in-suspend")),
    ("sdio 不得带 mmc-hs400-enhanced-strobe（truth 无，属 eMMC fe2e0000）",
     pk.r_not_has("/mmc@fe2d0000", "mmc-hs400-enhanced-strobe", "truth mmc@fe2d0000 无此属性")),
    ("sdio mmc-pwrseq → sdio_pwrseq", pk.r_ph("/mmc@fe2d0000", "mmc-pwrseq", "/sdio-pwrseq")),
    ("SD 槽(sdmmc) okay", pk.r_status("/mmc@fe2c0000", "okay")),
    ("SD 槽 bus-width=4", pk.r_cells("/mmc@fe2c0000", "bus-width", 4)),
    ("SD 槽 no-sdio（这槽只认 SD）", pk.r_has_bool("/mmc@fe2c0000", "no-sdio")),
    ("SD 槽 no-mmc", pk.r_has_bool("/mmc@fe2c0000", "no-mmc")),
]))

# ── ⑤ 面板 LED / 风扇 ────────────────────────────────────────
GROUPS.append(("LED与风扇", [
    ("/leds compatible = gpio-leds", pk.r_str("/leds", "compatible", "gpio-leds")),
    ("work LED label=sys", pk.r_str("/leds/work", "label", "sys")),
    ("work LED = nca9555 pin8 高有效", pk.r_gpio("/leds/work", "gpios", "nca9555", 8, AH)),
    ("work LED trigger=heartbeat",
     pk.r_str("/leds/work", "linux,default-trigger", "heartbeat")),
    ("pwr LED label=pwr", pk.r_str("/leds/pwr", "label", "pwr")),
    ("pwr LED = nca9555 pin7 高有效", pk.r_gpio("/leds/pwr", "gpios", "nca9555", 7, AH)),
    ("pwr LED trigger=default-on",
     pk.r_str("/leds/pwr", "linux,default-trigger", "default-on")),
    ("pwr LED default-state=on", pk.r_str("/leds/pwr", "default-state", "on")),
    ("data LED label=data", pk.r_str("/leds/data", "label", "data")),
    ("data LED = nca9555 pin4 高有效", pk.r_gpio("/leds/data", "gpios", "nca9555", 4, AH)),
    ("data LED default-state=off", pk.r_str("/leds/data", "default-state", "off")),
    ("g4 LED label=g4", pk.r_str("/leds/g4", "label", "g4")),
    ("g4 LED = nca9555 pin1 高有效", pk.r_gpio("/leds/g4", "gpios", "nca9555", 1, AH)),
    ("g4 LED default-state=off", pk.r_str("/leds/g4", "default-state", "off")),
    ("pwm-fan compatible = pwm-fan", pk.r_str("/pwm-fan", "compatible", "pwm-fan")),
    ("pwm-fan okay", pk.r_status("/pwm-fan", "okay")),
    ("pwm-fan pwms → pwm3", pk.r_ph("/pwm-fan", "pwms", "/pwm3")),
    ("pwm-fan cooling-levels = <0 50 100 150 200 255>",
     pk.r_cells_all("/pwm-fan", "cooling-levels", [0, 50, 100, 150, 200, 255])),
    ("pwm-fan temp-trips = 16℃起转 / 42℃全速（仓库统一口径）",
     pk.r_cells_all("/pwm-fan", "rockchip,temp-trips",
                    [16000, 1, 23000, 2, 30000, 3, 37000, 4, 42000, 5])),
    ("pwm3 okay（风扇 PWM）", pk.r_status("/pwm@fd8b0030", "okay")),
    ("pwm3 pinctrl-names=active（6.1 pwm-rockchip 只查 active 状态）",
     pk.r_str("/pwm@fd8b0030", "pinctrl-names", "active")),
    ("pwm3 pinctrl-0 → pinctrl/pwm3/pwm3m3-pins（truth 0x68 pwm3m3）",
     pk.r_ph("/pwm@fd8b0030", "pinctrl-0", "/pinctrl/pwm3/pwm3m3-pins")),
]))

# ── ⑥ 显示（HDMI1 + Type-C DP0）──────────────────────────────
GROUPS.append(("显示", [
    ("hdmi1 okay", pk.r_status("/hdmi@fdea0000", "okay")),
    ("hdmi1 enable = GPIO1_PC6 高有效",
     pk.r_gpio("/hdmi@fdea0000", "enable-gpios", "gpio1", PC6, AH)),
    ("hdmi1 pinctrl-0 首个 = hdmim1_tx1_cec",
     pk.r_ph("/hdmi@fdea0000", "pinctrl-0", "/pinctrl/hdmi/hdmim1-tx1-cec")),
    ("hdmi1 phys → hdptxphy_hdmi1", pk.r_ph("/hdmi@fdea0000", "phys", "/hdmiphy@fed70000")),
    ("hdmiphy@fed70000 okay", pk.r_status("/hdmiphy@fed70000", "okay")),
    ("hdmi0 必须 disabled（本板无 HDMI0）", pk.r_status("/hdmi@fde80000", "disabled")),
    ("edp0 必须 disabled（本板无 eDP 屏）", pk.r_status("/edp@fdec0000", "disabled")),
    ("dp0 必须 disabled（Type-C DP 属副板功能，已关闭）",
     pk.r_status("/dp@fde50000", "disabled")),
    ("usbdp_phy0 okay（Type-C orientation 角色切换保留）",
     pk.r_status("/phy@fed80000", "okay")),
    ("usbdp_phy0 orientation-switch", pk.r_has_bool("/phy@fed80000", "orientation-switch")),
    ("usbdp_phy1 okay", pk.r_status("/phy@fed90000", "okay")),
    ("hdptxphy0 必须 disabled（HDMI0 PHY 不用）", pk.r_status("/phy@fed60000", "disabled")),
    ("hdptxphy1 必须 disabled", pk.r_status("/phy@fed70000", "disabled")),
    ("hdptxphy_hdmi0 必须 disabled（HDMI0 PHY 不用）",
     pk.r_status("/hdmiphy@fed60000", "disabled")),
    ("route_hdmi1 okay", pk.r_status("/display-subsystem/route/route-hdmi1", "okay")),
    ("route_dp0 必须 disabled（仅保留 HDMI1 路由）",
     pk.r_status("/display-subsystem/route/route-dp0", "disabled")),
    ("route_hdmi0 必须 disabled", pk.r_status("/display-subsystem/route/route-hdmi0", "disabled")),
    ("route_edp0 必须 disabled", pk.r_status("/display-subsystem/route/route-edp0", "disabled")),
]))

# ── ⑦ 无线 / 蓝牙 / Type-C PD / 板载 MCU / RTC ───────────────
GROUPS.append(("无线与外设", [
    ("wireless-wlan compatible = wlan-platdata",
     pk.r_str("/wireless-wlan", "compatible", "wlan-platdata")),
    ("wireless-wlan wifi_chip_type = ap6275p",
     pk.r_str("/wireless-wlan", "wifi_chip_type", "ap6275p")),
    ("wireless-wlan okay", pk.r_status("/wireless-wlan", "okay")),
    ("WIFI,host_wake_irq = GPIO0_PB2 高有效",
     pk.r_gpio("/wireless-wlan", "WIFI,host_wake_irq", "gpio0", PB2, AH)),
    ("WIFI,poweren_gpio = GPIO1_PA5 高有效",
     pk.r_gpio("/wireless-wlan", "WIFI,poweren_gpio", "gpio1", PA5, AH)),
    ("wireless-wlan 不得自造 keep_wifi_power_on（原厂与蓝本均无）",
     pk.r_not_has("/wireless-wlan", "keep_wifi_power_on", "原厂 5.10 DTB 无此属性")),
    ("wireless-wlan pinctrl-0 仅 wifi-host-wake-irq（truth 0x1da；poweren 归 pcie2x1l0）",
     r_ph_list("/wireless-wlan", "pinctrl-0",
               ["/pinctrl/wireless-wlan/wifi-host-wake-irq"])),
    ("SMDT MCU = smdtmcu,STM8S00K3（i2c6@0x62）",
     pk.r_str("/i2c@fec80000/mcu@62", "compatible", "smdtmcu,STM8S00K3")),
    ("SMDT MCU reg = 0x62", pk.r_cells("/i2c@fec80000/mcu@62", "reg", 0x62)),
    ("nca9555 兼容串含 novosense,nca9555",
     pk.r_str_any("/i2c@fec80000/nca9555@20", "compatible", "novosense,nca9555")),
    ("RTC = haoyu,hym8563（i2c6@0x51）",
     pk.r_str("/i2c@fec80000/hym8563@51", "compatible", "haoyu,hym8563")),
    ("RTC wakeup-source", pk.r_has_bool("/i2c@fec80000/hym8563@51", "wakeup-source")),
]))

# ── ⑦b Type-C PD / DP Alt-Mode（按 6.1 参考板 rk3588-evb1-lp4 写法）──
FUSB = "/i2c@fec80000/fusb302@22"
CONN = FUSB + "/connector"
GROUPS.append(("Type-C PD", [
    ("fusb302 okay", pk.r_status(FUSB, "okay")),
    ("fusb302 compatible = fcs,fusb302", pk.r_str(FUSB, "compatible", "fcs,fusb302")),
    ("fusb302 reg = 0x22", pk.r_cells(FUSB, "reg", 0x22)),
    ("fusb302 中断父节点 = gpio0", pk.r_ph(FUSB, "interrupt-parent", "gpio0")),
    ("fusb302 中断 = GPIO0_PD3 低有效",
     pk.r_cells_all(FUSB, "interrupts", [PD3, 8])),
    ("fusb302 pinctrl-0 → usb-typec/usbc0-int",
     pk.r_ph(FUSB, "pinctrl-0", "/pinctrl/usb-typec/usbc0-int")),
    ("fusb302 vbus-supply → vbus5v0_typec",
     pk.r_ph(FUSB, "vbus-supply", "/vbus5v0-typec")),
    ("connector compatible = usb-c-connector",
     pk.r_str(CONN, "compatible", "usb-c-connector")),
    ("connector data-role = dual", pk.r_str(CONN, "data-role", "dual")),
    ("connector power-role = dual", pk.r_str(CONN, "power-role", "dual")),
    ("connector try-power-role = sink", pk.r_str(CONN, "try-power-role", "sink")),
    ("connector op-sink-microwatt = 1000000",
     pk.r_cells(CONN, "op-sink-microwatt", 1000000)),
    ("connector sink-pdos = PDO_FIXED(5000,1000,USB_COMM)",
     pk.r_cells(CONN, "sink-pdos", 0x4019064)),
    ("connector source-pdos = PDO_FIXED(5000,3000,USB_COMM)",
     pk.r_cells(CONN, "source-pdos", 0x401912c)),
    ("role-switch：fusb302 port@0 → dwc3_0 role switch",
     pk.r_ph(FUSB + "/ports/port@0/endpoint@0", "remote-endpoint",
             "/usbdrd3_0/usb@fc000000/port/endpoint@0")),
    ("role-switch：dwc3_0 回指 fusb302",
     pk.r_ph("/usbdrd3_0/usb@fc000000/port/endpoint@0", "remote-endpoint",
             FUSB + "/ports/port@0/endpoint@0")),
    ("dwc3_0 带 usb-role-switch",
     pk.r_has_bool("/usbdrd3_0/usb@fc000000", "usb-role-switch")),
    ("orientation：connector port@0 → usbdp_phy0 endpoint@0",
     pk.r_ph(CONN + "/ports/port@0/endpoint", "remote-endpoint",
             "/phy@fed80000/port/endpoint@0")),
    ("orientation：usbdp_phy0 回指 connector port@0",
     pk.r_ph("/phy@fed80000/port/endpoint@0", "remote-endpoint",
             CONN + "/ports/port@0/endpoint")),
    ("vbus5v0-typec regulator-fixed",
     pk.r_str("/vbus5v0-typec", "compatible", "regulator-fixed")),
    ("u2phy0_otg 带 typec-vbus-det（Type-C 无 ID 脚，靠 VBUS 检测）",
     pk.r_has_bool("/syscon@fd5d0000/usb2-phy@0/otg-port", "rockchip,typec-vbus-det")),
]))

# ── ⑧ 音频（仅主板 HDMI1 声卡；ES8388 模拟音频已关闭）────────
GROUPS.append(("音频", [
    ("hdmi1-sound okay", pk.r_status("/hdmi1-sound", "okay")),
    ("hdmi1-sound compatible = rockchip,hdmi",
     pk.r_str("/hdmi1-sound", "compatible", "rockchip,hdmi")),
    ("hdmi1-sound mclk-fs = 128",
     pk.r_cells("/hdmi1-sound", "rockchip,mclk-fs", 128)),
    ("hdmi1-sound 卡名 = rockchip-hdmi1",
     pk.r_str("/hdmi1-sound", "rockchip,card-name", "rockchip-hdmi1")),
]))

# ── ⑧b CPU / 显示 / 编码 OPP 供电（vendor 6.1 契约 + truth 电源轨）──
GROUPS.append(("CPU与OPP供电", [
    ("cpu@0 cpu-supply → DCDC_REG2(vdd_cpu_lit_s0)",
     pk.r_ph("/cpus/cpu@0", "cpu-supply", "/spi@feb20000/rk806single@0/regulators/DCDC_REG2")),
    ("cpu@0 mem-supply → DCDC_REG2(vdd_cpu_lit_s0，truth 同轨)",
     pk.r_ph("/cpus/cpu@0", "mem-supply", "/spi@feb20000/rk806single@0/regulators/DCDC_REG2")),
    ("cpu@400 cpu-supply → i2c@feaa0000/regulator@42(vdd_cpu_big0_s0)",
     pk.r_ph("/cpus/cpu@400", "cpu-supply", "/i2c@feaa0000/regulator@42")),
    ("cpu@400 mem-supply → i2c@feaa0000/regulator@42（truth 同轨）",
     pk.r_ph("/cpus/cpu@400", "mem-supply", "/i2c@feaa0000/regulator@42")),
    ("cpu@600 cpu-supply → i2c@feaa0000/regulator@43(vdd_cpu_big1_s0)",
     pk.r_ph("/cpus/cpu@600", "cpu-supply", "/i2c@feaa0000/regulator@43")),
    ("cpu@600 mem-supply → i2c@feaa0000/regulator@43（truth 同轨）",
     pk.r_ph("/cpus/cpu@600", "mem-supply", "/i2c@feaa0000/regulator@43")),
    ("vop-supply → DCDC_REG3(vdd_log_s0，6.1 vop OPP 契约)",
     pk.r_ph("/vop@fdd90000", "vop-supply", "/spi@feb20000/rk806single@0/regulators/DCDC_REG3")),
    ("rkvenc0 venc-supply → DCDC_REG4(vdd_vdenc_s0)",
     pk.r_ph("/rkvenc-core@fdbd0000", "venc-supply",
             "/spi@feb20000/rk806single@0/regulators/DCDC_REG4")),
    ("rkvenc0 mem-supply → DCDC_REG4（truth 单轨同节点，6.1 双元组契约）",
     pk.r_ph("/rkvenc-core@fdbd0000", "mem-supply",
             "/spi@feb20000/rk806single@0/regulators/DCDC_REG4")),
    ("rkvenc1 venc-supply → DCDC_REG4(vdd_vdenc_s0)",
     pk.r_ph("/rkvenc-core@fdbe0000", "venc-supply",
             "/spi@feb20000/rk806single@0/regulators/DCDC_REG4")),
    ("rkvenc1 mem-supply → DCDC_REG4（truth 单轨同节点，6.1 双元组契约）",
     pk.r_ph("/rkvenc-core@fdbe0000", "mem-supply",
             "/spi@feb20000/rk806single@0/regulators/DCDC_REG4")),
]))

# ── ⑨ 加速器 / USB / 看门狗 / 供电 ───────────────────────────
GROUPS.append(("加速器与USB", [
    ("gpu okay", pk.r_status("/gpu@fb000000", "okay")),
    ("gpu compatible 含 arm,mali-bifrost（kbase 只认这一串）",
     pk.r_str_any("/gpu@fb000000", "compatible", "arm,mali-bifrost")),
    ("NPU okay", pk.r_status("/npu@fdab0000", "okay")),
    ("NPU compatible = rockchip,rk3588-rknpu",
     pk.r_str("/npu@fdab0000", "compatible", "rockchip,rk3588-rknpu")),
    ("NPU IOMMU okay", pk.r_status("/iommu@fdab9000", "okay")),
    ("av1d 板级启用 okay（用户要求 AV1 硬解；6.1 mpp_av1dec 内建）",
     pk.r_status("/av1d@fdc70000", "okay")),
    ("av1d_mmu okay", pk.r_status("/iommu@fdca0000", "okay")),
    ("不得出现 5.10 分核 npu@fdac0000", pk.r_absent("/npu@fdac0000", "vendor 6.1 = 单节点三核")),
    ("不得出现 5.10 分核 npu@fdad0000", pk.r_absent("/npu@fdad0000", "vendor 6.1 = 单节点三核")),
    ("usbdrd3_0(otg) okay", pk.r_status("/usbdrd3_0/usb@fc000000", "okay")),
    ("usbdrd3_0 dr_mode=otg",
     pk.r_str("/usbdrd3_0/usb@fc000000", "dr_mode", "otg")),
    ("usbdrd3_1(host) okay", pk.r_status("/usbdrd3_1/usb@fc400000", "okay")),
    ("usbdrd3_1 dr_mode=host",
     pk.r_str("/usbdrd3_1/usb@fc400000", "dr_mode", "host")),
    ("usbhost3_0 okay", pk.r_status("/usbhost3_0", "okay")),
    ("usbhost3_0 控制器 host",
     pk.r_str("/usbhost3_0/usb@fcd00000", "dr_mode", "host")),
    ("SoC 看门狗必须 disabled（系统看门狗由 SMDT MCU 承担）",
     pk.r_status("/watchdog@feaf0000", "disabled")),
    ("vcc5v0-host 常开（USB host 5V 无 GPIO，开机即给）",
     pk.r_has_bool("/vcc5v0-host", "regulator-always-on")),
    ("vcc5v0-host boot-on", pk.r_has_bool("/vcc5v0-host", "regulator-boot-on")),
]))


# ── 原厂启用的媒体 / CAN / 休眠（本轮按原厂 DTB 补齐）──────────
GROUPS.append(("媒体CAN休眠", [
    ("jpege_ccu okay（原厂 JPEGE 编解码）", pk.r_status("/jpege-ccu", "okay")),
    ("jpege0 okay", pk.r_status("/jpege-core@fdba0000", "okay")),
    ("jpege1 okay", pk.r_status("/jpege-core@fdba4000", "okay")),
    ("jpege2 okay", pk.r_status("/jpege-core@fdba8000", "okay")),
    ("jpege3 okay", pk.r_status("/jpege-core@fdbac000", "okay")),
    ("rga3_core0 okay", pk.r_status("/rga@fdb60000", "okay")),
    ("rga3_core1 okay", pk.r_status("/rga@fdb70000", "okay")),
    ("rga2 okay", pk.r_status("/rga@fdb80000", "okay")),
    ("vepu okay（原厂启用）", pk.r_status("/vepu@fdb50000", "okay")),
    ("avsd_plus 保持原厂 disabled",
     pk.r_status("/avsd-plus@fdb51000", "disabled")),
    ("can0 disabled（OS can0=fea50000 无用接口，板级关闭）",
     pk.r_status("/can@fea50000", "disabled")),
    ("can1 disabled（DTS &can1=fea60000 原厂关闭）",
     pk.r_status("/can@fea60000", "disabled")),
    ("can2 disabled（OS can1=fea70000 无用接口，板级关闭）",
     pk.r_status("/can@fea70000", "disabled")),
    ("i2s5_8ch 保持原厂 disabled",
     pk.r_status("/i2s@fddf0000", "disabled")),
    ("rockchip-suspend okay（原厂）", pk.r_status("/rockchip-suspend", "okay")),
    ("sleep-debug-en=1", pk.r_cells("/rockchip-suspend", "rockchip,sleep-debug-en", 1)),
    ("sleep-mode-config=5（ARMPD|ARMOFF_DDRPD，原厂值）",
     pk.r_cells("/rockchip-suspend", "rockchip,sleep-mode-config", 5)),
    ("wakeup-config=0x100（仅 GPIO，原厂值）",
     pk.r_cells("/rockchip-suspend", "rockchip,wakeup-config", 0x100)),
]))


# ── ⑩ 主板范围（对齐 lyw-fn：只适配主板，副板/非主板功能关闭）──
GROUPS.append(("主板范围（副板功能关闭）", [
    # 蓝牙（AP6275P BT 属副板功能）
    ("wireless-bluetooth 不得存在（蓝牙不配置）",
     pk.r_absent("/wireless-bluetooth", "副板/非主板功能关闭")),
    ("pinctrl wireless-bluetooth 组不得存在",
     pk.r_absent("/pinctrl/wireless-bluetooth", "蓝牙 pinctrl 不配置")),
    ("uart9（蓝牙串口）必须 disabled",
     pk.r_status("/serial@febc0000", "disabled")),
    # 模拟音频 ES8388（副板 3.5mm/喇叭，属非主板功能）
    ("es8388-sound 不得存在（模拟声卡不配置）",
     pk.r_absent("/es8388-sound", "副板模拟音频关闭")),
    ("ES8388 codec@11 不得存在（i2c7 不挂 codec）",
     pk.r_absent("/i2c@fec90000/audio-codec@11", "ES8388 不配置")),
    ("i2c7 必须 disabled（ES8388 总线关闭）",
     pk.r_status("/i2c@fec90000", "disabled")),
    ("i2s0 必须 disabled（ES8388 音频时钟关闭）",
     pk.r_status("/i2s@fe470000", "disabled")),
    ("i2s7 必须 disabled（非 HDMI1 音频关闭）",
     pk.r_status("/i2s@fddf8000", "disabled")),
    ("pinctrl headphone 组不得存在（hp-det 不配置）",
     pk.r_absent("/pinctrl/headphone", "耳机检测 pinctrl 不配置")),
    # 按键 adc-keys（原厂 4 键，非主板保留功能）
    ("adc-keys 不得存在（原厂 4 键不配置）",
     pk.r_absent("/adc-keys", "仅保留 recovery gpio-keys")),
    ("saradc 必须 disabled（adc-keys 无消费者）",
     pk.r_status("/saradc@fec10000", "disabled")),
    # Type-C DP Alt-Mode（副板 DP 功能关闭；USB 角色/方向切换保留在 Type-C PD 组）
    ("dp0 endpoint@2（dp0_in_vp2）必须 disabled",
     pk.r_status("/dp@fde50000/ports/port@0/endpoint@2", "disabled")),
    ("usbdp_phy0_dp（dp-port）必须 disabled",
     pk.r_status("/phy@fed80000/dp-port", "disabled")),
    ("usbdp_phy0 不得带 rockchip,dp-lane-mux",
     pk.r_not_has("/phy@fed80000", "rockchip,dp-lane-mux", "DP Alt-Mode 关闭")),
    ("usbdp_phy0 不得带 sbu1-dc-gpios",
     pk.r_not_has("/phy@fed80000", "sbu1-dc-gpios", "DP Alt-Mode 关闭")),
    ("usbdp_phy0 不得带 sbu2-dc-gpios",
     pk.r_not_has("/phy@fed80000", "sbu2-dc-gpios", "DP Alt-Mode 关闭")),
    ("usbdp_phy0 不得带 svid",
     pk.r_not_has("/phy@fed80000", "svid", "DP Alt-Mode 关闭")),
    ("usbdp_phy0 不得有 endpoint@1（DP altmode mux 关闭）",
     pk.r_absent("/phy@fed80000/port/endpoint@1", "仅保留 orientation endpoint@0")),
    ("usb-c-connector 不得带 mode-switch",
     pk.r_not_has(CONN, "mode-switch", "DP Alt-Mode 关闭")),
    ("usb-c-connector 不得有 altmodes 子节点",
     pk.r_absent(CONN + "/altmodes", "DP Alt-Mode 关闭")),
    ("usb-c-connector 不得有 port@1（dp_altmode_mux 关闭）",
     pk.r_absent(CONN + "/ports/port@1", "仅保留 port@0 orientation")),
    # 保留的主板 HDMI1 音频链路
    ("i2s6_8ch okay（HDMI1 声卡时钟保留）",
     pk.r_status("/i2s@fddf4000", "okay")),
    ("hdmi1-sound rockchip,cpu → i2s6_8ch",
     pk.r_ph("/hdmi1-sound", "rockchip,cpu", "/i2s@fddf4000")),
    # 未用通用总线（原厂曾启用，非主板功能）
    ("i2c3 必须 disabled", pk.r_status("/i2c@feab0000", "disabled")),
    ("i2c8 必须 disabled", pk.r_status("/i2c@feca0000", "disabled")),
    ("uart0 必须 disabled", pk.r_status("/serial@fd890000", "disabled")),
    ("uart1 必须 disabled", pk.r_status("/serial@feb40000", "disabled")),
    ("uart4 必须 disabled", pk.r_status("/serial@feb70000", "disabled")),
    ("uart7 必须 disabled", pk.r_status("/serial@feba0000", "disabled")),
]))


def synth_tree():
    """合成"已知正确"的 AIOT-3588IED 树（路径照真机；phandle 内部自洽）。"""
    SY = {
        "gpio0": "/pinctrl/gpio@fd8a0000", "gpio1": "/pinctrl/gpio@fec20000",
        "gpio2": "/pinctrl/gpio@fec30000", "gpio3": "/pinctrl/gpio@fec40000",
        "gpio4": "/pinctrl/gpio@fec50000",
        "nca9555": "/i2c@fec80000/nca9555@20",
        "mdio1": "/ethernet@fe1c0000/mdio",
        "pwm3": "/pwm@fd8b0030",
        "hdmiphy1": "/hdmiphy@fed70000",
        "usbdp_phy0": "/phy@fed80000",
    }
    G0, G1, G2, G3, G4 = 0x101, 0x102, 0x103, 0x104, 0x105
    X9555, PHY1, V33P, PWRSEQ = 0x106, 0x107, 0x108, 0x10b
    PWM3, HMIPHY1, DPPORT, HPCEC, I2S6 = 0x10c, 0x10d, 0x10e, 0x110, 0x10f
    USBC_EP, DWC3_EP, ORIEN_EP, CONN0_EP = 0x120, 0x121, 0x122, 0x123
    USBC_INT, VBUST = 0x126, 0x127
    REG_LIT, REG_BIG0, REG_BIG1, REG_LOG, REG_VDENC = (
        0x160, 0x161, 0x162, 0x163, 0x164)
    WIFIPWR, WIFIHOST, PWM3M3 = (
        0x170, 0x171, 0x175)

    t = {
        "/": {"model": _s("Rockchip RK3588IE 5.10  Board"),
              "compatible": _s("rockchip,rk3588-evb7-lp4-v10") + _s("rockchip,rk3588")},
        "/__symbols__": syms(SY),
        "/chosen": {"stdout-path": _s("serial2:1500000n8")},
        "/serial@feb50000": {"status": _s("okay")},
        "/ethernet@fe1b0000": {"status": _s("disabled")},
        "/ethernet@fe1c0000": {
            "status": _s("okay"), "phy-mode": _s("rgmii-rxid"),
            "clock_in_out": _s("output"), "tx_delay": _p32(0x43),
            "snps,reset-gpio": _p32(G3, PB7, AL),
            "snps,reset-delays-us": _p32(0, 20000, 100000),
            "phy-handle": _p32(PHY1),
        },
        "/ethernet@fe1c0000/mdio/phy@1": {
            "compatible": _s("ethernet-phy-ieee802.3-c22"), "reg": _p32(1),
            "eee-broken-1000t": b"", "phandle": _p32(PHY1),
        },
        "/pcie@fe150000": {
            "status": _s("okay"), "compatible": _s("rockchip,rk3588-pcie"),
            "num-lanes": _p32(4),
            "max-link-speed": _p32(3),
            "reset-gpios": _p32(X9555, 15, AH),
            "vpcie3v3-supply": _p32(V33P),
        },
        "/pcie@fe170000": {
            "status": _s("okay"), "compatible": _s("rockchip,rk3588-pcie"),
            "max-link-speed": _p32(2),
            "reset-gpios": _p32(G3, PC6, AH),
            "rockchip,perst-inactive-ms": _p32(1000),
            "pinctrl-names": _s("default"), "pinctrl-0": _p32(WIFIPWR),
        },
        "/pcie@fe180000": {"status": _s("disabled")},
        "/pcie@fe190000": {
            "status": _s("okay"), "compatible": _s("rockchip,rk3588-pcie"),
            "reset-gpios": _p32(G1, PB4, AH),
        },
        "/sata@fe210000": {"status": _s("disabled")},
        "/sata@fe220000": {"status": _s("disabled")},
        "/sata@fe230000": {"status": _s("disabled")},
        "/mmc@fe2e0000": {
            "status": _s("okay"), "bus-width": _p32(8), "non-removable": b"",
            "mmc-hs400-1_8v": b"", "mmc-hs400-enhanced-strobe": b"",
        },
        "/mmc@fe2d0000": {
            "status": _s("okay"), "bus-width": _p32(4), "non-removable": b"",
            "supports-emmc": b"", "mmc-pwrseq": _p32(PWRSEQ),
            "keep-power-in-suspend": b"",
        },
        "/mmc@fe2c0000": {
            "status": _s("okay"), "bus-width": _p32(4),
            "no-sdio": b"", "no-mmc": b"",
        },
        "/leds": {"compatible": _s("gpio-leds")},
        "/leds/work": {"label": _s("sys"), "gpios": _p32(X9555, 8, AH),
                       "linux,default-trigger": _s("heartbeat")},
        "/leds/pwr": {"label": _s("pwr"), "gpios": _p32(X9555, 7, AH),
                      "linux,default-trigger": _s("default-on"),
                      "default-state": _s("on")},
        "/leds/data": {"label": _s("data"), "gpios": _p32(X9555, 4, AH),
                       "default-state": _s("off")},
        "/leds/g4": {"label": _s("g4"), "gpios": _p32(X9555, 1, AH),
                     "default-state": _s("off")},
        "/pwm-fan": {"compatible": _s("pwm-fan"), "status": _s("okay"),
                     "pwms": _p32(PWM3, 0, 50000, 0),
                     "cooling-levels": _p32(0, 50, 100, 150, 200, 255),
                     "rockchip,temp-trips": _p32(16000, 1, 23000, 2, 30000, 3,
                                                 37000, 4, 42000, 5)},
        "/pwm@fd8b0030": {"status": _s("okay"), "phandle": _p32(PWM3),
                          "pinctrl-names": _s("active"),
                          "pinctrl-0": _p32(PWM3M3)},
        "/hdmi@fdea0000": {
            "status": _s("okay"), "enable-gpios": _p32(G1, PC6, AH),
            "pinctrl-0": _p32(HPCEC), "phys": _p32(HMIPHY1),
        },
        "/hdmiphy@fed70000": {"status": _s("okay"), "phandle": _p32(HMIPHY1)},
        "/hdmi@fde80000": {"status": _s("disabled")},
        "/edp@fdec0000": {"status": _s("disabled")},
        "/dp@fde50000": {"status": _s("disabled")},
        "/dp@fde50000/ports/port@0/endpoint@2": {"status": _s("disabled")},
        "/phy@fed80000/dp-port": {"status": _s("disabled"), "phandle": _p32(DPPORT)},
        "/phy@fed80000": {
            "status": _s("okay"), "orientation-switch": b"",
        },
        "/phy@fed80000/port/endpoint@0": {
            "reg": _p32(0), "remote-endpoint": _p32(CONN0_EP),
            "phandle": _p32(ORIEN_EP),
        },
        "/phy@fed90000": {"status": _s("okay")},
        "/phy@fed60000": {"status": _s("disabled")},
        "/phy@fed70000": {"status": _s("disabled")},
        "/hdmiphy@fed60000": {"status": _s("disabled")},
        "/display-subsystem/route/route-hdmi1": {"status": _s("okay")},
        "/display-subsystem/route/route-dp0": {"status": _s("disabled")},
        "/display-subsystem/route/route-hdmi0": {"status": _s("disabled")},
        "/display-subsystem/route/route-edp0": {"status": _s("disabled")},
        "/wireless-wlan": {
            "compatible": _s("wlan-platdata"), "wifi_chip_type": _s("ap6275p"),
            "status": _s("okay"),
            "WIFI,host_wake_irq": _p32(G0, PB2, AH),
            "WIFI,poweren_gpio": _p32(G1, PA5, AH),
            "pinctrl-names": _s("default"), "pinctrl-0": _p32(WIFIHOST),
        },
        "/serial@febc0000": {"status": _s("disabled")},
        "/i2c@fec80000/mcu@62": {
            "compatible": _s("smdtmcu,STM8S00K3"), "reg": _p32(0x62),
        },
        "/i2c@fec80000/fusb302@22": {
            "compatible": _s("fcs,fusb302"), "reg": _p32(0x22),
            "status": _s("okay"), "interrupt-parent": _p32(G0),
            "interrupts": _p32(PD3, 8),
            "pinctrl-0": _p32(USBC_INT), "vbus-supply": _p32(VBUST),
        },
        "/i2c@fec80000/fusb302@22/ports/port@0/endpoint@0": {
            "reg": _p32(0), "remote-endpoint": _p32(DWC3_EP),
            "phandle": _p32(USBC_EP),
        },
        "/i2c@fec80000/fusb302@22/connector": {
            "compatible": _s("usb-c-connector"), "label": _s("USB-C"),
            "data-role": _s("dual"), "power-role": _s("dual"),
            "try-power-role": _s("sink"),
            "op-sink-microwatt": _p32(1000000),
            "sink-pdos": _p32(0x4019064),
            "source-pdos": _p32(0x401912c),
        },
        "/i2c@fec80000/fusb302@22/connector/ports/port@0/endpoint": {
            "remote-endpoint": _p32(ORIEN_EP), "phandle": _p32(CONN0_EP),
        },
        "/pinctrl/usb-typec/usbc0-int": {"phandle": _p32(USBC_INT)},
        "/vbus5v0-typec": {"compatible": _s("regulator-fixed"),
                           "phandle": _p32(VBUST)},
        "/i2c@fec80000/nca9555@20": {
            "compatible": _s("novosense,nca9555") + _s("nxp,pca9555"),
            "reg": _p32(0x20), "phandle": _p32(X9555),
        },
        "/i2c@fec80000/hym8563@51": {
            "compatible": _s("haoyu,hym8563"), "reg": _p32(0x51),
            "wakeup-source": b"",
        },
        "/hdmi1-sound": {
            "status": _s("okay"), "compatible": _s("rockchip,hdmi"),
            "rockchip,mclk-fs": _p32(128),
            "rockchip,card-name": _s("rockchip-hdmi1"),
            "rockchip,cpu": _p32(I2S6),
        },
        "/i2s@fddf4000": {"status": _s("okay"), "phandle": _p32(I2S6)},
        "/i2s@fe470000": {"status": _s("disabled")},
        "/i2s@fddf8000": {"status": _s("disabled")},
        "/i2c@feab0000": {"status": _s("disabled")},
        "/i2c@fec90000": {"status": _s("disabled")},
        "/i2c@feca0000": {"status": _s("disabled")},
        "/serial@fd890000": {"status": _s("disabled")},
        "/serial@feb40000": {"status": _s("disabled")},
        "/serial@feb70000": {"status": _s("disabled")},
        "/serial@feba0000": {"status": _s("disabled")},
        "/saradc@fec10000": {"status": _s("disabled")},
        "/gpu@fb000000": {"status": _s("okay"),
                          "compatible": _s("arm,mali-bifrost")},
        "/npu@fdab0000": {"status": _s("okay"),
                          "compatible": _s("rockchip,rk3588-rknpu")},
        "/iommu@fdab9000": {"status": _s("okay")},
        "/av1d@fdc70000": {"status": _s("okay")},
        "/iommu@fdca0000": {"status": _s("okay")},
        "/usbdrd3_0/usb@fc000000": {"status": _s("okay"), "dr_mode": _s("otg"),
                                     "usb-role-switch": b""},
        "/usbdrd3_0/usb@fc000000/port/endpoint@0": {
            "reg": _p32(0), "remote-endpoint": _p32(USBC_EP),
            "phandle": _p32(DWC3_EP),
        },
        "/syscon@fd5d0000/usb2-phy@0/otg-port": {
            "rockchip,typec-vbus-det": b"",
        },
        "/usbdrd3_1/usb@fc400000": {"status": _s("okay"), "dr_mode": _s("host")},
        "/usbhost3_0": {"status": _s("okay")},
        "/usbhost3_0/usb@fcd00000": {"status": _s("okay"), "dr_mode": _s("host")},
        "/watchdog@feaf0000": {"status": _s("disabled")},
        "/vcc5v0-host": {"compatible": _s("regulator-fixed"),
                         "regulator-always-on": b"", "regulator-boot-on": b""},
        "/vcc3v3-pcie30": {"phandle": _p32(V33P)},
        "/sdio-pwrseq": {"compatible": _s("mmc-pwrseq-simple"),
                         "phandle": _p32(PWRSEQ)},
        "/pinctrl/gpio@fd8a0000": {"phandle": _p32(G0)},
        "/pinctrl/gpio@fec20000": {"phandle": _p32(G1)},
        "/pinctrl/gpio@fec30000": {"phandle": _p32(G2)},
        "/pinctrl/gpio@fec40000": {"phandle": _p32(G3)},
        "/pinctrl/gpio@fec50000": {"phandle": _p32(G4)},
        "/pinctrl/hdmi/hdmim1-tx1-cec": {"phandle": _p32(HPCEC)},
        "/jpege-ccu": {"status": _s("okay")},
        "/jpege-core@fdba0000": {"status": _s("okay")},
        "/jpege-core@fdba4000": {"status": _s("okay")},
        "/jpege-core@fdba8000": {"status": _s("okay")},
        "/jpege-core@fdbac000": {"status": _s("okay")},
        "/rga@fdb60000": {"status": _s("okay")},
        "/rga@fdb70000": {"status": _s("okay")},
        "/rga@fdb80000": {"status": _s("okay")},
        "/vepu@fdb50000": {"status": _s("okay")},
        "/avsd-plus@fdb51000": {"status": _s("disabled")},
        "/can@fea50000": {"status": _s("disabled")},
        "/can@fea60000": {"status": _s("disabled")},
        "/can@fea70000": {"status": _s("disabled")},
        "/i2s@fddf0000": {"status": _s("disabled")},
        "/rockchip-suspend": {
            "status": _s("okay"), "rockchip,sleep-debug-en": _p32(1),
            "rockchip,sleep-mode-config": _p32(5),
            "rockchip,wakeup-config": _p32(0x100),
        },
        "/cpus/cpu@0": {"cpu-supply": _p32(REG_LIT),
                        "mem-supply": _p32(REG_LIT)},
        "/cpus/cpu@400": {"cpu-supply": _p32(REG_BIG0),
                          "mem-supply": _p32(REG_BIG0)},
        "/cpus/cpu@600": {"cpu-supply": _p32(REG_BIG1),
                          "mem-supply": _p32(REG_BIG1)},
        "/spi@feb20000/rk806single@0/regulators/DCDC_REG2": {
            "phandle": _p32(REG_LIT)},
        "/spi@feb20000/rk806single@0/regulators/DCDC_REG3": {
            "phandle": _p32(REG_LOG)},
        "/spi@feb20000/rk806single@0/regulators/DCDC_REG4": {
            "phandle": _p32(REG_VDENC)},
        "/i2c@feaa0000/regulator@42": {"phandle": _p32(REG_BIG0)},
        "/i2c@feaa0000/regulator@43": {"phandle": _p32(REG_BIG1)},
        "/vop@fdd90000": {"status": _s("okay"),
                          "vop-supply": _p32(REG_LOG)},
        "/rkvenc-core@fdbd0000": {
            "status": _s("okay"), "venc-supply": _p32(REG_VDENC),
            "mem-supply": _p32(REG_VDENC)},
        "/rkvenc-core@fdbe0000": {
            "status": _s("okay"), "venc-supply": _p32(REG_VDENC),
            "mem-supply": _p32(REG_VDENC)},
        "/pinctrl/wireless-wlan/wifi-poweren-gpio": {
            "phandle": _p32(WIFIPWR)},
        "/pinctrl/wireless-wlan/wifi-host-wake-irq": {
            "phandle": _p32(WIFIHOST)},
        "/pinctrl/pwm3/pwm3m3-pins": {"phandle": _p32(PWM3M3)},
    }
    return t


def extra_variants():
    """自动生成不了的负例（节点凭空出现型）。"""
    base = synth_tree()

    def add(path, props):
        t = {k: dict(v) for k, v in base.items()}
        t[path] = props
        return t

    def add_prop(path, prop, val):
        t = {k: dict(v) for k, v in base.items()}
        t.setdefault(path, {})[prop] = val
        return t

    def add_fallback_compat():
        t = {k: dict(v) for k, v in base.items()}
        for p in ("/pcie@fe150000", "/pcie@fe170000", "/pcie@fe190000"):
            t[p]["compatible"] = b"rockchip,rk3588-pcie\x00snps,dw-pcie\x00"
        return t

    return [
        ("三路 PCIe compatible 带回 snps,dw-pcie 回退（通用 dw-pcie 误绑）",
         add_fallback_compat()),
        ("加 /npu@fdac0000（5.10 分核形态）",
         add("/npu@fdac0000", {"status": _s("okay")})),
        ("加 /npu@fdad0000（5.10 分核形态）",
         add("/npu@fdad0000", {"status": _s("okay")})),
        ("把 /fiq-debugger 加回来并开成 okay",
         add("/fiq-debugger", {"status": _s("okay")})),
        ("加 /wifi-wl-reg-on（自造 regulator）",
         add("/wifi-wl-reg-on", {"compatible": _s("regulator-fixed"),
                                 "regulator-name": _s("wifi_wl_reg_on")})),
        ("给 /wireless-wlan 加 keep_wifi_power_on",
         add_prop("/wireless-wlan", "keep_wifi_power_on", b"")),
        ("加 /wireless-bluetooth（蓝牙副板功能）",
         add("/wireless-bluetooth", {"compatible": _s("bluetooth-platdata")})),
        ("加 /pinctrl/wireless-bluetooth",
         add("/pinctrl/wireless-bluetooth", {})),
        ("加 /es8388-sound（ES8388 模拟声卡）",
         add("/es8388-sound", {"compatible": _s("rockchip,multicodecs-card")})),
        ("加 /i2c@fec90000/audio-codec@11",
         add("/i2c@fec90000/audio-codec@11", {"compatible": _s("everest,es8388")})),
        ("加 /pinctrl/headphone",
         add("/pinctrl/headphone", {})),
        ("加 /adc-keys（原厂 4 键）",
         add("/adc-keys", {"compatible": _s("adc-keys")})),
        ("给 usbdp_phy0 加回 DP Alt-Mode 属性",
         add_prop("/phy@fed80000", "rockchip,dp-lane-mux", _p32(0, 1, 2, 3))),
        ("给 usbdp_phy0 加回 sbu1-dc-gpios",
         add_prop("/phy@fed80000", "sbu1-dc-gpios", _p32(0, 0, 0))),
        ("给 usbdp_phy0 加回 sbu2-dc-gpios",
         add_prop("/phy@fed80000", "sbu2-dc-gpios", _p32(0, 0, 0))),
        ("给 usbdp_phy0 加回 svid",
         add_prop("/phy@fed80000", "svid", _p32(0xff01))),
        ("给 usbdp_phy0 加回 endpoint@1（DP altmode mux）",
         add("/phy@fed80000/port/endpoint@1", {"reg": _p32(1)})),
        ("给 connector 加回 mode-switch",
         add_prop("/i2c@fec80000/fusb302@22/connector", "mode-switch", _p32(0))),
        ("给 connector 加回 altmodes",
         add("/i2c@fec80000/fusb302@22/connector/altmodes", {})),
        ("给 connector 加回 ports/port@1",
         add("/i2c@fec80000/fusb302@22/connector/ports/port@1", {"reg": _p32(1)})),
    ]


if __name__ == "__main__":
    sys.exit(pk.main(sys.argv, BOARD, GROUPS, synth_tree, extra_variants()))
