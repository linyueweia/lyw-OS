# tools/ —— 全仓唯一一套自检（6 块板共用，板间不复制）

> 为什么有这张表：7 个兄弟仓时代，同一件事有三四种判法（`verify-image.sh` 3 版、
> `console-rootfs-gate.py` 3 版、`dts-lint.py` 4 版、`official-roceos.txt` 6 版），
> 每换一块板就重新发明一遍自检。现在只有**一份实现**，板级差异走 `board.toml` 参数
> 或 `tools/boards/<id>-parity-check.py` 断言表。

## 一、按"什么时候跑"分组

| 阶段 | 命令 | 管什么 | 红了意味着 |
|---|---|---|---|
| 提交前 | `bash tools/verify-all.sh` | 语法 + 契约 + 官方偏离登记门禁 + 全部判据自测 + pin 唯一性 + 钩子/扩展/铺盘实跑 + CI 骨架（当前 168 项） | 不许 push |
| 提交前（含编译） | `bash tools/verify-all.sh --with-dtb` | 再加：逐板抓内核 include 链 → cpp+dtc → 通用/专属判据 | DTS 编不出来或语义不对 |
| CI gate | `python3 tools/contract-gate.py` | 生成物一致 / 分区表统一 / 公共字段同值 / 网口身份 / **首启网络 ④a** / 取证件指纹 | 契约破了，构建必歪 |
| CI roceos | `check-roceos.py` → `roceos-sync.py` | 核对官方 `stable_arm` 最新版 → 重建载荷发 release → 同步全仓 pin | 跟版链断 / pin 停旧版 |
| CI dtb | 见 `.github/workflows/build.yml` | 板级 DTB 语义 + 控制台 + 取证全树审计 | 不开整机 |
| 变更前 | `python3 tools/plan-boards.py` | 算出本次要构哪些板（push 只构改动板） | — |

## 二、脚本清单

### 2.1 契约与骨架（多板同仓专有）

