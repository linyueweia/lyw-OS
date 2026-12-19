# lyw-os —— iNextOS 多板标准适配仓

原先每块板一个仓（7 个 iNextOS 兄弟仓 + 5 个 fnOS 兄弟仓），同一个门禁有 3~6 个版本、
同一份上游 pin 有 6 个值、同一类坑被反复踩。本仓把 **iNextOS 侧**收敛成一个仓：

- **一块板 = 一个目录 + 一份 `board.toml`**；
- **公共逻辑只有一份**（`common/board-standard.inc`、`tools/`、CI 编排）；
- **分区表全仓统一 `msdos`（MBR）**，由生成器写死 + 契约门禁复核；
- **坑与自检各有唯一索引**：`docs/pitfalls/`、`tools/README.md`。

> **R5S（NanoPi R5S）不并入本仓** —— 按业主要求单独维护，其板级文件已从迁移范围排除。
> fnOS 侧的兄弟仓（`ai-ff` / `xck-nas` / `lyw-kf` / `GF` / `lyw-hk`）是**另一套系统**
> （官方飞牛基镜像 + 三件替换），不作为本仓 target；它们只提供板级事实的取证来源。

## 一、支持的板

| 目录 | 板 | SoC | 网口身份（`/etc/eth_order`） | 管理地址 | 迁移前仓库 |
|---|---|---|---|---|---|
| `boards/ai-733` | AI733（innohi MCU 电源板） | RK3588 | `0003:31:00.0` → eth0（LAN）<br>`0002:21:00.0` → eth1 | 192.168.100.1 @eth0 | `linyueweia/ai-ii`（已删库） |
| `boards/dc-a588` | DC A588（定昌） | RK3588 | `fe1b0000.ethernet` → eth0（LAN）<br>`0003:31:00.0`（RTL8111）→ eth1 | 192.168.100.1 @eth0 | `linyueweia/GG`（已删库） |
| `boards/hinlink-h88k` | Hinlink H88K | RK3588 | `0004:41:00.0` / `0003:31:00.0`（2.5G×2）<br>`fe1b0000.ethernet`（千兆）→ eth2 | 192.168.100.1 @eth2 | `linyueweia/lyw-hh`（已删库） |
| `boards/lyt-t68m` | LYT T68M（方法论母本） | RK3568 | `fe2a0000` / `fe010000`（GMAC）<br>`0002:21:00.0` / `0001:11:00.0`（RTL8125） | 192.168.100.1 @eth0 | `linyueweia/lyw-OS` |
| `boards/kickpi-k1` | KICKPI K1 | RK3568 | `fe010000` → eth0（WAN）<br>`fe2a0000` → eth1（LAN） | 192.168.100.1 @eth1 | `linyueweia/lyw-kk`（已删库） |
| `boards/g68-plus` | NSY G68 Plus（AX3000） | RK3568 | `fe2a0000` → eth0（LAN）<br>`fe010000` → eth1 | 192.168.100.1 @eth0 | `linyueweia/j86` |

规范蓝本是 **DC A588 那一套**（六道门 + 取证三件套最完整），不是 AI733。

