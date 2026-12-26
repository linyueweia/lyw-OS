# 视美泰 AIoT-3588IED（RK3588J）（`aiot-3588ied`）· iNextOS 板级入口

> 状态：**实机验收完成**（2026-12-26 主板范围对齐 `lyw-fn`：只适配主板功能、副板功能关闭；新 DTB sha256 `b2242b75…` 实机验证通过）：
> 2026-12-25 四轮 DTS 修复（6 类契约 / 三路 PCIe compatible / AV1 解码启用）+ 2026-12-26 副板功能关闭
> （蓝牙 / ES8388 模拟音频 / Type-C DP Alt-Mode / `adc-keys` / 未用总线）均已上板生效；
> `journalctl -b -p err` 59 行全为已登记固定噪音（较关闭前 63 行再少 4 行 ALSA udev GOTO），
> 失败服务 0；启动与主板功能验收通过（`[wireless].verified = true`）。验收命令清单见文末（保留作回归复核）。

| 项 | 值 |
|---|---|
| 板 id | `aiot-3588ied` |
| SoC | `rk3588`（RK3588J） |
| 板级设备树 | `dts/rk3588-aiot-3588ied.dts` |
| 编出的 DTB | `rk3588-aiot-3588ied.dtb`（`[build].boot_fdt_file = rockchip/rk3588-aiot-3588ied.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`rk3588-generic_defconfig` |
| 取证基线 | `factory-dtb` —— 原厂 Android 5.10 固件 3.boot.img 的 rk-kernel.dtb **原件**（sha256 `c7a69d71…`，1097 节点，取证归档 `linyueweia/aiot-3588ied-factory-hardware-facts`），见 `truth/README.md` |
| 全树审计 | `none`（原厂 5.10 vs vendor 6.1 跨内核线，没有同线基线可做逐属性审计） |
| 网口 | eth0 = 板载 GMAC1 `fe1c0000.ethernet`（RGMII-RXID，PHY@1，复位 GPIO3_B7）；eth1 = PCIe 网卡 `0004:41:00.0`（`pcie2x1l2`）；管理口 eth0（`192.168.100.1`） |
| 无线 | AP6275P（BCM43752，PCIe `pcie2x1l0`，`bcmdhd`，wlan0）；`verified=true`（2026-12-25 实机验收通过） |

> 范围说明：**只适配主板功能，副板/非主板功能不配置并关闭**（对齐 `lyw-fn` 主板口径）：
> 蓝牙（AP6275P BT，`wireless-bluetooth` / `uart9`）、ES8388 模拟音频（`i2c7` / `i2s0` / `i2s7` / `es8388-sound` /
> `hp-det`）、Type-C DP Alt-Mode（`dp0` / `usbdp_phy0` DP 部分）、`adc-keys`（`saradc`）以及未用总线
> （`i2c3` / `i2c8` / `uart0/1/4/7`）全部关闭或不存在；4G/5G 同样不配置。
> 保留的主板功能：GMAC1 + PCIe 三路、双 eMMC + TF、HDMI1 + HDMI1 声卡、LED×4、pwm-fan、RTC、nca9555、
> SMDT MCU、recovery `gpio-keys`、Type-C USB 角色/方向切换（`fusb302`）、AP6275P WiFi、调试 `uart2`。
> 硬件事实唯一来源为原厂 DTB 原件 `c7a69d71…`（`linyueweia/aiot-3588ied-factory-hardware-facts`），不再引用其它来源。

### 实板功能对照（AIoT-3588IED REV:1.1 / 2024-03-01，按实板照片逐项核对）

> 实板只有下表这些对外功能；表内“实板形态”均来自实板照片（前面板、顶面、底面三张），
> 未出现在表内的接口/器件一律不配置。

| 实板位置 / 接口 | 实板形态 | 板级 DTS / 配置 | 判定 |
|---|---|---|---|
| 前面板 2× RJ45（带链路灯） | 2 个千兆网口 | eth0 = GMAC1 `fe1c0000`（PHY@1，复位 GPIO3_B7）；eth1 = `pcie2x1l2` PCIe 网卡（复位 GPIO1_B4） | ✓ 已配；口序/网卡型号实机验收通过（2026-12-25） |
| 前面板 HDMI | 1× HDMI Type-A（竖插，仅输出） | `hdmi1`（fdea0000）+ `hdmi1-sound`；`hdmi0` disabled | ✓ |
| 前面板 USB-C | 1× Type-C | `usbdrd3_0`（dwc3_0 otg）+ `fusb302@22` + `usb-c-connector` 仅 USB 角色/方向切换（orientation）+ `u2phy0_otg typec-vbus-det`；`dp0` / DP Alt-Mode 关闭 | ✓ USB 角色切换（2026-12-26 复核）；DP 不配置 |
| 前面板 USB-A ×3 | 1× USB3 蓝口（与 USB2 堆叠）+ 2× USB2 | `usbhost3_0`（USB3）+ `usbdrd3_1`（host）+ `u2phy2/3` + EHCI/OHCI | ✓ |
| 前面板 4 颗状态灯 | 2 绿 + 2 红/绿 | `gpio-leds`：`sys`/`pwr`/`data`/`g4`（nca9555 pin 8/7/4/1） | ✓ |
| 板载 TF 卡座（丝印 TF） | 1× microSD | `sdmmc`（fe2c0000，no-sdio/no-mmc） | ✓ |
| 板载 M.2 #1（丝印 `M.2 SSD`） | M.2 NVMe | `pcie3x4`（复位 nca9555 pin15） | ✓ |
| 板载 M.2 #2（AP6275P 旁） | 扩展槽（原厂未启用） | `pcie2x1l1` disabled | ✓ 不配置 |
| AP6275P 模块 + 2× IPEX | WiFi（蓝牙属副板功能） | `pcie2x1l0` + `wireless-wlan`；蓝牙不配置（`wireless-bluetooth` 不存在、`pinctrl/wireless-bluetooth` 不存在、`uart9` disabled） | ✓ WiFi 实机验收通过；蓝牙关闭（2026-12-26） |
| 板载双 eMMC | 实板共 2 颗：底面 SoC 下方 1 颗 + 顶面 1 颗 | `sdhci`（fe2e0000，8-bit HS400 ES，`mmc0`）+ `sdio`（fe2d0000，4-bit non-removable，`supports-emmc`，`mmc-pwrseq = sdio_pwrseq`，HS400 ES，`mmc1`） | ✓ 已配 |
| RTC 电池座 + HYM8563 | 纽扣电池 + 芯片 | `rtc@51`（i2c6，wakeup-source） | ✓ |
| SMDT MCU | STM8S00K3（i2c6@0x62） | `smdtmcu` + `smdt_wdt` 用户态喂狗 | ✓ 实机验收通过（2026-12-25） |
| 风扇座（丝印 FAN） | 4pin | `pwm3`（20kHz）+ `pwm-fan`（16–42℃ 温控） | ✓ |
| 喇叭座 2×4（丝印 4R(1-2)/4R(4-5)） | 两路 4Ω 喇叭 | 非主板功能：ES8388 模拟音频不配置（`es8388-sound`/`audio-codec@11` 不存在，`i2c7`/`i2s0`/`i2s7` disabled） | — 不配置（副板功能关闭） |
| MIC 座 2pin（丝印 MIC） | 1 路麦克风 | 同上，ES8388 模拟音频关闭（无 `hp-det`/`play-pause-key`） | — 不配置（副板功能关闭） |
| 2× 红色 4pin（右缘） | 12V/5V 电源输出座（丝印不可辨，疑 SATA 供电） | `sata0/1/2` 全 disabled（实板无 SATA 数据口） | ✓ 不配置 |
| 排针 PWR-ON / 12V（底面） | 电源输入/开关 | regulator（12V 输入） | ✓ |
| MASKROM 按键 / Debugport（底面） | 按键 + 2pin 串口 | `gpio-keys`（recovery 键）+ `uart2`（ttyS2 1500000n8） | ✓ |
| FPC 排线座（左缘） | 副板/扩展排线座 | 无节点（副板功能不配置） | — |
| 4G/5G | 副板功能 | 无节点 | ✓ 不配置 |
| 副板/非主板扩展（蓝牙、ES8388 模拟音频、Type-C DP Alt-Mode、`adc-keys`、未用总线） | 副板功能 | 全部关闭/不配置：`wireless-bluetooth`/`es8388-sound`/`adc-keys` 及 pinctrl 组不存在；`uart9`/`i2c3`/`i2c7`/`i2c8`/`uart0/1/4/7`/`i2s0/5/7`/`saradc`/`dp0`/`usbdp_phy0_dp`/`route_dp0` disabled；`usb-c-connector` 无 `mode-switch`/`altmodes`/`port@1`，`usbdp_phy0` 无 DP 属性与 `endpoint@1` | ✓ 关闭（2026-12-26） |

> 音频说明：实板没有 3.5mm 耳机座；模拟音频（2×4 4R 喇叭座与 2pin MIC 座，原厂 ES8388）属副板/非主板功能，
> 按对齐 `lyw-fn` 主板口径关闭（2026-12-26）；仅保留主板 HDMI1 声卡（`hdmi1-sound` + `i2s6_8ch`）。

### 原厂 DTB 有节点、但实板无接口/未贴片的外设（不配置）

| 原厂节点/引脚 | 原厂 DTB 事实 | 实板核对 | 板级处理 |
|---|---|---|---|
| `i2c@feca0000`（i2c5）`tp2855@44`/`tp2855_2@47`/`tp2912@45` | techpoint HDMI→MIPI 视频解码 | 实板无 HDMI-in 口、无 CSI 排座，解码芯片未贴 | 不建；camera 子系统 disabled |
| `i2c@feca0000` `sh3001_acc@36`/`sh3001_gyro@36` | 六轴 IMU | 实板未见对应器件 | 不建 |
| `i2c@feac0000`（i2c4，原厂 disabled）`light@47`/`proximity@47`/`mpu_acc@68`/`mpu_gyro@68` | 光感/接近 + 加速度/陀螺 | 实板未见 | 保持 disabled |
| `hdmiin-sound` / `hdmiin-dc` | HDMI-in 音频 | 实板仅 1 个 HDMI 输出口，无 HDMI-in；`hdmirx-controller` 本身 disabled | 不建 |
| `bt1120-panel` / `route-rgb` | BT1120 RGB 面板模板 | 实板无屏、无 RGB 排座 | 不建 |
| `pwm3/ir_key1`（`rockchip,remotectl-pwm`） | 红外遥控（与 pwm-fan 复用 pwm3） | 实板前面板无红外接收头 | 不建；pwm3 只作 `pwm-fan` |
| `smdtio`（`smdt,smdtio`） | `led1-4` = nca9555 pin 8/7/4/1、`breathe_led` pin6、`usb0_power` pin0、`io1-4` pin 9-12、`xr21v1414` | 实板仅 4 颗面板灯与 MCU 实际使用，其余无对应器件 | 4 灯用标准 `gpio-leds`；其余不建 |
| `can@fea50000`（DTS &can0 = OS can0）/ `can@fea70000`（DTS &can2 = OS can1） | 原厂 okay（m0 引脚） | 实板无 CAN 端子/收发器（仅 SoC 引脚），OS 看到的 can0/can1 两个接口均无用 | **板级三路全 disabled**（&can0/&can1/&can2 全关，OS can0/can1 不再出现；原厂 truth 取证不动，见 truth/README） |
| `adc-keys`（back/menu/volume±） | 原厂 4 个 ADC 按键 | 实板只有 MASKROM/Debug 按键，无音量键 | 不建；`adc-keys` 不存在，`saradc` disabled（2026-12-26 副板功能关闭） |
| `wireless-bluetooth` + `uart9` | 原厂 AP6275P 蓝牙（bluetooth-platdata） | 蓝牙属副板功能，主板不配置 | 不建；`wireless-bluetooth`/pinctrl 组不存在，`uart9` disabled |
| `i2c7` ES8388 + `es8388-sound` + `i2s0`/`i2s7` | 原厂模拟声卡（multicodecs-card） | 模拟音频属副板功能，主板不配置 | 不建；i2c7/i2s0/i2s7 disabled，`es8388-sound`/`audio-codec@11`/`pinctrl/headphone` 不存在 |
| `dp0` / Type-C DP Alt-Mode（`mode-switch`/`altmodes`/`port@1`） | 原厂 DP0 okay | 副板 DP 功能；Type-C 仅保留 USB 角色切换 | `dp0`/`dp0_in_vp2`/`route_dp0`/`usbdp_phy0_dp` disabled；DP 属性与端点全部移除 |
| `test-power` | 原厂测试节点（无硬件描述） | 无对应器件 | 不建 |

## 板级事实（全部可追到 `truth/facts.md` 或原厂 DTB）

| 项 | 值 |
|---|---|
| model / compatible | `Rockchip RK3588IE 5.10  Board`（原厂两空格原名）/ `rockchip,rk3588-evb7-lp4-v10`, `rockchip,rk3588` |
| 启动链 | `serial@feb50000`（uart2，ttyS2 1500000n8）；`/chosen` 无 bootargs；fiq-debugger 不存在 |
| 有线 eth0 | GMAC1 `ethernet@fe1c0000`，`rgmii-rxid`，`tx_delay = 0x43`，PHY@1（`eee-broken-1000t`），复位 GPIO3_B7 低有效；GMAC0 `ethernet@fe1b0000` 保持 disabled |
| 有线 eth1 | PCIe `pcie2x1l2`（`fe190000`，域4 bus 0x40-0x4f，复位 GPIO1_B4）上的千兆网卡；原厂 5.10 用私有网卡驱动，vendor 6.1 依赖主线驱动（型号已随整机实机验收通过） |
| PCIe | `fe150000` pcie3x4（复位 nca9555 pin15，3.3V 由 `vcc3v3-pcie30` 供）；`fe170000` pcie2x1l0 = AP6275P 宿主（复位 GPIO3_C6，`pinctrl-0 = <&wifi_poweren_gpio>`（truth fe170000 pinctrl-0 = wifi-poweren-gpio，GPIO1_A5 func0 pull-up），`rockchip,perst-inactive-ms = 1000`；3.3V 由 `wireless-wlan` 的 `WIFI,poweren_gpio`（GPIO1_PA5，rfkill-wlan 驱动）上电，与原厂一致，不自造 regulator/vpcie3v3-supply）；`fe180000` disabled；`fe190000` pcie2x1l2 ok |
| SATA | 三路 `sata@fe210000/fe220000/fe230000` 原厂全 disabled，保持关闭 |
| 存储 | 双 eMMC：`mmc@fe2e0000`（sdhci，bus-width 8，HS400 ES，`mmc-hs400-enhanced-strobe`，底面 1 颗）+ `mmc@fe2d0000`（sdio，bus-width 4，non-removable，`supports-emmc`，`mmc-pwrseq = sdio_pwrseq`，HS400 1.8V + `keep-power-in-suspend`，**无** enhanced-strobe，顶面 1 颗）；TF `mmc@fe2c0000`（bus-width 4，no-sdio/no-mmc） |
| 显示 | 仅主板 HDMI1：`hdmi@fdea0000` ok（enable GPIO1_PC6，pinctrl hdmim1_tx1_cec / hdmim0_tx1_hpd / hdmim2_tx1_scl / hdmim2_tx1_sda，接 hdptxphy_hdmi1）；DP0 `dp@fde50000` **disabled**（Type-C DP Alt-Mode 属副板功能关闭）：`dp0_in_vp2`（`/dp@fde50000/ports/port@0/endpoint@2`）/`usbdp_phy0_dp`（`/phy@fed80000/dp-port`）/`route_dp0` 均 disabled；`usbdp_phy0` 仅 `orientation-switch` + `endpoint@0` ↔ `usbc0_orien_sw`，无 `rockchip,dp-lane-mux`/`sbu1-dc-gpios`/`sbu2-dc-gpios`/`svid`/`endpoint@1`；HDMI0 / eDP0 / hdptxphy0 / hdptxphy1 / hdmiphy@fed60000 全 disabled |
| 面板 LED | 4 颗都在 nca9555（i2c6@0x20）扩展 IO（原厂 `smdtio` 明确 `led1-4` = pin 8/7/4/1）：`sys`(pin 8, heartbeat)、`pwr`(pin 7, default-on/on)、`data`(pin 4, off)、`g4`(pin 1, off) |
| 风扇 | `pwm@fd8b0030`（pwm3，20kHz，`pinctrl-names = "active"` + `pwm3m3_pins` 对应 truth 0x68 GPIO1_A7 func11）+ `pwm-fan`（cooling-levels 0..255，`rockchip,temp-trips` 16℃起转/42℃全速，仓库统一口径） |
| 音频 | 仅主板 HDMI1 声卡：`hdmi1-sound`（`rockchip,hdmi`，`rockchip,card-name = rockchip-hdmi1`，mclk-fs 128，`rockchip,cpu = <&i2s6_8ch>`）+ `i2s@fddf4000`（i2s6_8ch）okay（`aplay -l` 仅 `card0 rockchiphdmi1`）。ES8388 模拟音频（`i2c7@0x11`/`es8388-sound`/`i2s0`/`i2s7`/`hp-det`）属副板/非主板功能，不配置：`i2c7`/`i2s0`/`i2s7` disabled，`es8388-sound`/`audio-codec@11`/`pinctrl/headphone` 不存在（2026-12-26 关闭） |
| 供电 | `vcc5v0-host`（无 GPIO，always-on/boot-on）；`vcc3v3-pcie30`、`vbus5v0-typec` 等按原厂启用事实保留；原厂无 `wifi-wl-reg-on`，AP6275P 3.3V 由 `wireless-wlan` 的 `WIFI,poweren_gpio` 上电 |
| RTC / MCU | HYM8563（i2c6@0x51，wakeup-source）；SMDT MCU STM8S00K3（i2c6@0x62，`smdtmcu,STM8S00K3`）—— 看门狗由 MCU 承担，需用户态喂狗 |
| 蓝牙 / 无线 | WiFi 保留 `wireless-wlan`（`wlan-platdata`，`wifi_chip_type = ap6275p`，`WIFI,host_wake_irq`/`poweren_gpio`，pinctrl-0 仅 `wifi-host-wake-irq`）；**蓝牙属副板功能不配置**：`wireless-bluetooth` 节点与 `pinctrl/wireless-bluetooth` 组不存在、`uart9` disabled（2026-12-26 关闭） |
| 看门狗 | SoC `watchdog@feaf0000` 显式 disabled（原厂即关闭） |
| 加速器 | GPU `arm,mali-bifrost`（kbase，`mali-supply`/`mem-supply` 同轨 vdd_gpu_s0）；NPU `rockchip,rk3588-rknpu` + IOMMU（`rknpu-supply`/`mem-supply` 同轨 vdd_npu_s0）；rkvenc0/1 `venc-supply` + `mem-supply` 同取 DCDC_REG4 `vdd_vdenc_s0`（truth 仅单轨 vdd_vdenc_s0，6.1 双元组 OPP 契约）；VOP `vop-supply = <&vdd_log_s0>`（truth DCDC_REG3，6.1 vop OPP 契约）；**AV1D 板级启用 okay**（truth 节点资源完整 + 6.1 内建 `CONFIG_ROCKCHIP_MPP_AV1DEC=y`、用户要求 AV1 硬解；详见下文 AV1 启用节）；JPEGE（`jpege-ccu` + 4 core）、RGA3（2 core）、RGA2、VEPU 按原厂 okay；AVSD 保持原厂 disabled（6.1 无 AVS+ 驱动） |
| CPU 供电 | truth 仅每簇首核带 supply：`cpu@0`（`cpu-supply`/`mem-supply` = vdd_cpu_lit_s0 0x12）、`cpu@400`（均 vdd_cpu_big0_s0 0x18）、`cpu@600`（均 vdd_cpu_big1_s0 0x1c）；从核不写 supply（与真相/6.1 EVB 一致；6.1 cluster OPP 为双元组，缺 mem-supply 会 -EINVAL） |
| 媒体 / CAN / 休眠 | 原厂 5.10 启用 `jpege-ccu`/`jpege-core@fdba0000..fdbac000`、`rga@fdb60000/7000/8000`、`vepu@fdb50000`，`i2s@fddf0000`（i2s5_8ch）/`i2s@fe470000`（i2s0）/`i2s@fddf8000`（i2s7）disabled；`rockchip-suspend` okay（sleep-mode-config=0x5 = ARMPD\|ARMOFF_DDRPD，wakeup-config=0x100 仅 GPIO）。vendor 6.1 公共层这些节点默认 disabled，板级按原厂打开/关闭。**CAN**：实板无 CAN 端子/收发器，OS 侧 `can0`（`fea50000`，DTS `&can0`）与 `can1`（`fea70000`，DTS `&can2`）均为无用接口，**板级 `&can0/&can1/&can2` 三路全 disabled**（原厂 truth 的 can0/can2 okay 属取证记录，板级覆盖登记偏离） |
| 未用总线 / ADC / 按键 | `i2c@feab0000`（i2c3）、`i2c@fec90000`（i2c7）、`i2c@feca0000`（i2c8）、`serial@fd890000`（uart0）/`@feb40000`（uart1）/`@feb70000`（uart4）/`@feba0000`（uart7）/`@febc0000`（uart9）、`saradc@fec10000` 全部 **disabled**；`adc-keys` 不存在（仅保留 recovery `gpio-keys`） |
| USB | `usbdrd3_0`（dwc3_0，dr_mode=otg）、`usbdrd3_1`（dwc3_1，host）、`usbhost3_0` 均 okay；`usbdp_phy0/1` 与 u3 口 okay，`usbdp_phy0` 仅 `orientation-switch` + `endpoint@0`（DP 部分关闭）；`u2phy0_otg` 保留 `rockchip,typec-vbus-det` |

### Type-C USB 角色切换（PD 保留；DP Alt-Mode 关闭）

原厂 i2c6@0x22 有 FUSB302 Type-C PD 控制器，原厂 Type-C 走 DP Alt-Mode 接 DP0。
按「只适配主板功能、副板功能关闭」对齐 `lyw-fn`（2026-12-26），Type-C 仅保留 USB
角色/方向切换与 PD 声明，DP Alt-Mode 整体关闭：

- 保留：`fusb302@22`（`compatible = "fcs,fusb302"`、reg 0x22、中断 GPIO0_PD3 低有效、
  `vbus-supply = <&vbus5v0_typec>`、`usbc0_int` pinctrl）；`usb-c-connector`（data/power-role dual、
  try-power-role sink、sink/source PDO 原厂值 5V/1A、5V/3A USB_COMM）；端点：fusb302 `port@0` ↔
  `usbdrd_dwc3_0` role-switch（`usbdrd_dwc3_0` `dr_mode="otg"` + `usb-role-switch`）、
  connector `port@0` ↔ `usbdp_phy0` `endpoint@0`（orientation）；`usbdp_phy0` 仅 `orientation-switch` +
  `endpoint@0`；`u2phy0_otg` 保留 `rockchip,typec-vbus-det`（Type-C 无 ID 脚，靠 VBUS 检测）。
- 关闭（节点不存在/disabled）：`usb-c-connector` 的 `mode-switch`、`altmodes/altmode@0`
  （`svid`/`vdo`）、`ports/port@1`；`usbdp_phy0` 的 `rockchip,dp-lane-mux`、`sbu1-dc-gpios`、
  `sbu2-dc-gpios`、`svid`、`port/endpoint@1`；`usbdp_phy0_dp`（`/phy@fed80000/dp-port`）disabled；
  `dp0`（`/dp@fde50000`）disabled、`dp0_in_vp2`（`/dp@fde50000/ports/port@0/endpoint@2`）disabled、
  `route_dp0` disabled。

说明：KC08 规则只拦**属性名赋值** `fcs,* = ...`，不误伤 `fcs,fusb302`；Type-C PD 组 21 条断言 +
「主板范围（副板功能关闭）」组 29 条断言（总数 211 条）。

## 本板特有件

| 件 | 说明 |
|---|---|
| `extras/board-services.sh` | 板级钩子：安装下面 4 个静态件并挂两个 systemd 服务；已在 `official-deviations.toml` 登记为 `pending-verify` |
| `assets/smdt_wdt` + `assets/smdt-wdt.service` | 静态 aarch64 喂狗工具 + 服务（每 10s 喂 SMDT MCU，i2c-6 0x62），避免未喂狗被 MCU 复位 |
| `assets/aiot-3588ied-set-mac.sh` + `assets/aiot-3588ied-fix-macs.service` | 两个有线口按 serial-number + 设备路径派生稳定 `02:` 本地 MAC（主线读不到 MCU 里的出厂 MAC，否则每次启动随机、roceos 按 MAC 认口反复重建） |
| `extensions/aiot-3588ied-roceos.sh` | 自动生成的 roceos 薄壳（`ROCEOS_WIRELESS_KIND="ap6275p"`），实现收敛在 `common/roceos-standard.inc`，不手写装机逻辑 |
| `truth/rk3588-aiot-3588ied-factory.dtb` | 原厂 5.10 板级真值（归档件，仅作硬件事实，不作 6.1 构建基线） |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（身份 / 网络口序 / 无线 / 偏离登记 / 取证状态 / 门禁） |
| `dts/rk3588-aiot-3588ied.dts` | vendor 6.1 板级 DTS（最小覆盖，公共层 include 末尾引入） |
| `extensions/aiot-3588ied-roceos.sh` | **生成物**（`python3 tools/genboard.py` 生成，禁止手改） |
| `config/boards/aiot-3588ied.csc` | **生成物**（同上） |
| `extras/board-services.sh` | 板级服务安装钩子 |
| `assets/` | 钩子安装的 4 个静态件 |
| `truth/README.md` | 取证基线来源、指纹与「为什么跨内核只做硬件事实不做全树审计」 |
| `truth/facts.md` | 原厂 DTB 自动提取的硬件事实表 |
| `docs/README.md` | 本文件 |
| `LEGACY-README.md` | 旧 `linyueweia/lyw-fn` 仓 AIOT-3588IED 的 README 原文（历史留档，路径是旧布局） |
| `tools/boards/aiot-3588ied-parity-check.py` | 本板 DTB 判据（211 条，`--selftest` 正例全绿 + 每条负例有效） |

## 判据与门禁

- 板级判据：`python3 tools/boards/aiot-3588ied-parity-check.py <dtb>` / `--selftest`
- 契约与骨架：`python3 tools/framework-lint.py`、`python3 tools/contract-gate.py aiot-3588ied`
- 6.1 静态契约：`python3 tools/kernel-contract-check.py boards/aiot-3588ied/dts/rk3588-aiot-3588ied.dts --board aiot-3588ied`
- 一键：`python3 tools/adapt-board.py aiot-3588ied --with-dtb --full`、`bash tools/verify-all.sh`
- 现有偏离仅 1 条：`aiot-extras-board-services`（`pending-verify`），其余 0 偏离；
  未新增 overlay / kernel patch / 私有扩展。

## 2026-12-25 iNextOS（vendor 6.1）全量启动日志核对与修复

用户提供 iNextOS 26.2.1（6.1.115-vendor-rk35xx）实机 journal/dmesg 全量错误日志（618 行）。
按本仓标准逐条落到「DTS 事实/契约缺陷」或「内核/固件/rootfs 固定噪音」，**只改前者**：

### 已修（DTS 层，全部有 truth 属性 + 6.1 驱动源码依据，并加判据锁死）

| 日志错误（去重） | 根因（源码实证） | 修复（符 truth） |
|---|---|---|
| `rockchip-pwm fd8b0030.pwm: No active pinctrl state` ×4 | 6.1 `pwm-rockchip.c` 只查 `"active"` pinctrl 状态；板级写 `"default"` | `&pwm3 pinctrl-names = "active"`（组仍 truth 0x68 `pwm3m3_pins`，GPIO1_A7 func11） |
| `rockchip-vop2 ... _opp_set_regulators: no regulator (vop) found` / `failed to set opp config/init opp info` ×4 | 基类 `vop_opp_table`（单 supply `vop`）需 `vop-supply` | `&vop vop-supply = <&vdd_log_s0>`（truth DCDC_REG3 真实电源轨；对齐 EVB） |
| `mpp_rkvenc2 ... Looking up venc-supply failed` / `no regulator (venc) found: -19` / `_opp_set_regulators -ENODEV` / `failed to init_opp_table` / `failed to add venc devfreq`（rkvenc0+1） | 基类 `venc_opp_table` 每档双元组 → 需 `venc-supply` + `mem-supply`（`rockchip_opp_set_config`: 有 `mem-supply` 才配第 2 路） | `&rkvenc0/&rkvenc1` 补 `venc-supply` + `mem-supply`（truth 仅单物理轨 DCDC_REG4 `vdd_vdenc_s0`；6.1 rk806-single 同节点双 label `vdd_vdenc_s0`/`vdd_vdenc_mem_s0`） |
| `cpu cpu0: opp_parse_supplies: Invalid number of elements in opp-microvolt (6) with supplies (1)` / `Failed to add OPP -22` / `OPP table can't be empty` | cluster OPP 每档 2×3 元组需 2 supply；板级只配 cpu-supply | 按 truth 仅每簇首核写 `cpu-supply` + `mem-supply`（`cpu@0` 同 vdd_cpu_lit_s0、`cpu@400` 同 vdd_cpu_big0_s0、`cpu@600` 同 vdd_cpu_big1_s0），其余从核不写 supply（同前） |
| `pin gpio4-20 already requested by febc0000.serial; cannot claim for wireless-bluetooth` / `could not request pin 148 ... group uart9m0-rtsn` / `rfkill_bt ... Error applying setting -22` | `&uart9` pinctrl-0 错含 `uart9m0_rtsn`，与 `wireless-bluetooth` 抢 GPIO4_C4；truth serial@febc0000 仅 xfer+ctsn | `&uart9 pinctrl-0 = <&uart9m0_xfer &uart9m0_ctsn>`；`wireless-bluetooth` 保留 rtsn（truth 0x1d5）；同时按 truth 把 `wifi_poweren_gpio` 从 `wireless-wlan` 移到 `pcie2x1l0 pinctrl-0`（truth fe170000 pinctrl-0=0x1ac），wlan pinctrl-0 仅 `wifi_host_wake_irq`（truth 0x1da） |
| 属性漂移（非本次报错但同源核对）：`&sdio` 缺 `keep-power-in-suspend`、多 `mmc-hs400-enhanced-strobe` | truth `mmc@fe2d0000` 有 keep-power-in-suspend、无 enhanced-strobe（该属性属 `mmc@fe2e0000`） | `&sdio` 按 truth 补齐/删除，判据加负例锁死 |

