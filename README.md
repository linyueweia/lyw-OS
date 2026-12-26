# lyw-os —— iNextOS 多板标准适配仓

原先每块板一个仓（7 个 iNextOS 兄弟仓 + 5 个 fnOS 兄弟仓），同一个门禁有 3~6 个版本、
同一份上游 pin 有 6 个值、同一类坑被反复踩。本仓把 **iNextOS 侧**收敛成一个仓：

- **一块板 = 一个目录 + 一份 `board.toml`**；
- **公共逻辑只有一份**（`common/board-standard.inc`、`common/roceos-standard.inc`、`common/dts/*.dtsi`、`tools/`、CI 编排）；
- **分区表全仓统一 `msdos`（MBR）**，由生成器写死 + 契约门禁复核；
- **坑与自检各有唯一索引**：`docs/pitfalls/`、`tools/README.md`；
- **全部改动的完整说明**：[`docs/改动说明.md`](docs/改动说明.md)（按主题 + 全部提交索引，含新增板 G68 Plus 专章）。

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
| `boards/g68-plus` | NSY G68 Plus（AX3000，**新增适配板**） | RK3568 | `fe2a0000` → eth0（RTL8367S conduit，不上面板）；面板 5 口 = DSA 从口 `lan1..lan4/wan` | 192.168.100.1 @br-lan | `linyueweia/j86`（保留） |
| `boards/aiot-3588ied` | 视美泰 AIoT-3588IED（**新增适配板，2026-12-25 实机验收完成；2026-12-26 对齐 lyw-fn 仅主板功能，副板功能关闭**） | RK3588J | `fe1c0000.ethernet` → eth0（GMAC1）；`0004:41:00.0`（PCIe YT6801）→ eth1 | 192.168.100.1 @eth0 | `linyueweia/lyw-fn`（保留） |
| `boards/zysj-2288a` | 众云世纪 ZYSJ2288A（**新增适配板，未上板验收**） | RK3588 | `0002:21:00.0`（PCIe）→ eth0；`0003:31:00.0`（PCIe）→ eth1 | 192.168.100.1 @eth0 | `linyueweia/lyw-fn`（保留） |

规范蓝本是 **DC A588 那一套**（六道门 + 取证三件套最完整），不是 AI733。
**合仓时的六块板均已上板实机验收**（前五板迁移前各自验收；G68 Plus 2026-12-14 上板起逐项实测，
记录见 `boards/g68-plus/docs/README.md`；AI733 的 MCU 关机修复、H88K 全部偏离项均已实机验证通过，2026-12-19 确认）。
`aiot-3588ied` 与 `zysj-2288a` 是 2026-12-23 按同一标准新增的两块板：其中 `aiot-3588ied` 已于 2026-12-25
完成四轮 DTS 修复（6 类契约 / 三路 PCIe compatible / AV1 启用）并**实机验收完成**（`[wireless].verified = true`，
用户确认“完美了，实机验收完毕”，`journalctl -b -p err` 修复项清零、剩余均为已登记固定噪音）；2026-12-26 又按
`lyw-fn` 主板口径关闭副板功能（蓝牙、ES8388 模拟音频、Type-C DP Alt-Mode、adc-keys、未用总线；仅保留主板功能），
新 DTB `b2242b75…` 实机上板复核通过（`journalctl -b -p err` 59 行全为已登记固定噪音、失败服务 0）；`zysj-2288a`
仍只过静态门禁、未上板验收。下文历史章节里的“六块板 / 六板”指合仓时的六块已验收板。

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
| DC A588 | AP6275P（PCIe, bcmdhd） | `wlan0` | ⏳ 等板：`lspci` 43ec + 固件 |
| G68 Plus | MT7916（PCIe, mt7915e，双 wiphy） | `wlan0` / `wlan1` | ✅ 实机 2.4G(ch6) + 5G(ch157) `AP-ENABLED`；固件/原厂 eeprom/link/hostapd 适配层（唯一要四件套的板） |
| T68M | AIC8800（SDIO, aic8800） | `wlan0` | ⏳ 固件随载荷装，wlan0 未单独验收 |
| H88K | 无（DTS 保留 `wifi_regon` 轨，未接模组） | — | — |
| K1 | 无（Seekwave SWT6621S 支持已移除） | — | — |

