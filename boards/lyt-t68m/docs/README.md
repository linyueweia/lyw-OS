# LYT T68M（`lyt-t68m`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `lyt-t68m` |
| SoC | `rk3568`（RK3568 / 双 GMAC + 双 PCIe RTL8125 四口；本仓**方法论母本**，2026-10~11 多轮实机验收） |
| 板级设备树 | `dts/rk3568-lyt-t68m.dts` |
| 编出的 DTB | `rk3568-lyt-t68m.dtb`（`[build].boot_fdt_file = rockchip/rk3568-lyt-t68m.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`radxa-e25-rk3568_defconfig` |
| 取证基线 | `run-capture`：CI run73 产出的真件 DTB（**回归夹具**，见 `truth/README.md`） |
| 全树审计 | `none`（run-capture 只能防回归，不能当硬件真值逐节点比） |
| 网口 | eth0 = `fe2a0000.ethernet`（LAN，管理口），eth1 = `fe010000.ethernet`，eth2/eth3 = RTL8125 `0002:21:00.0` / `0001:11:00.0` |
| 无线 | AIC8800（SDIO，`mmc@fe000000`），驱动 `=m`，固件随载荷装 |

## 本板踩过的坑（都写成了判据，别绕过去）

| 坑 | 现在由谁守 |
|---|---|
| GMAC 必须 `rgmii-rxid` + 显式 tx/rx delay；写 `rgmii-id` 时 vendor 分支会把延迟位清零（实测丢包 65~90%） | 板级判据 + DTS |
| EEE 1000T 必须由设备树 `eee-broken-1000t` 关，**不许**用用户态脚本关 | `[roceos].stale_paths` 反断言（见下） |
| 曾经用 `/usr/local/sbin/t68m-gmac-delay`、`t68m-eee-off`、`eth-eee-off.service` 等件补时序/关 EEE | `stale_paths` 清单：构建期断言这些路径**不得回流**。它们会与 DTS 抢同一件事，表现为「改了 DTS 没效果」。 |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（四口顺序 / AIC8800 / stale_paths / 取证） |
| `dts/` | 板级 DTS |
| `extensions/` | `t68m-roceos.sh`（薄壳） |
| `truth/` | `rk3568-lyt-t68m-run73.dtb` + `SHA256SUMS` + `README.md`（run73 夹具口径） |
| `docs/README.md` | 本文件（板级入口 —— 2026-12-12 补齐，之前这块板**一份 docs 都没有**） |
| `LEGACY-README.md` | 迁移前单板仓 `lyt-t68m-inextos` 的 README 原文（远端已下线，本文件是唯一追溯） |
| `config/boards/lyt-t68m.*` | **生成物**（`python3 tools/genboard.py lyt-t68m`） |

## 改这块板时只动这几处

1. 板级事实 → `board.toml`，然后 `python3 tools/genboard.py lyt-t68m`；
2. 断言 → `tools/boards/lyt-t68m-parity-check.py`（`--selftest` 必须通过）；
3. 说明 → 本文件；
4. 收尾 → `python3 tools/framework-lint.py` + `bash tools/verify-all.sh`。

## 验收判据（实机）

- 串口 `console=ttyS2,1500000` 到 `Reached target multi-user.target`；
- 四个口都在（`ip -br link`），管理口 192.168.100.1 可 ping；
- 打流不丢包（`iperf3` 1400B，之前 `rgmii-id` 会掉 65~90%）；
- `iw dev` 出 `wlan0`（AIC8800，固件在 `/lib/firmware/aic8800`）；
- `find / -name 't68m-gmac-delay' -o -name 't68m-eee-off'` 必须为空。