> 「迁移前仓库」只作**产地留痕**：装配不读它们，`[payload]` 与 `official-roceos.txt` 都指本仓。
> 2026-12-12 已删 `ai-ii` / `GG` / `lyw-hh` / `lyw-kk` 四仓（`j86` 保留不动），
> 全量 git 镜像留在 `D:\Hermes\backup\inextos-siblings-20261212\`。
> 这些名字现在指向 404 是**预期状态**，不是坏链 —— 但别再把它们当构建入口。

### 无线（`wlan0`）不属于 `eth_order`

`eth_order` / `udev` / `interfaces` 管的是**有线口改名与身份**；`wlan0` 由驱动自建，
不改名、不配 interfaces。但它必须在 `board.toml` 的 `[wireless]` 里**显式登记** ——
AI733 实机无线一直可用，整合后的契约里却一处都没提，属于"能用的东西在事实源里不存在"，
下一个人只会以为漏写。现在有/无都写清楚，镜像门禁也按它断言固件：

| 板 | 无线 | 接口 | 实机状态 |
|---|---|---|---|
| AI733 | AP6398S（SDIO, brcmfmac） | `wlan0` | ✅ 可用（用户确认） |
| DC A588 | AP6275P（PCIe, brcmfmac） | `wlan0` | ⏳ 等板：`lspci` 43ec + 固件 |
| G68 Plus | MT7916（PCIe, mt7915e） | `wlan0` | ⏳ 未上板（slot 待 `lspci`） |
| T68M | AIC8800（SDIO, aic8800） | `wlan0` | ⏳ 固件随载荷装，wlan0 未单独验收 |
| H88K | 无（DTS 保留 `wifi_regon` 轨，未接模组） | — | — |
| K1 | 无（Seekwave SWT6621S 支持已移除） | — | — |

## 二、目录结构

```
lyw-os/
├── boards/<id>/
│   ├── board.toml                    # ★ 唯一事实源（模型/SoC/网口/**无线**/分区表/取证件/钩子）
│   ├── config/boards/<id>.csc        # 由 genboard.py 生成（勿手改，CI 会判红）
│   ├── dts/*.dts(.dtsi)              # 板级设备树（stage.py 铺到 userpatches/kernel/<dir>/dt/）
│   ├── extensions/*.sh               # 板级扩展（roceos 那份是生成的薄壳，其余手写）
│   ├── overlay/                      # 板级 overlay 文件（如 h88k 的 roceos-ai 官方件）
│   ├── extras/*.sh                   # 板级钩子（内联进生成的板级配置）
│   ├── assets/                       # 需要装进镜像的脚本（如 MCU 断电 hook）
│   ├── truth/                        # 取证基线件 + SHA256SUMS（只读）
│   ├── docs/  ref/                   # 板级证据 / 参考件（非真值）
│   └── legacy.csc.orig               # 迁移前原板级配置（对照用）
├── common/board-standard.inc         # ★ 公共钩子：分区表断言 / 网口四文件 / 驱动口径 / hold dtb
├── common/roceos-standard.inc        # ★ roceos 装机唯一实现（6 板共用；板级只剩薄壳）
├── patch/kernel/<kernel_patch_dir>/  # ★ 板级内核补丁源（board.toml 的 kernel_patches 声明；
│                                     #   铺进构建树是 userpatches/kernel/<dir>/，别多写一层 patch/）
├── templates/board.csc.tmpl          # 生成模板（板级配置）
├── templates/roceos-extension.sh.tmpl # 生成模板（roceos 扩展薄壳）
├── templates/workflow-board.yml.tmpl # 生成模板（每板手动工作流）
├── tools/                            # ★ 唯一一套自检（见 tools/README.md）
│   ├── boards/<id>-parity-check.py   # 板级断言表（叠加在通用判据上）
│   ├── stage.py                      # 铺构建树（--check 静态验证布局闭合）
│   ├── roceos-sim.py                 # roceos 扩展实跑（假载荷装到假 rootfs）
│   └── hooks-sim.py                  # 公共钩子实跑（假 SDCARD）
├── docs/pitfalls/                    # ★ 统一坑库（见索引）
├── official-roceos.txt               # roceos 载荷 pin 唯一真源（全仓一份）
├── last-upstream-sha                 # armbian-easepi 上游 pin（全仓一份）
└── .github/workflows/
    ├── build.yml                     # 全仓入口：push / 定时 / 一次编多块（gate → plan → dtb/build matrix）
    └── board-<id>.yml                # 每板手动入口（生成物）：Actions 侧栏点板名即编这块板
```

> **手动只编一块板**：别在 `build.yml` 的 `board` 下拉里挑，直接点侧栏里那块板的名字。
> `board-<id>.yml` 由 `tools/genboard.py` 从 `templates/workflow-board.yml.tmpl` 生成，
> 与 `build.yml` 的 `dtb`/`build` 步骤逐条一致（`workflow-plan-lint.py --parity` 钉着）。

## 三、两条硬规则

### 3.1 事实只写一遍：`board.toml` → 生成 → 契约门禁

板级配置**不手写**。`board.toml` 里只有十几行事实，`tools/genboard.py` 生成
`config/boards/<id>.conf`；CI 与本地都用 `--check` 复核，手改生成物直接判红。

这样做的直接收益：7 仓时代的"同一段注释六个版本""某仓漏改一个钩子"在结构上不可能再发生。

### 3.2 分区表全仓统一 `msdos`（MBR）

GPT 的备份头 / `last_usable_lba` / 保护 MBR count 都按**镜像文件大小**算，dd 进更大的卡后
内核严格校验会**拒表** → 只出 `mmcblkX`、不出 `p1 p2` → `Waiting for root device`。
MBR 没有这三个字段，任何容量的卡免修补。

- 生成器只接受 `msdos`（写别的直接报错）；
- `contract-gate.py` 读回生成物再验一遍；
- `verify-image-gate.sh` 验产物表非 GPT；
- 迁移前的 3 板 gpt（h88k / kickpi-k1 / g68-plus）已统一为 msdos。

## 四、本地使用

```bash
# 1) 只校验（最快，无网络）
bash tools/verify-all.sh

# 2) 含逐板真实编译（抓 vendor include 链 → cpp + dtc -@ → 通用/专属判据）
bash tools/verify-all.sh --with-dtb
bash tools/verify-all.sh --board ai-733 --with-dtb

# 3) 单道门
python3 tools/contract-gate.py
python3 tools/genboard.py --check
BOARD_ID=ai-733 python3 tools/boards/generic-parity-check.py build/board.dtb
python3 tools/boards/ai-733-parity-check.py build/board.dtb
python3 tools/console-rootfs-gate.py build/board.dtb
```

改完 `board.toml` 或 DTS 后固定动作：

```bash
python3 tools/genboard.py          # 重新生成板级配置
bash tools/verify-all.sh --with-dtb
git add -A && git commit
```

## 五、CI

**两个入口，一套逻辑**：

| 入口 | 触发 | 用途 |
|---|---|---|
| `.github/workflows/build.yml` | push / 每日定时 / 手动（`board` 下拉） | 全仓门禁 + 按改动分片的 DTB 快验；手动时可选 `all` 或多块 |
| `.github/workflows/board-<id>.yml` | **仅手动** | 只编这一块板。Actions 侧栏点板名 = 选板，不必在下拉里挑 |

单板入口是**生成物**（`genboard.py`），不是手抄的 6 份：`dtb`/`build` 的步骤与
`build.yml` 逐条相同，`--parity` 判据比对，改一边忘另一边就红。它**不带 push/schedule** ——
否则 push 一次会同时触发两份文件，同一块板的 DTB 验两遍。

`build.yml` 分层：

| job | 粒度 | 做什么 |
|---|---|---|
| `gate` | 全仓一次 | `genboard --check` + `contract-gate --selftest/--` + dts-lint 自测 + 编排推演 + 策划器自测 + 新板接入自测 + 布局消费者 + 规划矩阵 |
| `upstream` | 全仓一次 | `last-upstream-sha` ↔ `jjm2473/armbian-easepi@easepi-v26.02` HEAD |
| `dtb` | **按板 matrix** | 抓 include 链 → cpp+dtc `-@` → 通用判据 + 板级判据 + 控制台门禁 + 取证全树审计 |
| `build` | **按板 matrix** | `stage` 铺树 → 取框架 → 编译 → 镜像自证 → 压缩 `xz` + 双 sha（仅 `task=auto|build` 手动触发） |
| `publish` | **按板 matrix** | 下载本板 artifact → `tools/mk-release.py` 算 tag/正文 → `gh release create`。**每板一个 Release**，tag = `<板>-<YYYYMMDD>-r<run号>` |

**跑哪几块板由 `tools/plan-boards.py` 决定，不是"每次都全量"**：

- `push` 只跑**改动涉及**的板（只改了 `boards/lyt-t68m/` → 只跑 T68M）；只有改
  `common/` / `tools/` / `templates/` / `.github/` 这些**共用层**才全量 —— 共用层出问题
  是六块板一起出问题，漏跑等于放过；
- `gate` 的 checkout 固定 `fetch-depth: 0`：分片靠 `git diff $GITHUB_BEFORE $GITHUB_SHA`，
  浅克隆下这条命令必然 128，策划器就会把「不知道改了什么」当成「只改了文档」→ 0 块板 →
  整发 run 40 秒绿、什么都没验（详见 `docs/pitfalls/06-CI与门禁.md` §06.7）；
- 手动触发 `board=` 支持 `all`｜单块 `ai-733`｜多块 `ai-733,dc-a588`，**默认不再是"点了就跑六块"**；
- **并发组按板**（`image-<board>` / `dtb-<board>`）：单板 dispatch 不会被另一块板的 run
  堵住，也不会像 workflow 级并发那样把排队中的单板 run 顶掉；
- 这些语义由 `plan-boards.py --selftest` 钉住（单板分片 / 共享层全量 / 文档改动 → 0 块 /
  未知板即报错 / `boards/` 下有目录没 `board.toml` 即报错）。
- **零 `actions/cache`**：框架源码目录是 git worktree，缓存 `sources` 而不缓存 `git-bare`
  会让指针悬空（`exit 43: Bare repo worktree gitdir not found`），增量收益≈0、失败率 100%。

### 5.0 产物在哪：artifact 与 Release 不是一回事

| | workflow artifact | GitHub Release |
|---|---|---|
| 位置 | 该 run 页面最底部的 **Artifacts** 区 | 仓库首页右侧 **Releases** |
| 有效期 | 14 天，过期自动删 | 长期 |
| 下载 | 需登录，且必须进对应 run 才找得到 | 直接链接，可给别人 |
| 用途 | 排障、比对、临时取件 | **刷机取件** |

今天六块板的整机构建全绿、镜像也都在 artifacts 里，但 Releases 页面停在旧格式的
`t68m-20261209-r139` —— 原因不是构建失败，是**合仓重写工作流时 `gh release create`
那一段没被搬过来**。现在由 `publish` 作业负责，判据在 `tools/verify-all.sh` 的骨架自证里
（`CI 有发布环节` / `每板工作流也带发布`），删掉或漏掉会直接红。

发布件的三条硬约束（`tools/mk-release.py`，`--selftest` 8 例）：

1. dist 里**恰好一份** `*.img.xz` —— 两份就是混了两次构建，发出去刷错镜像没人能分辨；
2. **三个校验件齐全**（`.img.xz.sha` 必带，`.img.sha` 留档用于排障）；
3. 压缩后 **≥500MiB** —— 小于它说明框架没铺全（空流程也能吐个 `.img`）。

### 5.1 新增一块板：照骨架填（七步）

完整字段表与每一步的"为什么"见 **[`docs/框架标准.md`](docs/框架标准.md)**；逐字段说明
见 [`templates/board.toml.tmpl`](templates/board.toml.tmpl)。骨架是固定的：

```
boards/<id>/
├── board.toml            唯一事实源
├── dts/                  板级设备树
├── config/boards/        生成物（genboard 出，禁止手改）
├── extensions/           扩展薄壳（逻辑在 common/*.inc）
├── docs/README.md        板级入口（板 id / SoC / DTB / 取证状态 四事实必须写）
├── truth/                取证基线 + README.md（没有基线也要有，写"为什么没有"）
└── LEGACY-README.md      迁移前旧仓原文（删库后唯一追溯）
```

七步：

```bash
# 1) 起骨架（目录 + 生成物 + 门禁 TODO；不继承母板的取证与说明）
python3 tools/newboard.py <新板id> --from dc-a588 --name "厂商 型号"

# 2) 填事实表（对着 templates/board.toml.tmpl 逐项改实测值，硬件事实一个都不许继承）
# 3) 放 DTS 到 boards/<id>/dts/，文件头写清来源与重写原因
# 4) 定取证：truth/ 放件 + SHA256SUMS，或保持 kind="none" 并在 truth/README.md 写清原因
# 5) 写判据 tools/boards/<id>-parity-check.py（必须能跑 --selftest，负例真会红）
# 6) 写入口 boards/<id>/docs/README.md（四事实 + 本板特有件 + 验收判据）

# 7) 四条判据全绿
python3 tools/contract-gate.py <新板id>   # 反复跑到 0 条红，它会逐条说还差什么
python3 tools/framework-lint.py           # 骨架八条，六板一致
python3 tools/doc-path-lint.py            # 文档点名的仓内件真在
python3 tools/genboard.py --check         # 生成物没漂
bash tools/verify-all.sh                  # 全仓
```

不需要改 workflow、不需要改脚本 —— 策划器按 `boards/*/board.toml` 发现板，
`dtb`/`build` 的 matrix 由它驱动；`genboard.py` 还会顺带生成
`.github/workflows/board-<id>.yml`，Actions 侧栏里立刻多一个能点的板名。

脚手架**故意不继承母板的取证件与生成物**：`truth/`、`config/`、`extensions/` 不拷
—— 继承别人的取证就是两块板共用一份证据，是最危险的假绿；`docs/` 也不拷（别人的
说明不是你的说明），但**会生成空壳**，`framework-lint` 会因为它缺四事实一直红。
新板的 `truth.kind` 先落 `none`、`gates.parity` 先留空，门禁红着催你补齐，
而不像"复制粘贴一块板"那样**全绿但全是母板的伪影**。

这条链本身有自证：`tools/newboard.py --selftest` 在临时仓里真造一块板，断言
「生成物出现 → 契约门禁认这块板 → 策划器把它纳入 CI」。另有两道克隆判据：
两块板的 `[board].model` 逐字相同 → 直接红；`truth/` 里出现别的板 id 的件 → 直接红。

**「全绿」不等于「实机能起」**：本仓唯一的实机判据是插卡烧录后串口到
`Reached target multi-user.target`；DTB 判据绿只证明语义自洽。

## 六、迁移进度（诚实标注）

| 阶段 | 内容 | 状态 |
|---|---|---|
| B1 | 骨架 + 6 板契约 + 生成器 + 公共钩子 + 门禁/坑库统一 + DTB 快验 CI | ✅ 完成 |
| B2 | 整机构建 job（`stage` 铺树 → 编译 → 镜像自证）按板 matrix 接入 | ✅ 接入（`task=build`；首次真构建需手动跑一次） |
| B3 | roceos 扩展 6 份收敛为「公共实现 + 薄壳」 | ✅ 完成（`common/roceos-standard.inc`） |
| B4 | 管理地址守护（每 20s 补 192.168.100.1，跟随桥）收敛为公共逻辑 | ✅ 完成（`std_admin_ip_watchdog`） |
| B5 | 构建树铺盘通道（DTS / 内核补丁 / 扩展 / overlay 真的进框架目录） | ✅ 完成（`tools/stage.py`，6 负例自测） |
| B6 | **框架层固化**：骨架八条判据 + 文档路径判据 + 字段表模板 + 七步流程 + 六板矩阵 | ✅ 完成（`tools/framework-lint.py` / `tools/doc-path-lint.py` / `docs/框架标准.md`） |

**行为等价性不靠实机证明**：B4 的搬迁用 `tools/hooks-sim.py` 在假 SDCARD 上把公共钩子
真跑一遍（6 板 × 8 项：四文件内容、守护脚本接线、`sh -n`、wants 链接、驱动黑名单、
smartmontools 未启用），离线几秒完成，已进 CI 的 `gate` job。它顺带抓到了一个真 bug：
`std_network` 里那条「interfaces 必须含管理地址」的构建期断言写成了 `^address`，
而 heredoc 生成的行有 4 空格缩进 —— 这条断言从落地起就从未在本地执行过，
一直在等真构建才炸。这也说明：**"构建期断言"必须能在不构建时被跑一遍**。

**关于实机**：AI733 / DC A588 / H88K / K1 / T68M 在迁移前的各自仓里都已实机验收通过
（h88k 实机 192.168.10.90、K1/T68M/A588 各自刷卡验收），本仓没有推翻这些结论，
也没有"未验证就不敢动"的说法 —— 收敛只搬既有实机逻辑，判据是产物等价，不是再刷一次卡。
**G68 Plus 是唯一没上过板的**（旧仓 `LEGACY-README.md` 里 `⑥ 实机验收 ⏳ 待有板`），
它的 DTS 判据全绿只代表语义自洽，不代表这台机器能起。
**AI733 仍有一项待实机**：关机修复（i2c4m3 + 删假属性 + shutdown hook）。
**B2 未接时**：本仓不产出整机镜像，任何"绿"只覆盖 DTS/判据/钩子产物，不宣称镜像可启动。

## 七、文档索引

- **自检总表**：[`tools/README.md`](tools/README.md) —— 每个脚本管什么、何时跑、有没有自测
- **FFmpeg 硬编统一修复**：[`docs/FFmpeg硬编统一修复.md`](docs/FFmpeg硬编统一修复.md) —— 全仓六板 rkmpp 不可用的根因/公共 dtsi/实机验证/排障命令
- **统一坑库**：[`docs/pitfalls/00-索引.md`](docs/pitfalls/00-索引.md) —— 现象→根因→处置→判据落点
  - [01 启动链](docs/pitfalls/01-启动链.md)（零输出 / uart2 / bootargs）
  - [02 网络与网口身份](docs/pitfalls/02-网络与网口身份.md)（PCIe 不上电 / eth_order / r8168 MAC / EEE）
  - [03 分区表与镜像](docs/pitfalls/03-分区表与镜像.md)（GPT→MBR / _minimal / 网络栈 / 残次镜像）
  - [04 关机与电源](docs/pitfalls/04-关机与电源.md)（MCU 断电帧 / i2c4m3 / DTS 里的假属性）
  - [05 DTB 与真值](docs/pitfalls/05-DTB与真值.md)（真值优先级 / `dtc -@` / 属性名随内核线变）
- **首启网络对齐官方口径（通用指导）**：[`docs/首启网络对齐官方口径-通用指导.md`](docs/首启网络对齐官方口径-通用指导.md) —— 官方 `istorenext-init-network` 源码依据 / 默认关 watchdog / DSA 交换板唯一例外（G68）判定与登记
- **板级证据**：`boards/<id>/docs/`、`boards/<id>/truth/SOURCE.md`

## 八、上游与 pin

- 框架：`jjm2473/armbian-easepi @ easepi-v26.02`，`last-upstream-sha` 记录。
- 内核：`armbian/linux-rockchip @ rk-6.1-rkr5.1`（vendor 6.1），DTB 快验与整机构建同源。
- roceos：`official-roceos.txt` 是**唯一** pin；6 块板扩展里的 `ROCEOS_PAYLOAD_SHA256`
  必须与它同值（迁移时已把 5 个不同版本统一到当前 3.0.19）。
