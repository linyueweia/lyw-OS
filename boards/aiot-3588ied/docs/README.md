# 视美泰 AIoT-3588IED（RK3588J）（`aiot-3588ied`）· iNextOS 板级入口

> 状态：**未上板验证**（只有仓内静态门禁全绿，`[wireless].verified = false`）。
> 不得据此宣称可启动、网口/WiFi 或任一外设已通；上板验收清单见文末。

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
| 无线 | AP6275P（BCM43752，PCIe `pcie2x1l0`，`bcmdhd`，wlan0）；`verified=false` |

> 范围说明：**4G/5G 属副板功能，主板不配置**（原厂 DTB 亦无 4G/5G 节点/引脚，主板 DTS 不保留任何 4G/5G 配置）。
> 硬件事实唯一来源为原厂 DTB 原件 `c7a69d71…`（`linyueweia/aiot-3588ied-factory-hardware-facts`），不再引用其它来源。

### 实板功能对照（AIoT-3588IED REV:1.1 / 2024-03-01，按实板照片逐项核对）

> 实板只有下表这些对外功能；表内“实板形态”均来自实板照片（前面板、顶面、底面三张），
> 未出现在表内的接口/器件一律不配置。

| 实板位置 / 接口 | 实板形态 | 板级 DTS / 配置 | 判定 |
|---|---|---|---|
| 前面板 2× RJ45（带链路灯） | 2 个千兆网口 | eth0 = GMAC1 `fe1c0000`（PHY@1，复位 GPIO3_B7）；eth1 = `pcie2x1l2` PCIe 网卡（复位 GPIO1_B4） | ✓ 已配；口序/网卡型号待上板 |
| 前面板 HDMI | 1× HDMI Type-A（竖插，仅输出） | `hdmi1`（fdea0000）+ `hdmi1-sound`；`hdmi0` disabled | ✓ |
| 前面板 USB-C | 1× Type-C | `usbdrd3_0`（dwc3_0 otg）+ `fusb302@22` PD + `dp0`（经 `usbdp_phy0`，DP Alt-Mode） | ✓ |
| 前面板 USB-A ×3 | 1× USB3 蓝口（与 USB2 堆叠）+ 2× USB2 | `usbhost3_0`（USB3）+ `usbdrd3_1`（host）+ `u2phy2/3` + EHCI/OHCI | ✓ |
| 前面板 4 颗状态灯 | 2 绿 + 2 红/绿 | `gpio-leds`：`sys`/`pwr`/`data`/`g4`（nca9555 pin 8/7/4/1） | ✓ |
| 板载 TF 卡座（丝印 TF） | 1× microSD | `sdmmc`（fe2c0000，no-sdio/no-mmc） | ✓ |
| 板载 M.2 #1（丝印 `M.2 SSD`） | M.2 NVMe | `pcie3x4`（复位 nca9555 pin15） | ✓ |
| 板载 M.2 #2（AP6275P 旁） | 扩展槽（原厂未启用） | `pcie2x1l1` disabled | ✓ 不配置 |
| AP6275P 模块 + 2× IPEX | WiFi/BT | `pcie2x1l0` + `wireless-wlan`/`wireless-bluetooth` + `uart9` | ✓ 待上板 |
| 板载 eMMC（底面 SoC 下方） | 1 颗 | `sdhci`（fe2e0000，8-bit HS400 ES） | ✓ |
| 第二颗 eMMC（SDIO） | 实板共 2 颗 eMMC：底面 SoC 下方 1 颗（sdhci）+ 顶面 1 颗（sdio，原厂 `supports-emmc`） | `sdio`（fe2d0000，4-bit non-removable，`mmc-pwrseq = sdio_pwrseq`，HS400 ES） | ✓ 已配 |
| RTC 电池座 + HYM8563 | 纽扣电池 + 芯片 | `rtc@51`（i2c6，wakeup-source） | ✓ |
| SMDT MCU | STM8S00K3（i2c6@0x62） | `smdtmcu` + `smdt_wdt` 用户态喂狗 | ✓ 待上板 |
| 风扇座（丝印 FAN） | 4pin | `pwm3`（20kHz）+ `pwm-fan`（16–42℃ 温控） | ✓ |
| 喇叭座 2×4（丝印 4R(1-2)/4R(4-5)） | 两路 4Ω 喇叭 | `es8388-sound`（Headphone/Speaker 路由） | ✓ |
| MIC 座 2pin（丝印 MIC） | 1 路麦克风 | `es8388-sound`（Main Mic LINPUT1/2） | ✓ |
| 2× 红色 4pin（右缘） | 12V/5V 电源输出座（丝印不可辨，疑 SATA 供电） | `sata0/1/2` 全 disabled（实板无 SATA 数据口） | ✓ 不配置 |
| 排针 PWR-ON / 12V（底面） | 电源输入/开关 | regulator（12V 输入） | ✓ |
| MASKROM 按键 / Debugport（底面） | 按键 + 2pin 串口 | `uart2`（ttyS2 1500000n8） | ✓ |
| FPC 排线座（左缘） | 副板/扩展排线座 | 无节点（副板功能不配置） | — |
| 4G/5G | 副板功能 | 无节点 | ✓ 不配置 |

