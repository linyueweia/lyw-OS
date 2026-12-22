# 旧仓留档 —— 众云世纪 ZYSJ2288A（RK3588）

> **历史归档：迁移前旧仓 `linyueweia/lyw-fn` 的 README 原文，未改写。**
> 文中的目录/路径都是旧仓结构（飞牛 6.18.18 线，如 `refs/`、`uboot/`、`gates/`），
> 不要照着操作。现行事实源是 `boards/zysj-2288a/board.toml` 与 `boards/zysj-2288a/dts/`；
> 本仓是 iNextOS vendor 6.1 线，两者只共享板级硬件事实（见 `docs/框架标准.md`），
> 不互抄 DTS/内核代码。本文件只用来查"当时为什么这么改"。

---

# 众云世纪 ZYSJ2288A（RK3588）板级说明

> 状态：**待上板验证飞牛启动（`[verified].status = "unverified"`）**。
> 已按 `docs/板级DTS适配标准.md` 标准 D 链路重做：板级 DTS 按 **6.18.18 完整内核树**
> （`unifreq/linux-6.18.y@v6.18.18`）源码重写，树内 `cpp + dtc` 编译产物冻结为真值
> `refs/rk3588-zysj-2288a-truth.dtb`（`origin = "kernel-tree"`），delta 为空；
> 原厂 Android 12 DTB 只作只读硬件事实来源。飞牛镜像上的启动、双网口、SATA、
> 显示/音频与加速器行为仍需上板验收，**不得宣称百分百启动**。

## 板级事实

| 项 | 值 |
|---|---|
| SoC / 内存 | RK3588，LPDDR4（原厂 loader `rk3588_ddr_lp4_1848M`） |
| 构建真值 | `refs/rk3588-zysj-2288a-truth.dtb`（217,586 B，1277 节点，sha256 `db3a7ad4…`）；由 `dts/rk3588-zysj-2288a.dts` 按 6.18.18 完整树（commit `d601855d…`，91755 文件）重写、树内 dtc（`DTC 1.7.2-g52f07dcc`）编译冻结 |
| 原厂硬件事实来源（只读） | 原厂 Android 12 固件 `update-rk3588(12.0.1_#6286_2288a-v2.0)-lvds_edp_hdmi_1920_1080` 的板级 DTB（279,642 B，1555 节点）：只读取引脚/供电/外设地址/复位脚，不作构建基线 |
| model / compatible | `Rockchip RK3588 ZYSJ 2288A V10 Board` / `rockchip,rk3588-ZYSJ-2288A-v10`, `rockchip,rk3588-evb1-lp4-v10`, `rockchip,rk3588` |
| DTB 构建 | 标准 D：冻结真值 + `dts/rk3588-zysj-2288a-delta.dts`（当前为空）；最终 DTB 预编译存档 `refs/prebuilt/rk3588-zysj-2288a.dtb`，输入未变时构建/CI 直接复用 |
| 双千兆网口 | **两口均为 PCIe 网卡**：`pcie@fe170000`（`pcie2x1l0`，reset GPIO1_B4）/ `pcie@fe180000`（`pcie2x1l1`，reset GPIO4_A2 + `rtl8111_isolate` GPIO1_A4） |
| 有线 GMAC | `ethernet@fe1b0000` / `ethernet@fe1c0000` 关闭（原厂 disabled，保持） |
| SATA | `sata@fe210000` okay（`combphy0_ps` 独占；`pcie@fe190000` disabled）；`sata@fe220000/fe230000` disabled |
| SATA/PCIe 供电 | `pcie-sata-pwr`（标准 regulator-fixed，**GPIO4_C4 低有效**，boot-on/always-on）；原厂 `rkxx_user_gpio` 私有节点主线无对应驱动，不建 |
| 存储 / SDIO WiFi | eMMC `mmc@fe2e0000`（HS400 ES）＋ TF `mmc@fe2c0000`；SDIO WiFi `mmc@fe2d0000`（`sdio_pwrseq`，reset GPIO0_C4 低有效，LPO 共用 HYM8563） |
| 调试串口 | `serial@feb50000` + `uart2m0-xfer`（GPIO0_B5/B6）→ ttyS2 1500000n8；`/chosen` 无 bootargs（树内无 fiq-debugger） |
| 面板灯 | `/leds/work`（GPIO3_B7，heartbeat），由 board.json 声明给飞牛 led-set |
| 风扇 | `pwm@fd8b0020`（pwm2，`pwm2m2`，GPIO4_C2，20kHz）+ `pwm-fan`；EVB `pwm@febe0010`（pwm9）关闭（避免抢 SD 引脚） |
| 背光 / 显示 | 背光 `pwm13`（`pwm13m1`，25kHz，`enable-gpios = GPIO4_A7`，供电 `vcc3v3-lcd-edp0` GPIO2_C4 高有效）；eDP0 `edp@fdec0000` okay（`edp-panel`，`force-hpd`，接 vp2）；HDMI1 `hdmi@fdea0000` okay（`enable-gpios = GPIO4_B7`，接 vp1）+ `hdmi1-sound` + `hdmi1-con`；DSI0/HDMI0 关闭（原厂 DSI 面板走私有初始化序列，主线无通用驱动） |
| 音频 | `rt5616@1b`（i2c8）+ `rt5616-sound`（标准 `simple-audio-card`，`hp-det-gpios = GPIO2_B5`，`mclk-fs = 512`） |
| 蓝牙 | `uart7`（`uart7m1_xfer + ctsn/rtsn`）已启用；原厂 `bluetooth-platdata` 未标型号，**暂不挂 serdev**，确定型号后再补 |
| RTC | HYM8563（`i2c6` 0x51），中断 GPIO0_B0（`hym8563_int`） |
| 电源 | `vcc5v0-host`（GPIO4_C3 高有效，常开）、`vcc5v0-otg`（GPIO4_C1 高有效，供 `u2phy0_otg`）、`vcc3v3-lcd-edp0`（GPIO2_C4）、`vcc3v3-lcd0-n`（GPIO1_C4）、`vcc_1v1_nldo_s3`、`pcie30_avdd*` 等；`i2c0` 有 rk8602@42 + rk8603@43、`i2c2` rk8602@42（vdd_npu） |
| 看门狗 | SoC `watchdog@feaf0000` 显式 disabled（原厂即关闭） |
| 通用外设控制器 | 按原厂启用事实补齐：`i2c3`（i2c3m0_xfer）、`i2c4`（i2c4m3_xfer）、`i2c7`（i2c7m0_xfer）、`uart0`（uart0m2_xfer）、`uart1`（uart1m1_xfer）、`uart3`（uart3m2_xfer）、`uart6`（uart6m1_xfer）、`uart8`（uart8m0_xfer）、`uart9`（uart9m1_xfer）均 okay |
| 加速器 | GPU `rockchip,rk3588-mali-csf` / `arm,mali-valhall`；NPU `npu@fdab0000` 三核聚合（`core_mask = all`）；VPU/RGA/JPEG/MPP-SRV/AV1/crypto 均 okay；`usbdp_phy0/1` `dp-lane-mux = <2 3>` |
| U-Boot 载荷 | `uboot/zysj-2288a-first16m.bin`（**标准 A 统一引导件**：本板原厂 RKNS loader @0x8000 + ai-733 已验证 armbian 2017.09 FIT @0x800000；原厂 Android FIT 已弃用，换件待上板验证，详见 `uboot/README.md`） |
| 成熟度 | 待实机验证（unverified；DTB 为 6.18.18 完整树源码产物，原厂 12.0 DTB 仅作硬件事实） |

