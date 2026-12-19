# Hinlink H88K（`hinlink-h88k`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `hinlink-h88k` |
| SoC | `rk3588`（RK3588 / 2.5GbE×2 + 千兆，实机 192.168.10.90 验收） |
| 板级设备树 | `dts/rk3588-hinlink-h88k.dts` |
| 编出的 DTB | `rk3588-hinlink-h88k.dtb`（`[build].boot_fdt_file = rockchip/rk3588-hinlink-h88k.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`rock-5b-rk3588_defconfig` |
| 取证基线 | **未取证（`none`）** —— 无出厂 DTB / 无实机提取树，见 `truth/README.md` |
| 全树审计 | `none`（没有基线就不能比，审计跳过是**显式登记**的事实） |
| 网口 | eth0/eth1 = 2.5G（`0004:41:00.0`、`0003:31:00.0`），eth2 = 千兆 `fe1b0000.ethernet`（LAN，管理口） |
| 无线 | 无（出厂无模组；DTS 保留 `wifi-regon` 轨，不产生 wlan0） |

## 本板特有件（换了别的板就不存在）

| 件 | 为什么必须有 |
|---|---|
| `overlay/roceos-ai/{server.py,roceos-ai.service}` | roceos-ai 必须用**官方新版**：旧版无模型时每 5 秒崩溃重启（实机 NRestarts=206），且 OTA 期间旧后端被提前拉起 → 升级假成功。sha256 由扩展内断言钉死。 |
| `[roceos].final_mount = "MOUNT"` | 本板 armbian 框架阶段 rootfs 挂载点是 `MOUNT`；公共层会先验证它确实是 rootfs 再动手 —— 拿错挂载点会把 `ln` 建到宿主机上，产出假绿。 |
| `[roceos].use_overlay_ai = true` | 上面那两件走 overlay，不走扩展内联。 |
| `extras/audio-naming.sh` | 声卡命名（本板 HDA/HDMI 混排，靠脚本归名）——复刻官方同名钩子。 |
| `extras/lcd-fw-initrd.sh` | 官方 initrd 固件钩子（240x135 SPI LCD 固件打进 initrd）——迁移时曾漏挂，2026-12-19 按官方原文恢复。 |
| `lyw-hh-clock` / `lyw-hh-leds` 扩展 | 时钟树与面板灯，属于本板硬件形态。 |

## 一处已收敛并改为官方口径的实现（别在板里再写一遍）

首启管理地址 `192.168.100.1` 由官方 `istorenext-init-network` 首启读 `/root/.default-network` 写入；
本板 `admin_ip_watchdog = false`（2026-12-19 对齐官方口径），构建期 `interfaces` 只留 `lo`、
**不安装任何常驻守护**。旧仓 `lyw-hh/extensions/lyw-hh-net.sh` 的守护已收敛到
`common/board-standard.inc` 的 `std_admin_ip_watchdog`，但默认关闭（仅声明 `bridge_name` 的
DSA 桥板 G68 例外会启用）。
板级只保留事实（`[network]`），**不要在 `extensions/` 里写第二份**。

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（口序铁律 / overlay / 挂载点 / 取证状态） |
| `dts/` | 板级 DTS |
| `extensions/` | `lyw-hh-roceos.sh` / `lyw-hh-clock.sh` / `lyw-hh-leds.sh`（薄壳） |
| `overlay/` | 构建期铺进 `userpatches/overlay/` 的件（roceos-ai 官方新版） |
| `extras/` | 板级钩子（声卡命名） |
| `truth/` | **无基线**，只有 `README.md` 说明为什么没有（诚实标注，不是漏） |
| `docs/H88K-适配工作流与判据.md` | 适配过程与判据清单（实机取证记录） |
| `LEGACY-README.md` | 迁移前旧仓 `lyw-hh` 的 README 原文 |
| `config/boards/hinlink-h88k.*` | **生成物**（`python3 tools/genboard.py hinlink-h88k`） |

## 改这块板时只动这几处

1. 板级事实 → `board.toml`，然后 `python3 tools/genboard.py hinlink-h88k`；
2. 断言 → `tools/boards/hinlink-h88k-parity-check.py`（`--selftest` 必须通过）；
3. 说明 → 本文件；
4. 收尾 → `python3 tools/framework-lint.py` + `bash tools/verify-all.sh`。

## 验收判据（实机）

> 2026-12-19 用户确认：本板全部实机验证项均已通过（H88K 偏离项维持登记，`hardware-required`）。

- 串口 `console=ttyS2,1500000` 到 `Reached target multi-user.target`；
- `ip -br link` 顺序：两个 2.5G 在前、千兆在后；首启由官方脚本在千兆口写 `192.168.100.1`，初始化后交还系统（单 IP）；
- 关机/重启正常（本板无 MCU 关机问题）；
- roceos-ai 起得来且 `NRestarts` 不增长（旧版会 5 秒一崩）。
