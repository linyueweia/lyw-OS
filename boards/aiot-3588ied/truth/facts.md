# 原厂真值硬件事实表（自动提取）

> 来源：`/root/.codebuddy/artifact/2f8a7d30-9c21-4f0b-1da0-de63f2702000/lyw-OS/boards/aiot-3588ied/truth/rk3588-aiot-3588ied-factory.dtb`（1097 节点，sha256 `ef695a99a5b3ec7eb08df2dcc05a13d084167d3178fa23eb9323c1973f76dc36`）。本表只记录硬件事实；属性名/节点路径是否可用，以目标内核树四查法（S4）为准。

## 1. 身份与启动链

| 项 | 值 |
|---|---|
| model | Rockchip RK3588IE 5.10  Board |
| compatible | rockchip,rk3588-evb7-lp4-v10 | rockchip,rk3588 |
| SoC（推断） | rk3588 |
| stdout-path | - |
| bootargs | earlycon=uart8250,mmio32,0xfeb50000 console=ttyFIQ0 irqchip.gicv3_pseudo_nmi=0 root=PARTUUID=614e0000-0000 rw rootwait |
| fiq-debugger | okay |
| 串口节点 | /serial@fd890000=okay；/serial@feb40000=okay；/serial@feb50000=disabled；/serial@feb60000=disabled；/serial@feb70000=okay；/serial@feb80000=disabled；/serial@feb90000=disabled；/serial@feba0000=okay；/serial@febb0000=disabled；/serial@febc0000=okay |
| 节点数 / pinctrl 组 / thermal-zones | 1097 / 227 / 7 |

## 2. 以太网控制器

| 节点 | 状态 | phy-mode | tx/rx delay | PHY / fixed-link | reset | EEE 1000T 关闭 |
|---|---|---|---|---|---|---|
| ethernet@fe1b0000 | disabled | - | -/- | - | - | - |
| ethernet@fe1c0000 | okay | rgmii-rxid | 67/- | /ethernet@fe1c0000/mdio/phy@1 reg=1 compatible=ethernet-phy-ieee802.3-c22 | gpio@fec40000 pin15 低有效 | - |

## 3. PHY 与交换芯片

| 节点 | 类别 | 状态 | reg/端口数 | compatible |
|---|---|---|---|---|
| phy@1 | PHY | okay | 1 | ethernet-phy-ieee802.3-c22 |

## 4. PCIe / WiFi / 网口别名

| 节点 | 类别 | 状态 | 关键属性 |
|---|---|---|---|
| pcie@fe150000 | PCIe | okay | bus-range=0 15; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=nca9555@20 pin15 高有效 |
| pcie@fe160000 | PCIe | disabled | bus-range=16 31; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=- |
| pcie@fe170000 | PCIe | okay | bus-range=32 47; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=gpio@fec40000 pin22 高有效 |
| pcie@fe180000 | PCIe | disabled | bus-range=48 63; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=- |
| pcie@fe190000 | PCIe | okay | bus-range=64 79; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=gpio@fec20000 pin12 高有效 |
| syscon@fd5b8000 | PCIe | okay | bus-range=-; reg-names=-（缺 config！）; reset=- |
| wifi-enable-h | WiFi | okay | - |
| wireless-bluetooth | WiFi | okay | - |
| bt-irq-gpio | WiFi | okay | - |
| bt-reset-gpio | WiFi | okay | - |
| bt-wake-gpio | WiFi | okay | - |
| uart9-gpios | WiFi | okay | - |
| wireless-wlan | WiFi | okay | - |
| wifi-host-wake-irq | WiFi | okay | - |
| wifi-poweren-gpio | WiFi | okay | - |
| wireless-bluetooth | WiFi | okay | bluetooth-platdata |
| wireless-wlan | WiFi | okay | wlan-platdata |
| ethernet0 | alias | - | /ethernet@fe1b0000 |
| ethernet1 | alias | - | /ethernet@fe1c0000 |

## 5. 灯 / 按键 / 风扇

| 类别 | 名称 | 状态 | GPIO / 编码 / 触发 |
|---|---|---|---|
| LED | work | - | gpios=-; trigger=heartbeat |
| 按键(adc-keys) | back | - | code=158; gpios=- |
| 按键(adc-keys) | menu | - | code=139; gpios=- |
| 按键(adc-keys) | volume down | - | code=114; gpios=- |
| 按键(adc-keys) | volume up | - | code=115; gpios=- |
| 按键(gpio-keys) | GPIO RECOVERY | - | code=66; gpios=gpio@fec20000 pin9 低有效 |
| 风扇 | pwm-fan | okay | cooling-levels=-; pwms=458 0 50000 0 |

