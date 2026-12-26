# truth/ —— 本板取证基线（`factory-dtb`）

`[truth].kind = "factory-dtb"`：基线来自**原厂整机固件提取的板级 DTB**，
不是设计稿，也不是本仓 DTS 编出来的同源件。只提供**硬件事实**（引脚/供电/外设地址/
复位脚/原厂启用状态），不作 vendor 6.1 的构建基线。

## 文件与指纹

| 文件 | 说明 |
|---|---|
| `rk3588-aiot-3588ied-factory.dtb` | 原厂 Android 5.10 板级 DTB **原件**，1097 节点，172,059 B，sha256 `c7a69d714f416bbc7e86dca48da304470965a3576793de146e4e448047c8d5de` |
| `rk3588-aiot-3588ied-factory.dts` | 上面 DTB 的反编译件（`dtc -I dtb -O dts`），供人读与事实提取 |
| `facts.md` | `tools/factory-facts.py` 自动提取的硬件事实表 |
| `facts.json` | 同上的结构化版本 |
| `SHA256SUMS` | 以上 4 个文件的指纹，门禁与人工核对用 |

来源：原厂 Android 5.10 固件 `3.boot.img` 里的 `rk-kernel.dtb`（与 recovery 分区的
`rk3588_smdt_3588IE_v10.dtb` 为同一文件），取自原厂硬件事实归档
`linyueweia/aiot-3588ied-factory-hardware-facts` 的 boot `/images/fdt`
（`原厂DTB_boot_images_fdt.dtb`）。本目录归档件是**逐字节原厂原件**，
sha256 `c7a69d714f416bbc7e86dca48da304470965a3576793de146e4e448047c8d5de`，
未做任何重编或改写——它是本板硬件事实的唯一来源。

> 历史说明：本目录曾用「SoC 级 `compatible` 对齐后重编」的 `ef695a99…` 作为基线，
> 该修正已全部撤销，恢复为原厂原件 `c7a69d71…`。

## 为什么 `[gates].audit = "none"`

原厂树是 **Android 5.10** 口径，本仓构建走 **vendor 6.1**（完全不同的 dtsi 与驱动绑定）：

- 原厂 `chosen` 写死 `bootargs`、`fiq-debugger` okay，6.1 必须删/关；
- 原厂 GPU 写 `arm,mali-valhall`，6.1 kbase 只认 `arm,mali-bifrost`；
- 原厂 PCIe `reg-names` 只有 `pcie-apb/pcie-dbi` 两段、缺 `config`（6.1 会 Oops）；
- 原厂 `fcs,*` 私有属性在 6.1 改名为 `rockchip,suspend-voltage-selector`；
- 原厂节点数 1097（>900），是整棵 SoC 树，6.1 板级只写最小覆盖、绝不整棵搬。

因此 5.10 真值树与 6.1 编出的 DTB **不能逐属性全树比对**，`audit=none` 是显式登记的事实，
不是漏配。要防的回归由两层守：

1. `truth/facts.md`（从原厂真值自动提取的硬件事实）；
2. 板级判据 `tools/boards/aiot-3588ied-parity-check.py`（211 条断言，覆盖身份/启动链/
   网口/PCIe/存储/LED/显示/无线/Type-C/音频/加速器/媒体/CAN/休眠/USB、关键 disabled 项，
   2026-12-25 按 iNextOS 6.1 实机日志补齐的 CPU/VOP/rkvenc OPP supply、pwm3 active、
   uart9/蓝牙引脚归属、sdio 属性，三路 PCIe compatible 只留 rockchip,rk3588-pcie /
   不含 snps,dw-pcie 的双向断言，以及 2026-12-26「主板范围（副板功能关闭）」29 条——
   蓝牙/ES8388 模拟音频/Type-C DP Alt-Mode/adc-keys/未用总线关闭项与保留的 HDMI1 音频断言）。

## 怎么补实机真值（把基线升到 `run-capture`）

整机上板启动后，在目标板上打包运行中的 FDT：

```bash
# 在目标板上（拿到 multi-user.target 后）
dtc -I fs -O dts /proc/device-tree > rk3588-aiot-3588ied-run.dts
dtc -I dts -O dtb rk3588-aiot-3588ied-run.dts -o rk3588-aiot-3588ied-run.dtb
sha256sum rk3588-aiot-3588ied-run.dtb > SHA256SUMS.run
```

把运行件放进本目录，`board.toml` 的 `[truth]` 改为 `kind = "run-capture"`（填新
`dtb`/`dts`/`sha256sums` 与 `source` 日期），并同步更新本文件与指纹；
`[gates].audit` 只有拿到独立基线后才允许从 `none` 升到 `hardware-truth`。

## 本板实机验收记录（2026-12-25 通过；2026-12-26 主板范围关闭后复核）