| 脚本 | 作用 | 自测 |
|---|---|---|
| `contract-gate.py` | 全仓契约门禁：`board.toml`→csc 生成物一致、分区表必须 msdos、公共字段全仓同值、网口四文件同源、**首启网络 ④a（非桥板 `admin_ip_watchdog=false`；声明 `bridge_name` 的 DSA 桥板必须 `true` 且声明 `bridge_ports`）**、扩展存在、truth 指纹与 `official-roceos.txt`↔六板扩展 pin 同值 | `--selftest`（16/16） |
| `official-parity-gate.py` | **官方偏离登记门禁**：读仓根 `official-deviations.toml`，自动扫描每板 extensions / extras.hooks / kernel_patches / overlay / admin_ip_watchdog / bridge_name / 分区表 —— 未登记即红；已登记但板上已不存在（失效登记）也红；evidence 路径必须存在；`official_pin` 必须等于 `last-upstream-sha`（官方一升级就红，强制复核台账）。标准件除外：`istorenext` 与本仓生成的 `*-roceos` 薄壳 | `--selftest`（10 例） |
| `genboard.py` | 从 `boards/<id>/board.toml` 生成 `config/boards/<id>.conf`、`extensions/<roceos>.sh`（薄壳）、`.github/workflows/board-<id>.yml`；`--check` 只校验 | — |
| `import-smoke.py` | 对 `tools/` 每个脚本做 `exec_module` 可加载检查（`--name__ != "__main__"`），抓搬目录/改名后的 import 断链 | 每轮 verify-all + CI gate |
| `layout-lint.py` | 布局消费者门禁：workflow 引用的 `build/userpatches/<路径>` 必须真被 `stage.py` 铺出；禁用多一层 `userpatches/patch/`；含负例自测 | `--selftest` |
| `plan-boards.py` | CI matrix 输入：dispatch 指定 / push 按改动目录 / schedule 全量 | `--selftest` |
| `hooks-sim.py` | **不构建、不刷机**：读 board.toml 造变量 → source `common/board-standard.inc` → 钩子跑在假 SDCARD 上 → 断言产物（非桥板 interfaces 仅 `lo` 且不装守护、桥板 interfaces 含地址+`bridge-ports` 且守护含 `owned()`/`nomaster`/`BRIDGE_PORTS`、驱动黑名单、smartmontools）。6 板 × 8 项，秒级 | 每板执行（6/6） |
| `stage.py` | **铺构建树**：`--board X --dest D` 把 `config/boards/`、`userpatches/config/common/`、`extensions/`、`patch/kernel/<dir>/{dt,*.patch}`、`common/dts/*.dtsi`、`overlay/`、`assets/<id>/` 铺成框架认的 userpatches 布局；`--check` 静态验证闭合（配置的 source 可解析、`boot_fdt_file` 有对应 dts、dts 的 `#include` 全在树内、扩展引用的 `${SRC}/patch/...` 与 `${USERPATCHES_PATH}/overlay/...` 都在、`[extras].assets` 真被铺出来、每个 `bash -n`）。不铺 = 整机构建用默认 DTB，板级适配静默失效 | `--selftest`（7 负例） |
| `extras-sim.py` | **板级钩子实跑**：extras 钩子被内联进板级配置后，构建树里没有 `boards/<id>/` 这一层 —— 钩子取静态件必须走 `${USERPATCHES_PATH}/assets/`。这里 stage 铺树 → 造假 SRC/SDCARD → source 生成的配置 → 调钩子 → 断言 `dst=${SDCARD}/...` 真被装出且与源件逐字节一致；负例抽掉 assets 必须报红。漏了这一层，真构建要跑到 customize-image 才 `exit_with_error`（约 90 分钟末尾） | 有 extras 的板逐板 + 负例 |
| `roceos-sim.py` | **roceos 扩展实跑**：造最小假载荷（`roceos.service` 按 tar mode 钉成 **0666**，复现官方载荷）→ stage 铺树 → 把扩展装到假 rootfs → 断言应用/服务/wants 链接/nginx/apt pin/固件空壳/软链/ttyFIQ0 mask + **三份 unit 权限 0644**。扩展里的 `[[ -L ]]` 断言需要真 Linux（Windows 无 SeCreateSymbolicLinkPrivilege），本机自动降级为 install-only 并把链接项标 SKIP；Windows 的 `chmod` 不改 mode，故权限位断言只在 Linux/CI 真验、本机显式跳过 | 6 板 × 19~23 项（合计 120 项）；`--selftest` 权限负例（装机后打回 0666 必须红） |
| `link-audit.py` | **文档断链扫描**：合仓后每个板目录多一层（`boards/<id>/`），`../tools/`、`../.github/` 这类相对引用会静默失效。只跟 `./`、`../` 开头的本地引用（含 markdown 链接与反引号路径），跳过 http/# 与 `legacy/` 历史件 | 每轮 verify-all 执行 |
| `framework-lint.py` | **标准板骨架八条**：目录五件套 / 四份说明件 / 文档四事实（板 id·SoC·DTB 名·取证状态）/ 五个必表态键 / 取证自洽 / 不继承别人取证 / 判据真能自测（**真跑一次**，不是 grep 源码）/ `audit≠none` 必须有基线。`--matrix` 打六板矩阵 | `--selftest`（9 负例） |
| `doc-path-lint.py` | **文档点名件在位**：行内代码里的「仓根相对路径」必须在仓里（或板目录下）真存在。与 `link-audit.py` 分工：后者管 `./`、`../`，这条管 `tools/…`、`truth/…` 这类。首段必须是仓内真实顶层目录 —— 内核树/armbian 树路径（`drivers/x.c`、`config/sources/…`）不判。例外写 `doc-path-allowlist.txt`，必须带理由 | `--selftest`（正例 3 / 负例 1 / 不误判 1 / allowlist 2 / 留档豁免 1 / 省略号谓词 3） |
| `newboard.py` | **新板脚手架**：克隆骨架（不继承母板 truth/ 取证件）→ 生成 `docs/README.md` 与 `truth/README.md` 空壳 → `genboard` → 规划器识别；`--blank-dts` 用 `dts-skeleton.py` 从零出 6.1 空白骨架（不继承母板事实）；末尾直接打「还差什么」 | `--selftest`（造板→生成→门禁→策划器 + blank-dts） |
| `dtb-extract.py` | **S1 拆原厂固件**：全镜像扫 FDT 魔数 `0xD00DFEED`，校验头部/解析节点数，按完整度排序输出候选文件 + 偏移/sha256/model + ★推荐真值；坏头/越界自动拒绝 | `--selftest`（多候选排序/推荐/sha/坏头负例） |
| `factory-facts.py` | **S3 硬件事实表**：解析 phandle→标签/路径，按 9 类输出 Markdown+JSON（以太网/PHY/交换/PCIe/WiFi/灯键扇/电源轨/存储/音频/USB）；并列出 `bootargs`/fiq/`fcs,`/`mali-valhall`/PCIe 缺 config/`rtlgsw`/`rgmii-id` 等跨内核迁移提示 | `--selftest`（事实分类/phandle/提示/JSON） |
| `dts-skeleton.py` | **S7 空白最小覆盖骨架**：按 SoC 生成 `rk356x/8.dtsi` + PMIC + chosen（无 bootargs）+ fiq disabled + media-drm dtsi + TODO；可吃 facts.json 写事实摘要注释；默认不覆盖已有文件（`--force`） | `--selftest`（双 SoC 骨架过契约检查/摘要/不覆盖） |
| `kernel-contract-check.py` | **6.1 跨内核契约静态门**：14 条规则（KC01–KC15 去 KC07）编译前秒级拦住已知必错写法；`--all` 逐板查；历史板只能在 `kernel-contract-allowlist.toml` 逐条豁免，新板必须 0 ERROR | `--selftest`（14 规则正负例 + 注释误报 + 白名单语义） |
| `adapt-board.py` | **新增板一键体检/下一步导航**：汇总 骨架→contract-gate→genboard→dts-lint→kernel-contract→判据自测→官方偏离→framework-lint→（`--with-dtb`）真编译→（`--full`）verify-all，输出就绪度与逐条下一步；`--report` 写 Markdown 报告 | `--selftest`（现有板离线全绿/缺板负例/报告渲染） |

