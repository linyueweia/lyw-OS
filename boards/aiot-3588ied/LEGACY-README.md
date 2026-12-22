# 旧仓留档 —— 视美泰 AIoT-3588IED（RK3588J）

> **历史归档：迁移前旧仓 `linyueweia/lyw-fn` 的 README 原文，未改写。**
> 文中的目录/路径都是旧仓结构（飞牛 6.18.18 线，如 `refs/`、`uboot/`、`gates/`），
> 不要照着操作。现行事实源是 `boards/aiot-3588ied/board.toml` 与 `boards/aiot-3588ied/dts/`；
> 本仓是 iNextOS vendor 6.1 线，两者只共享板级硬件事实（见 `docs/框架标准.md`），
> 不互抄 DTS/内核代码。本文件只用来查"当时为什么这么改"。

---

# 视美泰 AIoT-3588IED（RK3588J）板级说明

> 状态：**待上板验证飞牛启动（`[verified].status = "unverified"`）**。
> 已按 `docs/板级DTS适配标准.md` 标准 D 链路重做：板级 DTS 按 **6.18.18 完整内核树**
> （`unifreq/linux-6.18.y@v6.18.18`）源码重写，树内 `cpp + dtc` 编译产物冻结为真值
> `refs/rk3588-aiot-3588ied-truth.dtb`（`origin = "kernel-tree"`），delta 为空；
> 原厂 Android 5.10 DTB 只作只读硬件事实来源。飞牛镜像上的启动、双网口、WiFi/蓝牙、
> Type-C DP、加速器与 MCU 看门狗行为仍需上板验收，**不得宣称百分百启动**。

## 板级事实

