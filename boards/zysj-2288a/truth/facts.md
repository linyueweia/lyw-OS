# 原厂真值硬件事实表（自动提取）

> 来源：`/root/.codebuddy/artifact/2f8a7d30-9c21-4f0b-1da0-de63f2702000/lyw-OS/boards/zysj-2288a/truth/rk3588-zysj-2288a-factory.dtb`（1555 节点，sha256 `dc5303e2263576c9a756a218bb97d08c1e3380d1151b20afc228c3eb0b56ed3e`）。本表只记录硬件事实；属性名/节点路径是否可用，以目标内核树四查法（S4）为准。

## 1. 身份与启动链

| 项 | 值 |
|---|---|
| model | Rockchip RK3588 ZYSJ 2288A V10 Board |
| compatible | rockchip,rk3588-ZYSJ-2288A-v10 | rockchip,rk3588-evb1-lp4-v10 | rockchip,rk3588 |
| SoC（推断） | rk3588 |
| stdout-path | - |
| bootargs | earlycon=uart8250,mmio32,0xfeb50000 console=ttyFIQ0 irqchip.gicv3_pseudo_nmi=0 |
| fiq-debugger | okay |
| 串口节点 | /serial@fd890000=okay；/serial@feb40000=okay；/serial@feb50000=disabled；/serial@feb60000=okay；/serial@feb70000=disabled；/serial@feb80000=disabled；/serial@feb90000=okay；/serial@feba0000=okay；/serial@febb0000=okay；/serial@febc0000=okay |
| 节点数 / pinctrl 组 / thermal-zones | 1555 / 636 / 7 |

## 2. 以太网控制器

| 节点 | 状态 | phy-mode | tx/rx delay | PHY / fixed-link | reset | EEE 1000T 关闭 |
|---|---|---|---|---|---|---|
| gmac0 | disabled | - | -/- | - | - | - |
| gmac1 | disabled | - | -/- | - | - | - |
| gmac_uio0 | disabled | - | -/- | - | - | - |
| gmac_uio1 | disabled | - | -/- | - | - | - |

## 3. PHY 与交换芯片

| 节点 | 类别 | 状态 | reg/端口数 | compatible |
|---|---|---|---|---|
| rgmii_phy | PHY | okay | 1 | ethernet-phy-ieee802.3-c22 |
| rt5616 | switch | okay | 0 | realtek,rt5616 |
| rtl8111 | switch | okay | 1 | - |
| rtl8111_isolate | switch | okay | 0 | - |

## 4. PCIe / WiFi / 网口别名

| 节点 | 类别 | 状态 | 关键属性 |
|---|---|---|---|
| pcie3x4 | PCIe | disabled | bus-range=0 15; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=gpio4 pin14 高有效 |
| pcie3x2 | PCIe | disabled | bus-range=16 31; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=- |
| pcie2x1l0 | PCIe | okay | bus-range=32 47; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=gpio1 pin12 高有效 |
| pcie2x1l1 | PCIe | okay | bus-range=48 63; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=gpio4 pin2 高有效 |
| pcie2x1l2 | PCIe | disabled | bus-range=64 79; reg-names=pcie-apb, pcie-dbi（缺 config！）; reset=- |
| pcie30_phy_grf | PCIe | okay | bus-range=-; reg-names=-（缺 config！）; reset=- |
| wireless-bluetooth | WiFi | okay | - |
| bt_irq_gpio | WiFi | okay | - |
| bt_reset_gpio | WiFi | okay | - |
| bt_wake_gpio | WiFi | okay | - |
| uart7_gpios | WiFi | okay | - |
| wireless-wlan | WiFi | okay | - |
| wifi_host_wake_irq | WiFi | okay | - |
| wifi_poweren_gpio | WiFi | okay | - |
| wireless_bluetooth | WiFi | okay | bluetooth-platdata |
| wireless_wlan | WiFi | okay | wlan-platdata |
| ethernet0 | alias | - | /ethernet@fe1b0000 |
| ethernet1 | alias | - | /ethernet@fe1c0000 |

## 5. 灯 / 按键 / 风扇