### 2.2 语义判据（板级 DTB）

| 脚本 | 作用 | 归属 |
|---|---|---|
| `boards/generic-parity-check.py` | **所有板的底线**：model/compatible 身份、/chosen 无 bootargs、stdout-path 在位、fiq 未独占、eth_order 各口 okay、节点数下限（防 dtc 漏 `-@`）、**HDMI TX PHY（`hdptxphy_hdmi0/1`）与 DP PHY（`hdptxphy0/1`）不得同时 okay**（互斥负例） | 公共 |
| `boards/ai-733-parity-check.py` | AI733 专属 11 组：PCIe config 段、7 个 gpio-hog 上电、网卡 3.3V、**i2c4 必须 m3 且 MCU 节点不得夹带 wdt_\*/system-power-controller** | 板级 |
| `boards/dc-a588-parity-check.py` | A588 106 条 + R2 反例 6 条（gmac0/SATA0/SDIO/GPU CSF） | 板级 |
| `boards/lyt-t68m-parity-check.py` | T68M：GMAC 时序、LDO、HDMI、mpp；`stale_paths` 反断言 | 板级 |
| `boards/g68-plus-parity-check.py` | G68 **113 条**：PCIe config 段/bus-range/PERST、RTL8367S DSA 五口（`realtek,rtl8365mb`、port@0-4/7）、双灯（work PC0/heartbeat + led-power PC4/on）、WiFi 模板位、gmac1/sdmmc2 disabled、媒体 quirk（rkvenc/rkvdec）；`--selftest` 113/113 + 真实 DTB 113/113 | 板级 |
| `boards/kickpi-k1-parity-check.py` | K1 66 条：gmac reset 引脚（gpio2 PD3，**禁止回退成 gpio3 PB3**）、rgmii+双向 delay、EEE 1000T 关闭、mdio 占位 PHY、NVMe 槽 GPIO 上电、pcie30phy 不得写 data-lanes、SATA 只在 sata0、NPU 必须 disabled | `--selftest`（66/66） |
| `boards/hinlink-h88k-parity-check.py` | H88K 56 条：gmac0 rgmii-rxid 单侧 delay、2.5G 两口走 pcie2x1l0/l1（含 reset 脚）、pcie3x4 NVMe + 按需 3V3、HDMI 双 enable 脚、NPU 开启但禁止 5.10 分核节点 | `--selftest`（56/56） |
| `boards/kickpi-k1-image-gate.sh` | K1 镜像层（SATA/NVMe 模块在位） | 板级 |
| `console-rootfs-gate.py` | `/chosen` 无 bootargs + `stdout-path`（认 `/serial@...` 与 `serial2:...` 两写法）+ `fiq-debugger` 必须 disabled | `--selftest`（3 例，含真实出厂负例） |
| `dts-lint.py` | 板级 DTS 纯文本语法（秒级，先于编译） | `--selftest` |
| `factory-parity-audit.py` | 取证基线 vs 产物的全树语义审计（硬红必须 0，白名单逐条登记） | 自带正/负例 |
| `pin-map-audit.py` | 引脚级逐脚对照（A 类漏接 / B 类挪用 / C 类功能错位） | 合成 DTB |
| `spec-pins-crosscheck.py` | 规格书引脚表 ↔ 实编译 DTB（不依赖基线，唯一能发现"基线本身错"的一道） | `--selftest` |
| `reverify-factory.py` | 拿到原厂 DTB 后判断哪些结论要翻案（先比 SHA，输入=基线时判"自证无效"） | — |
| `hardware-truth-gate.py` | 真值树 vs 产物 + 双 console 口径（ttyFIQ0/ttyS2）；同时是**自包含 FDT 解析器** | `--selftest` |
| `boot-silence-triage.py` | `Starting kernel` 后零输出的五分钟分诊（区分"能零输出"与"只能有日志后挂"） | — |
| `lib/fdtlib.py` | FDT 解析/序列化**唯一实现库**（不得往里加断言）；含 `label→真实路径` 符号表归一（`_canon` / `apply_symbols`），判据因此可以按 `&gmac0` 语义写，不绑地址 |
| `lib/paritykit.py` | 板级判据的**跑法与自测骨架**：跑真 DTB + "合成正例全绿 + 每条判据必有一处单点篡改能精确报红" 的自测。板级脚本只声明断言表与合成树 |