判据由 185 条增至 **204 条**（新增 CPU/OPP 供电组 10 条、pcie2x1l0 pinctrl、wlan pinctrl 唯一、蓝牙 rtsn、uart9 pinctrl 精确列表、sdio keep-power + 禁 enhanced-strobe、pwm3 active+组、vop/venc supply；`--selftest` 204/204 负例有效）。第二轮再增至 **210 条**（三路 PCIe compatible 正向+禁 `snps,dw-pcie` 6 条，见下节）。

### 已核对为内核/固件/发行层固定噪音（非 DTS 缺陷，按真值不造属性）

| 日志（去重） | 归类与源码依据 |
|---|---|
| `dw-pcie fe150000/fe170000/fe190000: invalid resource / Failed to initialize host` + `probe failed -22` ×多次 | 首轮判为通用 `snps,dw-pcie` 驱动先匹配试探失败、随后 `rk-pcie` 接手；**第二轮已定位可消除**：直接在三路启用节点覆写 `compatible = "rockchip,rk3588-pcie"` 只留 rk-pcie（见下节），不再作为不可修噪音保留 |
| `rk-pcie ... invalid prsnt-gpios property` / `Looking up vpcie3v3-supply ... failed` / `fe150000: can't get current limit.` | `pcie-dw-rockchip.c` 中对可选属性 `dev_info` / `regulator_get_optional` 无则提示；`can't get current limit` 是 `vcc3v3_pcie30` 固定 regulator 无电流上限的 `dev_warn`；truth 三个节点本就无 prsnt-gpios / 仅 fe150000 有 vpcie3v3-supply，不补假属性 |
| `rk806 spi2.0: no sleep-setting state / no reset-setting pinctrl state / no dvs-setting pinctrl state`、`shutdown-sequence missing! / vb-shutdown-sequence missing! / dvs-suspend-control-by missing!` | 6.1 `rk806-core.c` 对可选 pinctrl 态/可选序列属性的 `dev_err/dev_info`；truth rk806 仅 `default`+`pmic-power-off` 两态（0x142-0x146），6.1 官方 `rk3588-rk806-single.dtsi` 亦无这些态/属性，不造假态 |
| `mpp_rkvdec2 fdc38100/fdc48100: shared_niu_a/h is not found!` + `rkvdec2_init:1198/1201: No niu aclk/hclk reset resource define` | 6.1 `mpp_rkvdec2.c` 的 `mpp_err` 提示（非 return）；基类 rkvdec reset-names 为 video_a/h/core，无 shared_niu，官方 EVB 同 |
| `rk_gmac-dwmac fe1c0000: Can not read property: rx_delay.` / `set rx_delay to 0xffffffff` / `cannot get clock mac_clk_rx/mac_clk_tx/clk_mac_speed` / `IRQ eth_lpi not found` / `supply phy not found, using dummy regulator` | 6.1 `dwmac-rk.c` 对 `rx_delay`、RK3588 未提供的 3 个时钟、可选 `eth_lpi` IRQ 与 `phy` supply 的固定 `dev_err`；truth/基类 gmac1 仅 `tx_delay=0x43` 与 5 个 clocks（无 rx_delay/mac_clk_rx/tx/clk_mac_speed），不造属性/时钟 |
| `mali fb000000.gpu: rockchip_pvtpll_set_volt_sel: error cfg clk_id=5 voltsel (-1)`；`RKNPU ... clk_id=6 voltsel (-1)` | `rockchip_opp_select.c` 调 SIP SMC `pvtpll_config`，返回 `res.a0=-1` 来自 ATF/固件侧不支持该 clk_id 的电压选择，非 DTS |
| `RKNPU fdab0000.npu: can't request region for resource [mem 0xfdab0000-...]` ×3 | `rknpu_drv.c:1359-1367`：`devm_ioremap_resource` 返回 `-EBUSY` 后回退 `devm_ioremap`，驱动非致命；来源为平台资源占用，非 DTS |
| `debugfs: Directory 'fb000000.gpu-mali' with parent 'vdd_gpu_s0' already present!`、`fdab0000.npu-rknpu` 同理、`vdd_gpu_s0/vdd_npu_s0: Failed to create debugfs directory` | **第二轮更正根因**：`regulator/core.c:1926` 按 `"<dev>-<supply>"` 建 debugfs 目录；vendor 的 GPU/NPU 驱动自身与 OPP core 各自 `regulator_get` 一次同名 supply（kbase+`dev_pm_opp_set_regulators`；`rknpu_drv.c:1323`+`rknpu_devfreq.c:642`），第二次同名目录触发告警；非 DTS、非故障 |
| `rockchip-thermal fec00000.tsadc: Missing rockchip,grf property` | `rockchip_thermal.c` 对可选 `rockchip,grf` 的 `dev_warn`；truth tsadc 与 6.1 基类均无该属性 |
| `phy ... Looking up vbus-supply/phy-supply failed`、`pca953x 6-0020: supply vcc not found, using dummy regulator`、`dwhdmi ... avdd-0v9/avdd-1v8-supply failed`、`dwmmc fe2d0000 ... vmmc/vqmmc-supply failed`、`rockchip-pm-domain ... Looking up <pdu>-supply failed`（10+ 路） | 内核 `devm_regulator_get(_optional)` 对节点未声明 supply 的提示，驱动回退 dummy/可选（不阻断）；truth 这些节点本就未声明对应 supply 属性（5.10 未接），按"不造硬件事实"不补假供电映射；需实机功能验证时再按原理图补证 |
| `arm-scmi firmware:scmi: Failed. SCMI protocol 17 not active.` | 固件 SCMI 协议表不含 protocol 17（Sensor），平台固件固定提示 |
| `rockchip_canfd fea50000.can can0 / fea70000.can can2: bit-timing not yet defined` | CAN netdev 运行期未配 bitrate（`ip link set canX type can bitrate`）的提示，非 DTS；实板无 CAN 端子/收发器，**DTS 三路全 disabled（OS can0=fea50000、OS can1=fea70000 两块均关闭）**，重建 DTB 后这两行均应消失（待重刷确认） |
| `[drm] failed to init overlay plane Cluster0..3-win1`、`vop2_bind vp0/vp3 assign plane mask [0x0] primary plane INVALID[-1]`、`display-subsystem: failed to parse loader memory` / `Cannot find any crtc or sizes` | vop2 对未启用 vp（vp0/vp3）/无 logo reserved-memory 的 `DRM_WARN/INFO`，非故障；`route_dp0`+`route_hdmi1` 已建 crtc |
| `[dhd] config_bcm43752a2_pcie_ag.txt Open failed`、`wl_is_fils_supported err -19/-22`、`WLC_GET_ASSOCLIST error -19`、`dhd_ioctl_entry_local invalid parameter`、`eth0: Failed to get driver`、`iw ... set power_save off failed` | bcmdhd 驱动加载了但 rootfs 缺 AP6275P 配置/固件片段、且 AP 未连接；属 **rootfs 固件/用户态**，非板级 DTS；2026-12-25 实机验收通过（`verified=true`） |
| `systemd-udevd` alsa/setfont、`BPF LSM`、`blkmapd/rpc.idmapd`、`minidlnad`、`roceos.log can0/can1 加入 br-lan1 失败`、`policy block SNI` 等 | 发行版/rootfs 服务日志（本板无 CAN 端子、无 br-lan1 对应接口）；非 DTS |
| `efi: UEFI not found` / `DMI not present` / `iommu strict mode` / `lkdtm` / `mpp_service ... author` | 内核启动 info |

