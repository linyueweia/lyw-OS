# 全量核对报告：本仓 vs 官方框架（armbian-easepi @ easepi-v26.02）

> 核对基准日：**2026-12-19**（初版当日上午；随后当日改动已并入本报告 —— 首启网络全仓对齐、
> FFmpeg 六板统一、AI-733 可选 HDMI、roceos 权限 0644、roceos 自动跟版恢复并跟到 3.0.20）。
> 范围：本仓全部跟踪文件 + 官方框架全树 9191 文件（无截断）。文件数随提交增长，本文陈述机制不逐个点文件数。
> 方法：逐文件读取头部作用说明，A 类写进镜像的运行逻辑逐行对照官方源码，B 类工程脚手架按用途定性。

## 0. 一句话结论

本仓 = **官方框架（构建骨架）+ 官方 iNextOS 扩展（roceos 网页后台 / istorenext 首启网络）+ 板级硬件适配（DTS/驱动/真值）**。
"官方框架源码里没有"的东西分两类：**镜像运行逻辑**（是否偏离官方口径）和**适配仓库工程脚手架**（官方框架本来就不含，是仓库自身所需）。

## 1. 官方源码的首启网络机制（权威，逐行）

来自 `jjm2473/armbian-easepi@easepi-v26.02`：

| 文件 | 作用 |
|---|---|
| `packages/bsp/istorenext/fix-ifaces-name` + `.service` | 读 `/proc/device-tree/eth_order` 或 `/etc/eth_order`，按设备路径/BDF 把网口改名 eth0..ethN；`Before=istorenext-init-network.service` |
| `packages/bsp/istorenext/istorenext-init-network` + `.service` | 首启读 `.default-network`（无则取最大 ethN）→ 覆盖写 `interfaces`（lo + static 192.168.100.1/24）→ **自禁用、删 `.default-network`**；oneshot，`Before=networking.service` |
| 官方 `extensions` 下的 `istorenext.sh`（框架源码，不在本仓） | enable `fix-ifaces-name.service` / `networking.service` / `istorenext-init-network.service`，disable `dhcpcd.service`；装 roceos 相关包 |
| 官方范例板 easepi-a2 的板级配置（框架源码 config/boards，不在本仓） | `post_family_tweaks__…_udev_network_interfaces()` 一次写三件：`70-persistent-net.rules` + `.default-network` + `eth_order`；另有 `apt-mark hold linux-dtb-vendor-rk35xx`；`IMAGE_PARTITION_TABLE=gpt` |

**官方明确没有**：① 常驻补地址 watchdog；② 构建期写死 `interfaces`（官方首启才写）；③ 常驻"建桥/撤桥"逻辑。
**官方通用层没有、但官方范例板 csc 有**：udev 静态改名规则 `70-persistent-net.rules` + `.default-network` + `eth_order`（本仓四文件同源即复刻此范例板，见 §2）。
另：官方框架全部 `.service` 的 git mode 均为 `100644`（56 个零例外），`roceos.service` 也应为 644。

## 2. A 类：写进镜像的运行逻辑（逐项对照）