### 2.3 镜像与包

| 脚本 | 作用 |
|---|---|
| `verify-image-gate.sh` | 镜像层闭环（**全部由 `board.toml` 驱动，脚本里没有任何一块板的私有字符串**）：分区表非 GPT、boot.scr↔armbianEnv↔p2 UUID、④ dtb 用契约里的 `boot_fdt_file`、fstab/init/模块；⑧ 无线固件按 `[wireless]`；⑨ **网口身份**按 `[network]`（eth_order 同值、udev 逐口与死规则反断言、`.default-network`、`blacklist_modules` 真被拦住；**非桥板构建期 interfaces 只允许 `lo`、不得写 static 100.1；声明 `bridge_name` 的桥板必须有地址与 `bridge-ports`**）；⑩ roceos 收尾（ttyFIQ0 mask、/opt/roceos、3 个 service 的 wants 链接、nginx 站点与 default 移除、apt 防护、空壳包）；⑪ **发行件口径**按 `[build]`（镜像名 `_minimal`、rootfs 体积下限 `GATE_MIN_ROOTFS_MIB`=1000、8MiB 处 FIT 魔数、`GATE_RKBIN_DIR` 给出时比对引导区 DDR blob 来源、`networking_stack=none` ⇒ 无 NM/nmcli/配置/netplan 且 ethtool 在位、`extensions` 含 istorenext ⇒ init-network 真挂 networking.service、smartmontools 包在但不启用）。跑时给 `BOARD_ID=`，缺则 rc=2 拒跑 | `verify-image-gate-selftest.py`（58 项全过） |
| `verify-image-gate-selftest.py` | 镜像门禁的自测：按各板契约造假 M1/M2 树 + 稀疏假镜像（8MiB 处写 FIT 魔数、0x8000 处写 DDR blob），正例断言 ④/⑨/⑩/⑪/⑫ 全绿，**逐条负例**断言真的会红（eth_order 错序 / 缺 udev / 死规则 / 非桥板写死 static 100.1 / 黑名单没拦 / 契约 dtb 缺失 / 镜像名无 `_minimal` / 固件名板名段或结构错 / 非 FIT 魔数 / 引导区无 DDR blob / rootfs 体积不足 / 有 NM / smartmontools 被启用或包缺失 / istorenext 未挂 / roceos 服务缺 wants 链接 / 关机 hook 不在位或不可执行 / 解释器缺失 / 帧抄错一位 / 没排除 reboot / 缺 halt）+ 无 BOARD_ID 拒跑（共 58 项）。**为什么必须有**：2026-12-12 那次 90 分钟构建，镜像是对的，判据却写死了另一块板；⑪ 那批判据原先只有单板仓在判 | 每轮 verify-all + CI gate |
| `packages-parity-check.py` | 包集合 vs 官方 minimal 口径（918 包那个坑） |
| `gpt-fix.py` | GPT 元数据校验/修复（MBR 时自动跳过；保留作历史卡兜底） |