> **诚实结论**：DTS 层可修的 6 类错误已全部按 truth + 6.1 源码修复并加判据（185→204 条）；
> 其余条目按驱动源码逐条核对为内核/固件/rootfs 固定噪音，不造 truth 外属性。修复后镜像需重新
> 构建并**重刷实机**抓 journal 确认上述 6 类不再出现；未重刷验证前不得宣称"启动日志全零/百分百启动"。
> **续**：2026-12-25 第二轮已重刷首轮 DTB（`03651b43…`）实证上述 6 类全部消失，并再修 `dw-pcie` 一类，见下节。

## 2026-12-25 第二轮 iNextOS（vendor 6.1）实机日志复核

用户重刷首轮构建 DTB（sha256 `03651b43…`，与 `25dbf8d` 真编译产物逐字节一致）后给出最新
`journalctl -b -p err` 日志（92 行文本 / **81 err / 430 warning**，iNextOS-8USN，6.1.115-vendor-rk35xx，
本次启动 12:33:31；本轮文件只含 err 级，不含全量 dmesg warning）。

### 首轮 6 类修复实机实证

首轮 6 类 DTS 修复的日志全部从新 err 中消失：
`pwm3 ... No active pinctrl state`、`vop ... no regulator (vop)` / `failed to set opp config`、
`rkvenc ... no regulator (venc)` / `failed to add venc devfreq`、`cpu cpu0 ... opp-microvolt (6) ... -22` /
`OPP table can't be empty`、`pin gpio4-20 already requested by febc0000.serial` / `rfkill_bt ... -22`、
以及 sdio 属性相关项；首轮修复方向已被实机日志确认。

