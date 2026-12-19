# NSY G68 Plus（`g68-plus`）· iNextOS 板级入口

> 六块板中**唯一的新增适配板**（2026-12-12 合仓后从 `linyueweia/j86` 并入并完成从原厂固件到实机的全套适配），
> 也是六块板中**唯一的 RTL8367S DSA 交换板**与**唯一首启网络例外**。
> 完整改动记录见 [`docs/改动说明.md`](../../../docs/改动说明.md) 的「新增适配板子：G68 Plus」专章。

| 项 | 值 |
|---|---|
| 板 id | `g68-plus` |
| SoC | `rk3568`（RK3568B2 / AX3000 路由器：2×GMAC → RTL8367S 五口交换 + MT7916 WiFi6 + M.2 NVMe + eMMC） |
| 板级设备树 | `dts/rk3568-g68-plus.dts`（**官方最小覆盖**：`#include "rk3568.dtsi"` + 板级差异 + 末尾 `#include "rk3568-media-drm.dtsi"`，约 894 行） |
| DTB 文件名 | `rk3568-g68-plus.dtb`（`[build].boot_fdt_file = rockchip/rk3568-g68-plus.dtb`，实测 1021 节点） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`radxa-e25-rk3568_defconfig` |
| 取证基线 | `factory-dtb`：原厂 SPI NOR 备份 `NSY-G68.img` `@0x300800` 的内核 dtb（114007 B / 734 节点 / 5193 行）→ 反编译件 `truth/rk3568-nsy-g68-plus.dts.factory-spi`，指纹见 `truth/SHA256SUMS`（**板级硬件事实唯一来源**） |
| 全树审计 | `none`（走板级专属 **113 条**判据 `tools/boards/g68-plus-parity-check.py`，绑 6.1 树真实路径 + 原厂硬件事实；`--selftest` 113/113、真实 DTB 113/113） |
| 网口 | 面板 5 口 = RTL8367S **DSA 从口** `lan1 lan2 lan3 lan4 wan`；`gmac0(fe2a0000)` 是交换机 CPU/conduit 口 `eth0`（不上面板）；`gmac1(fe010000)` 实机 `phy_id=0xffff` 无 PHY，**已 disabled**；`eth_order` 只登记 `fe2a0000.ethernet` |
| 无线 | MT7916（PCIe，AX3000，`mt7915e`）；**已实机验证**：2.4G(ch6) / 5G(ch157) 均可 `AP-ENABLED`，`wlan0` 桥进 `br-lan1` |
| 首启网络 | **六板唯一例外**：管理口是 DSA 五口桥 `br-lan`，构建期保留桥定义 + `admin_ip_watchdog = true`；其余五板已默认关 watchdog 对齐官方 |
| 实机状态 | **已上板并实机验收**（2026-12-14 首次上板，12-15/12-16 继续验证 DSA 五口、FFmpeg 硬编、首启桥与单 IP；镜像 `g68-plus-20261214-r6`） |

## 板级硬件事实（全部来自原厂 SPI 真值 A，经三份交叉独立核对）

