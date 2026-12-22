# 众云世纪 ZYSJ2288A（RK3588）（`zysj-2288a`）· iNextOS 板级入口

> 状态：**未上板验证**（只有仓内静态门禁全绿，`[wireless].verified = false`）。
> 不得据此宣称可启动、双网口/SATA 或任一外设已通；上板验收清单见文末。

| 项 | 值 |
|---|---|
| 板 id | `zysj-2288a` |
| SoC | `rk3588` |
| 板级设备树 | `dts/rk3588-zysj-2288a.dts` |
| 编出的 DTB | `rk3588-zysj-2288a.dtb`（`[build].boot_fdt_file = rockchip/rk3588-zysj-2288a.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`rk3588-generic_defconfig` |
| 取证基线 | `factory-dtb` —— 原厂 Android 12 固件 `update-rk3588(12.0.1_#6286_2288a-v2.0)-lvds_edp_hdmi_1920_1080` 的板级 DTB（1555 节点），见 `truth/README.md` |
| 全树审计 | `none`（原厂 Android 12 vs vendor 6.1 跨内核线，没有同线基线可做逐属性审计） |
| 网口 | 两个千兆口**均为 PCIe 网卡**：eth0 = `pcie2x1l0`（`0002:21:00.0`，reset GPIO1_B4）；eth1 = `pcie2x1l1`（`0003:31:00.0`，reset GPIO4_A2 + `rtl8111_isolate`）；原生 GMAC0/GMAC1 保持 disabled；管理口 eth0（`192.168.100.1`） |
| 无线 | 原厂有 SDIO WiFi 槽但未标型号，本仓暂不登记（`enabled=false`，`wireless_kind=none`）；DTS 保留 `&sdio` + `sdio_pwrseq` |

## 板级事实（全部可追到 `truth/facts.md` 或原厂 DTB）

| 项 | 值 |
|---|---|
| model / compatible | `Rockchip RK3588 ZYSJ 2288A V10 Board` / `rockchip,rk3588-ZYSJ-2288A-v10`, `rockchip,rk3588-evb1-lp4-v10`, `rockchip,rk3588` |
| 启动链 | `serial@feb50000`（uart2，ttyS2 1500000n8）；`/chosen` 无 bootargs；fiq-debugger 不存在 |
| 双千兆 PCIe | **两口完全按原厂 DTB 对齐，并按 `docs/pitfalls/02 §2.1` 补全上电阻断链**：`pcie2x1l0`（`fe170000`，ok，domain 2，bus 0x20-0x2f，max-link-speed 2，num-lanes 1，phys = combphy1_ps，reset GPIO1_B4 高有效，独立 `pcie2x1l0-perstn` pinctrl func0/pull-none，`vpcie3v3-supply = pcie-sata-pwr`）；`pcie2x1l1`（`fe180000`，ok，domain 3，bus 0x30-0x3f，max-link-speed 2，num-lanes 1，phys = combphy2_psu，reset GPIO4_A2 高有效，独立 `pcie2x1l1-perstn` + `rtl8111_isolate` 两组 pinctrl，`vpcie3v3-supply = pcie-sata-pwr`）；`pcie2x1l2` / `pcie3x4` / `pcie3x2` 全 disabled；两口 3.3V 由常开的 `pcie-sata-pwr`（GPIO4_C4 高有效，上游 `vcc12v-dcin` 常开）提供；`blacklist_modules = r8168`（RTL8111 统一走内核 r8169） |
| 原生 GMAC | `ethernet@fe1b0000`（gmac0）与 `ethernet@fe1c0000`（gmac1）原厂即 disabled，保持关闭（两路 RJ45 是 PCIe 网卡，不是 GMAC） |
| SATA | `sata@fe210000` ok（compatible `rockchip,rk-ahci` + `snps,dwc-ahci`，phys = combphy0_ps，`PORT_IMPLEMENTED=1`，单口）；`sata@fe220000/fe230000` disabled；`combphy0/1/2`（`phy@fee00000/fee10000/fee20000`）均 ok。**原厂 Android 实机存在「插上 SATA 盘就开不了机/花屏」的供电硬件现象**：DTS 只能保证控制器/PHY/使能脚，修不了 SATA POWER JACK 的线序、带载与 12V 压降；详见下方「SATA 供电核对」 |
| SATA/PCIe 供电 | `pcie-sata-pwr`（regulator-fixed，GPIO4_C4 **高有效**，always-on/boot-on，pinctrl `pcie_sata_pwr_en`）；`system-5v0-en`（GPIO1_PB1 高有效常开，pinctrl `system_5v0_en_pin`）、`system-3v3-en`（GPIO3_PD5 高有效常开，pinctrl `system_3v3_en_pin`）——三者替代原厂私有节点 `rkxx_user_gpio` 的默认输出（1=高=开） |
| 存储 | eMMC `mmc@fe2e0000`（bus-width 8，HS400 ES）；SDIO `mmc@fe2d0000`（bus-width 4，non-removable，no-sd/no-mmc，supports-SDIO，sd-uhs-sdr104，`mmc-pwrseq = sdio_pwrseq`）；TF `mmc@fe2c0000`（bus-width 4，no-sdio/no-mmc，disable-wp） |
| SDIO 上电时序 | `sdio-pwrseq`（mmc-pwrseq-simple，reset GPIO0_C4 低有效，`clocks = hym8563`，post-power-on-delay 200ms） |
| 显示 | eDP0 `edp@fdec0000` ok（`force-hpd`，接 `hdptxphy0`）+ `panel-edp0`（simple-panel，1920x1080@148.5MHz，129×171mm，回指 eDP0 port@1）；HDMI1 `hdmi@fdea0000` ok（enable GPIO4_B7，pinctrl 首项 hdmim2_tx1_cec，接 hdptxphy_hdmi1）；HDMI0 / DP0 / hdmiphy@fed60000 / hdptxphy1 全 disabled |
| 背光 / 面板灯 / 风扇 | 背光 `pwm@febf0010`（pwm13，25kHz，enable GPIO4_A7，pwm-names `lvds`，供电 `vcc3v3-lcd-edp0`，默认亮度 200）；原厂 5.10 为双路 `pwm5`(mipi)+`pwm13`(lvds)，本机走 eDP/LVDS 面板（`panel-edp0`），只接 `lvds` 一路（6.1 主线 pwm-backlight 只取单路，避免误取 mipi 路；原厂私有 `bl-*` 属性不迁）；`pwm5`/`pwm9`/`pwm15` 保持 disabled；面板灯 `/leds/work` = GPIO3_B7 高有效，heartbeat；风扇 `pwm@fd8b0020`（pwm2，20kHz）+ `pwm-fan` |
| 音频 | RT5616（i2c8@0x1b）+ `rt5616-sound`（simple-audio-card，hp-det GPIO2_B5，mclk-fs 512）；`hdmi1-sound`（rockchip,hdmi，mclk-fs 128）；`hdmiin-sound`（rockchip,hdmi，cpu = i2s7_8ch，codec = `hdmirx_ctrler`，卡名 `rockchip,hdmiin`） |
| HDMI IN | `hdmirx-controller@fdee0000` ok（原厂启用）：`#sound-dai-cells = 1`、`hpd-trigger-level = 1`、det GPIO1_PD5 低有效、`pinctrl-0 = hdmim1_rx + hdmirx_det` |
| 供电 | `vcc5v0-host`（GPIO4_C3 高有效，always-on）、`vcc5v0-otg`（GPIO4_C1 高有效）、`vcc3v3-lcd-edp0`（GPIO2_C4 高有效，boot-on）、`system-5v0-en`（GPIO1_PB1 高有效常开）、`system-3v3-en`（GPIO3_PD5 高有效常开）；`u2phy0_otg` vbus = `vcc5v0-otg`，其余 u2phy 口 phy-supply = `vcc5v0-host` |
| RTC | HYM8563（i2c6@0x51，wakeup-source，pinctrl `hym8563_int`，中断 GPIO0_B0 低有效），同时给 SDIO 供 32.768kHz 时钟 |
| 蓝牙/无线 | `uart7` 已启用；按原厂补齐 `wireless-bluetooth`（bluetooth-platdata：reset GPIO3_PB1、wake GPIO0_PA0、wake_host_irq GPIO3_PB4、uart_rts GPIO3_PC2 低有效、32k 时钟 HYM8563、pinctrl 4 组）与 `wireless-wlan`（wlan-platdata：host_wake GPIO0_PB2、poweren GPIO0_PC4）；原厂 `wifi_chip_type` 为空串未标型号，本仓无线仍登记 `enabled=false`，不挂 WiFi 驱动/不挂 BT serdev |
| 看门狗 | SoC `watchdog@feaf0000` 显式 disabled（原厂即关闭） |
| USB | `usbdrd3_0`（dwc3_0，otg）与 `usbdrd3_1`（dwc3_1，host）ok；`usbhost3_0` disabled；`usbdp_phy0/1` 与 u3 口 ok（`dp-lane-mux = <2 3>`） |
| 加速器/媒体/CAN/休眠 | GPU `arm,mali-bifrost`（kbase）；NPU `rockchip,rk3588-rknpu` + IOMMU；AV1D 保持原厂 disabled（仅 `av1d_mmu` okay）；JPEGE（ccu+4 core）、RGA3（2 core）、RGA2、VEPU、AVSD 按原厂 okay；CAN 按原厂只启用 `can1`（`can1m1_pins`），`can0/can2` disabled；`rockchip-suspend` okay（sleep-mode-config=0x1 仅 ARMPD，wakeup-config=0x100 仅 GPIO） |

## SATA 供电核对（2026-12-23 增补）

**先给结论**：这块板的 SATA 盘供电不走标准 15pin ATX 口，而是板载 **4pin 2.0mm SATA POWER JACK**；DTS 里只体现控制器 `sata0`+`combphy0_ps` 与 3.3V/使能 GPIO，**5V/12V 的线序、带载和压降是硬件链路，DTB 无法修复**。两块板插盘都出现不启动/花屏，且原厂 Android 同现象，优先按硬件供电排查，不要先怀疑 DTB。

### 原厂规格书的接口定义（众云世纪 ZYSJ-2288A 规格书）

| SATA POWER JACK 序号 | 定义 | 属性 |
|---:|---|---|
| 1 | 5V | 输出 |
| 2 | GND | 地线 |
| 3 | GND | 地线 |
| 4 | 12V | 输出 |

- 座子间距 **2.0mm**，不是普通 SATA 15pin 电源口；配套线束必须按上表 1=5V、2/3=GND、4=12V 一一对应。
- 若线束/转接头把 12V 与 5V 对调（或 GND 错位），轻则不认盘/保护，重则烧硬盘，**不要靠猜或试插**。
- 3.5 寸机械盘还需要 12V（spin-up 峰值约 1.5–2A），规格书电源适配器标称 12V 2A–5A；只用 2A 头或细线时，盘启动瞬间 12V 被拉低会连带背光/显示 12V 抖动 → 花屏或掉电重启。3.5 寸盘建议 12V/5A 以上适配器+短粗线；2.5 寸盘只吃 5V，才适合从主板 5V 插口/外部 5V 单独取电（必须共地，且不要与板载 SATA 5V 并接反灌）。
- 若改从外部 5V 给 2.5 寸盘供电：SATA 15pin 只接 5V 与 GND（7–9 为 5V、4–6/10–12 为 GND，13–15 的 12V 留空），外部电源地与主板地必须相连；这是隔离 5V 供电的验证手段，不是长期飞线方案。
- 主板 5V 插口/扩展口的 5V 与 3.3V 使能由原厂私有 GPIO `system_5v0_en`（GPIO1_PB1，默认值 1=高=开）与 `system_3v3_en`（GPIO3_PD5，默认值 1=高=开）控制；本 DTS 已按高有效常开补成 regulator，避免主线漏开这两路外设供电。

### 上板先量再插（不接盘）

1. 断电：用万用表二极管/通断档确认所配 SATA 电源线 4 个针脚与上表一致，且 5V/12V 之间、对 GND 无短路。
2. 空载上电（**不插盘**）：万用表直流档，黑表笔接 GND（pin2/3），红表笔量 pin1 应约 +5V、pin4 应约 +12V；反了/为 0 就绝不能插盘。
3. 不插盘启动：`dmesg | grep -iE 'ahci|ata[0-9]|sata|combphy'` 应能看到 AHCI 控制器与 combphy0；`lsblk` 无盘属正常。
4. 若空载 5V/12V 正常、AHCI 也正常，再换 12V/5A 电源适配器+确认线序后插盘；仍花屏/掉电则用外部 5V（仅 2.5 寸盘）隔离 5V 供电再试。若插盘瞬间 12V 明显跌落或板子重启，属主板 SATA 供电/12V 走线带载能力问题，需硬件侧处理（改供电/限流/换盘），不是 DTB 能修的。
5. 原先旧适配把 `pcie_sata_pwr`（GPIO4_C4）当低有效拉低；复核原厂 `rkxx_user_gpio` 同节点 `lcd_bl_en`/`usb_pwr` 与标准节点 `/backlight`(PA7 高有效)、`/vcc5v0-host`(PC3 高有效) 的默认电平后，已纠正为高有效常开（1=高=开）。该脚只控 3.3V/使能，不直接决定 5V/12V 功率，所以即使纠正也解决不了线序/带载问题。

## 本板特有件

| 件 | 说明 |
|---|---|
| `extensions/zysj-2288a-roceos.sh` | 自动生成的 roceos 薄壳（`ROCEOS_WIRELESS_KIND="none"`），实现收敛在 `common/roceos-standard.inc`，不手写装机逻辑 |
| `truth/rk3588-zysj-2288a-factory.dtb` | 原厂 Android 12 板级真值（归档件，仅作硬件事实，不作 6.1 构建基线） |
| 板级 extras / assets / overlay / kernel patch | **无**（默认 0 偏离；`official-deviations.toml` 中本板无登记条目） |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（身份 / 网络口序 / 无线 / 取证状态 / 门禁） |
| `dts/rk3588-zysj-2288a.dts` | vendor 6.1 板级 DTS（最小覆盖，公共层 include 末尾引入） |
| `extensions/zysj-2288a-roceos.sh` | **生成物**（`python3 tools/genboard.py` 生成，禁止手改） |
| `config/boards/zysj-2288a.csc` | **生成物**（同上） |
| `truth/README.md` | 取证基线来源、指纹与「为什么跨内核只做硬件事实不做全树审计」 |
| `truth/facts.md` | 原厂 DTB 自动提取的硬件事实表 |
| `docs/README.md` | 本文件 |
| `LEGACY-README.md` | 旧 `linyueweia/lyw-fn` 仓 ZYSJ2288A 的 README 原文（历史留档，路径是旧布局） |
| `tools/boards/zysj-2288a-parity-check.py` | 本板 DTB 判据（219 条，`--selftest` 正例全绿 + 每条负例有效） |

## 判据与门禁

- 板级判据：`python3 tools/boards/zysj-2288a-parity-check.py <dtb>` / `--selftest`
- 契约与骨架：`python3 tools/framework-lint.py`、`python3 tools/contract-gate.py zysj-2288a`
- 6.1 静态契约：`python3 tools/kernel-contract-check.py boards/zysj-2288a/dts/rk3588-zysj-2288a.dts --board zysj-2288a`
- 一键：`python3 tools/adapt-board.py zysj-2288a --with-dtb --full`、`bash tools/verify-all.sh`
- 本板 0 偏离：没有 overlay / kernel patch / 私有扩展 / extras 钩子。

## 上板验收清单（未做之前不得宣称完成）

```bash
# 1) 串口 1500000 8N1 看 U-Boot 与内核到 multi-user.target（uart2）
# 2) 两个千兆口是否按 PCIe 网卡枚举、驱动与口序
lspci -nn; lspci -k                        # 期望两路 Ethernet controller，确认 pcie2x1l0 型号
ip -br link; for i in /sys/class/net/eth*; do echo "$i $(cat $i/operstate)"; done
ethtool eth0 2>/dev/null | grep -E 'Speed|Link detected'
# 3) SATA 上电与认盘（先不插盘看 AHCI，再插盘看 link/掉电）
dmesg | grep -iE 'ahci|ata[0-9]|sata|combphy'; lsblk
# 4) eDP 面板 / 背光 / HDMI1 / 音频
dmesg | grep -iE 'edp|hdmi|rt5616|hym8563'; ls /sys/class/backlight/
# 5) SDIO / RTC / LED / 风扇 / USB
ls /sys/bus/sdio/devices/ 2>/dev/null; ls /sys/class/leds/; dmesg | grep -iE 'mmc2|fe2d0000|rt5616'
# 6) 加速器
dmesg | grep -iE 'mali|rknpu|iommu|rkv'; cat /sys/kernel/debug/rknpu/load 2>/dev/null
```

## 未实机验证项（诚实清单）

1. **启动**：整机镜像尚未在 ZYSJ2288A 上启动验收，不能宣称可启动。
2. **两个 PCIe 网口**：`pcie2x1l0` 上现有什么型号的网卡未知（原厂 DTS 无私有驱动名标注，需 `lspci` 确认）；`pcie2x1l1` 按 RTL8111 走 r8169，`rtl8111_isolate` 隔离时序需实测；eth0/eth1 顺序与管理口按 `pcie2x1l0 → pcie2x1l1` 推定。镜像需带 r8169 及 `rtl_nic` 固件并确认 `r8168` 被 `install /bin/false` 拦住（`ethtool -P` 应得到稳定 MAC），两口都需 `ip -br link` + `ethtool` 实测千兆 link 与打流。
3. **SATA**：`sata0` 与 `pcie-sata-pwr`（GPIO4_C4 高有效）、`system-5v0-en`（GPIO1_PB1 高有效）、`system-3v3-en`（GPIO3_PD5 高有效）已按原厂事实接好，但**原厂 Android 实机就有「插上 SATA 盘就开不了机/花屏」的硬件现象**；先按「SATA 供电核对」空载量 5V/12V 与线序、确认 12V/5A 适配器，再插盘。插盘异常属供电硬件问题，DTS 无法修复。
4. **eDP 面板与背光**：`simple-panel` 时序（1920x1080@148.5MHz）、`force-hpd`、pwm13 背光与 `vcc3v3-lcd-edp0` 上电顺序均未实机确认；原厂 `pwm5`(mipi 背光)/`pwm9`/`pwm15` 本适配未启用，如接 MIPI 屏需按原厂补 `&pwm5` + `pwm5m1_pins` 并确认 6.1 pwm-backlight 多路语义。
5. **HDMI1 与音频**：HDMI1 enable GPIO4_B7、RT5616（i2c8@0x1b、hp-det GPIO2_B5、mclk-fs 512）与 `hdmi1-sound` 未实机验证。
6. **SDIO WiFi**：型号未标、未登记无线（`enabled=false`）；`&sdio` + `sdio_pwrseq` 仅保留硬件槽，本仓不加载 WiFi 驱动。
7. **蓝牙**：`uart7` 已启用但未挂 serdev，待确认模组型号。
8. **RTC / USB / LED / 风扇**：HYM8563 中断极性、`usbdrd3_0` OTG 与 vbus 关系、`/leds/work` GPIO3_B7 丝印对应、pwm2 风扇均待实机核对。
9. **AV1D**：保持原厂 disabled；若需要 AV1 硬解再显式打开并补判据。
10. **HDMI IN / CAN / 媒体 / 休眠**：`hdmirx_ctrler` + `hdmiin-sound`、`can1`（`can1m1`）、JPEGE/RGA3/RGA2/VEPU/AVSD、`rockchip-suspend` 均按原厂 DTB 补齐并通过静态判据，但 HDMI RX 采集与声卡、CAN 收发、媒体硬编出流、挂起唤醒均未上板验证。
11. **无线 platdata**：`wireless-wlan`/`wireless-bluetooth` 已按原厂补 GPIO 事实与 pinctrl，但 `wifi_chip_type` 原厂为空、BT 型号未标，本仓仍 `enabled=false`，不加载 WiFi/BT 驱动；`clocks = refclko25_eth0_out` 未复刻（6.1 时钟语义待上板确认）。