### 本轮 DTS 修复：PCIe compatible 只留 `rockchip,rk3588-pcie`（消除 dw-pcie 双驱动试探）

| 日志错误（新 err） | 根因（6.1 vendor 源码） | 修复 |
|---|---|---|
| `dw-pcie fe150000/fe170000/fe190000.pcie: invalid resource`、`Failed to initialize host`（6 行；首轮 dmesg 还有 `probe ... failed with error -22`） | 基类 compat 是 `"rockchip,rk3588-pcie", "snps,dw-pcie"`；vendor 6.1 内建通用平台驱动 `pcie-designware-plat.c`（`builtin_platform_driver`，驱动名 `dw-pcie`）只 match `"snps,dw-pcie"`，其 `dw_pcie_host_init()` 按 reg-names `"dbi"`/`"config"` 取资源；RK3588 基类 3 段 reg-names 是 `"pcie-apb","pcie-dbi","config"` → 取 `"dbi"` 得 NULL → `devm_pci_remap_cfg_resource` 打 `invalid resource` 返回 `-EINVAL` → `Failed to initialize host`；随后 `pcie-dw-rockchip.c`（`rk-pcie`，match `rockchip,rk3588-pcie`，取 `pcie-dbi/pcie-apb`）才正常绑定 | `&pcie3x4`/`&pcie2x1l0`/`&pcie2x1l2` 覆写 `compatible = "rockchip,rk3588-pcie";`（去掉 fallback `snps,dw-pcie`），让 rk-pcie 唯一匹配；rk-pcie 驱动表/资源名/功能均不依赖该 fallback。`compatible` 属内核驱动契约、不属原厂硬件事实（`docs/框架标准.md §0.1`）；truth 双串仅作取证对照 |