| 子系统 | 事实 | 本仓落地 |
|---|---|---|
| SoC | RK3568（`rockchip,rk3568`）；根 compatible 含原厂溯源串 `rockchip,rk3568-evb1-ddr4-v10-linux-mt7916-spi-nor` | 根节点 `compatible = "nsy,g68-plus", "...evb1...mt7916...", "rockchip,rk3568"` |
| 网口拓扑 | `gmac0` RGMII + fixed-link → RTL8367S CPU 口（tx 0x3c / rx 0x2f）；`gmac1` RGMII + `phy-handle`（tx 0x4f / rx 0x26），实机无 PHY | DSA `mdio0/switch@29`；`&gmac1 disabled` + 删 `ethernet1` alias |
| 交换芯片 | RTL8367S（`realtek,rtl8365mb`，6.1 binding 明列支持），port@0-4 = lan1-4/wan，port@7 = CPU→gmac0 | 6.1 标准 DSA 五口（Linux 识别 5 个独立口、可配 VLAN）；不用原厂 4.19 私有 `rtlgsw@0` |
| EEE | 千兆口 `eee-broken-1000t` 必须由设备树关；overlay 里不得出现用户态关闭脚本 | `[roceos].note` 反断言 + parity 判据 |
| 无线 | MT7916 走 PCIe（AX3000），供电随 slot，DTS 里无 `WL_REG_ON`；`wireless-wlan` 是 `ap6398s` 模板位必须 disabled；`sdio-pwrseq`（gpio3 PD5）与 MT7916 无关 | 驱动 `mt7915e` + 固件/校准/命名/频段适配四件事（见下方特有件） |
| 电源灯 | `led-power` = gpio0 **PC4** 高有效常亮（`default-state="on"` + pinctrl `led-power-en`）；`work` = gpio0 **PC0** + `heartbeat`；两灯独立 | 2026-12-14 实机逐脚验证 PC4 靠 DC 可控，DTS 双灯并列，判据 2 灯断言 |
| 串口/控制台 | uart2 `fe660000` @1500000 → `console=ttyS2`；fiq-debugger 必须 disabled | `stdout-path = "/serial@fe660000:1500000n8"`；`fiq-debugger disabled` |
| PCIe | 3 控制器 bus-range 必须错开 `00-0f / 10-1f / 20-2f`；6.1 `reg-names` 必须三段 `pcie-dbi/pcie-apb/config`；3.0 两路 bifurcation | 补 `config` 段（0xf4000000/0xf2000000/0xf0000000 各 0x100000）；缺段会 `Missing *config* reg space` → probe Oops |
| 存储 | eMMC `sdhci(mmcc@fe310000)` 8bit HS200；SPI NOR `sfc`；`sdmmc2` 无卡无 pinctrl 必须 disabled | `sdmmc2 disabled` + 删 `sdio_pwrseq`（否则每次启动 20+ 行 pinctrl 报错） |
| USB / I2C / 其它 | `usb2-phy fe8a0000/fe8b0000`、i2c0/i2c1/i2c4、rk809、tsadc、saradc okay；摄像头/显示/音频/SATA 等公版 IP 不用 | 显式 disabled，并写进判据负向断言 |

## 本板特有件（换了别的板就不存在）

| 件 | 为什么必须有 |
|---|---|
| **DSA 五口桥**（`board.toml`：`bridge_name="br-lan"`、`bridge_ports=[lan1..lan4,wan]`、`admin_interface/default_interface="br-lan"`） | 5 个面板口都是 RTL8367S 的 DSA 从口，要让「插任意面板口都能进后台」必须把 5 口收进同一二层域。管理地址必须加在**桥**上（加成员口会被桥吞掉）。 |
| **首启网络守护（唯一例外）** | 官方 `istorenext-init-network` 首启会用简单模板**整文件覆盖** `/etc/network/interfaces`，把 `bridge-ports` 等全部抹掉 → `Cannot find device "br-lan"` → 五口全 DOWN、100.1 永不落地。公共层 `std_admin_ip_watchdog` 的桥板分支以**单一常驻循环**自愈：`build()` 重建桥+成员+100.1（首启进后台）；`owned()` 发现后台已建带 IPv4 的 `br-*`（如 `br-lan1`）→ 先 `nomaster` 解绑全部成员再 flush/down/`ip link delete` 旧 `br-lan` → 100.1 消失，**消除双 IP**。`admin_ip_watchdog = true` 是门禁允许的唯一开法（契约 ④a 强制桥板必须 true、非桥板必须 false）。 |
| `assets/70-g68-wlan0.link` + `assets/70-g68-wlan1.link` | `mt7915e` 原名为 `wlan0`，systemd 可预测命名会改成 `wlp1s0`，而 roceos 二进制硬编码 `/sys/class/net/wlan0`；MT7916 被驱动拆成两个 wiphy（DBDC），两个 phy 共用同一 PCI BDF，第二条 `.link` 消除 `File exists` rename 告警并钉住 `wlan1`。 |
| `assets/mt7916_{rom_patch,wm,wa,eeprom,eeprom_backup}.bin` | 驱动 `strings mt7915e.ko` 写死 `mediatek/mt7916_*` 固件名，armbian-firmware 只带 mt7915 那套 → 缺一个 probe 就 `error -2`，连 `wlan0` 都没有。**eeprom 必须是原厂件**（`NSY-G68.img @0x1fe0000` 抠出，MAC `00:0c:43:26:60:98`，含原厂 TX 功率校准）：通用件 MAC 全 0 → 每次开机随机 MAC、roceos 绑定失效、5G 无法校准。钩子对 MAC 与整块 SHA256 双重断言（`807ae2ad80dc17cf17eaecb417bbd9cc0432c9a4db2244f1c9b0a75741527157`）。 |
| `assets/hostapd-g68-shim` + `extras/hostapd-band-shim.sh` | `mt7915e` 对 MT7916 硬编码 DBDC → 2.4G/5G 各一个 phy；roceos 只操作 `wlan0` 一个接口，开 5G 时把 ch157 施加到 2.4G 的 phy → hostapd exit 1 → 后台回滚「不支持 5GHz」。shim 在 hostapd 启动前按 conf 的 `hw_mode` 把 `wlan0` 迁到匹配 `Band 2:` 的 phy（含 eeprom MAC 统一、按当前 phy 判定避免反复重建）。真身另存 `/usr/lib/g68/hostapd.real` 防 dpkg 升级破坏。 |
| **媒体/硬编 quirk**（DTS 末尾） | 公共 `rk3568-media-drm.dtsi` 打开 MPP 与显示路由后，G68 的 PMIC(rk808) 读 chip id 失败 → 无 `vdd_logic` → `rkvenc/rkvdec` 的 supply 悬空永久 `EPROBE_DEFER`。板级 quirk：删 `venc-supply`/`vdec-supply` 与 `operating-points-v2`、`rkvdec` 锁频 396M + `rockchip,disable-auto-freq`、IOMMU 改双串 `"rockchip,rk3568-iommu", "rockchip,iommu-v2"`。实机 `h264_rkmpp`/`hevc_rkmpp` 均 rc=0。 |
| **双灯**（`led-power` PC4 常亮 + `work` PC0 heartbeat） | iNextOS 无用户态点灯，电源灯必须 DTS `default-state="on"`；work 灯心跳是「内核活着」的可见证据。 |
| **反断言：overlay 不得出现用户态 EEE 关闭脚本** | 1000T EEE 必须由 DTS `eee-broken-1000t` 关；用户态脚本会与 PHY 属性打架并掩盖真因。 |