## 关键事实：为什么不开 GMAC、SATA 为什么特殊

1. **双网口不是 RK3588 GMAC。** 原厂 Android DTB 里两路 GMAC 全是 disabled、连 pinmux 都没配；
   但安卓实机两个 RJ45 都能跑满千兆。原厂真值里同时启用的只有 `pcie@fe170000` / `pcie@fe180000`
   两路 PCIe 2x1，并各自带 reset-gpios —— 两口是 PCIe 网卡。若按 GMAC 方案启用 GMAC，
   就会抢走 SDIO WiFi、音频、风扇、摄像头、蓝牙、USB 的焊盘，且与安卓实机现象矛盾。
   因此本板 **保持 GMAC disabled、不做任何焊盘让位**，直接沿用原厂两路 PCIe。
2. **SATA0 的 DTB 配置本身是通的**（`sata@fe210000` okay + combphy0，`pcie@fe190000` disabled），
   但电源使能 `pcie_sata_pwr = GPIO4_C4` 低有效只存在于 Android 私有节点 `rkxx_user_gpio`，
   飞牛 6.18 上游内核没有该驱动。板级 DTS 不建私有节点，直接以标准 `pcie-sata-pwr`
   regulator-fixed 常开把 GPIO4_C4 拉低，同时给两路 PCIe 网卡与 SATA 供电。
3. **安卓实机「插 SATA 盘开不了机」** 属供电/上电时序硬件现象：DTS 只能保证使能脚被拉低，
   若插盘仍导致无法开机或掉电，需硬件侧解决（改供电/换盘/限流），不是 DTB 能修的。
   上板必须按下面清单实测并记录结果。