### 2.4 上游与载荷

| 脚本 | 作用 |
|---|---|
| `fetch_dts_chain.py` | 递归抓 vendor 内核里板级 DTS 的 include 链（raw，21~28 个文件，替代 250MB 全仓；处理 symlink 头文件） |
| `check-roceos.py` | 核对 `official-roceos.txt` 的 `version` 与官方更新通道（`stable_arm` / `arm64`）最新版；退出码 0=一致 / 1=落后（交 `roceos-sync.py`）/ 2=输入或网络错误；`--summary` 写步骤摘要，`--emit-latest <json>` 把接口响应落盘供跟版复用（同一 job 只查一次官方接口，避免 runner 瞬时不可达造成假红） |
| `roceos-sync.py` | 自动跟官方 roceos：查版本 → 下官方包并校验 sha256/size → 按官方安装映射重建本仓载荷 → 更新 `official-roceos.txt`（唯一真源）与六板 `extensions/*.sh` 的 `ROCEOS_PAYLOAD_SHA256`（全验后统一改）；退出码 0=已最新 / 10=已重建并写 pin / 2=失败；默认 `--repo lyw-OS`，`--latest-json <file>` 复用核对结果（跳过在线查询，CI 必带），`--force <ver>` / `--dry-run` 可测 |
| `mk-release.py` | 生成每板 Release 元信息（固定滚动 tag `inextos-<板>-latest` / 标题 / 正文 / 附件清单），不联网；三条硬约束：dist 恰好一份 `*.img.xz`、两校验件齐全（`.img.xz.sha` 必带、`.img.sha` 留档）、发布正文点名本镜像与双 sha；`--selftest` 10 例（正 5 / 负 5） |
| `publish-release.sh` | 每板滚动发布：调 `mk-release.py` 生成元信息 → 清理本板历史 `<板>-<YYYYMMDD>-r<N>` → 先删同名 `inextos-<板>-latest` 再重建（`--latest=false`），仓库常驻 Release = 板数；`--selftest` 覆盖删旧/不误删别板/覆盖重建/首次创建 |
| `patch-hunk-lint.py` | 内核 patch 的 hunk 行号/context 静态检查 |
| `verify-assert-lint.py` | 断言脚本自身的静态检查（grep 断言写错时会静默失效） |
| `net-pin-check.py` | 网口引脚与角色映射（读板级配置 + rootfs） |
| （无） | K1 DTS 反编译转写已用完，工具归档到 `legacy/one-shot-tools/` |

## 三、自测是硬要求

每道门禁都必须有 `--selftest`，且**负例必须精确报红**——否则它就是"永远绿"的装饰品。
`verify-all.sh` 会逐个跑；漏了自测的脚本在 review 时直接打回。

反例的三种来源（按可信度）：
1. 内存合成树 + 字节篡改（最快，覆盖全部分支）；
2. 真实取证基线件（出厂/实机件天然是负例，最可信）；
3. 历史事故原件（如 dc-a588 出厂 DTB 的 `bootargs PARTUUID` —— 判据拦不住它等于没在干活）。