## 实机验收记录（2026-12-14 ~ 2026-12-16）

| 日期 | 验证项 | 结果 |
|---|---|---|
| 12-14 | 首次上板（镜像 `g68-plus-20261214-r6`） | 串口到 `multi-user`；整机可起、进度条进后台 |
| 12-14 | `gmac1` 是否存在 | 实机 `phy_id=0xffff` 无 PHY → `disabled`；`eth_order` 仅 `fe2a0000.ethernet`，不多出永久 DOWN 的 eth1 |
| 12-14 | `sdmmc2` | 无卡无 pinctrl，每次启动 20+ 行报错 → `disabled`（连同 `sdio_pwrseq`） |
| 12-14 | 灯 | 逐脚验证：PC4 拉高亮/拉低灭 = 电源灯（补 `led-power` 常亮）；PC0 不受影响 = 独立 work 灯（保持 heartbeat） |
| 12-14 | WiFi | 换回原厂 eeprom（MAC `00:0c:43:26:60:98`、含原厂 TX 校准）；`wlan0/wlan1` 命名稳定无 rename 告警；2.4G(ch6) 与 5G(ch157) 均 `AP-ENABLED`，`wlan0` 桥进 `br-lan1` |
| 12-15 | DSA 五口 | `ip link` 出现 `lan1..lan4/wan` 五个独立口，gmac0 为 conduit `eth0`；可与 VLAN 配置配合 |
| 12-15 | FFmpeg 硬编 | `/dev/dri/card0`、`supports-device` 含 `RKVDEC`/`RKVENC`；`h264_rkmpp`/`hevc_rkmpp` 实测 rc=0；roceos「编码能力」显示 `h264_rkmpp hevc_rkmpp` |
| 12-15 | 首启网络 | 官方脚本覆盖 interfaces 导致 `br-lan` 不存在、五口 DOWN；修复为管理地址落 DSA 桥 `br-lan` + 守护自愈建桥后，任意面板口可进 100.1 后台（HTTP 200、ping 0 丢包、5 从口 forwarding） |
| 12-16 | 改新 IP 后的双 IP | 后台自建 `br-lan1` 接管后，旧 `br-lan` 的 100.1 被撤桥清除；重启/长期运行均单 IP |
| 12-19 | 全仓首启网络对齐官方 | 五块非桥板关闭 watchdog、构建期不写 static 100.1；G68 按登记例外保持不变（契约 ④a 强制） |

> 详细经过与源码级推演见 [`docs/首启网络对齐官方口径-通用指导.md`](../../../docs/首启网络对齐官方口径-通用指导.md) §4 与
> [`docs/pitfalls/02-网络与网口身份.md`](../../../docs/pitfalls/02-网络与网口身份.md) 02.5 / 02.7 / 02.8。

## 判据与门禁（本板相关）