## 按 6.18.18 树重写时补齐 / 有意不建

- **补齐（原厂启用且树内有等价节点）**：`i2c0/2/3/4/6/7/8`、`uart0/1/3/6/7/8/9`、`pwm2/pwm13`、
  `sdhci/sdio/sdmmc`、`sata0`、`pcie2x1l0/l1`、`edp0 + edp-panel`、`hdmi1 + hdmi1_sound`、
  `rt5616` 声卡、`hym8563` RTC、LED/风扇/adc-keys、`&wdt disabled`、`pcie-sata-pwr`、
  `usbdp_phy0/1`。
- **有意不建（树内无驱动/绑定，不伪造节点）**：
  - 厂商 `rkxx_user_gpio`（主线无驱动，用标准 regulator 表达其 GPIO 事实）；
  - 厂商 `simple-panel-dsi` 面板初始化序列（主线无通用驱动 → `dsi0` 保持 disabled）；
  - `wireless-wlan` / `bluetooth-platdata` 包装节点（WiFi 用 `&sdio + sdio_pwrseq`，BT 只启 `uart7`）；
  - 摄像头 / 触摸 / 陀螺仪等外设私有节点（树内无对应绑定）；
  - 原厂 `pwm-fan` 的 `rockchip,temp-trips` 私有扩展（温控由用户态按 board.json 调速）。

## 上板验收清单（未做之前不得宣称完成）

```bash
# 1) 串口 1500000 8N1 看 U-Boot 与内核启动（uart2 m0）
# 2) 两个千兆口是否按 PCIe 网卡枚举、能否跑满千兆
lspci -nn                         # 期望两路 Ethernet controller（Realtek 10ec:8168/8125 等）
ip -br link; for i in /sys/class/net/eth*; do \
  echo "$i $(cat $i/operstate) $(cat $i/speed 2>/dev/null)"; done
ethtool eth0 2>/dev/null | grep -E 'Speed|Link detected'
# 3) SATA 是否上电认盘（先不插盘看 AHCI，再插盘看 link/掉电）
dmesg | grep -iE 'ahci|ata[0-9]|sata|combphy'
lsblk
# 4) 外设保留：SDIO WiFi / 音频 / 风扇 / LED / 显示
ls /sys/bus/sdio/devices/; ls /sys/class/leds/; cat /sys/class/thermal/thermal_zone0/temp
dmesg | grep -iE 'edp|hdmi|rt5616|hym8563'
# 5) NPU 三核 / AV1 / crypto
dmesg | grep -iE 'rknpu|rkv|rk_crypto|rk_crypto2'; cat /sys/kernel/debug/rknpu/load 2>/dev/null
```

## 本板目录

| 位置 | 内容 |
|---|---|
| `board.toml` | 板级契约（真值指纹、载荷、env、board_json、rknn、注入件、门禁） |
| `dts/rk3588-zysj-2288a.dts` | **板级 DTS 源码**：按 6.18.18 完整树重写，树内 dtc 编译即冻结真值 |
| `dts/rk3588-zysj-2288a-delta.dts` | 标准 D 板级增量（当前为空；将来改动写 `&{/路径}` 并跑 `bash common/build-dtb.sh zysj-2288a`） |
| `assets/board.json` | 飞牛用户态板级配置：work LED / pwm-fan / NPU core_mask=all |
| `gates/dts-gate.sh` | DTB 硬门禁（唯一入口，带 `--selftest` 负例） |
| `refs/` | 冻结真值 DTB + 反编译 + SHA256SUMS + 真值来源说明 + `prebuilt/` 预编译存档 |
| `uboot/` | 标准 A U-Boot 载荷（本板 RKNS loader + ai-733 已验证 armbian 2017.09 FIT 重排）+ 说明 + SHA256SUMS（飞牛启动待上板验收） |
| `docs/align-report.md` | 硬件事实 → 6.18.18 板级 DTS 逐子系统对照表 |

## 与标准骨架的差异

- 真值 `origin = "kernel-tree"`：由 6.18.18 完整树源码重写并编译，原厂 12.0 DTB 仅作只读硬件事实；
  `caliber-gate` advisory（0 差异，待上板验证后再切 enforce）；`official-parity` 仅 2 处 SoC 级
  PMU 中断号缺口（`/pmu-a55`、`/pmu-a76 interrupts`，与 `dc-a588` 同源，非板级差异）。
- U-Boot 载荷已换为标准 A 引导件（本板原厂 RKNS loader + ai-733 已验证 armbian 2017.09 FIT；原厂 Android 2017.09 FIT 已弃用），飞牛启动、双网口与 SATA 仍需上板验收。
- `[verified].status = "unverified"`。