| 项 | 值 |
|---|---|
| SoC / 内存 | RK3588J，8GB LPDDR4，PMIC RK806（spi2） |
| 构建真值 | `refs/rk3588-aiot-3588ied-truth.dtb`（221,235 B，1311 节点，sha256 `81aaadf9…`）；由 `dts/rk3588-aiot-3588ied.dts` 按 6.18.18 完整树（commit `d601855d…`，91755 文件）重写、树内 dtc（`DTC 1.7.2-g52f07dcc`）编译冻结 |
| 原厂硬件事实来源（只读） | 原厂 Android 5.10 固件 `3.boot.img` 的 `rk-kernel.dtb`（与 recovery 的 `rk3588_smdt_3588IE_v10.dtb` 同文件，1097 节点）：只读取引脚/供电/外设地址/复位脚，不作构建基线 |
| model / compatible | `Rockchip RK3588IE 5.10  Board` / `rockchip,rk3588-evb7-lp4-v10`, `rockchip,rk3588` |
| DTB 构建 | 标准 D：冻结真值 + `dts/rk3588-aiot-3588ied-delta.dts`（当前为空）；最终 DTB 预编译存档 `refs/prebuilt/rk3588-aiot-3588ied.dtb`，输入未变时构建/CI 直接复用 |
| 有线网口 eth0 | **GMAC1** `ethernet@fe1c0000`，`phy-mode = rgmii-rxid`，PHY addr 1，复位 **GPIO3_B7** 低有效，`tx_delay = 0x43` |
| 有线网口 eth1 | **PCIe** `pcie@fe190000` 上的 YT6801 千兆（`1f0a:6801`）；原厂 5.10 用私有 `fuxi-gmac`，主线 6.18 依赖 `dwmac-motorcomm` |
| GMAC0 | `ethernet@fe1b0000` 关闭（原厂 disabled，保持） |
| PCIe | `fe150000` NVMe（`vpcie3v3-supply = vcc3v3-pcie30`，复位 nca9555 pin 15）／`fe170000` WiFi AP6275P（BCM43752，`pcie2x1l0`，复位 GPIO3_C6）／`fe190000` YT6801；`fe160000`/`fe180000` disabled；`fe170000` 下 `wifi@0,0`（`pci14e4,449d` + 32k LPO + `wifi_wl_reg_on` GPIO1_A5 常开） |
| SATA | 三路 `sata@fe210000/fe220000/fe230000` 全 disabled（保持关闭；本板 SATA 是否可用需上板/原理图确认） |
| 存储 | eMMC `mmc@fe2e0000`（HS400 ES，系统盘）＋ 第二 eMMC `mmc@fe2d0000`（HS200）＋ TF `mmc@fe2c0000`（vmmc = `vcc-3v3-sd-s0`，GPIO3_C1） |
| 调试串口 | `serial@feb50000` + `uart2m0-xfer`（GPIO0_B5/B6）→ ttyS2 1500000n8；`/chosen` 无 bootargs（树内无 fiq-debugger） |
| Type-C / DP | `i2c6` 下 `fusb302@22`（中断 GPIO0_D3）+ `connector`（`usb-c-connector`，dual-role，DP Alt-Mode svid `0xff01`）；`usbdp_phy0` 接 `usb_host0_xhci`（otg/role-switch）与 `dp0`（`rockchip,dp-lane-mux = <0 1 2 3>`），`dp0_in` ← `vp2_out_dp0`、`dp0_out` → `usbdp_phy0`；`sbu1-dc-gpios = GPIO4_B1`、`sbu2-dc-gpios = GPIO0_D1` |
| LED | 4 颗面板灯（丝印 DATA/SYS/PWR/4G）在 `nca9555@20` 扩展 IO（i2c6，带 `nxp,pca9555` 回退）：`sys`(pin 8, heartbeat)、`pwr`(pin 7, default-on)、`data`(pin 4)、`g4`(pin 1) |
| 风扇 | `pwm@fd8b0030`（pwm3，`pwm3m3`，20kHz）+ `pwm-fan`（cooling-levels 0..255） |
| 音频 | ES8388（`i2c7` 0x11）+ `es8388-sound`（标准 `simple-audio-card`，`hp-det-gpios = GPIO4_C2`，`mclk-fs = 256`）；HDMI1 声卡走树内 `hdmi1_sound` |
| 显示 | HDMI1 `hdmi@fdea0000` ok（`enable-gpios = GPIO1_C6`）+ `hdmi1-con`；DP0 经 Type-C 输出；eDP/DSI0 关闭（原厂 disabled） |
| 供电事实 | 新增 `vcc3v3-lcd0-n`（GPIO1_B3 高有效，boot-on，原厂启用、本板无板载屏只保留电源事实）、`pcie20-avdd0v85`（0.85V，boot-on/always-on）；`vcc5v0-peripherals`（GPIO3_D5 高有效）、`vbus5v0-typec` |
| RTC / MCU | HYM8563（`i2c6` 0x51）；SMDT MCU STM8S00K3（`i2c6` 0x62，`smdtmcu,STM8S00K3`）—— **MCU 看门狗需用户态喂狗** |
| 蓝牙 | `uart9`（`uart9m0_xfer + ctsn/rtsn`）+ serdev `brcm,bcm43752-bt`（LPO 共用 HYM8563，clock-output 32k） |
| 看门狗 | SoC `watchdog@feaf0000` 显式 disabled（原厂即关闭，系统看门狗由 SMDT MCU 承担） |
| 加速器 | GPU `rockchip,rk3588-mali-csf` / `arm,mali-valhall`；NPU `npu@fdab0000` 三核聚合（`core_mask = all`）；VPU 编解码（rkvdec×2 / rkvenc×2）、RGA、JPEG 编解码、MPP-SRV 均 okay；AV1 解码、crypto okay；IOMMU 为 `rockchip,rk3588-iommu` 串 |
| 通用外设控制器 | 按原厂启用事实补齐：`i2c3`（i2c3m0_xfer）、`i2c8`（i2c8m2_xfer）、`uart0`（uart0m0_xfer）、`uart1`（uart1m1_xfer）、`uart4`（uart4m0_xfer）、`uart7`（uart7m0_xfer）均 okay |
| U-Boot 载荷 | `uboot/aiot-3588ied-first16m.bin`（**标准 A 统一引导件**：Rockchip SDK v1.21.114 RKNS loader @0x8000 + ai-733 已验证 armbian 2017.09 FIT @0x800000；原厂 Android FIT 已弃用，换件待上板验证，详见 `uboot/README.md`） |
| 成熟度 | 待实机验证（unverified；DTB 为 6.18.18 完整树源码产物，原厂 5.10 仅作硬件事实） |