| 判据 | 管什么 |
|---|---|
| `tools/boards/g68-plus-parity-check.py` | 113 条板级断言：身份/PCIe（config 段、bus-range、PERST）、网口时序、DSA 五口（port@0-4/7、compatible）、双灯、WiFi 模板位、gmac1/sdmmc2 disabled、媒体 quirk 等；`--selftest` 113/113，真实 DTB 113/113 |
| `tools/boards/generic-parity-check.py` | 公共底线：model/compatible、`/chosen` 无 bootargs、`stdout-path`、节点数 ≥900、HDMI TX PHY / DP PHY 互斥 |
| `tools/console-rootfs-gate.py` | 控制台/挂根口径 |
| `tools/hooks-sim.py` | 桥板分支断言：interfaces 有管理地址 + `bridge-ports`；守护脚本含 `owned()` / `ip link delete` / `nomaster` / `BRIDGE_PORTS` |
| `tools/extras-sim.py` | extras 钩子真跑：5 个 mt7916 固件 + 原厂 eeprom、两个 `.link`、hostapd shim 真被装出且与源件一致；负例抽掉 assets 必红 |
| `tools/roceos-sim.py` | 本板 roceos 扩展装机（无线 `wireless_kind = "mt7916"`）+ 3 个 service 权限 0644 断言 |
| `tools/verify-image-gate.sh` | 镜像层：`eth_order`/udev/桥板 interfaces、`.default-network`、MT7916 固件空壳、roceos readiness |
| `bash tools/verify-all.sh [--board g68-plus --with-dtb]` | 全仓/单板汇总；CI `dtb` matrix 逐板快验 + `build` 整机构建 + `publish` 每板 Release |

## 目录索引

| 路径 | 是什么 |
|---|---|
| `board.toml` | **唯一事实源**（身份 / DSA 网络与桥例外 / 无线 / 取证 / 扩展 / 帧与媒体） |
| `dts/rk3568-g68-plus.dts` | 板级 DTS（`rk3568.dtsi` 打底 + 板级覆盖 + `rk3568-media-drm.dtsi`） |
| `config/boards/g68-plus.csc` | **生成物**（`python3 tools/genboard.py g68-plus`） |
| `extensions/g68-plus-roceos.sh` | **生成物**（roceos 薄壳，逻辑在 `common/roceos-standard.inc`） |
| `extras/hostapd-band-shim.sh` | 无线三件套钩子（固件/校准/命名/频段适配层） |
| `assets/` | 钩子装入镜像的静态件：MT7916 固件与 eeprom、`70-g68-wlan0.link`、`70-g68-wlan1.link`、`hostapd-g68-shim` |
| `truth/` | 原厂 SPI 反编译件（唯一真值）+ 同树参照件 + `SHA256SUMS` + `SOURCE.md`；`truth/README.md` 说明角色 |
| `docs/README.md` | 本文件（板级入口） |
| `docs/三份全量交叉验证.md` | 2026-12-13 静态三份（A 原厂 SPI / B 本仓 / C 飞牛 6.18）31 子系统逐项核对报告（含上板后更新注记） |
| `docs/9tripod-x3568-v4.csc.reference`、`docs/hinlink-h68k.csc.reference` | 同 SoC 参考配置，**非硬件真值**，不得照抄 |
| `LEGACY-README.md` | 迁移前旧仓 `linyueweia/j86` 的 README 原文（只作追溯，文中「待实机」为当时状态） |

## 改这块板时只动这几处

1. 板级事实 → `boards/g68-plus/board.toml`，然后 `python3 tools/genboard.py g68-plus`（生成物不许手改）；
2. DTS → `boards/g68-plus/dts/rk3568-g68-plus.dts`，改完 `python3 tools/dts-lint.py boards/g68-plus/dts/rk3568-g68-plus.dts` 并跑带 `--with-dtb` 的核验；
3. 断言 → `tools/boards/g68-plus-parity-check.py`（`--selftest` 必须仍 113/113 且负例有效）；
4. 说明 → 本文件与 `docs/改动说明.md`；
5. 收尾 → `python3 tools/framework-lint.py` + `python3 tools/contract-gate.py` + `bash tools/verify-all.sh`。

## 已知边界（诚实标注）

- 网口 LED 未做适配：标准 DSA `rtl8365mb` 驱动无 LED 代码，本板不宣称网口灯可控；
- 本板无 HDMI 输出：不使用 `common/dts/rk3588-hdmi-display.dtsi`，DTS 保持无显示节点；
- `truth.kind = "factory-dtb"` 是原厂固件提取件，不是整机实测运行件；上板后的实测修正（gmac1/sdmmc2/双灯/DSA/eeprom）以 `truth/SOURCE.md` 的后续修订记录与本节「实机验收记录」为准；
- 判据全绿 ≠ 实机能起：本板实机结论只来自上表日期列出的实测，其它回归仍以串口到 `multi-user.target` 为准。
