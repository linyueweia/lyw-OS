# KICKPI K1（`kickpi-k1`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `kickpi-k1` |
| SoC | `rk3568`（RK3568B2 / 软路由：SATA + NVMe + MaxIO 双千兆，实机 192.168.10.128 取证） |
| 板级设备树 | `dts/rk3568-kickpi-k1.dts` |
| 编出的 DTB | `rk3568-kickpi-k1.dtb`（`[build].boot_fdt_file = rockchip/rk3568-kickpi-k1.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`）+ **2 个本板独占内核补丁**，`radxa-e25-rk3568_defconfig` |
| 取证基线 | **未取证（`none`）** —— 无出厂/实机提取 DTB，见 `truth/README.md` |
| 全树审计 | `none`（无基线可比；实机事实靠 `docs/K1-实机取证.md` + 板级判据） |
| 网口 | eth0 = `fe010000.ethernet`（WAN），eth1 = `fe2a0000.ethernet`（LAN，管理口） |
| 无线 | 无（Seekwave SWT6621S 的驱动/固件/DT 支持已于 2026-10-14 移除） |

## 本板独占的内核补丁（写进别的板会改掉别人的内核行为）

| 补丁 | 缺了会怎样 |
|---|---|
| `general-drv-net-phy-maxio-mae0621a.patch` | 双千兆用自建 Maxio MAE0621A PHY 驱动；缺它 DWMAC 报 `DMA engine initialization failed`，两个口全哑。 |
| `rockchip-pm-domain-ack-warn.patch` | 域 idle 请求拿不到 ACK 时把 `panic` 降级为 `WARN`；原样 panic 会让整机 ~15.9s 挂死。 |

## 本板特有件

| 件 | 为什么必须有 |
|---|---|
| 7 个扩展：`-roceos` / `-kernel-config` / `-maxio` / `-net-roles` / `-module-selfheal` / `-nvme-selfheal` / `-update-guard` | 依次负责：板级 roceos 事实、内核配置片段、MaxIO 驱动装载、网口角色归一（MAC 各机不同，不能写死）、树外模块自愈、NVMe 自愈、升级守卫（OTA 期间不许旧后端抢先）。 |
| `[wireless].enabled = false` | 这是**登记事实**，不是漏写 —— 过去 SDIO WiFi 零应答，差异在内核不在 DT。 |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（口序 / 内核补丁 / 7 个扩展 / 取证状态） |
| `dts/` | 板级 DTS（2026-10-13 按官方模式重写，见文件头注释） |
| `extensions/` | 7 个薄壳扩展（逻辑在 `common/*.inc`，薄壳由 genboard 生成） |
| `extras/` | 已删除（原 nm-order 钩子给不存在的 NetworkManager 写 drop-in，2026-12-19 实机核对后收敛） |
| `truth/` | **无基线**，只有 `README.md` 说明（诚实标注） |
| `docs/K1-实机取证.md` | 实机事实：口序、MAC 行为、NVMe、SATA |
| `docs/K1-适配工作流与判据.md` | 适配流程与判据清单 |
| `docs/K1-启动链诊断-20261013.md`（+`-续`） | 早期静默死亡的诊断全过程（方法论价值最高） |
| `LEGACY-README.md` | 迁移前旧仓 `lyw-kk` 的 README 原文 |
| `config/boards/kickpi-k1.*` | **生成物**（`python3 tools/genboard.py kickpi-k1`） |

> 2026-12-19 收敛：原 nm-order 钩子（给 NetworkManager.service 写顺序 drop-in）因镜像
> `networking_stack = "none"`、无 NetworkManager（官方标准镜像同样不带）而无消费者，已删除并同步删台账条目；
> 本板现在无 extras 钩子，`[extras].hooks = []`。

## 改这块板时只动这几处

1. 板级事实 → `board.toml`，然后 `python3 tools/genboard.py kickpi-k1`；
2. 断言 → `tools/boards/kickpi-k1-parity-check.py`（`--selftest` 必须通过）；
3. 说明 → 本文件；
4. 收尾 → `python3 tools/framework-lint.py` + `bash tools/verify-all.sh`。

## 验收判据（实机）

- 串口 `console=ttyS2,1500000` 到 `Reached target multi-user.target`；
- `ip -br link`：eth0 = WAN（DHCP），eth1 = LAN（192.168.100.1）；
- 两个千兆口都能通（MaxIO 驱动加载，`dmesg | grep -i maxio` 有 probe 成功）；
- NVMe 与 SATA 盘都认得到（`lsblk`）；
- 点关机不挂死（pm-domain 补丁生效）。