判据新增 6 条（三路各 `r_str_any rockchip,rk3588-pcie` + `r_str_none snps,dw-pcie`），总数 204 → **210 条**，
`--selftest` **210/210** 负例有效（含“三路 compatible 带回 `snps,dw-pcie`”专项变体）；
`docs/DTS节点适配通用标准.md` §2 的 PCIe 行同步该规则。

### 本轮剩余日志逐条归类（内核/ATF/rootfs/固件固定噪音；不改 DTS、不造 truth 外属性）

| 新日志条目（去重） | 归类与源码依据 |
|---|---|
| `rk806 spi2.0: no sleep-setting state / no reset-setting pinctrl state / no dvs-setting pinctrl state` | `rk806-core.c:637-655` 对可选 pinctrl 态 `"pmic-sleep"/"pmic-reset"/"pmic-dvs"` 的 `dev_err`（`sleep`/`dvs` 驱动只 lookup 未使用；`reset` 仅关机路径按需 select）；truth rk806 仅 `default`+`pmic-power-off`（0x142-0x146），6.1 官方 `rk3588-rk806-single.dtsi` 亦不定义这三态；不造 PMIC 状态 |
| `rk_gmac-dwmac fe1c0000: Can not read property: rx_delay.` / `set rx_delay to 0xffffffff` / `cannot get clock mac_clk_rx/mac_clk_tx/clk_mac_speed` | `dwmac-rk.c:2788-2797` 无条件解析 `rx_delay`，缺则置 -1；本板 `phy-mode="rgmii-rxid"` 走 `set_to_rgmii(tx_delay, -1)` 忽略 rx_delay（2917/2928），功能无影响；truth 无 `rx_delay`、官方 EVB 同注释；这 3 个时钟在 RK3588 CRU 不存在（仅 CLK_GMAC_125M/50M 等），`rk_gmac_clk_init` 缺失只 `dev_err` 继续 |
| `arm-scmi firmware:scmi: Failed. SCMI protocol 17 not active.` | 固件 SCMI 协议表不含 protocol 17（Sensor）；ATF/SCMI 固件固定提示 |
| `mpp_rkvdec2 fdc38100/fdc48100.rkvdec-core: shared_niu_a/h is not found!` + `rkvdec2_init:1198/1201: No niu aclk/hclk reset resource define` | `mpp_common.c:642-672` 找不到 `niu_a/niu_h` 再找 `shared_niu_*`，都无则 `dev_err` 返回 NULL；`mpp_rkvdec2.c:1196-1201` 仅 `mpp_err` 不退出；truth 与 6.1 基类 rkvdec reset-names 均只有 `video_a/video_h/video_core/...`，无 niu 资源 |
| `rockchip-vop2 fdd90000.vop: Supported VOP aclk dvfs, normal mode:500000000, reset mode:0, advanced mode:750000000` | **首轮修复后的正常信息**：`rockchip_drm_vop2.c:15095` 用 `dev_err` 打印（vendor 级别用错），仅当 `vop-supply`/OPP 成功建立才出现，不是故障 |
| `debugfs: Directory 'fb000000.gpu-mali' with parent 'vdd_gpu_s0' already present!`、`'fdab0000.npu-rknpu' with parent 'vdd_npu_s0' already present!` | `drivers/regulator/core.c:1926` `create_regulator()` 按 `"<dev>-<supply>"` 建 debugfs 目录；GPU/NPU 驱动自身与 OPP core 各取一次同名 supply 句柄（kbase+`dev_pm_opp_set_regulators`；`rknpu_drv.c:1323`+`rknpu_devfreq.c:642`），第二次同名目录触发 debugfs 告警；非致命、与 DTS 无关 |
| `mali fb000000.gpu/cpu cpu0/cpu cpu4/cpu cpu6/RKNPU ... rockchip_pvtpll_set_volt_sel: error cfg clk_id=5/0/2/3/6 voltsel (-1)` | `rockchip_opp_select.c:2062-2084` 向 ATF 发 SIP SMC `PVTPLL_VOLT_SEL`（`pvtpll_clk_id` 取节点首 clock id：0/2/3=CPU 簇、5=GPU、6=NPU），`res.a0=-1` 为 ATF 固件侧返回错误；无 DTS 开关可关，base OPP 表的 `rockchip,pvtm-pvtpll` 也不应删改；属 ATF 固件层 |
| `RKNPU fdab0000.npu: can't request region for resource [mem 0xfdab0000/0xfdac0000/0xfdad0000-...]` ×3 | 硬件地址窗重叠：`rknpu_mmu` 的 IOMMU 寄存器 `iommu@fdab9000/fdaca000/fdada000` 落在 NPU core0/1/2 各自 64KB 窗口 `fdab0000/fdac0000/fdad0000` 内且先被 `rockchip-iommu` 用 `devm_request_mem_region` 占用；`rknpu_drv.c:1359-1375` 对 `-EBUSY` 明确回退 `devm_ioremap` 继续 probe，属设计内兼容 |
| `mpp[pid]: mpp_platform: client 4 / client 12 driver is not ready!`（多次） | 用户态 libmpp `osal/mpp_platform.c:130-160` 比对自身 RK3588 `vcodec_type` 与内核上报位：client 4=`VPU_CLIENT_AV1DEC`、client 12=`VPU_CLIENT_AVSPLUS_DEC`（`osal/inc/mpp_dev_defs.h:14-32`）；truth 本板 `av1d@fdc70000` 与 `avsd-plus@fdb51000` 均 `disabled`，内核不上报这两位；按 truth 保持 disabled，属用户态期望与板级硬件事实差异，非 DTS 缺陷 |
| `rockchip_canfd fea50000.can can0 / fea70000.can can1: bit-timing not yet defined` | CAN netdev 被 rootfs（roceos 尝试并入网桥）`ip link set up` 但未配 bitrate 的运行期提示；实板无 CAN 端子/收发器，现 DTS 三路全 disabled（OS can0=fea50000、can1=fea70000 均关闭），重建 DTB 后这两行均应消失（待重刷确认） |
| `systemd-udevd 90-alsa-restore.rules GOTO ... has no matching label`、`systemd-tmpfiles /var/log/journal`、`blkmapd rpc_pipefs`、`[dhd] STATIC-MSG... / _dhd_module_init` | 发行版 udev 规则/系统服务与 bcmdhd 模块启动 printk，非 DTS |

> **诚实结论（第二轮）**：首轮 6 类修复已在实机日志确认消失；本轮把最后一类 DTS 可修项（`dw-pcie` 双驱动试探 6 行）
> 按 6.1 驱动契约修掉并加判据（210 条）。其余条目已按源码逐条归入内核/ATF/rootfs/固件固定噪音，未造 truth 外属性。
> 新 DTB（本地真编译 sha256 `5aa7a7c0…`）仍需**重刷实机**抓 `journalctl -b -p err` 确认 `dw-pcie` 6 行消失，并核查 PCIe 设备（0004:41/0002:21）枚举正常；
> 重刷验证前不得宣称"启动日志零错误/百分百启动"。
> **续**：2026-12-25 第三轮已重刷该 DTB（sha256 `5aa7a7c0…`）实机确认 `dw-pcie` 6 行消失，见下节。