> 音频说明：实板没有 3.5mm 耳机座，模拟音频只从 2×4 4R 喇叭座与 2pin MIC 座引出；
> `hp-det`（GPIO4_C2）/`hp-con`（nca9555 pin14）按原厂保留，用于两路 4Ω 输出切换。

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
| `can@fea50000`（can0）/ `can@fea70000`（can2） | 原厂 okay（m0 引脚） | 实板无 CAN 端子/收发器（仅 SoC 引脚） | 按原厂保留 okay，待上板确认是否测试点 |
| `adc-keys`（back/menu/volume±） | 原厂 4 个 ADC 按键 | 实板只有 MASKROM/Debug 按键，无音量键 | 不建 |
| `test-power` | 原厂测试节点（无硬件描述） | 无对应器件 | 不建 |

## 板级事实（全部可追到 `truth/facts.md` 或原厂 DTB）

| 项 | 值 |
|---|---|
| model / compatible | `Rockchip RK3588IE 5.10  Board`（原厂两空格原名）/ `rockchip,rk3588-evb7-lp4-v10`, `rockchip,rk3588` |
| 启动链 | `serial@feb50000`（uart2，ttyS2 1500000n8）；`/chosen` 无 bootargs；fiq-debugger 不存在 |
| 有线 eth0 | GMAC1 `ethernet@fe1c0000`，`rgmii-rxid`，`tx_delay = 0x43`，PHY@1（`eee-broken-1000t`），复位 GPIO3_B7 低有效；GMAC0 `ethernet@fe1b0000` 保持 disabled |
| 有线 eth1 | PCIe `pcie2x1l2`（`fe190000`，域4 bus 0x40-0x4f，复位 GPIO1_B4）上的千兆网卡；原厂 5.10 用私有网卡驱动，vendor 6.1 依赖主线驱动（型号待上板 `lspci` 确认） |
| PCIe | `fe150000` pcie3x4（复位 nca9555 pin15，3.3V 由 `vcc3v3-pcie30` 供）；`fe170000` pcie2x1l0 = AP6275P 宿主（复位 GPIO3_C6，`rockchip,perst-inactive-ms = 1000`；3.3V 由 `wireless-wlan` 的 `WIFI,poweren_gpio`（GPIO1_PA5，rfkill-wlan 驱动）上电，与原厂一致，不自造 regulator/vpcie3v3-supply）；`fe180000` disabled；`fe190000` pcie2x1l2 ok |
| SATA | 三路 `sata@fe210000/fe220000/fe230000` 原厂全 disabled，保持关闭 |
| 存储 | 双 eMMC：`mmc@fe2e0000`（sdhci，bus-width 8，HS400 ES，底面 1 颗）+ `mmc@fe2d0000`（sdio，bus-width 4，non-removable，`supports-emmc`，`mmc-pwrseq = sdio_pwrseq`，HS400 ES，顶面 1 颗）；TF `mmc@fe2c0000`（bus-width 4，no-sdio/no-mmc） |
| 显示 | HDMI1 `hdmi@fdea0000` ok（enable GPIO1_C6，pinctrl hdmim1_tx1_cec / hdmim0_tx1_hpd / hdmim2_tx1_scl / hdmim2_tx1_sda，接 hdptxphy_hdmi1）；DP0 `dp@fde50000` ok（经 `usbdp_phy0`，`dp-lane-mux = <0 1 2 3>`，sbu1 GPIO4_B1，sbu2 GPIO0_D1）；HDMI0 / eDP0 / hdptxphy0 / hdptxphy1 / hdmiphy@fed60000 全 disabled |
| 面板 LED | 4 颗都在 nca9555（i2c6@0x20）扩展 IO（原厂 `smdtio` 明确 `led1-4` = pin 8/7/4/1）：`sys`(pin 8, heartbeat)、`pwr`(pin 7, default-on/on)、`data`(pin 4, off)、`g4`(pin 1, off) |
| 风扇 | `pwm@fd8b0030`（pwm3，20kHz）+ `pwm-fan`（cooling-levels 0..255，`rockchip,temp-trips` 16℃起转/42℃全速，仓库统一口径） |
| 音频 | ES8388（i2c7@0x11）+ `es8388-sound`（`rockchip,multicodecs-card`，卡名 `rockchip-es8388`，hp-det GPIO4_C2，hp-con = nca9555 pin14，play-pause-key，mclk-fs 256，路由含 Headphone/Speaker Power）；`hdmi1-sound`（rockchip,hdmi，mclk-fs 128）。实板为 2×4 4R 喇叭座（4R(1-2)/4R(4-5)）+ 2pin MIC 座，**无 3.5mm 耳机座** |
| 供电 | `vcc5v0-host`（无 GPIO，always-on/boot-on）；`vcc3v3-pcie30`、`vbus5v0-typec` 等按原厂启用事实保留；原厂无 `wifi-wl-reg-on`，AP6275P 3.3V 由 `wireless-wlan` 的 `WIFI,poweren_gpio` 上电 |
| RTC / MCU | HYM8563（i2c6@0x51，wakeup-source）；SMDT MCU STM8S00K3（i2c6@0x62，`smdtmcu,STM8S00K3`）—— 看门狗由 MCU 承担，需用户态喂狗 |
| 蓝牙 | `wireless-bluetooth`（bluetooth-platdata）：复位 GPIO2_PC1、唤醒 GPIO1_PC4、host_wake GPIO0_PA0、UART RTS GPIO4_PC4 低有效、32k 时钟取 HYM8563 |
| 看门狗 | SoC `watchdog@feaf0000` 显式 disabled（原厂即关闭） |
| 加速器 | GPU `arm,mali-bifrost`（kbase）；NPU `rockchip,rk3588-rknpu` + IOMMU；AV1D 保持原厂 disabled（仅 `av1d_mmu` okay）；JPEGE（`jpege-ccu` + 4 core）、RGA3（2 core）、RGA2、VEPU 按原厂 okay；AVSD 保持原厂 disabled |
| 媒体 / CAN / 休眠 | 原厂 5.10 启用 `jpege-ccu`/`jpege-core@fdba0000..fdbac000`、`rga@fdb60000/7000/8000`、`vepu@fdb50000`、`can@fea50000`（can0）与 `can@fea70000`（can2，实板无 CAN 端子/收发器，仅 SoC 引脚），`can@fea60000` disabled、`i2s@fddf0000`（i2s5_8ch）disabled；`rockchip-suspend` okay（sleep-mode-config=0x5 = ARMPD\|ARMOFF_DDRPD，wakeup-config=0x100 仅 GPIO）。vendor 6.1 公共层这些媒体/CAN/休眠节点默认 disabled，板级已按原厂逐个打开/关闭 |
| USB | `usbdrd3_0`（dwc3_0，dr_mode=otg）、`usbdrd3_1`（dwc3_1，host）、`usbhost3_0` 均 okay；`usbdp_phy0/1` 与 u3 口 okay |