| 机制 | 官方 | 本仓 5 板 | 本仓 G68 | 定性 |
|---|---|---|---|---|
| `fix-ifaces-name` 改名 | 有 | 有（官方扩展自动装） | 有 | 官方一致 |
| `/etc/eth_order` | 有（喂改名脚本） | 有（`std_network` 写） | 有 | 官方一致（官方机制的输入） |
| `.default-network` | 有（读后删） | 有（`std_network` 写） | 有（`br-lan`） | 官方一致（官方机制的输入） |
| `interfaces` 100.1 | 首启写 | **构建期不写（只留 `lo`，首启由官方脚本写）** | 构建期桥定义+地址（登记例外） | 5 板对齐官方；G68 唯一例外 |
| `init-network` 自禁用 | 有 | 有 | 有 | 官方一致 |
| udev `70-persistent-net.rules` | 范例板 csc 有 | **有**（复刻官方范例板） | 有 | **官方范例板一致**（用户已验证的网口命名，保留） |
| watchdog 常驻守护 | 无 | **已关（`admin_ip_watchdog=false`，不安装）** | 保留 `true` + 桥板单一循环（自愈建桥 / 接管后撤桥） | 5 板对齐官方；G68 登记例外 |
| roceos 装机（`common/roceos-standard.inc`） | 官方扩展装 | 有（公共层唯一实现） | 有 | 官方一致 |
| **roceos service 权限 0644** | 官方框架 56 个 `.service` 全 644 | `cp -a` 后统一 `chmod 0644` + 断言 | 同左 | **官方一致**（官方载荷 `roceos.service` 为 666 → systemd 每次启动告警，已归一） |
| **roceos 版本 pin（跟版）** | 在线升级通道 `stable_arm` | `official-roceos.txt` + 六板扩展同值，自动跟到 3.0.20 | 同左 | 官方通道一致（自动跟版 job） |
| r8168→r8169 驱动黑名单 | 无 | 有（ai-733） | — | 实机修复（MAC 漂移） |
| msdos 分区强制 | 无（框架默认 GPT） | 有 | 有 | 实机修复（大卡拒表） |
| hold dtb 包 | 无 | 有 | 有 | 实机修复（升级覆盖板级 dtb） |
| smartmontools 禁用 | 无 | 有 | 有 | 对齐官方（包在不启用） |
| **media/drm 公共 dtsi（FFmpeg rkmpp）** | 无 | 有（`common/dts/rk3568-media-drm.dtsi` / `rk3588-media-drm.dtsi`，六板 include） | 有（+ G68 quirk） | 板级修复（rkmpp 需 `/dev/dri`；缺则 SIGSEGV） |
| **可选 HDMI 显示输出** | 无 | 仅 ai-733 include `common/dts/rk3588-hdmi-display.dtsi` | — | 按板可选（TX PHY 与 DP PHY 互斥，generic 判据） |
| 关机/电源 hook | 无 | 有（ai-733 MCU） | 有（默认系统关机链） | 板级修复（实机断电再上电） |
| 时钟/LED 扩展 | 无 | 有（h88k） | 有（双灯在 DTS：work PC0 + led-power PC4） | 板级修复（实机验证） |
| K1 内核补丁/模块自愈/NVMe 自愈/网口角色归一 | 无 | 有（k1） | — | 板级修复（实机验证） |
| G68 DSA 五口桥 + 桥守护 | 无 | — | 有（`realtek,rtl8365mb` 五口；`br-lan` 例外） | **登记例外，见首启网络通用指导 §4** |

## 3. B 类：工程脚手架（官方框架不含，仓库自身所需）

- `tools/`：生成器 `genboard.py`、各类门禁 `contract-gate.py` / `verify-*.sh` / `hooks-sim.py` / `roceos-sim.py`、
  跟版 `check-roceos.py` / `roceos-sync.py`、发布 `mk-release.py`、真值校验 `hardware-truth-gate.py` 等 —— 自检、跟版与渲染，不写进镜像。
- `docs/`：改动说明、框架标准、首启网络指导、FFmpeg 修复、SOP、全量核对报告 + 坑库 9 篇 —— 知识沉淀。
- `templates/` 4 个：csc / toml / 扩展 / workflow 模板 —— 新板骨架。
- `.github/workflows/` 7 个：全仓入口 + 6 板单板工作流 —— CI（gate / upstream / roceos / dtb / build / publish）。
- `boards/*/board.toml`：板级事实唯一真源。
- `boards/*/truth/`、`legacy/`：硬件真值取证件、历史单板仓归档。
- `patch/kernel/*.patch`：树外内核补丁（Maxio PHY / pm-domain）。

## 4. 2026-12-19 已实施改动汇总

- **首启网络全仓对齐官方**：五板（ai-733/dc-a588/h88k/k1/t68m）关闭常驻 watchdog、移除构建期写死 `interfaces`
  （只留 `lo`，static 100.1 由官方 `istorenext-init-network` 首启读 `.default-network` 写入）；
  默认值固化到模板/生成器/契约门禁 ④a（非桥板必须 `false`，桥板必须 `true` + 声明桥）。
- **G68 Plus（唯一例外）**：DSA 桥板保留构建期桥定义 + `admin_ip_watchdog=true`；公共守护单一循环，
  首启自愈建桥、后台建 `br-lan1` 接管后 `nomaster` 解绑并撤旧桥，消除双 IP（不动其它五板）。