| 类别 | 名称 | 状态 | GPIO / 编码 / 触发 |
|---|---|---|---|
| LED | work_led | - | gpios=gpio3 pin15 高有效; trigger=heartbeat |
| 按键(adc-keys) | back | - | code=158; gpios=- |
| 按键(adc-keys) | menu | - | code=139; gpios=- |
| 按键(adc-keys) | volume down | - | code=114; gpios=- |
| 按键(adc-keys) | volume up | - | code=115; gpios=- |
| 风扇 | fan | okay | cooling-levels=0 50 100 150 200 255; pwms=465 0 50000 0 |

## 6. 固定电源轨

| 名称 | 状态 | GPIO | always-on | 高有效 |
|---|---|---|---|---|
| pcie20_avdd0v85 | okay | - | yes | - |
| pcie20_avdd1v8 | okay | - | yes | - |
| pcie30_avdd0v75 | okay | - | yes | - |
| pcie30_avdd1v8 | okay | - | yes | - |
| vcc12v_dcin | okay | - | yes | - |
| vcc3v3_lcd_edp0 | okay | gpio2 pin20 高有效 | - | yes |
| vcc3v3_lcd0_n | okay | gpio1 pin20 高有效 | - | yes |
| vcc3v3_pcie30 | okay | - | - | yes |
| vcc5v0_host | okay | gpio4 pin19 高有效 | yes | yes |
| vcc5v0_otg | okay | gpio4 pin17 高有效 | - | yes |
| vcc5v0_sys | okay | - | yes | - |
| vcc5v0_usb | okay | - | yes | - |
| vcc5v0_usbdcin | okay | - | yes | - |

## 7. 存储

| 节点 | 状态 | bus-width | 不可拔 | supports-emmc | vmmc | vqmmc | CD | pwrseq |
|---|---|---|---|---|---|---|---|---|
| sdmmc | okay | 4 | - | - | - | - | - | - |
| sdio | okay | 4 | yes | - | - | - | - | sdio_pwrseq (/sdio-pwrseq) |
| sdhci | okay | 8 | yes | - | - | - | - | - |
| SATA /sata@fe210000 | okay | - | - | - | - | - | - | - |
| SATA /sata@fe220000 | disabled | - | - | - | - | - | - | - |
| SATA /sata@fe230000 | disabled | - | - | - | - | - | - | - |

## 8. 音频 / USB

| 类别 | 节点 | 状态 | 属性 |
|---|---|---|---|
| 音频 | hdmi0_sound | disabled | rockchip,hdmi |
| 音频 | hdmi1_sound | okay | rockchip,hdmi |
| 音频 | hdmiin-sound | okay | rockchip,hdmi |
| 音频 | rt5616_sound | okay | simple-audio-card |
| USB | aclk_usb | okay | dr_mode=-; rockchip,rk3588-clock-gate-link |
| USB | hclk_usb | okay | dr_mode=-; rockchip,rk3588-clock-gate-link |
| USB | usb_host0_ehci | okay | dr_mode=-; rockchip,rk3588-ehci generic-ehci |
| USB | usb_host0_ohci | okay | dr_mode=-; generic-ohci |
| USB | usb_host1_ehci | okay | dr_mode=-; rockchip,rk3588-ehci generic-ehci |
| USB | usb_host1_ohci | okay | dr_mode=-; generic-ohci |
| USB | usbdrd3_0 | okay | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usbdrd_dwc3_0 | okay | dr_mode=otg; snps,dwc3 |
| USB | usbdrd3_1 | okay | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usbdrd_dwc3_1 | okay | dr_mode=host; snps,dwc3 |
| USB | usbhost3_0 | disabled | dr_mode=-; rockchip,rk3588-dwc3 rockchip,rk3399-dwc3 |
| USB | usbhost_dwc3_0 | disabled | dr_mode=host; snps,dwc3 |

## 9. 6.1 跨内核迁移提示（自动识别，最终以四查法为准）

1. chosen 写死了 bootargs（6.1 会盖掉引导器生成的 root=UUID）→ 板级 DTS 必须删掉
2. fiq-debugger 为 okay（会抢 uart2，console=ttyS2 静默）→ 6.1 板级必须 disabled
3. chosen 缺 stdout-path（串口无输出）
4. 在 /pcie@fe150000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
5. 在 /pcie@fe160000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
6. 在 /pcie@fe170000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
7. 在 /pcie@fe180000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
8. 在 /pcie@fe190000 的 reg-names 缺 config 段（6.1 需 dbi/apb/config 三段，缺则 Oops）
9. 节点数 1555（>900）：这是一整棵 SoC 树。板级 DTS 只写最小覆盖，绝不整棵搬