### Type-C PD / DP Alt-Mode（按 6.1 参考板完整声明）

原厂 i2c6@0x22 有 FUSB302 Type-C PD 控制器，Type-C 走 DP Alt-Mode 接 DP0。按 vendor 6.1
参考板 `rk3588-evb1-lp4.dtsi` 的写法，板级 DTS 已完整声明：

- `fusb302@22`：`compatible = "fcs,fusb302"`、reg 0x22、中断 GPIO0_PD3 低有效、
  `vbus-supply = <&vbus5v0_typec>`、`usbc0_int` pinctrl；
- `usb-c-connector`：data/power-role dual、try-power-role sink、sink/source PDO 取原厂值
  （5V/1A、5V/3A，USB_COMM）、DP altmode `svid=0xff01`、`mode-switch = <&dp0>`；
- 端点：fusb302 `port@0` ↔ `usbdrd_dwc3_0` role-switch；connector `port@0` ↔
  `usbdp_phy0` endpoint@0（orientation）；connector `port@1` ↔ `usbdp_phy0` endpoint@1
  （DP alt-mode mux）；`usbdrd_dwc3_0` 加 `usb-role-switch`；
- `u2phy0_otg` 加 `rockchip,typec-vbus-det`（Type-C 无 ID 脚，靠 VBUS 检测）。