## 按 6.18.18 树重写时补齐 / 有意不建

- **补齐（原厂启用且树内有等价节点）**：`i2c3/i2c8/uart0/uart1/uart4/uart7/i2c7/i2c6`、`wifi@0,0`、
  `uart9` 蓝牙 serdev、`fusb302 + usb-c-connector + DP Alt-Mode` 整链、`&wdt disabled`、
  `vcc3v3-lcd0-n`、`pcie20-avdd0v85/1v8`、LED 四灯与 `nca9555`、`pwm-fan`、`es8388-sound`、
  `gpio-keys` 恢复键（GPIO1_B1 低有效，KEY_F8）与 ADC 音量键。
- **有意不建（树内无驱动/绑定，不伪造节点）**：
  - `can@fea*`：原厂启用，但 6.18.18 主线树无 RK3588 CAN 控制器节点；
  - 摄像头 `gc2053/gc2093/gc2099`、触摸 `ilitek/ts@5d`、陀螺仪 `gs_stk8baxx/mpu6500/sh3001`；
  - 厂商私有 `wireless-wlan` / `bluetooth-platdata` / `smdtio` / `rk-headset` / `hdmirx` 等包装节点
    （已用主线等价节点替代；未替代的是树内无绑定的私有扩展）。
- 原厂 `backlight`、`panel@0` 为 disabled，本板无板载屏，保持关闭。

## 板级件（装配时注入 rootfs）

| 件 | 作用 |
|---|---|
| `assets/smdt_wdt` + `smdt-wdt.service` | 修好作者原版 smdt_wdt 工具（yifengyou/aiot-3588ied tools/smdt_wdt）的 `retries == 2` 笔误并静态编译；每 10s 喂 MCU 看门狗（i2c-6 0x62） |
| `assets/aiot-3588ied-set-mac.sh` + service | 两个有线口按 serial-number + 设备路径派生稳定 02: 本地 MAC（主线读不到 MCU 里的出厂 MAC） |
| `assets/firmware/brcm/*43752*` | AP6275P (BCM43752) 主线 `brcmfmac` 固件（来自本板原厂 vendor 固件，注入 `/lib/firmware/brcm/`） |
| `common/fix-rknn-core.sh` + service | NPU 三核钉核（`core_mask=all`） |

## 关键风险与未验证项（上板优先核对）

1. **YT6801 网卡**：需确认飞牛 6.18 内核的 `stmmac` 是否含 `dwmac-motorcomm`；若 `lspci -k -s 0004:41:00.0` 无驱动，需走 `modules/` 补丁路线。
2. **AP6275P WiFi/蓝牙**：固件已注入，WiFi 走 `pcie2x1l0` + `wifi@0,0`（`14e4:449d`），蓝牙走 `uart9` serdev `brcm,bcm43752-bt`；仍需实机确认 `brcmfmac` probe、板级参数（`brcmfmac43752-pcie.txt`）与 serdev 绑定。
3. **MCU 看门狗**：若未及时喂狗可能被 MCU 复位；上板先确认 `systemctl status smdt-wdt` 与 `i2cdetect -y 6` 能看到 0x62。
4. **LED 映射**：`sys/pwr/data/g4` 与丝印 DATA/SYS/PWR/4G 的对应按原厂 `smdtio` 顺序推定（pin 8/7/4/1），上板用 `/sys/class/leds/` 核对。
5. **GMAC1**：复位脚为 GPIO3_B7（原厂事实），本 DTB 已带 `rockchip,grf/php_grf`，仍需上板看 `eth0` 是否 probe 成功。
6. **Type-C DP Alt-Mode**：按 RK3588 主线范式接通 `fusb302 + usbdp_phy0 + dp0(in=vp2)`，需上板实测热插拔、方向切换与外接屏点亮。
7. **TF 卡 / SATA**：原厂 SD regulator 曾报 `failed to enable vmmc regulator`；SATA 原厂全 disabled，均需上板确认。
8. **CAN**：树内无节点，未建；若硬件确有 CAN，需另行补控制器节点。