> 用户 2026-12-25 确认“完美了，实机验收完毕”；2026-12-26 按 `lyw-fn` 主板口径关闭副板功能
> （新 DTB sha256 `b2242b75…`）后实机复核通过：`journalctl -b -p err` 59 行均为已登记固定噪音
> （较关闭前 63 行少 4 行 ALSA udev GOTO），失败服务 0；关闭项节点不存在/disabled，保留项正常。
> truth 基线仍保持**原厂 5.10 取证件**（未升 `run-capture`，如后续需要运行态基线再按上节归档）。

- PCIe 网卡（`pcie2x1l2`）型号与 vendor 6.1 驱动匹配；
- AP6275P 的 PCIe 枚举与 `bcmdhd` 固件加载（`wireless-wlan` 绑定），`[wireless].verified = true`；
  2026-12-26 起蓝牙按副板功能关闭（`wireless-bluetooth`/pinctrl 组不存在、`uart9` disabled、无 `hci` 设备）；
- SMDT MCU（i2c6@0x62）喂狗与两个有线口的稳定 MAC 服务（偏离登记升为 `hardware-required`）；
- 4 颗 nca9555 LED 的丝印对应关系；
- Type-C / FUSB302：2026-12-25 原验收通过；2026-12-26 起 DP Alt-Mode 按副板功能关闭
  （`dp0`/`dp0_in_vp2`/`usbdp_phy0_dp`/`route_dp0` disabled，`mode-switch`/`altmodes`/`port@1`/DP 属性移除），
  保留 fusb302 + USB 角色/方向切换（`typec/port0` `data_role=host`、`power_role=source` 实机复核正常）；
- 双 eMMC 枚举：`mmc0` = sdhci（`fe2e0000`，8-bit）+ `mmc1` = sdio（`fe2d0000`，4-bit，原厂 `supports-emmc`，`mmc-pwrseq = sdio_pwrseq`）两颗均识别；
- AV1 硬解：原厂 5.10 把 `av1d@fdc70000` 设 disabled（节点资源完整且 `av1d_mmu` okay），
  2026-12-25 按用户要求板级启用 okay（6.1 `CONFIG_ROCKCHIP_MPP_AV1DEC=y`），
  重刷 `b42aef07…` DTB 后实机验收通过（libmpp `client 4` 提示消失）；AVSD 无 6.1 驱动保持 disabled；
- JPEGE/RGA3/RGA2/VEPU 硬编出流、`rockchip-suspend` 挂起唤醒；
- CAN：实板无 CAN 端子/收发器，OS 侧 `can0`（`fea50000`，DTS `&can0`）与 `can1`（`fea70000`，DTS `&can2`）均无用，**板级三路全 disabled**（见下节板级覆盖）；
  factory 原件中 `can@fea50000`/`can@fea70000` 的 `okay` 只作原厂固件历史取证，不代表本仓最终配置。

## 板级覆盖（不改取证原件）

取证原件（`rk3588-aiot-3588ied-factory.dtb/.dts` 及 `SHA256SUMS`）是原厂固件的**逐字节原件**，
不因板级决策回写；板级配置与原件不同的项在此登记：

| 节点 | 原厂取证原件 | 本仓板级配置 | 原因 |
|---|---|---|---|
| `can@fea50000` / `can@fea70000` | `okay` | `disabled` | 实板无 CAN 端子/收发器，OS 侧 `can0`（`fea50000`）与 `can1`（`fea70000`）均无用接口，板级三路全关（`can@fea60000` 原厂已 disabled） |
| `wireless-bluetooth`、`pinctrl/wireless-bluetooth`、`uart9` | 存在 / `okay` | 节点不存在 / `uart9` `disabled` | 2026-12-26 主板范围对齐 `lyw-fn`：蓝牙属副板功能不配置，仅保留 `wireless-wlan`（WiFi） |
| `es8388-sound`、`i2c7`（`audio-codec@11`）、`i2s0_8ch`、`i2s7_8ch`、`pinctrl/headphone` | 存在 / `okay` | 节点不存在 / 控制器 `disabled` | 2026-12-26 主板范围对齐 `lyw-fn`：ES8388 模拟音频属副板功能关闭，仅保留 HDMI1 声卡（`hdmi1-sound` + `i2s6_8ch`） |
| `adc-keys`、`saradc` | 存在 / `okay` | 节点不存在 / `saradc` `disabled` | 2026-12-26 副板功能关闭（仅保留 recovery `gpio-keys`） |
| `dp0`、`dp0` 端口 `endpoint@2`、`route-dp0`、`phy@fed80000/dp-port` | `okay` | `disabled` | 2026-12-26 Type-C DP Alt-Mode 属副板功能关闭；`usb-c-connector` 移除 `mode-switch`/`altmodes`/`port@1`，`usbdp_phy0` 仅保留 `orientation-switch` + `endpoint@0`（USB 角色/方向切换保留） |
| `i2c3`（`feab0000`）、`i2c8`（`feca0000`）、`uart0`/`uart1`/`uart4`/`uart7`、`i2s5_8ch` | 原厂多为 `okay`（`i2s5_8ch` 原厂 `disabled`） | `disabled` | 2026-12-26 未用通用总线/非主板功能关闭（原厂启用记录仅作取证事实） |