说明：KC08 规则现已精确化为只拦**属性名赋值** `fcs,* = ...`（原意拦 6.18 遗留的
`fcs,suspend-voltage-selector`），不再误伤 6.1 树内 FUSB302 驱动的标准兼容串
`fcs,fusb302`；判据含 26 条 Type-C 断言。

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
| `tools/boards/aiot-3588ied-parity-check.py` | 本板 DTB 判据（185 条，`--selftest` 正例全绿 + 每条负例有效） |

## 判据与门禁

- 板级判据：`python3 tools/boards/aiot-3588ied-parity-check.py <dtb>` / `--selftest`
- 契约与骨架：`python3 tools/framework-lint.py`、`python3 tools/contract-gate.py aiot-3588ied`
- 6.1 静态契约：`python3 tools/kernel-contract-check.py boards/aiot-3588ied/dts/rk3588-aiot-3588ied.dts --board aiot-3588ied`
- 一键：`python3 tools/adapt-board.py aiot-3588ied --with-dtb --full`、`bash tools/verify-all.sh`
- 现有偏离仅 1 条：`aiot-extras-board-services`（`pending-verify`），其余 0 偏离；
  未新增 overlay / kernel patch / 私有扩展。

## 上板验收清单（未做之前不得宣称完成）

```bash
# 1) 串口 1500000 8N1 看 U-Boot 与内核到 multi-user.target（uart2）
# 2) 网口与口序
lspci -nn; lspci -k -s 0004:41:00.0          # 确认 PCIe 网卡型号与驱动
ip -br link; ethtool eth0 2>/dev/null | grep -E 'Speed|Link'
dmesg | grep -iE 'fe1c0000|stmmac|dwmac'
# 3) 存储与 SDIO
lsblk; dmesg | grep -iE 'mmc0|mmc1|mmc2|fe2e0000|fe2c0000|fe2d0000'
# 4) 无线 / 蓝牙 / RTC / MCU 喂狗
lspci -k -s 0002:21:00.0; ls /sys/class/net/wl* 2>/dev/null; dmesg | grep -iE 'bcmdhd|ap6275p|hci|uart9'
i2cdetect -y 6; systemctl status smdt-wdt aiot-3588ied-fix-macs
# 5) 显示 / 音频 / LED / 风扇
ls /sys/class/leds/; dmesg | grep -iE 'hdmi|dp0|usbdp|es8388|rt5616'
# 6) 加速器
dmesg | grep -iE 'mali|rknpu|iommu'; cat /sys/kernel/debug/rknpu/load 2>/dev/null
```

