# truth/ —— 本板取证基线（`factory-dtb`）

`[truth].kind = "factory-dtb"`：基线来自**原厂整机固件提取的板级 DTB**，
不是设计稿，也不是本仓 DTS 编出来的同源件。只提供**硬件事实**（引脚/供电/外设地址/
复位脚/原厂启用状态），不作 vendor 6.1 的构建基线。

## 文件与指纹

| 文件 | 说明 |
|---|---|
| `rk3588-zysj-2288a-factory.dtb` | 原厂 Android 12 板级 DTB 提取件，1555 节点，279,642 B，sha256 `dc5303e2263576c9a756a218bb97d08c1e3380d1151b20afc228c3eb0b56ed3e` |
| `rk3588-zysj-2288a-factory.dts` | 上面 DTB 的反编译件（`dtc -I dtb -O dts`），供人读与事实提取 |
| `facts.md` | `tools/factory-facts.py` 自动提取的硬件事实表 |
| `facts.json` | 同上的结构化版本 |
| `SHA256SUMS` | 以上 4 个文件的指纹，门禁与人工核对用 |

来源：原厂 Android 12 固件
`update-rk3588(12.0.1_#6286_2288a-v2.0)-lvds_edp_hdmi_1920_1080` 的板级 DTB
（原始提取件即归档件，未重编；与本仓 `[truth].source` 一致）。

## 为什么 `[gates].audit = "none"`

原厂树是 **Android 12** 口径，本仓构建走 **vendor 6.1**（不同 dtsi 与驱动绑定）：

- 原厂 `chosen` 写死 `bootargs`、`fiq-debugger` okay，6.1 必须删/关；
- 原厂 PCIe `reg-names` 只有 `pcie-apb/pcie-dbi` 两段、缺 `config`（6.1 会 Oops）；
- 原厂板级节点大量使用厂商私有包装（`rkxx_user_gpio`、`wireless-wlan`、`bluetooth-platdata`、
  `simple-panel-dsi` 等），vendor 6.1 用标准 regulator / mmc-pwrseq / simple-panel 等绑定替代；
- 原厂节点数 1555（>900），是整棵 SoC 树，6.1 板级只写最小覆盖、绝不整棵搬。

因此 Android 12 真值树与 6.1 编出的 DTB **不能逐属性全树比对**，`audit=none` 是显式登记的事实，
不是漏配。要防的回归由两层守：

1. `truth/facts.md`（从原厂真值自动提取的硬件事实）；
2. 板级判据 `tools/boards/zysj-2288a-parity-check.py`（210 条断言，覆盖身份/启动链/
   双网口 PCIe/存储与 SATA/板级供电/面板与 eDP 时序/显示/音频/RTC/USB/加速器与 disabled 项）。

## 怎么补实机真值（把基线升到 `run-capture`）

整机上板启动后，在目标板上打包运行中的 FDT：

```bash
# 在目标板上（拿到 multi-user.target 后）
dtc -I fs -O dts /proc/device-tree > rk3588-zysj-2288a-run.dts
dtc -I dts -O dtb rk3588-zysj-2288a-run.dts -o rk3588-zysj-2288a-run.dtb
sha256sum rk3588-zysj-2288a-run.dtb > SHA256SUMS.run
```

把运行件放进本目录，`board.toml` 的 `[truth]` 改为 `kind = "run-capture"`（填新
`dtb`/`dts`/`sha256sums` 与 `source` 日期），并同步更新本文件与指纹；
`[gates].audit` 只有拿到独立基线后才允许从 `none` 升到 `hardware-truth`。

## 本板仍需实机确认的硬件事实

- 两个 PCIe 网口的具体型号与驱动匹配（尤其 `pcie2x1l0` 未知型号）；
- `pcie-sata-pwr`（GPIO4_C4 低有效）与 SATA 插盘稳定性；
- eDP `simple-panel` 时序 / `force-hpd` / pwm13 背光；
- RT5616 声卡与 HDMI1 声卡；
- SDIO WiFi 模组型号（当前未登记无线）与蓝牙型号；
- HYM8563 中断、USB OTG vbus、LED GPIO3_B7 丝印对应。