## 2026-12-25 第三轮 iNextOS（vendor 6.1）实机日志复核：第二轮 DTB 实机确认

用户重刷第二轮构建 DTB（sha256 `5aa7a7c0…`，与本仓 `f33fa22` 真编译件逐字节一致）后给出最新
`journalctl -b -p err` 日志（86 行文本 / **75 err / 415 warning**，失败服务：无，iNextOS-8USN，
6.1.115-vendor-rk35xx，12:55:35 启动，12:55:48 已进用户态，该文件只含 err 级）。

- **第二轮 PCIe 修复实机确认**：与第二轮日志逐行比对（去时间戳/PID 后 diff），
  `dw-pcie fe150000/fe170000/fe190000: invalid resource / Failed to initialize host` 6 行全部消失；
  **无任何新增错误类别**，err 81 → 75 正好只差这 6 行；其余差异只是 PID 与进程数
  （本轮 14 个进程 28 行 `mpp_platform`，上轮 15 个进程 30 行）。
- **首轮 6 类修复继续为零**：pwm3 active / vop-supply / rkvenc supply / CPU mem-supply /
  uart9+rfkill 引脚冲突 / sdio 相关 err 均未再出现。

### 本轮 75 行 err 逐类归类（12 类，0 条未归类；全部为已登记固定噪音，不改 DTS）

| 行数 | 日志（去重） | 归类与源码/真值依据（同第二轮） |
|---:|---|---|
| 3 | `rk806 spi2.0: no sleep-setting state / no reset-setting pinctrl state / no dvs-setting pinctrl state` | `rk806-core.c:637-655` 对可选 pinctrl 态 `pmic-sleep/pmic-reset/pmic-dvs` 的 `dev_err`；truth 与 6.1 官方 `rk3588-rk806-single.dtsi` 均只绑定 `default`+`pmic-power-off`，vendor 6.1 全树 `arch/arm64/boot/dts/rockchip/` 搜 `pmic-sleep/pmic-reset/pmic-dvs` **0 个板绑定**（所有 RK3588 官方板同报）；`sleep/dvs` 状态驱动只 lookup 未使用，`reset` 仅重启路径可选 select，按真值不造状态（truth 的 dvs*_slp/rst 组未被 5.10 真值绑定，强行绑会改重启时序） |
| 5 | `rk_gmac-dwmac fe1c0000: Can not read property: rx_delay.` / `set rx_delay to 0xffffffff` / `cannot get clock mac_clk_rx/mac_clk_tx/clk_mac_speed` | `dwmac-rk.c:2788-2797` 无条件读 `rx_delay`；本板 `phy-mode = "rgmii-rxid"` 实际忽略该值；RK3588 CRU 无那 3 个时钟；truth 仅 `tx_delay = 0x43`；vendor 6.1 全树 `rx_delay` **0 个 RK3588 板属性**（官方板同报），补值即造真值外时序 |
| 1 | `arm-scmi firmware:scmi: Failed. SCMI protocol 17 not active.` | 固件 SCMI 协议表不含 Sensor 17，ATF/固件侧 |
| 8 | `mpp_rkvdec2 fdc38100/fdc48100: shared_niu_a/h is not found!` + `rkvdec2_init:1198/1201: No niu aclk/hclk reset resource define`（2 核 ×4） | `mpp_common.c:642-672` / `mpp_rkvdec2.c:1196-1201` 可选 niu reset 仅 `mpp_err` 不退出；truth 与 6.1 基类 reset-names 无 niu 资源 |
| 1 | `rockchip-vop2 fdd90000.vop: Supported VOP aclk dvfs, normal mode:500000000...` | `rockchip_drm_vop2.c:15095` 用 `dev_err` 打印的正常 DVFS 信息（首轮修好 `vop-supply` 后才出现） |
| 4 | `debugfs: Directory 'fb000000.gpu-mali'/'fdab0000.npu-rknpu' with parent 'vdd_gpu_s0'/'vdd_npu_s0' already present!` 各 ×2 | `regulator/core.c:1926` 按 `<dev>-<supply>` 建目录；GPU/NPU 驱动自身与 OPP core 各 `regulator_get` 一次同名 supply；非故障 |
| 5 | `mali`/`cpu cpu0`/`cpu cpu4`/`cpu cpu6`/`RKNPU`: `rockchip_pvtpll_set_volt_sel: error cfg clk_id=5/0/2/3/6 voltsel (-1)` | `rockchip_opp_select.c:2062-2084` 调 ATF SIP SMC，`res.a0 = -1` 为固件返回；无 DTS 开关 |
| 3 | `RKNPU fdab0000.npu: can't request region for resource [mem 0xfdab0000/0xfdac0000/0xfdad0000-...]` | IOMMU 寄存器落在 NPU core 窗口内先占用 → `-EBUSY`，`rknpu_drv.c:1359-1375` 按设计回退 `devm_ioremap` |
| 11 | `[dhd] _dhd_module_init: in Dongle Host Driver ...`（含 1 行续行）+ 9 行 `STATIC-MSG` `dhd_wlan_mem_prealloc` | bcmdhd 模块初始化 printk（err 级），非 DTS |
| 4 | `systemd-udevd` `90-alsa-restore.rules:18/22 GOTO` ×2、`systemd-tmpfiles` `/var/log/journal`、`blkmapd` `rpc_pipefs` | rootfs/发行版服务日志 |
| 28 | `mpp[pid]: mpp_platform: client 4 / client 12 driver is not ready!`（14 进程 ×2） | 用户态 libmpp 期望 `VPU_CLIENT_AV1DEC(4)`/`VPU_CLIENT_AVSPLUS_DEC(12)`；**已处理**：`av1d` 按用户要求板级启用并实机验收通过，client 4 的 14 行随 AV1 DTB 消失（75 → 约 61 err）；`avsd-plus` 因 6.1 MPP 无 AVS+ 驱动保持 disabled，client 12 的 14 行仍为固定噪音 |
| 2 | `rockchip_canfd fea50000.can can0 / fea70000.can can1: bit-timing not yet defined` | rootfs 拉起 CAN 未配 bitrate 的运行期提示；`fea70000` 即 truth `can2`（无 CAN alias 时内核按 probe 顺排显示为 `can1`）；**后续处理**：实板无 CAN 端子/收发器，OS 侧 can0（fea50000）与 can1（fea70000）均已板级关闭（DTS &can0/&can1/&can2 三路全 disabled）；重建 DTB 后这两行均应消失（待重刷确认） |
| **75** | **合计** | **未归类 0 条；DTS 可修项 0 条** |

> **实机验收结论（第四轮，2026-12-25）**：第二轮 DTB（`5aa7a7c0…`）实机复核两轮修复项清零（75 行全为固定噪音）；
> 随后按用户要求启用 AV1，新 DTB（`b42aef07…`）重刷后用户确认“完美了，实机验收完毕”——四轮改动全部上板通过，
> 剩余 err 均为已登记非 DTS 固定噪音（约 61 行，主要为 libmpp client 12、rk806 可选态、gmac 提示、ATF/firmware 返回与 rootfs 服务），
> **无剩余 DTS 可修项**；`[wireless].verified = true`，整机验收完成。日志仍含上述内核/ATF/rootfs 噪音，不称“日志字面零 err”。

### 可修性复核：只改 aiot 板级 DTS 能否再消行（结论：不能，本轮 DTS 零改动）

针对剩余 75 行逐类检查“是否存在只影响本板的 DTS 合法改动能消掉”，结论均否：

| 候选 | 板级硬改后的效果 | 为什么不做（真值/官方契约/行为） |
|---|---|---|
| 给 rk806 补 `pmic-sleep`/`pmic-reset`/`pmic-dvs` 三态（可消 3 行） | 用 truth 里未引用的 `rk806_dvs*_slp/rst` 组拼状态 | 6.1 官方 `rk3588-rk806-single.dtsi`、6.18/主线、所有 RK3588 原厂真值（AIoT、ZYSJ、AI733 等）都只有 `default`+`pmic-power-off`；truth 组组合语义无依据，且 `pmic-reset` 会在 reboot 时真切引脚、改重启时序（未实机验证） |
| 给 rkvdec0/1 补 `niu_a`/`niu_h` reset（可消 8 行） | 把 CRU 里存在的 `SRST_A/H_RKVDECx_BIU` 加进 `reset-names` | 6.1 官方基类与 6.18 树、原厂 truth 都只列 `video_a/video_h/video_core/video_cabac/video_hevc_cabac`；补上会让驱动复位流程新增 BIU 复位动作，属未验证行为变更 |
| 给 gmac1 补 `rx_delay`（最多消 2 行，3 个时钟仍无解） | 编一个延迟值 | vendor 6.1 全 RK3588 官方板 `rx_delay` 0 命中、truth 无该属性，本板 `rgmii-rxid` 实际忽略；补值即造假时序 |
| 打开 `av1d@fdc70000` + `avsd-plus@fdb51000`（最多消 28 行） | 让用户态 libmpp 看到 client 4/12 | `av1d` 已按用户明确要求启用（见下节 AV1 启用节：SoC 块完整 + 6.1 `mpp_av1dec` 内建）；`avsd-plus` 仍不启用：vendor 6.1 MPP 无 AVS+ 驱动物（`mpp_service` 未注册 `MPP_DEVICE_AVSPLUS_DEC`），开了也无驱动绑定 |
| 其余 8 类（debugfs 同名、ATF `pvtpll` -1、RKNPU EBUSY 回退、vop2 `dev_err`、SCMI 17、dhd printk、systemd/udev/tmpfiles、gmac 3 时钟） | 无板级开关 | 由驱动调试注册/ATF 固件/rootfs 用户态触发，DTS 无法表达；原 CAN bit-timing 2 行（OS can0=fea50000、can1=fea70000）已通过板级三路全禁用消除 |