### 首启网络：六板默认对齐官方，G68 是唯一登记例外

官方 `istorenext-init-network` 首启读 `.default-network` 写一次 `192.168.100.1` 后自禁用、
删文件；**官方没有「每 20 秒补 100.1」的常驻 watchdog**。因此：

- **五块非桥板**：`admin_ip_watchdog = false`、构建期 `interfaces` 只写 `lo`、static 100.1 交给官方脚本首启写；
- **G68 Plus（DSA 交换板，唯一例外）**：管理口是五从口桥 `br-lan`，官方脚本整文件覆盖 `interfaces`
  会抹掉 `bridge-ports` → 建不出桥。保留构建期桥定义 + 显式 `admin_ip_watchdog = true`
  （契约门禁 ④a 强制：声明 `bridge_name` 的板必须 true、非桥板必须 false），
  守护单一循环「首启自愈建桥 → 后台建 `br-lan1` 接管后解绑并撤桥」消除双 IP。

权威依据与判定树见 [`docs/首启网络对齐官方口径-通用指导.md`](docs/首启网络对齐官方口径-通用指导.md)。

## 二、目录结构

```
lyw-os/
├── boards/<id>/
│   ├── board.toml                    # ★ 唯一事实源（模型/SoC/网口/**无线**/首启网络/分区表/取证件/钩子）
│   ├── config/boards/<id>.csc        # 由 genboard.py 生成（勿手改，CI 会判红）
│   ├── dts/*.dts(.dtsi)              # 板级设备树（末尾 include common/dts 对应公共 dtsi）
│   ├── extensions/*.sh               # 板级扩展（roceos 那份是生成的薄壳，其余手写）
│   ├── overlay/                      # 板级 overlay 文件（如 h88k 的 roceos-ai 官方件）
│   ├── extras/*.sh                   # 板级钩子（内联进生成的板级配置）
│   ├── assets/                       # 需要装进镜像的脚本/固件（如 AI733 MCU 关机、G68 无线三件套）
│   ├── truth/                        # 取证基线件 + SHA256SUMS + SOURCE（只读）
│   ├── docs/  ref/                   # 板级入口 README + 证据报告（非真值）/ 参考件
│   └── legacy.csc.orig               # 迁移前原板级配置（对照用）
├── common/board-standard.inc         # ★ 公共钩子：首启网络/分区表断言/网口四文件/驱动口径/hold dtb/守护
├── common/roceos-standard.inc        # ★ roceos 装机唯一实现（6 板共用；含 service 权限 0644 归一 + 断言）
├── common/dts/rk3568-media-drm.dtsi  # ★ 公共媒体/硬编/显示路由（RK3568 六板统一 include）
├── common/dts/rk3588-media-drm.dtsi  # ★ 公共媒体/硬编/显示路由（RK3588）
├── common/dts/rk3588-hdmi-display.dtsi # ★ 可选 HDMI 显示层（仅按板 include；AI733 已用）
├── patch/kernel/<kernel_patch_dir>/  # ★ 板级内核补丁源（board.toml 的 kernel_patches 声明；
│                                     #   铺进构建树是 userpatches/kernel/<dir>/，别多写一层 patch/）
├── templates/board.toml.tmpl         # 字段表模板（逐字段怎么填）
├── templates/board.csc.tmpl          # 生成模板（板级配置）
├── templates/roceos-extension.sh.tmpl # 生成模板（roceos 扩展薄壳）
├── templates/workflow-board.yml.tmpl # 生成模板（每板手动工作流）
├── tools/                            # ★ 唯一一套自检（见 tools/README.md）
│   ├── boards/<id>-parity-check.py   # 板级断言表（叠加在通用判据上）
│   ├── stage.py                      # 铺构建树（--check 静态验证布局闭合）
│   ├── roceos-sim.py                 # roceos 扩展实跑（假载荷装到假 rootfs；权限 0644 断言 + 负例）
│   ├── roceos-sync.py / check-roceos.py # 官方 roceos 版本核对 + 自动重建载荷/同步全仓 pin
│   ├── hooks-sim.py                  # 公共钩子实跑（假 SDCARD）
│   └── mk-release.py                 # 每板 Release 元信息（恰好一份 img.xz + 三校验件 + 大小下限）
├── docs/                             # 框架标准 / 改动说明 / 首启网络指导 / FFmpeg 修复 / 坑库
├── official-roceos.txt               # roceos 载荷 pin 唯一真源（全仓一份，当前 3.0.20）
├── last-upstream-sha                 # armbian-easepi 上游 pin（全仓一份）
└── .github/workflows/
    ├── build.yml                     # 全仓入口：push / 每日定时 / 一次编多块（gate → upstream → roceos → dtb/build → publish）
    └── board-<id>.yml                # 每板手动入口（生成物）：Actions 侧栏点板名即编这块板（含 publish）
```