## 6. 固定电源轨

| 名称 | 状态 | GPIO | always-on | 高有效 |
|---|---|---|---|---|
| pcie20_avdd0v85 | okay | - | yes | - |
| pcie20_avdd1v8 | okay | - | yes | - |
| pcie30_avdd0v75 | okay | - | yes | - |
| pcie30_avdd1v8 | okay | - | yes | - |
| vbus5v0_typec | okay | - | - | yes |
| vcc_1v1_nldo_s3 | okay | - | yes | - |
| vcc_3v3_sd_s0 | okay | gpio@fec40000 pin17 高有效 | - | yes |
| vcc12v_dcin | okay | - | yes | - |
| vcc3v3_lcd0_n | okay | gpio@fec20000 pin11 高有效 | - | yes |
| vcc3v3_pcie30 | okay | - | - | yes |
| vcc5v0_host | okay | - | yes | yes |
| vcc5v0_peripherals | okay | gpio@fec40000 pin29 高有效 | yes | yes |
| vcc5v0_sys | okay | - | yes | - |
| vcc5v0_usb | okay | - | yes | - |
| vcc5v0_usbdcin | okay | - | yes | - |

## 7. 存储

| 节点 | 状态 | bus-width | 不可拔 | vmmc | vqmmc | CD | pwrseq |
|---|---|---|---|---|---|---|---|
| mmc@fe2c0000 | okay | 4 | - | vcc-3v3-sd-s0-regulator (/vcc-3v3-sd-s0-regulator) | PLDO_REG5 (/spi@feb20000/rk806single@0/regulators/PLDO_REG5) | - | - |
| mmc@fe2d0000 | okay | 4 | yes | - | - | - | sdio-pwrseq (/sdio-pwrseq) |
| mmc@fe2e0000 | okay | 8 | yes | - | - | - | - |
| SATA /sata@fe210000 | disabled | - | - | - | - | - | - |
| SATA /sata@fe220000 | disabled | - | - | - | - | - | - |
| SATA /sata@fe230000 | disabled | - | - | - | - | - | - |

## 8. 音频 / USB

| 类别 | 节点 | 状态 | 属性 |
|---|---|---|---|
| 音频 | dp0-sound | disabled | rockchip,hdmi |
| 音频 | dp1-sound | disabled | rockchip,hdmi |
| 音频 | es8388-sound | okay | rockchip,multicodecs-card |
| 音频 | hdmi0-sound | disabled | simple-audio-card |
| 音频 | hdmi1-sound | okay | simple-audio-card |
| 音频 | hdmiin-sound | okay | simple-audio-card |
| 音频 | spdif-tx0-sound | disabled | simple-audio-card |
| 音频 | spdif-tx1-sound | disabled | simple-audio-card |
| USB | aclk_usb@fd7c08a8 | okay | dr_mode=-; rockchip,rk3588-clock-gate-link |
| USB | hclk_usb@fd7c08a8 | okay | dr_mode=-; rockchip,rk3588-clock-gate-link |
| USB | usb@fc800000 | okay | dr_mode=-; rockchip,rk3588-ehci generic-ehci |
| USB | usb@fc840000 | okay | dr_mode=-; rockchip,rk3588-ohci generic-ohci |
| USB | usb@fc880000 | okay | dr_mode=-; rockchip,rk3588-ehci generic-ehci |
| USB | usb@fc8c0000 | okay | dr_mode=-; rockchip,rk3588-ohci generic-ohci |
| USB | usbdrd3_0 | okay | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usb@fc000000 | okay | dr_mode=otg; snps,dwc3 |
| USB | usbdrd3_1 | okay | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usb@fc400000 | okay | dr_mode=host; snps,dwc3 |
| USB | usbhost3_0 | okay | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usb@fcd00000 | okay | dr_mode=host; snps,dwc3 |

## 9. 6.1 跨内核迁移提示（自动识别，最终以四查法为准）

1. chosen 写死了 bootargs（6.1 会盖掉引导器生成的 root=UUID）→ 板级 DTS 必须删掉
2. fiq-debugger 为 okay（会抢 uart2，console=ttyS2 静默）→ 6.1 板级必须 disabled
3. chosen 缺 stdout-path（串口无输出）
4. 在 /gpu@fb000000 发现 arm,mali-valhall → 6.1 基类已绑 arm,mali-bifrost，不写 compatible
5. 在 /pcie@fe150000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
6. 在 /pcie@fe160000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
7. 在 /pcie@fe170000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
8. 在 /pcie@fe180000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
9. 在 /pcie@fe190000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
10. 节点数 1097（>900）：这是一整棵 SoC 树。板级 DTS 只写最小覆盖，绝不整棵搬