## 上板验收清单（未做之前不得宣称完成）

```bash
# 1) 串口 1500000 8N1 看 U-Boot 与内核启动（uart2 m0）
# 2) 网口
lspci -nn; lspci -k -s 0004:41:00.0          # YT6801 驱动是否 dwmac-motorcomm
ip -br link; ethtool eth0 2>/dev/null | grep -E 'Speed|Link'
dmesg | grep -iE 'fe1c0000|stmmac|dwmac|yt6801'
# 3) 存储
lsblk; dmesg | grep -iE 'mmc0|mmc1|mmc2|fe2e0000|fe2c0000'
# 4) 外设
ls /sys/class/leds/; systemctl status pwm-fancontrol led-set smdt-wdt aiot-3588ied-fix-macs
cat /sys/class/thermal/thermal_zone0/temp
lspci -k -s 0002:21:00.0; ls /sys/bus/pci/drivers/brcmfmac/ 2>/dev/null; ip -br link | grep wl
# 蓝牙 serdev / Type-C DP
dmesg | grep -iE 'bcm43752|hci|serdev|fusb302|usbdp|dp0'
# 5) 加速器
ls /dev/dri /dev/mpp_service /dev/rga 2>/dev/null
dmesg | grep -iE 'mali|panthor|rknpu|rkv|jpeg|rk_crypto'
cat /sys/kernel/debug/rknpu/load 2>/dev/null
# 6) 重启/关机
systemctl reboot; poweroff
```

## 本板目录

| 位置 | 内容 |
|---|---|
| `board.toml` | 板级契约（真值指纹、载荷、env、board_json、rknn、注入件、门禁） |
| `dts/rk3588-aiot-3588ied.dts` | **板级 DTS 源码**：按 6.18.18 完整树重写，树内 dtc 编译即冻结真值 |
| `dts/rk3588-aiot-3588ied-delta.dts` | 标准 D 板级增量（当前为空；将来改动写 `&{/路径}` 并跑 `bash common/build-dtb.sh aiot-3588ied`） |
| `assets/` | board.json、smdt_wdt、set-mac 脚本、AP6275P 固件 |
| `gates/dts-gate.sh` | DTB 硬门禁（唯一入口，带 `--selftest` 负例） |
| `refs/` | 冻结真值 DTB + 反编译 + SHA256SUMS + 真值来源说明 + `prebuilt/` 预编译存档 |
| `uboot/` | 标准 A U-Boot 载荷（SDK RKNS loader + ai-733 已验证 armbian 2017.09 FIT 重排）+ 说明 + SHA256SUMS |
| `docs/align-report.md` | 硬件事实 → 6.18.18 板级 DTS 逐子系统对照表 |

## 与标准骨架的差异

- 真值 `origin = "kernel-tree"`：由 6.18.18 完整树源码重写并编译，原厂 5.10 DTB 仅作只读硬件事实；
  `caliber-gate` enforce 0 差异；`official-parity` 仅 2 处 SoC 级 PMU 中断号缺口
  （`/pmu-a55`、`/pmu-a76 interrupts`，与 `dc-a588` 同源，非板级差异）。
- U-Boot 载荷已换为标准 A 引导件：FIT 为 ai-733 已验证 armbian 2017.09（原厂 Android FIT 已弃用），loader 为 Rockchip SDK v1.21.114（原厂包未提供 loader，如实标注）。
- `[verified].status = "unverified"`：飞牛镜像上的启动与外设行为仍待上板验收。