> **手动只编一块板**：别在 `build.yml` 的 `board` 下拉里挑，直接点侧栏里那块板的名字。
> `board-<id>.yml` 由 `tools/genboard.py` 从 `templates/workflow-board.yml.tmpl` 生成，
> 与 `build.yml` 的 `dtb`/`build`/`publish` 步骤逐条一致（`workflow-plan-lint.py --parity` 钉着）。

## 三、两条硬规则

### 3.1 事实只写一遍：`board.toml` → 生成 → 契约门禁

板级配置**不手写**。`board.toml` 里只有十几行事实，`tools/genboard.py` 生成
`config/boards/<id>.csc` / `extensions/<roceos>.sh` / `.github/workflows/board-<id>.yml`；
CI 与本地都用 `--check` 复核，手改生成物直接判红。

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
# 1) 只校验（离线，约 168 项；Windows 下较慢，Linux/CI 快）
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
python3 tools/roceos-sim.py --selftest      # service 0644 权限负例（Linux/CI 真验 mode）
python3 tools/check-roceos.py --pinned official-roceos.txt
```

改完 `board.toml` 或 DTS 后固定动作：

```bash
python3 tools/genboard.py <板id>   # 重新生成该板生成物（csc / 扩展薄壳 / 单板工作流）
bash tools/verify-all.sh
git add -A && git commit
```

## 五、CI

**两个入口，一套逻辑**：

| 入口 | 触发 | 用途 |
|---|---|---|
| `.github/workflows/build.yml` | push（忽略纯 md/docs）/ 每日 03:00 CST 定时 / 手动（`board` 下拉） | 全仓门禁 + 上游/roceos 跟踪 + 按改动分片的 DTB 快验 + 整机构建/发布；手动可选 `all` 或多块 |
| `.github/workflows/board-<id>.yml` | **仅手动** | 只编这一块板（DTB 快验 → 整机构建 → **publish**）。Actions 侧栏点板名 = 选板 |

单板入口是**生成物**（`genboard.py`），不是手抄的 6 份：`dtb`/`build`/`publish` 的步骤与
`build.yml` 逐条相同，`--parity` 判据比对，改一边忘另一边就红。它**不带 push/schedule** ——
否则 push 一次会同时触发两份文件，同一块板的 DTB 验两遍。

`build.yml` 分层：

| job | 粒度 | 做什么 |
|---|---|---|
| `gate` | 全仓一次 | `genboard --check` + `contract-gate --selftest/--`（含首启网络 ④a）+ dts-lint 自测 + 编排推演 + 策划器自测 + 新板接入自测 + 布局消费者 + `roceos-sim`（含 0644 权限负例）+ 镜像门禁自测 + 规划矩阵 |
| `upstream` | 全仓一次 | `last-upstream-sha` ↔ `jjm2473/armbian-easepi@easepi-v26.02` HEAD |
| `roceos` | 全仓一次 | 每日/手动核对官方 `stable_arm/arm64` 最新版 → 需跟版时下载官方包、重建载荷、更新固定滚动 release `roceos-payload`（资产 `roceos-payload-<版本>.tar.gz`，只留最近两版，历史按版本 release 自动清理）、把 pin 写回 `official-roceos.txt` + 六板 `extensions/*.sh` 并 bot 提交回 `main`（只 add 这些文件，绝不带 `.github/workflows/`） |
| `dtb` | **按板 matrix** | 抓 include 链 → cpp+dtc `-@` → 通用判据 + 板级判据 + 控制台门禁 + 取证全树审计 |
| `build` | **按板 matrix** | `stage` 铺树 → 取框架 → 编译 → 镜像自证 → 压缩 `xz` + 双 sha（仅 `task=auto\|build` 手动触发） |
| `publish` | **按板 matrix**（全仓）/ 单板写死 | 下载本板中转 artifact → `tools/publish-release.sh`（内部调 `mk-release.py`）：**每板一个滚动 Release**，tag = `inextos-<板>-latest`，先删同名旧 Release 与本板历史 `<板>-<YYYYMMDD>-r<run号>` 再重建。仓库常驻 Release = 板数（6 板 + 1 个公共 roceos 载荷），不随构建次数累积；**发布成功后立即删除本板镜像中转 artifact**（失败保留 1 天），Actions 不再长期堆积 800MB/次镜像 |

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
| 有效期 | 仅作本次 run 的「构建 → 发布」中转：发布成功后立即删除，失败保留 1 天 | 长期 |
| 下载 | 需登录，且必须进对应 run 才找得到 | 直接链接，可给别人 |
| 用途 | 仅中转；排障保留（失败时 1 天内） | **刷机取件** |

> **2026-12-26 修复**：`build` 每次把约 800MB 镜像传给 `publish` 都走 Actions artifact，过去保留 14 天，
> 免费账号会积到几十 GB 触发 `Artifact storage quota has been hit`（所有板上传步骤一起失败，与板级代码无关）。
> 现在模板与 `build.yml` 的 `publish` 作业在发布成功后立即用 API 删除 `image-<板>` 工件，`retention-days`
> 压到 1 天（失败排查用）；`lyw-os` 与 `lyw-fn` 已清理历史存量镜像工件（分别 43.5GB / 29.8GB）。

历史背景：合仓重写工作流时曾漏掉 `gh release create`，Releases 一度停在旧格式的
`t68m-20261209-r139`；`090f15d` 补回发布环节，`134339d` 修复全部六板单板工作流发布失败
（单板 `publish` 不再走按板 matrix）并加门禁防回归。现在 `publish` 正常产出每板 Release，
现在每板固定滚动 tag `inextos-<板>-latest`（例如 `inextos-g68-plus-latest`），每次构建覆盖旧附件；roceos 载荷固定 `roceos-payload`（资产按版本命名、只留最近两版）。历史上按次的 `g68-plus-20261214-r6`、`roceos-payload-3.0.20` 会在下次对应构建/跟版时自动清理。

发布件的三条硬约束（`tools/mk-release.py`，`--selftest` 7 例）：

1. dist 里**恰好一份** `*.img.xz` —— 两份就是混了两次构建，发出去刷错镜像没人能分辨；
2. **三个校验件齐全**（`.img.xz.sha` 必带，`.img.sha` 留档用于排障）；
3. 压缩后 **≥500MiB** —— 小于它说明框架没铺全（空流程也能吐个 `.img`）。

### 5.1 新增一块板：九步 + 一键适配脚本

> **新增板的唯一权威入口是 [`docs/新增板通用标准.md`](docs/新增板通用标准.md)**——官方对齐锚点表
> + 全流程九步 + 适配工具链 + 机器强制矩阵 + 红线 + G68 例外判定，从零到出固件先看这一份。
>
> **一键体检（随时跑，缺什么红什么，逐条给下一步命令）**：
> `python3 tools/adapt-board.py <新板id> --with-dtb --full`
>
> 展开阅读：字段表与每一步的"为什么"见 **[`docs/框架标准.md`](docs/框架标准.md)**；逐字段说明
> 见 [`templates/board.toml.tmpl`](templates/board.toml.tmpl)；原厂固件拆真值/跨内核迁移见
> [`docs/从原厂固件到板级适配.md`](docs/从原厂固件到板级适配.md) 与
> [`docs/原厂固件跨内核适配标准.md`](docs/原厂固件跨内核适配标准.md)。骨架是固定的：

```
boards/<id>/
├── board.toml            唯一事实源
├── dts/                  板级设备树（rk35xx.dtsi 打底 + 板级差异 + common/dts 媒体 dtsi）
├── config/boards/        生成物（genboard 出，禁止手改）
├── extensions/           扩展薄壳（逻辑在 common/*.inc）
├── docs/README.md        板级入口（板 id / SoC / DTB / 取证状态 四事实必须写）
├── truth/                取证基线 + README.md（没有基线也要有，写"为什么没有"）
└── LEGACY-README.md      迁移前旧仓原文（删库后唯一追溯）
```

九步（每步都有脚本，全部带 `--selftest`，已接入 `verify-all.sh` 与 CI）：

| 步 | 做什么 | 命令 / 产物 |
|---|---|---|
| 1 | 起骨架；`--blank-dts` 直接生成 6.1 空白 DTS（不继承母板任何硬件事实） | `python3 tools/newboard.py <新板id> --from dc-a588 --name "厂商 型号" --blank-dts` |
| 2 | 拆原厂固件：全镜扫 FDT，按节点数排序给候选真值 | `python3 tools/dtb-extract.py 原厂.img -o boards/<id>/truth/factory` |
| 3 | 提硬件事实表（9 类 + 跨内核旧写法迁移提示） | `python3 tools/factory-facts.py truth/<真值>.dtb -o boards/<id>/truth/facts.md --json boards/<id>/truth/facts.json` |
| 4 | 填 `board.toml` 事实表（对着 `templates/board.toml.tmpl` 逐项改实测值，硬件事实不继承；默认 `admin_ip_watchdog=false`，仅 DSA 桥板显式 `true` + 声明桥） | 编辑 `boards/<id>/board.toml` |
| 5 | 写/生成 DTS：`#include` 目标内核树 dtsi + 板级差异 + `rk356x/8-media-drm.dtsi`；过 6.1 契约静态门 | `python3 tools/dts-skeleton.py --id <id> --soc rk3568 --name "..." --facts boards/<id>/truth/facts.json -o boards/<id>/dts/<板>.dts --force`；`python3 tools/kernel-contract-check.py boards/<id>/dts/<板>.dts --board <id>` |
| 6 | 定取证：`truth/` 放件 + `SHA256SUMS`；没有就 `kind="none"` 并在 `truth/README.md` 写清原因 | 编辑 `board.toml [truth]` |
| 7 | 写判据 `tools/boards/<id>-parity-check.py`（必须 `--selftest`，负例真红） | `python3 tools/boards/<id>-parity-check.py --selftest` |
| 8 | 写入口 `boards/<id>/docs/README.md`（四事实 + 本板特有件 + 验收判据） | `python3 tools/doc-path-lint.py` |
| 9 | 一键体检跑绿 + 提交前门禁 | `python3 tools/adapt-board.py <新板id> --with-dtb --full`（骨架/契约/生成物/DTS 语法/6.1 契约/判据/官方偏离/真编译/全仓门禁一次跑完并给下一步）；`bash tools/verify-all.sh` |

```bash
# 最常用三条（其余步骤按上表）
python3 tools/newboard.py <新板id> --from dc-a588 --name "厂商 型号" --blank-dts   # 起骨架
python3 tools/dtb-extract.py 原厂.img -o boards/<id>/truth/factory               # 拆固件找真值
python3 tools/adapt-board.py <新板id> --with-dtb --full                           # 一键体检到全绿
```

一键体检的判定：**全绿前不许提交**；`kernel-contract-check` 对新增板要求 0 ERROR（历史六板只在 `tools/kernel-contract-allowlist.toml` 逐条豁免）；未登记的官方偏离由 `official-parity-gate.py` 拦红。

不需要改 workflow、不需要改脚本 —— 策划器按 `boards/*/board.toml` 发现板，
`dtb`/`build`/`publish` 的 matrix 由它驱动；`genboard.py` 还会顺带生成
`.github/workflows/board-<id>.yml`，Actions 侧栏里立刻多一个能点的板名。
roceos 的装机逻辑与 `service` 权限 0644 归一由公共层 `common/roceos-standard.inc` 自动完成，
新板只需一份由 genboard 生成的薄壳扩展与 `official-roceos.txt` 同值 pin。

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

## 六、迁移与现状（诚实标注）

| 阶段 | 内容 | 状态 |
|---|---|---|
| B1 | 骨架 + 6 板契约 + 生成器 + 公共钩子 + 门禁/坑库统一 + DTB 快验 CI | ✅ 完成 |
| B2 | 整机构建 job（`stage` 铺树 → 编译 → 镜像自证）+ 每板 Release | ✅ 已接入并产出（`publish` 逐步修复完成） |
| B3 | roceos 扩展 6 份收敛为「公共实现 + 薄壳」 | ✅ 完成（`common/roceos-standard.inc`；service 权限统一 0644 + 断言） |
| B4 | 首启网络/管理地址守护收敛为公共层 | ✅ 完成；2026-12-19 按官方口径**默认关 watchdog**，五板构建期不写 static 100.1；仅 G68（DSA 桥板）保留桥守护（单一循环、后台接管后撤桥） |
| B5 | 构建树铺盘通道（DTS / 内核补丁 / 扩展 / overlay / assets 真的进框架目录） | ✅ 完成（`tools/stage.py`，7 负例自测） |
| B6 | **框架层固化**：骨架八条判据 + 文档路径判据 + 字段表模板 + 七步流程 + 六板矩阵 | ✅ 完成（`tools/framework-lint.py` / `tools/doc-path-lint.py` / `docs/框架标准.md`） |
| B7 | 全仓统一修复：FFmpeg 硬编（六板公共 dtsi）、AI-733 可选 HDMI、roceos 权限 0644、恢复 roceos 自动跟版（3.0.20） | ✅ 完成（2026-12-15 ~ 12-19） |
| B8 | **新增板适配工具链**：拆原厂固件 / 事实表 / DTS 空白骨架 / 6.1 契约静态门 / 一键体检（`adapt-board.py`），全部自测并接入门禁与 CI | ✅ 完成（2026-12-19，`79adf73`） |

**行为等价性不靠实机证明**：B4 的搬迁用 `tools/hooks-sim.py` 在假 SDCARD 上把公共钩子
真跑一遍（6 板 × 8 项：四文件内容、守护脚本接线、`sh -n`、wants 链接、驱动黑名单、
smartmontools 未启用），离线几秒完成，已进 CI 的 `gate` job。它顺带抓到了一个真 bug：
`std_network` 里那条「interfaces 必须含管理地址」的构建期断言写成了 `^address`，
而 heredoc 生成的行有 4 空格缩进 —— 这条断言从落地起就从未在本地执行过，
一直在等真构建才炸。这也说明：**"构建期断言"必须能在不构建时被跑一遍**。

**关于实机**：

- **AI733 / DC A588 / H88K / K1 / T68M** 在迁移前各自仓里均已实机验收（h88k 实机 192.168.10.90、
  K1/T68M/A588 各自刷卡验收），本仓收敛只搬既有实机逻辑，判据是产物等价，不推翻既有结论；
- **G68 Plus 2026-12-14 起已上板实机验收**：原厂 SPI 真值 → 最小覆盖 DTS → DSA 五口、
  双灯（work PC0 heartbeat + led-power PC4 常亮）、MT7916（2.4G/5G 可开、原厂 eeprom）、
  FFmpeg 硬编（`h264_rkmpp`/`hevc_rkmpp` rc=0）、首启 `br-lan` 桥进后台与单 IP 均已实测；
  记录见 `boards/g68-plus/docs/README.md` 与 `boards/g68-plus/docs/三份全量交叉验证.md` §7；
- **AI733 MCU 关机修复已实机确认通过**（2026-12-19 用户确认）：i2c4m3 + 删假属性 + shutdown hook，
  「点关机不再自动上电」实机验证通过；
- **H88K 全部偏离项已实机验证通过**（2026-12-19 用户确认）；
- **DC A588 无线 / T68M wlan0** 未单独实机验收（见上表）。

**当前已知状态**：CI 六板 DTB 快验全绿、整机构建与单板发布均已验证可用；
`roceos` 跟版作业恢复后已自动跟到官方 **3.0.20**（载荷资产 `roceos-payload-3.0.20.tar.gz`，从滚动改造起归入固定 release `roceos-payload`；
pin 与六板扩展 `ROCEOS_PAYLOAD_SHA256` 同值 `6db222cc…`）。全绿仍只代表契约/判据自洽，
刷机前请以对应板实机记录为准。

## 七、文档索引

- **★ 新增板通用标准（唯一权威入口）**：[`docs/新增板通用标准.md`](docs/新增板通用标准.md) — 官方对齐锚点表 / 全流程九步 / 机器强制矩阵 / 红线 / G68 例外判定，新增板从零到出固件先看这份
- **★ DTS 节点适配通用标准**：[`docs/DTS节点适配通用标准.md`](docs/DTS节点适配通用标准.md) — 11 类节点（启动链/网络/媒体/显示/音频/存储/USB/电源IO/散热/GPU-NPU/按键灯）的官方依据 + 公共层 vs 板级 + 门禁 + 新增板做法，全仓所有板通用
- **全部改动说明（按主题 + 完整提交索引）**：[`docs/改动说明.md`](docs/改动说明.md) — 从 T68M 适配、合仓、G68 Plus 新增适配到 3.0.20 的每一项改动、文件、判据与验证
- **自检总表**：[`tools/README.md`](tools/README.md) — 每个脚本管什么、何时跑、有没有自测
- **框架标准**：[`docs/框架标准.md`](docs/框架标准.md) — 新板骨架/字段表/七步/六板矩阵
- **从原厂固件到板级适配**：[`docs/从原厂固件到板级适配.md`](docs/从原厂固件到板级适配.md) — 拆固件/判真值/提事实/写 dts/上板实机 SOP
- **★ 原厂固件跨内核适配标准**：[`docs/原厂固件跨内核适配标准.md`](docs/原厂固件跨内核适配标准.md) — 原厂内核(4.19/5.10/6.18)与本仓 vendor 6.1 不一致时的差异地图 / 四查法 / 驱动缺失四条路 / S0–S12 / DoD
- **首启网络对齐官方口径（通用指导）**：[`docs/首启网络对齐官方口径-通用指导.md`](docs/首启网络对齐官方口径-通用指导.md) — 官方 `istorenext-init-network` 源码依据 / 默认关 watchdog / G68 例外判定与登记
- **FFmpeg 硬编统一修复**：[`docs/FFmpeg硬编统一修复.md`](docs/FFmpeg硬编统一修复.md) — 全仓六板 rkmpp 根因/公共 dtsi/G68 quirk/AI733 可选 HDMI/排障命令
- **全量核对报告（本仓 vs 官方框架）**：[`docs/全量核对报告-本仓vs官方框架.md`](docs/全量核对报告-本仓vs官方框架.md)
- **官方偏离登记与官方对齐门禁**：[`docs/官方偏离登记与官方对齐门禁.md`](docs/官方偏离登记与官方对齐门禁.md) — 机器可读台账 `official-deviations.toml` + `tools/official-parity-gate.py`，未登记偏离/失效登记/官方 pin 变化即红
- **统一坑库**：[`docs/pitfalls/00-索引.md`](docs/pitfalls/00-索引.md) — 现象→根因→处置→判据落点
  - [01 启动链](docs/pitfalls/01-启动链.md)（零输出 / uart2 / bootargs）
  - [02 网络与网口身份](docs/pitfalls/02-网络与网口身份.md)（PCIe 不上电 / eth_order / r8168 MAC / EEE / 首启网络 / DSA 桥）
  - [03 分区表与镜像](docs/pitfalls/03-分区表与镜像.md)（GPT→MBR / _minimal / 网络栈 / 残次镜像）
  - [04 关机与电源](docs/pitfalls/04-关机与电源.md)（MCU 断电帧 / i2c4m3 / DTS 里的假属性）
  - [05 DTB 与真值](docs/pitfalls/05-DTB与真值.md)（真值优先级 / `dtc -@` / 属性名随内核线变）
  - [06 CI 与门禁](docs/pitfalls/06-CI与门禁.md)（0 job / skipped 假绿 / 浅克隆分片 / 发布失败 / roceos 跟版消失）
  - [07 构建树与补丁](docs/pitfalls/07-构建树与补丁.md)（补丁/DTS 铺盘位置 / 布局消费者）
  - [08 骨架与文档层](docs/pitfalls/08-骨架与文档层.md)（空壳 README / 指空文档 / 伪自测）
  - [09 权限与系统日志](docs/pitfalls/09-权限与系统日志.md)（service 0666 world-writable / 官方基线日志判定）
- **板级入口**：`boards/<id>/docs/README.md`（G68 实机记录与三份交叉报告在 `boards/g68-plus/docs/`）
- **板级证据**：`boards/<id>/truth/SOURCE.md`、`boards/<id>/docs/`

## 八、上游与 pin

- 框架：`jjm2473/armbian-easepi @ easepi-v26.02`，`last-upstream-sha` 记录。
- 内核：`armbian/linux-rockchip @ rk-6.1-rkr5.1`（vendor 6.1），DTB 快验与整机构建同源。
- roceos：`official-roceos.txt` 是**唯一** pin（`version` / `payload_url` / `payload_sha256`）；
  六板扩展里的 `ROCEOS_PAYLOAD_SHA256` 必须与它同值（`contract-gate` 双向断言）。
  当前跟随官方 **3.0.20**（`stable_arm` / `arm64` 通道，`payload_sha256: 6db222cc6f006d3f462f6e4d34d4b6b3a62891a32a1a817323ad483e07addb09`），
  由 `build.yml` 的 `roceos` job 每日/手动自动核对与跟版（`tools/check-roceos.py` → `tools/roceos-sync.py`），
  跟版后 bot 只提交 `official-roceos.txt` + `boards/*/extensions/*.sh`。**不要手改 pin**。
- roceos `systemd` unit 权限统一 `0644`（官方框架全部 `.service` 为 `100644`；官方载荷里
  `roceos.service` 为 0666 会让 systemd 每次启动告警 `world-writable`）。构建期由
  `common/roceos-standard.inc` 归一并在 `roceos__assert` / `roceos-sim.py` 断言，Windows 上只验装机、
  Linux/CI 验真实权限位。