> 除上述 AV1 启用外，其余项均不改；本轮 DTS 仅改 `boards/aiot-3588ied/dts/` 的 `&av1d`，其余 7 块板零影响。

### 2026-12-25 AV1 解码器板级启用（用户要求；仅本板 DTB）

- **为什么原厂是 disabled**：truth 的 `av1d@fdc70000` 节点资源齐全（reg `vcd/cache/afbc`、3 中断、ACLK/PCLK_AV1、
  2 reset、`rockchip,srv`、taskqueue-node 11、`power-domains = RK3588_PD_AV1`、`iommus = <&av1d_mmu>`），
  且 `iommu@fdca0000`（av1d_mmu，compatible `rockchip,iommu-av1`）在 truth 就是 `okay`；`status = "disabled"`
  是原厂 5.10 产品配置 / SoC 基类默认（vendor 6.1 `rk3588s.dtsi` 与官方所有 RK3588 板也都默认 disabled），
  **不是硬件不存在**。
- **6.1 能不能开**：vendor 6.1 `drivers/video/rockchip/mpp/mpp_av1dec.c` 匹配 `"rockchip,av1-decoder"`，
  Armbian `linux-rk35xx-vendor.config` 与 vendor `rockchip_linux_defconfig` 均 `CONFIG_ROCKCHIP_MPP_AV1DEC=y`
  （`mpp_service.c` 注册 `MPP_DEVICE_AV1DEC = 4`），所以只要板级 `&av1d status = "okay"` 就会 probe 并把
  client 4 上报给 libmpp。
- **改动**：`&av1d { status = "okay"; };`（`&av1d_mmu` 原已 okay）；判据改为断言 `/av1d@fdc70000` okay，
  仍 210 条；各板 DTS 独立编译，只影响本板 DTB。
- **实机结果（2026-12-25 第四轮）**：本 DTB（sha256 `b42aef07…`）重刷上板后，14 个用户态进程的
  `mpp_platform: client 4 driver is not ready!` 消失（75 → 约 61 err），`client 12`（`VPU_CLIENT_AVSPLUS_DEC`）
  因 6.1 MPP 无 AVS+ 驱动保留为固定噪音；用户确认“完美了，实机验收完毕”，AV1 启用与整机验收通过。

### 2026-12-25 CAN0/CAN1（OS 接口）关闭

- **动因**：用户确认实机网页/`ip -br link` 里就是 `can0`（`fea50000.can`）与 `can1`（`fea70000.can`）两个接口，均无用处，要求关闭；
  实板照片核对无 CAN 端子/收发器，只有 SoC 引脚。
- **命名对应（避免混淆）**：DTS 源码标签 `&can0`=`fea50000`（OS 注册为 `can0`）、`&can1`=`fea60000`（原厂已 disabled，不注册）、
  `&can2`=`fea70000`（OS 在前者关闭后顺排注册为 `can1`）；dts 里没有 can aliases。
- **改动**：`&can0`、`&can2` 由 `okay` 改 `disabled`（`&can1` 原已 disabled），DTS 三路全关 → OS 侧 `can0`/`can1` 均不再出现；
  判据“媒体CAN休眠”组 3 条断言 `/can@fea50000`、`/can@fea60000`、`/can@fea70000` 全 disabled（总数仍 210 条）。
- **与 truth 的关系**：原厂 5.10 取证原件里 `can@fea50000`/`can@fea70000` 是 `okay`（原厂固件启用记录）；
  truth 目录的 DTB/DTS/SHA256SUMS 是取证原件，**不修改**（改了就不再是“逐字节原厂原件”）；板级覆盖为 disabled 属正常
  “真值取证 vs 板级配置”差异，已登记在 `truth/README.md`“板级覆盖”与本节。
- **预期日志**：重建 DTB 后 `rockchip_canfd fea50000.can can0 / fea70000.can can1: bit-timing not yet defined` 2 行应消失（待重刷确认）。

## 2026-12-26 主板范围对齐 lyw-fn：关闭副板功能（仅主板适配）

用户指令：“跟飞牛系统一样，只要适配主板的功能就可以了，副板的功能不需要适配了，关闭副板的功能。”
本板原 lyw-os DTS 的蓝牙、ES8388 模拟音频、Type-C DP Alt-Mode、adc-keys 与未用总线全部按 `lyw-fn`
最终主板范围裁剪关闭；仅保留主板功能，其余板（以及公共层）零改动。

### DTS 裁剪（仅 `boards/aiot-3588ied/dts/rk3588-aiot-3588ied.dts`）

| 类别 | 关闭内容（DTS 结果） |
|---|---|
| 蓝牙（副板功能） | 删除根节点 `wireless-bluetooth`、`pinctrl/wireless-bluetooth` 4 个引脚组；`&uart9` 由 okay → **disabled**（不再有蓝牙串口/引脚占用；WIFI 的 `wireless-wlan` 完整保留） |
| ES8388 模拟音频（副板功能） | 删除根节点 `es8388-sound`（含 `play-pause-key`）与 `pinctrl/headphone/hp-det`；`&i2c7`（fec90000）删除 `audio-codec@11` 并改 **disabled**；`&i2s0_8ch`、`&i2s7_8ch` 改 **disabled**；保留 `hdmi1-sound` + `i2s6_8ch` |
| Type-C DP Alt-Mode（副板功能） | `&dp0` 删除 `svid` 并改 **disabled**；`&dp0_in_vp2`、`&route_dp0`（删 `connect`）、`&usbdp_phy0_dp` 改 **disabled**；`&usbdp_phy0` 删除 `rockchip,dp-lane-mux`/`sbu1-dc-gpios`/`sbu2-dc-gpios`/`svid` 与 `endpoint@1`，仅留 `orientation-switch` + `endpoint@0`；`usb-c-connector` 删除 `mode-switch`、`altmodes`、`ports/port@1`；**保留** fusb302、role-switch、orientation 与 `u2phy0_otg rockchip,typec-vbus-det` |
| adc-keys（副板功能） | 删除根节点 `adc-keys`（4 键）；`&saradc` 删除 `vref-supply` 并改 **disabled**；仅保留 recovery `gpio-keys` |
| 未用总线（非主板功能） | `&i2c3`、`&i2c8`、`&uart0`、`&uart1`、`&uart4`、`&uart7` 由 okay → **disabled**（删 pinctrl）；`i2s5_8ch` 原已 disabled；`&uart2` 调试串口保留 |

未改动的主板项：GMAC1（eth0）、`pcie3x4`/`pcie2x1l0`（WiFi 宿主）/`pcie2x1l2`（YT6801）、双 eMMC + TF、
HDMI1（`hdmi1` + `hdmi1_sound` + `i2s6`）、LED×4、`pwm3` + `pwm-fan`、HYM8563 RTC、nca9555、SMDT MCU、
recovery `gpio-keys`、Type-C USB role-switch/orientation、CAN 三路/SATA 三路关闭、`rockchip-suspend`、
`&wdt` disabled、`&av1d`/`&av1d_mmu` okay；未动 `common/`、其它 7 块板及脚本。

### 判据（210 → 211 条）

- 新增「主板范围（副板功能关闭）」组 29 条：`wireless-bluetooth`/`pinctrl/wireless-bluetooth`/`es8388-sound`/
  `audio-codec@11`/`pinctrl/headphone`/`adc-keys` 不存在；`uart9`/`i2c7`/`i2s0`/`i2s7`/`saradc`/`dp0`/
  `dp0_in_vp2`/`usbdp_phy0_dp`/`route_dp0`/`i2c3`/`i2c8`/`uart0`/`uart1`/`uart4`/`uart7` disabled；
  `usbdp_phy0` 无 `rockchip,dp-lane-mux`/`sbu1-dc-gpios`/`sbu2-dc-gpios`/`svid`、无 `endpoint@1`；
  `usb-c-connector` 无 `mode-switch`/`altmodes`/`port@1`；保留项断言 `i2s6_8ch` okay 与
  `hdmi1-sound rockchip,cpu → i2s6_8ch`。
- 移除已关闭功能的正向断言（蓝牙 7、ES8388 11、Type-C DP 5、显示 DP 7 等）；`--selftest` **211/211** 负例有效
  （新增 14 个专项负例变体：加回被关闭节点/属性逐一验证报红）。

### 真编译与实机验证（2026-12-26）

- 真编译 DTB sha256 **`b2242b75675d67ab2719a3d631a83be691f311d8211bd123bc4419834d8198cd`**（`b2242b75…`）；
  节点 1520 → 1499（移除 21 个节点，15 处 status okay→disabled），均为上表关闭项。
- 实机（192.168.1.1，iNextOS 26.2.1 trixie，`6.1.115-vendor-rk35xx`）：备份旧 DTB 到
  `/root/rk3588-aiot-3588ied.dtb.orig-20261226`（`a0fec787…`），部署新 DTB 后重启，`/boot/dtb/...dtb`
  sha256 与新件一致；22s 内 SSH 可达，`systemctl is-system-running = running`，失败服务 **0**，
  `/sys/kernel/debug/devices_deferred` 仅 `mtd_vendor_storage`（既有非故障项）。
