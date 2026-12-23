# AI733（`ai-733`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `ai-733` |
| SoC | `rk3588`（RK3588 / LPDDR4X 8G / eMMC，innohi 电源管理 MCU 板） |
| 板级设备树 | `dts/rk3588-ai-733.dts` |
| 编出的 DTB | `rk3588-ai-733.dtb`（`[build].boot_fdt_file = rockchip/rk3588-ai-733.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`rk3588-generic_defconfig` |
| 取证基线 | `firmware-extract`：fnOS 6.18.18 实机固件提取树（`truth/`，最高真值） |
| 全树审计 | `hardware-truth`（`[gates].audit`，与 truth DTB 逐节点比） |
| 网口 | eth0 = PCIe RTL8168h `0003:31:00.0`（LAN），eth1 = `0002:21:00.0` |
| 无线 | AP6398S（SDIO，`mmc@fe2d0000`，brcmfmac），实机 wlan0 可连 |

## 本板特有件（换了别的板就不存在）

| 件 | 为什么必须有 |
|---|---|
| `extras/mcu-poweroff.sh` → `/usr/lib/systemd/system-shutdown/` | 12V 总轨由板载 MCU 掌权。内核 poweroff 只写 PMIC 的 DEVICE_OFF，MCU 没收到「正常关机」帧就把掉电判成异常、重新拉电 —— 用户看到「点关机 → 又自己开机」。正解是关机末段由用户态发 i2c 断电帧（`01 00 00 00 ff 00 00`），且只对 `poweroff`/`halt` 发，`reboot` 绝不发。 |
| `[leds]`（green=`LIGHT_BOARD_BLUE` GPIO2_B6，red=`LIGHT_BOARD_YELLOW` GPIO0_C5） | 之前 DTS 里没有 leds 节点 ⇒ 内核从未接管这两颗灯：红灯由 u-boot 点亮后没人熄灭，所以「开机红灯、系统起来了还是红灯」。现在由契约 + 判据双向钉住（DTS 里有 label、DTB 里引脚/trigger 全对）。 |
| 7 个 gpio-hog（GPIO2_C3 ext_3V3 等） | 两颗 RTL8168h 在 PCIe 上，缺电就 Link Fail（LTSSM 0x3），两个口全哑。 |
| 风扇 `pwm-fan` + `&pwm1` | `pwm-fan` 绑 `&pwm1`（PWM1 m1 = GPIO1_D3，period 50000ns），6 档 `0/50/100/150/200/255`，vendor 6.1 `rockchip,temp-trips` 产品曲线 **16/22/28/34/42℃ → 档位 1..5**（16℃起转 / 42℃全速）。**`&pwm1` 的 `pinctrl-names` 必须是 `"active"`**（vendor 6.1 `rockchip-pwm` 只 lookup `active`）；写成主线 6.18 的 `"default"` 时 probe 报 `No active pinctrl state` → pwm1 无 pwmchip → `pwm-fan: supplier fd8b0010.pwm not ready` 永远 deferred probe pending → 风扇任何温度都不转（2026-12-23 实机 dmesg 定位）。判据：`ai-733-parity-check.py` ⑨ 逐条钉死 pwm1 / pwm-fan / 温度全表。 |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（网口顺序 / 取证 / 扩展 / 关机帧 / 灯） |
| `dts/` | 板级 DTS（`#include "rk3588.dtsi"`，不自带 SoC 树） |
| `extensions/` | `ai733-roceos.sh`（薄壳，逻辑在 `common/roceos-standard.inc`） |
| `extras/` `assets/` | 关机钩子与其静态件（构建期铺到 `userpatches/assets/ai-733/`） |
| `truth/` | 取证三件套：DTB + DTS + SHA256SUMS + SOURCE（`README.md` 说明来源） |
| `docs/BOOT-CHAIN-PITFALLS.md` | 引导链踩坑记录（uboot → kernel 早期静默死亡那类） |
| `LEGACY-README.md` | 迁移前旧仓 `ai-ii` 的 README 原文（删库后唯一追溯） |
| `config/boards/ai-733.*` | **生成物**，由 `python3 tools/genboard.py ai-733` 出，不要手改 |

## 改这块板时只动这几处

1. 板级事实 → `board.toml`，然后 `python3 tools/genboard.py ai-733`；
2. 断言 → `tools/boards/ai-733-parity-check.py`（改完跑 `--selftest`，负例必须有效）；
3. 说明 → 本文件；
4. 收尾 → `python3 tools/framework-lint.py` + `bash tools/verify-all.sh`。

## 验收判据（实机）

> 2026-12-19 用户确认：本板已实机验证通过，MCU 关机可正常断电（点关机后不再自动上电）。

- 串口 `console=ttyS2,1500000` 到 `Reached target multi-user.target`；
- 绿灯 `heartbeat` 闪（常亮看不出卡死）、红灯灭；
- 点关机 → 机器停住，**不再自动上电**（MCU 收到断电帧）；点重启 → 必须正常重启；
- 两个网口 `ethtool -P` 稳定 MAC（不许 `Random ether addr`）；
- `iw dev` 出 `wlan0` 且能连。