## 未实机验证项（诚实清单）

1. **启动**：整机镜像尚未在 AIOT-3588IED 上启动验收，不能宣称可启动。
2. **eth0/eth1 口序与管理口**：`order` 与 `admin_interface = eth0` 按硬件拓扑推定，需 `ip -br link` 实测核对。
3. **PCIe 网卡（eth1）**：`pcie2x1l2` 网卡的具体型号与 vendor 6.1 驱动匹配需 `lspci -k` 确认。
4. **AP6275P WiFi/蓝牙**：`bcmdhd` + 软链固件 + `wireless-wlan`/`wireless-bluetooth` 绑定均未上板验证；`verified=false`。
5. **SMDT MCU 看门狗与稳定 MAC 服务**：`smdt_wdt` 喂狗周期、`i2c-6 0x62` 地址、set-mac 派生出的口序均待实机确认；对应偏离登记仍为 `pending-verify`。
6. **LED 映射**：`sys/pwr/data/g4` 取原厂 `smdtio` 的 `led1-4`（nca9555 pin 8/7/4/1），丝印对应需 `/sys/class/leds/` 核对。
7. **GMAC1 PHY**：复位 GPIO3_B7、PHY@1、`tx_delay=0x43` 来自原厂事实，仍需看 probe 与打流。
8. **Type-C DP / FUSB302 PD**：fusb302 + usb-c-connector + 端点/role-switch 已按 6.1 参考板声明并通过静态判据，但 PD 协商、角色切换、DP Alt-Mode 热插拔均未上板验证；还需 `zcat /proc/config.gz | grep FUSB302` 确认镜像内核启用该驱动。
9. **TF / SATA / 双 eMMC**：TF 卡识别需实机确认；原厂 SATA 全 disabled 且实板无 SATA 数据口（2× 红色 4pin 仅供电）；双 eMMC（sdhci `mmc0` + sdio `mmc1`）均需 `lsblk`/`dmesg | grep -E 'mmc0|mmc1'` 确认两颗都枚举。
10. **USB3 资源共用**：`usbhost3_0` 与 `pcie2x1l2` 共用 combphy 资源，需实机确认同时 okay 不冲突。
11. **`av1d` 是否需打开**：当前保持原厂 disabled；若实机需要 AV1 硬解再显式打开并补判据。
12. **媒体硬编 / CAN / 休眠**：JPEGE/RGA3/RGA2/VEPU 已按原厂 okay，但硬编/转码实机出流、`rockchip-suspend` 挂起唤醒均未验证；CAN0/CAN2 按原厂保留 okay，但实板无 CAN 端子/收发器，是否测试点待确认；`can1` 与 `i2s5_8ch` 按原厂保持 disabled。
13. **音频增强项**：`es8388-sound` 的 `hp-con-gpio`（nca9555 pin14 耳机/外放切换）、`play-pause-key`（原厂未配 `io-channels`，6.1 multicodecs 驱动无 ADC 通道时不注册按键）、Headphone/Speaker Power 路由均按原厂声明，需上板实测出声与耳机切换。
14. **风扇温控**：`rockchip,temp-trips` 16/23/30/37/42℃ 五段（仓库统一 16–42℃ 口径）需上板用 `cat /sys/class/hwmon/hwmon*/pwm*` 与温升验证；原厂 5.10 只有 `pwms`，无温控曲线。
15. **实板不存在的外设**：红外 `ir_key1`、`smdtio` 私有 IO（`breathe_led`/`usb0_power`/`io1-4`/`xr21v1414`）、i2c4/i2c5 传感器与 `tp2855/tp2912`、HDMI-in、BT1120 面板——原厂 DTB 有节点，但实板照片核对无对应接口/器件（详见上文“实板功能对照”），不配置。