- `journalctl -b -p err` **63 → 59 行**：少掉的 4 行是 ALSA udev `90-alsa-restore.rules GOTO`（声卡数量减少后
  触发次数从 6 行降为 2 行）；其余 59 行全部是此前已登记固定噪音（mpp client 12 ×14、rk806 ×3、gmac ×5、
  rkvdec2 ×8、vop2 ×1、debugfs 同名 ×4、pvtpll ×5、RKNPU EBUSY ×3、SCMI ×1、dhd ×10、udev ×2、tmpfiles ×1、blkmapd ×1），
  **无新增错误类别**；`dmesg -l err,crit` 仍 42 行（同上既有固定噪音）。
- 关闭项实机核对：`/proc/device-tree` 无 `wireless-bluetooth`/`es8388-sound`/`adc-keys`/`pinctrl/wireless-bluetooth`/
  `pinctrl/headphone`/`audio-codec@11`；`uart9`/`i2c3`/`i2c7`/`i2c8`/`uart0`/`uart1`/`uart4`/`uart7`/`i2s0`/`i2s5`/`i2s7`/
  `saradc`/`dp0`/`dp0_in_vp2`/`usbdp_phy0_dp`/`route_dp0` 全为 `disabled`；`usbdp_phy0` 仅 `port/endpoint@0`，
  `usb-c-connector` 无 `altmodes`/`port@1`、`ports` 仅 `port@0`，`/sys/class/bluetooth` 为空。
- 保留项实机核对：`aplay -l` 仅 `card 0 rockchiphdmi1`；`/proc/bus/input/devices` 仅 `rockchip-hdmi1`、`gpio-keys`、
  `rk805 pwrkey`（原 `adc-keys` 与 ES8388 Headset 消失）；`ip -br link` 有 eth0/eth1/wlan0（eth1 up 192.168.1.1/24，
  wlan0 存在、bcmdhd 加载）；`lsblk` 双 eMMC（mmcblk0/mmcblk2）+ NVMe（nvme0n1）；LED `sys`(heartbeat)/`pwr`(default-on)/
  `data`/`g4`；`hwmon9` = `pwmfan`（`pwm1=100`）；`smdt-wdt`/`aiot-3588ied-fix-macs` active；三路 PCIe 节点 okay；
  `port0` typec `data_role=host`、`power_role=source`；DRM `card0-HDMI-A-1` connector 在位。
- 诚实边界：`journalctl` 仍有 59 行非 DTS 固定噪音，不称“日志字面零 err”；实机验证仅覆盖本次裁剪范围与保留项回归，
  未做 HDMI 实际出图/风扇全温区等长时压力测试（此前 2026-12-25 已验收）。

## 上板验收清单（2026-12-26 已复核，保留作回归复核）

```bash
# 1) 串口 1500000 8N1 看 U-Boot 与内核到 multi-user.target（uart2）
# 2) 网口与口序
ip -br link; cat /proc/net/dev | grep -E 'eth|wlan'
dmesg | grep -iE 'fe1c0000|stmmac|dwmac'
# 3) 存储与 SDIO
lsblk; dmesg | grep -iE 'mmc0|mmc1|mmc2|fe2e0000|fe2c0000|fe2d0000'
# 4) 无线（仅 WiFi，无蓝牙）/ RTC / MCU 喂狗
ls /sys/class/net/wl* 2>/dev/null; dmesg | grep -iE 'bcmdhd|ap6275p'
ls /sys/class/bluetooth 2>/dev/null          # 应为空（蓝牙关闭）
i2cdetect -y 6; systemctl status smdt-wdt aiot-3588ied-fix-macs
# 5) 显示 / 音频（仅 HDMI1）/ LED / 风扇
ls /sys/class/leds/; aplay -l                # 仅 card0 rockchiphdmi1
cat /sys/class/hwmon/hwmon9/pwm1
# 6) 副板功能关闭核对（应 absent 或 disabled）
for p in wireless-bluetooth es8388-sound adc-keys pinctrl/wireless-bluetooth pinctrl/headphone; do
  [ -e /proc/device-tree/$p ] && echo "PRESENT $p" || echo "absent $p"; done
for p in serial@febc0000 i2c@feab0000 i2c@fec90000 i2c@feca0000 dp@fde50000; do
  echo -n "$p: "; tr -d '\0' < /proc/device-tree/$p/status; echo; done
# 7) 加速器
dmesg | grep -iE 'mali|rknpu|iommu'; cat /sys/kernel/debug/rknpu/load 2>/dev/null
```

## 验收项与回归核对记录（2026-12-25 整机实机验收通过；2026-12-26 主板范围关闭后复核）

> 用户 2026-12-25 确认“完美了，实机验收完毕”：以下 1–15 项均随四个 DTB 版本逐轮上板，
> 整机验收结论为**全部通过**；2026-12-26 按 `lyw-fn` 主板范围关闭副板功能后，对主板保留项与关闭项
> 逐项复核通过（新增第 16 项；第 4/8/13 项按最终范围更新）。明细保留，供后续改动回归核对。

1. **启动**：2026-12-25 第四轮重刷 AV1 启用 DTB（sha256 `b42aef07…`）实机验收完毕；2026-12-26 再刷主板范围关闭 DTB
   （sha256 `b2242b75…`），启动到用户态、失败服务 0，`journalctl -b -p err` 59 行均为已登记固定噪音（较关闭前 63 行少 4 行 ALSA udev GOTO）。
2. **eth0/eth1 口序与管理口**：`order` 与 `admin_interface = eth0` 随整机实机验收通过（2026-12-25）。
3. **PCIe 网卡（eth1）**：`pcie2x1l2` 网卡型号与 vendor 6.1 驱动匹配随整机实机验收通过（2026-12-25）。
4. **AP6275P WiFi**：`bcmdhd` + 软链固件 + `wireless-wlan` 绑定实机验收通过（2026-12-25）；`verified=true`。**蓝牙**原验收随 2026-12-26 主板范围关闭：`wireless-bluetooth` 节点/引脚组不存在、`uart9` disabled、`/sys/class/bluetooth` 为空。
5. **SMDT MCU 看门狗与稳定 MAC 服务**：`smdt_wdt` 喂狗、`i2c-6 0x62`、set-mac 稳定 MAC 实机验收通过；对应偏离登记已升为 `hardware-required`。
6. **LED 映射**：`sys/pwr/data/g4`（`smdtio` `led1-4`，nca9555 pin 8/7/4/1）实机验收通过（2026-12-25）。
7. **GMAC1 PHY**：复位 GPIO3_B7、PHY@1、`tx_delay=0x43` 实机验收通过（2026-12-25）。
8. **Type-C USB 角色切换 / FUSB302**：fusb302 + usb-c-connector + role-switch + orientation 实机验收通过（2026-12-25），2026-12-26 复核 `typec/port0` `data_role=host`/`power_role=source` 正常；**DP Alt-Mode** 按主板范围关闭（`dp0`/`dp0_in_vp2`/`usbdp_phy0_dp`/`route_dp0` disabled，`mode-switch`/`altmodes`/`port@1`/DP 属性与 `endpoint@1` 不存在）。
9. **TF / SATA / 双 eMMC**：TF 卡识别实机验收通过；SATA 按原厂 disabled（实板无数据口）；双 eMMC（sdhci `mmc0` + sdio `mmc1`）两颗枚举实机验收通过（2026-12-25）。
10. **USB3 资源共用**：`usbhost3_0` 与 `pcie2x1l2` 共用 combphy 同时 okay 实机验收通过（2026-12-25）。
11. **AV1 硬解**：`&av1d = okay`（6.1 `mpp_av1dec` 内建、truth 节点资源完整 + `av1d_mmu` okay）已随 `b42aef07…` DTB 实机验收通过（client 4 提示消失）；`avsd-plus` 保持 disabled（6.1 MPP 无 AVS+ 驱动，client 12 提示为固定噪音）。
12. **媒体硬编 / CAN / 休眠**：JPEGE/RGA3/RGA2/VEPU 硬编/转码与 `rockchip-suspend` 挂起唤醒实机验收通过（2026-12-25）；**OS 侧 CAN0/CAN1 两个接口均无用，板级 DTS `&can0/&can1/&can2` 三路全 disabled**（OS can0=`fea50000`、OS can1=`fea70000`；DTS `&can1`=`fea60000` 原厂已关）；`i2s5_8ch` 保持 disabled。
13. **音频（仅 HDMI1）**：2026-12-25 的 ES8388 模拟音频增强项随 2026-12-26 主板范围关闭（`es8388-sound`/`audio-codec@11` 不存在，`i2c7`/`i2s0`/`i2s7` disabled）；保留 `hdmi1-sound`（`rockchip,hdmi`）+ `i2s6_8ch` okay，2026-12-26 实机复核 `aplay -l` 仅 `card 0 rockchiphdmi1`。
14. **风扇温控**：`rockchip,temp-trips` 16/23/30/37/42℃ 五段（仓库统一 16–42℃ 口径）实机温升/调速验收通过（2026-12-25）。
15. **实板不存在的外设**：红外 `ir_key1`、`smdtio` 私有 IO（`breathe_led`/`usb0_power`/`io1-4`/`xr21v1414`）、i2c4/i2c5 传感器与 `tp2855/tp2912`、HDMI-in、BT1120 面板——原厂 DTB 有节点，但实板照片核对无对应接口/器件（详见上文“实板功能对照”），不配置。
16. **主板范围关闭复核（2026-12-26）**：新 DTB `b2242b75…` 上板后，`/proc/device-tree` 中被关闭节点均不存在或 `disabled`；`aplay -l` 无 ES8388 声卡、`/proc/bus/input/devices` 无 `adc-keys`/ES8388 Headset；保留项（双 eMMC/NVMe、eth0/eth1/wlan0、HDMI1 connector、LED×4、pwmfan、smdt-wdt、fix-macs、三路 PCIe、typec port0）均正常，无新增错误类别。