- **FFmpeg 硬编统一修复（六板）**：新增 `common/dts/rk3568-media-drm.dtsi` / `rk3588-media-drm.dtsi`
  并六板 include；G68 保留板级媒体 quirk；实机 `h264_rkmpp`/`hevc_rkmpp` rc=0。
- **AI-733 可选 HDMI 显示**：新增 `common/dts/rk3588-hdmi-display.dtsi`（仅 AI-733 include），
  `generic-parity-check.py` 增 HDMI TX PHY / DP PHY 互斥断言；实机 HDMI 出画面。
- **roceos service 权限 0644**：公共层装机后统一 `chmod 0644`，`roceos__assert` 断言三份 unit 权限；
  `roceos-sim.py` 钉 `0666` 假载荷 + `--selftest` 负例（Linux/CI 真验 mode，Windows 只验装机并显式跳过）。
- **roceos 自动跟版恢复**：`build.yml` 恢复 `roceos` job（合仓时丢失），`roceos-sync.py` 改为全仓单源
  （`official-roceos.txt` + 六板扩展 pin）；CI run #218 全绿并自动跟到 **3.0.20**（`994db6a`）。
- **H88K 官方 initrd 固件钩子恢复**：审计发现官方 hinlink-h88k 板级配置的
  `post_family_tweaks_bsp__hinlink_h88k_bsp_firmware_in_initrd` 迁到 `board.toml` 时漏挂
  （240x135 SPI LCD 固件进 initrd）。已按官方原文恢复为 `boards/hinlink-h88k/extras/lcd-fw-initrd.sh`
  并挂进 `[extras].hooks`；`extras-sim.py` 增加 bsp 钩子桩，在假 rootfs 上实跑断言装出可执行 hook。
- **官方偏离登记 + 门禁**：新增 `official-deviations.toml`（22 条逐项登记）与
  `tools/official-parity-gate.py`（未登记扩展/钩子/补丁/overlay/watchdog、失效登记、
  官方 pin 变化均判红），接入 `verify-all.sh` 与 CI；详见
  [`官方偏离登记与官方对齐门禁.md`](官方偏离登记与官方对齐门禁.md)。
- **默认值与注释口径归一**：`BOARD_ADMIN_WATCHDOG` 缺省 `yes`→`no`；模板/扩展里
  "默认开 / interfaces 兜底写管理地址 / NetworkManager 管网"等与官方口径冲突的注释全部改正
  （纯注释与默认值，不改任何板级产物值）。

## 5. 风险闭环（原"移除前风险"逐条结论）

1. **k1/h88k 的 `admin_interface` ≠ `default_interface`**：这不是本次引入，且**首启 100.1 落点
   从来由 `.default-network`（=default_interface）决定**——构建期 interfaces 写的是 admin_interface，
   但首启会被官方脚本整文件覆盖成 default_interface。所以移除构建期写死不改变任何落点，
   用户已验证的插线方式照常进后台。按用户"网口命名别动、按已验证的做"，字段一律保留。
2. **h88k `net-pin-check.py` 判据冲突**：该判据为旧单板仓遗留，整合仓的 verify-all/CI 均未调用
   （仅文档引用），不影响本仓门禁；`default_interface` 保持原值，不在本次改动范围。
3. **无法逐板实机验证**：已用机器判据替代人工兜底——`.default-network` 回读（构建期）+ udev/eth_order
   （钩子产物）+ 官方 service 挂 networking（镜像门禁 ⑪）+ 非桥板构建期无 static（镜像门禁 ⑨）
   四条链路全部钉死，任一缺失即红；AI-733 实机（2026-12-19）已确认单 IP 与 `roceos.service` 0644。
4. **G68 的桥/地址依赖构建期 `bridge-ports`**：已明确排除在五板对齐之外，保留并登记为唯一例外；
   实机已验证首启进后台与撤桥后单 IP。
5. **roceos pin 唯一性 / 权限**：`contract-gate` 断言 `official-roceos.txt` 与六板扩展同值；
   `roceos-sim.py` 断言三份 unit 权限 0644；`verify-all.sh` §5 断言跟版 job 与脚本在位、无缓存；
   CI job 只提交 `official-roceos.txt` + `boards/*/extensions/*.sh`（禁带 workflow，GITHUB_TOKEN 无 workflows 权限）。
