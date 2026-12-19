# 全量核对报告：本仓 vs 官方框架（armbian-easepi @ easepi-v26.02）

> 核对时间：2026-12-19。范围：本仓全部 203 个文件 + 官方框架全树 9191 文件（无截断）。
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

**官方明确没有**：① 常驻补地址 watchdog；② udev 静态改名规则 `70-persistent-net.rules`；③ 构建期写死 `interfaces`（官方首启才写）；④ 常驻"建桥/撤桥"逻辑。

## 2. A 类：写进镜像的运行逻辑（逐项对照）

| 机制 | 官方 | 本仓 5 板 | 本仓 G68 | 定性 |
|---|---|---|---|---|
| `fix-ifaces-name` 改名 | 有 | 有（官方扩展自动装） | 有 | 官方一致 |
| `/etc/eth_order` | 有（喂改名脚本） | 有（`std_network` 写） | 有 | 官方一致（官方机制的输入） |
| `.default-network` | 有（读后删） | 有（`std_network` 写） | 有 | 官方一致（官方机制的输入） |
| `interfaces` 100.1 | 首启写 | **构建期不写（只留 `lo`，首启由官方脚本写）** | 构建期桥定义+地址（例外保留） | 5 板已对齐官方；G68 例外 |
| `init-network` 自禁用 | 有 | 有 | 有 | 官方一致 |
| `udev 70-persistent-net.rules` | 无 | **有** | 有 | **官方没有 = 额外兜底②** |
| watchdog 常驻守护 | 无 | **已关 `no`** | 保留 `yes`+桥 | 5 板已对齐官方；G68 例外 |
| r8168→r8169 驱动黑名单 | 无 | 有（ai-733） | — | 实机修复（MAC 漂移） |
| msdos 分区强制 | 无（框架默认 GPT） | 有 | 有 | 实机修复（大卡拒表） |
| hold dtb 包 | 无 | 有 | 有 | 实机修复（升级覆盖板级 dtb） |
| smartmontools 禁用 | 无 | 有 | 有 | 对齐官方（包在不启用） |
| media/drm 硬编 dtsi | 无 | 有 | 有 | 板级修复（rkmpp 需 /dev/dri） |
| 关机/电源 hook | 无 | 有（ai-733 MCU） | 有 | 板级修复（实机断电再上电） |
| 时钟/LED/声卡命名 | 无 | 有（h88k） | — | 板级修复（实机验证） |
| K1 内核补丁/模块自愈/NVMe 自愈/网口角色归一 | 无 | 有（k1） | — | 板级修复（实机验证） |
| G68 DSA 五口桥 + watchdog 桥自愈 | 无 | — | 有 | **用户指定例外，本次不动** |

## 3. B 类：工程脚手架（官方框架不含，仓库自身所需）

- `tools/` 45 个：生成器 `genboard.py`、门禁 `contract-gate.py`/`verify-*.sh`/`hooks-sim.py`、真值校验 `hardware-truth-gate.py` 等——自检与渲染，不写进镜像。
- `docs/` 13 个：坑库 8 篇 + SOP + 框架标准 + 本次通用指导——知识沉淀。
- `templates/` 4 个：csc/toml/扩展/workflow 模板——新板骨架。
- `.github/workflows/` 7 个：全仓入口 + 6 板单板工作流——CI。
- `boards/*/board.toml`：板级事实唯一真源。
- `boards/*/truth/`、`legacy/`：硬件真值取证件、历史单板仓归档。
- `patch/kernel/*.patch`：树外内核补丁（Maxio PHY / pm-domain）。

## 4. 本次改动范围（2026-12-19 已实施）

- **构建期写死 `interfaces`**：五板（ai-733/dc-a588/h88k/k1/t68m）移除，非桥板只留 `lo` 骨架，
  static 100.1 完全由官方 `istorenext-init-network` 首启读 `.default-network` 写入 → 完全对齐官方。
- **udev `70-persistent-net.rules`**：保留不动——它属于用户已实机验证的网口命名，官方靠
  `fix-ifaces-name` 做同类事，此处是等价落地而非新功能。
- **`.default-network` 落点**：保持写 `default_interface`，字段一字不改；并新增构建期回读断言，
  确保官方脚本首启的输入在位且正确。
- **G68 Plus**：桥板保留构建期桥定义 + watchdog，完全不动（官方脚本会抹桥，见通用指导第 4 节）。
- **其余项（第 2、3 类）**：实机硬件修复与工程脚手架，非塞进镜像的网络功能，维持现状。

## 5. 风险闭环（原"移除前风险"逐条结论）

1. **k1/h88k 的 `admin_interface` ≠ `default_interface`**：这不是本次引入，且**首启 100.1 落点
   从来由 `.default-network`（=default_interface）决定**——构建期 interfaces 写的是 admin_interface，
   但首启会被官方脚本整文件覆盖成 default_interface。所以移除构建期写死不改变任何落点，
   用户已验证的插线方式照常进后台。按用户"网口命名别动、按已验证的做"，字段一律保留。
2. **h88k `net-pin-check.py` 判据冲突**：该判据为旧单板仓遗留，整合仓的 verify-all/CI 均未调用
   （仅文档引用），不影响本仓门禁；`default_interface` 保持原值，不在本次改动范围。
3. **无法实机验证**：已用机器判据替代人工兜底——`.default-network` 回读（构建期）+ udev/eth_order
   （钩子产物）+ 官方 service 挂 networking（镜像门禁 ⑪）+ 非桥板构建期无 static（镜像门禁 ⑨）
   四条链路全部钉死，任一缺失即红。仍需用户刷机实机确认首启可进后台。
4. G68 的桥/地址依赖构建期 `bridge-ports`，已明确排除，产物逐字节不变。
