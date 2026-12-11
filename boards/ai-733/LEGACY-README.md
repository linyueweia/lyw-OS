# AI733（RK3588）的 iNextOS 板级适配仓库

> **历史归档：迁移前旧仓 README 原文，未改写。** 文中的目录/路径都是旧仓结构（例如
> `patch/kernel/...`、`config/boards/...`），不要照着操作。
> 现行事实源是 `boards/<id>/board.toml` 与 `boards/<id>/dts/`；构建树布局由
> `tools/stage.py` 铺出，规则见仓根 `README.md`。本文件只用来查"当时为什么这么改"。


> **本仓 = AI733（RK3588）的 iNextOS 整机构建适配**。唯一硬件真值 = `linyueweia/ai-ff`
> 仓库（**已在实机完美启动系统，业主确认的可信真值**）：
> ① 硬件真值树 `ai-ff/refs/rk3588-ai-733-fnos-hardware-truth.dtb`（本仓
> `factory/rk3588-ai-733-fnos-hardware-truth.dtb` 与之字节同源，从能启动本板的 fnOS 6.18.18
> 固件提取，880 节点）；② 该仓 `dts/rk3588-ai-733.dts`（6096 行 dtc 反编译展开树）的
> 节点/物理基址/status/GPIO 硬件事实。本仓据此按 vendor 6.1 树重写为 580 行 `#include`
> 源码形态（只含基类 `rk3588.dtsi` + `rk3588-rk806-single.dtsi`，**刻意不含
> `rk3588-linux.dtsi`**，见 §二之「二次定案」），内核属性按 vendor 6.1 裁定；**不是飞牛 fnOS 软件栈**（那是 ai-ff 仓）。
> **不引用 `linyueweia/ai` 的任何取证件**——那套 EVB7 反编译树资料有问题，且把缺
> PCIe config 段的错误骨架固化成正确值。

## 一、板型与真值

真值链（2026-12-11 重建）：

| 真值件 | 来源 | 用途 |
|---|---|---|
| `dts/rk3588-ai-733.dts`（ai-ff，6096 行 dtc 反编译展开树） | 实机启动的 fnOS 固件 | 板级硬件事实蓝本：节点/物理基址/status/GPIO（本仓据此按 vendor 6.1 重写为 580 行 `#include` 源码形态，见 §二） |
| `rk3588-ai-733-fnos-hardware-truth.dtb`（880 节点） | 实机启动的 fnOS 固件 | 硬件事实最高仲裁：身份/基址/关键节点 |
| `armbian/linux-rockchip @ rk-6.1-rkr5.1` | iNextOS 内核树 | GPU/NPU/console/WiFi 上电等内核属性口径 |

AI733 关键硬件事实：

| 项 | 真值 |
|---|---|
| 身份 | `model="AI733 RK3588 Board"`、`compatible="ai733,rk3588","rockchip,rk3588"`（无 EVB7 模板名） |
| 网口 | 两口均在 PCIe：`0003:31:00.0`(pcie2x1l1,fe180000)=eth0/插线侧、`0002:21:00.0`(pcie2x1l0,fe170000)=eth1；板载 GMAC `fe1b0000`/`fe1c0000` 出厂 disabled，不使能 |
| WiFi | AP6398S SDIO（`mmc@fe2d0000=okay`），`mmc-pwrseq-simple` + WL_REG_ON=GPIO4_PC2 + pcf8563 32k LPO |
| PCIe | `fe170000`/`fe180000` = okay 且**必须带 `config` reg 段**，`fe190000` = disabled |
| 存储 | eMMC `mmc@fe2e0000`(8bit)、TF `mmc@fe2c0000`(vmmc 3.3V)、SATA `fe210000` |
| 电源管理 | MCU `i2c@feac0000/mcu_s105@40`（`innohi,mcu_s105`，wdt 0x3c/0x01）+ `gpio-innohi` |
| 串口 | **ttyS2**：uart2 `okay` + pinctrl `uart2m0_xfer`，`/chosen` `stdout-path=serial2:1500000n8`，`fiq-debugger` `disabled`（与 ai-ff 真值同口径） |
| 风扇 | `pwm-fan` PWM1 m1，6 档 `0/50/100/150/200/255`，内核 `rockchip,temp-trips` 16/22/28/34/42℃ |

## 二、为什么重建（2026-12-11）

旧板级 DTS 是 `linyueweia/ai` 那颗 `boot-fdt.dtb` 的 11719 行反编译树（该来源已弃用），靠手工打 8 处补丁
维持。实机串口（`uart-aiii.log`）坐实其致命缺陷：

```
rk-pcie fe170000.pcie: Missing *config* reg space
rk-pcie fe170000.pcie: failed to initialize host
Internal error: Oops ... rk_pcie_remove+0x98/0x1d0  (Comm: rk-pcie)
... Kernel panic - not syncing: Attempted to kill init!
```

根因：反编译树 PCIe 节点只有 `pcie-apb`/`pcie-dbi` 两段 reg，丢了基类第 3 段 `config`；
6.1.115 的 rk-pcie 驱动按 `reg-names` 取该段，缺则 probe 失败 → devres 回滚里空指针写坏
内核内存 → 后续 systemd 阶段 panic。旧门禁把这套错误骨架逐属性固化成"正确值"，门禁止了纠错。

**重建方案**：整棵丢弃反编译树，改为 `#include "rk3588.dtsi"` 源码形态重写（K1 线同款救活法）。
PCIe `config` 段、时钟、电源域从基类正确继承；板级硬件事实（节点/基址/status/GPIO）照 ai-ff 的
fnOS 真值树与 DTS 逐项核对，但**不照抄其文件形态**——ai-ff 的 DTS 本身是 6096 行 dtc 反编译展开树
（0 个 `#include`、0 个 `&label`，非源码形态），本仓是按 vendor 6.1 树重写的 580 行源码形态；
内核属性（GPU=mali-bifrost、NPU=rknpu、WiFi 供电口径）按 vendor 6.1 裁定；**console 走 ttyS2**，
因为引导器 `boot-rk35xx.cmd` 的 `serialcon` 默认就是 ttyS2（`console=both` ⇒ `console=ttyS2,1500000`），
它从不注入 ttyFIQ0 —— 2026-12-11 实机串口日志定案（详见 §六 启动链）。

### 二次定案（2026-12-11）：`Starting kernel ...` 后零输出的分层归因

上一版已把 console 改成 ttyS2（uart2 okay + `uart2m0_xfer` + `stdout-path` + fiq 关），
实机仍是 `Starting kernel ...` 之后一个字节都没有。逐节点比对**能启动的 ai-ff 真值 DTB** 后定位：

| 节点 | 上一版（含 `rk3588-linux.dtsi`） | ai-ff 真值（能启动） |
|---|---|---|
| `/dmc`（`rockchip,rk3588-dmc`，DDR 动态调频） | **okay** | 不存在 |
| `cspmu` / `debug` / `minidump` / `fiq-debugger` / `optee` | 全部在场 | 全部不存在 |
| `reserved-memory` | `ramoops@110000`(0x110000-0x1f0000) + `cma` 8MB + `drm-logo` | 只有 `shmem@10f000` |

这些节点**全部来自 Rockchip vendor 的 `rk3588-linux.dtsi`**（基类 `rk3588s.dtsi` 里 `dmc`/`dfi`
默认 `disabled`，是它用 `&dmc { status = "okay"; center-supply=…; mem-supply=…; }` 打开）。

**分层归因（2026-12-11 复核修正；先看启动时序，再谈根因）**

**直接原因（2026-12-11 21:10 定案；对 release r6 / commit `0cf9650` 的产物 DTB 实测）**

用户在 `Starting kernel ...` 之后看到零字节的那一版，DTB 里是这样（`dtc` 反编译 / `fdtget` 实测）：

```text
/serial@feb50000    status = "disabled"        ← 8250 没有端口，ttyS2 设备根本不存在
/fiq-debugger       status = "okay"            ← serial-id = 2，独占同一路 uart
/chosen             stdout-path 不存在；bootargs 已被 /delete-property/
```

而引导器 `boot-rk35xx.cmd` 注入的是 `console=ttyS2,1500000 console=tty1`
（`console=both`）、`loglevel=1`（`verbosity=1`）、`earlycon=off`，
**它从不注入 `console=ttyFIQ0`**。四件事叠起来的因果链：

| 事实 | 后果 |
|---|---|
| `uart2 = disabled` | 8250 不注册端口，内核里没有 `ttyS2` 这个设备 |
| cmdline `console=ttyS2` | 内核绑定一个不存在的 console，绑定失败且不吭声 |
| fiq-debugger okay 但 cmdline 无 `console=ttyFIQ0` | `ttyFIQ0` 存在，却不是 console |
| 无 stdout-path + `earlycon=off` + `loglevel=1` | 连 earlycon 和 INFO 都没有出口 |

→ **printk 的四个出口全被堵死。内核其实一直在跑（甚至可能已经挂上根分区），
但没有任何地方能打出一个字节。** 这不是 DDR 被拖死，也不是内核崩溃，
是「内核在没有控制台的黑暗里跑」。这也解释了为什么反复改 `console=` 参数毫无效果：
**该修的是 DTB 里那路 uart 必须是 okay 的，而不是 cmdline 往哪儿打。**

修复（commit `b66ca85`）：DTS 不再 include `rk3588-linux.dtsi`（fiq 节点连带消失），
`&uart2` 恢复 `okay` + `uart2m0_xfer`，`/chosen` 写 `stdout-path=serial2:1500000n8`；
CI 同时把 `armbianEnv` 定为 `console=serial` / `verbosity=7` / `earlycon=on`。
产物 DTB 已实测：uart2 okay、stdout-path 在、fiq 不存在、dmc disabled。

**不是原因、但必须一起关掉的稳定性隐患**

- `&dmc { status="okay" }` / `&dfi { status="okay" }`：dmc 的 OPP 依赖
  `nvmem-cells = <&log_leakage>, <&dmc_opp_info>`（参考板 OTP 数据），本板不匹配会在调频时 hang。
  **但 `rockchip_dmc.c` 末行是 `module_platform_driver()`，即 `device_initcall`，排在 `console_init()` 之后**
  —— 它只能造成"有日志之后卡死/panic"，**不可能造成零输出**。上一版把它写成零输出根因是时序错误。
- `ramoops@110000` / `cma` 8MB / `drm-logo`：只有与 `kernel_addr_r`/`ramdisk_addr_r` 重叠时才早期踩内存；
  本板不重叠。列入"不抄"清单，是为了不让未知内存布局进树。

**为什么兄弟仓 kk 的"三合一"（verbosity=7 + earlycon=on）仍静默，而本仓不是同一个死法**：
kk 的板级 DTS 把 `uart2` 让给了 fiq-debugger（uart2 在 6.1 dtsi 里默认 disabled），
8250 连端口都没有，调高 loglevel 也无处可写；本仓 `uart2` 是 okay 的，缺的是"把 fiq 拿掉 + 放开日志级别"。

判定用一条命令：`python3 tools/boot-silence-triage.py --dtb <dtb> --config <config> --env <armbianEnv.txt>`，
干净 DTB 应返回 2（本层无解释项），脏 DTB 报 RISK，且 `dmc` 只出 NOTE。

**修复**：本仓 `rk3588-ai-733.dts` 不再 `#include "rk3588-linux.dtsi"`，只留
`rk3588.dtsi`（基类）+ `rk3588-rk806-single.dtsi`（PMIC/regulator）；`&fiq_debugger`、
`&optee` 覆盖块一并删除（节点不再存在，比写 disabled 更彻底）。
产物 DTB 现状：`dmc`/`dfi` = disabled，`cspmu`/`debug`/`fiq`/`optee`/`minidump`/
`ramoops`/`cma`/`drm-logo` **全部不存在**，`chosen` 只有 `stdout-path`，`uart2` = okay + `uart2m0-xfer`，
与 ai-ff 真值逐项一致。CI 同时强制 `verbosity=7` + `earlycon=on`，作为第二重保险：
**只要内核能执行到 `setup_arch` 的 earlycon 注册，就必然有输出**；若刷机后仍零字节，
说明死点在 `setup_arch` 之前（Image 格式/加载地址/内存），与 DTS 节点无关。

> **完整踩坑档**：[`docs/BOOT-CHAIN-PITFALLS.md`](docs/BOOT-CHAIN-PITFALLS.md) —— 分诊表（零输出 / `Starting kernel` 后静默 / `Waiting for root` / emergency 各查什么）、
> 兄弟仓 kk(RK3568) 与本仓(RK3588) 两次事故的完整时间线与证据、通用规则与禁止清单。
> 换板/复现同类症状先读它：**`Starting kernel` 后静默不要再改 console、不要再换 DDR**。

## 三、仓库结构

```
config/boards/ai-733.csc            板级配置（BOOTCONFIG/RELEASE/网络栈/扩展白名单）
docs/BOOT-CHAIN-PITFALLS.md         启动链踩坑档（分诊表 + kk/AI733 双案例 + 禁止清单）
extensions/ai733-roceos.sh          roceos 网页后台扩展 + WiFi 固件防护
patch/kernel/rk35xx-vendor-6.1/dt/rk3588-ai-733.dts  板级 DTS（源码形态，无反编译 .dtsi）
factory/                            fnOS 硬件真值件（ai-ff 同源）+ fnOS boot 链
tools/                              门禁脚本 + 跟版工具
.github/workflows/build.yml         单一 CI：upstream → roceos → dtb → build
last-upstream-sha / official-roceos.txt   框架指纹 / roceos 版本 pin
```

## 四、CI（四 job）

1. **upstream**：比对 armbian-easepi 框架 HEAD 与仓内指纹。
2. **roceos**：核对官方 stable → 重建 web-UI 载荷 → 发 release → 改两处 pin。
3. **dtb**：内核同款 `cpp` + `dtc -@` 编译源码形态 DTS → 三道语义门禁；红了不开整机。
4. **build**：**构建前 apt 源自检** → 整机构建 → 注入板级件/扩展 → QEMU 交叉 → 镜像启动/挂根闭环 → **体积下限门禁** → 出包 → 自动 release。

`workflow_dispatch` 的 `task`：`auto`/`check`/`build`/`dtb`。

## 五、五道门禁

| 门 | 脚本 / 位置 | 作用 |
|---|---|---|
| ① 源码形态 DTB 硬门禁 | `verify-ai733-source-dts.py` | 身份/console/PCIe config(Oops 根因)/网口/WiFi/MCU/加速器/温控/RTC/TF 供电；零外部依赖、负例自测 |
| ② 控制台/挂根 | `console-rootfs-gate.py` | `/chosen` 无 bootargs + `stdout-path=serial2:1500000n8`、uart2 okay 且 pinmux=uart2m0、fiq-debugger disabled；6 组正/负例自测 |
| ③ fnOS 硬件真值 | `hardware-truth-gate.py` | 以 ai-ff 真值裁定身份/关键节点/物理基址/status，`--console ttyS2` 口径 |
| ④ 镜像启动闭环 | `verify-image-gate.sh` | 分区表/boot.scr/fdtfile+rootdev=UUID/dtb model/Image+initrd/modules/fstab/WiFi 固件 |
| ⑤ 网络自检 + 体积下限 | `build.yml`（build job） | 构建前 apt 源 DNS/HTTP 探测（10 次重试，失败直接红）；压缩后 `.img.xz` 必须 ≥ 500MiB，Release 预检再兜一次 |

⑤ 来自 2026-12-11 的 189MB 残次件事故：构建期 apt DNS 挂 13 处导致 rootfs 缺包，压出 188.8MB 空壳。兄弟仓同口径（GG 803.7MB / lyw-hh 930.9MB / lyw-OS 804.4MB）都是 800~930MB 级，500MiB 下限余量充足。**门禁全绿必须同时核对产物体积**，只看 "build job success" 不够。

配套：`dts-lint.py`（语法）、`gpt-fix.py`（MBR 兜底）、`packages-parity-check.py`（包集合）。

## 六、本地验证（推 GitHub 前必跑，任一红不许 push）

```bash
# 一键全绿闸门（语法 / 各门禁自测 / factory 指纹 / 真实编译+三道语义门 / CI 骨架自证）
# 需要内核树才能做真实编译：KERNEL_TREE 指向已解包的 armbian/linux-rockchip（CI 由 dtb job 下载）
KERNEL_TREE=/path/to/linux-rockchip bash tools/verify-all.sh

# 或分步：
python3 tools/dts-lint.py --selftest
python3 tools/verify-ai733-source-dts.py /tmp/rk3588-ai-733.dtb
python3 tools/console-rootfs-gate.py --selftest
python3 tools/console-rootfs-gate.py /tmp/rk3588-ai-733.dtb
python3 tools/hardware-truth-gate.py --selftest
python3 tools/hardware-truth-gate.py factory/rk3588-ai-733-fnos-hardware-truth.dtb /tmp/rk3588-ai-733.dtb --console ttyS2
bash -n config/boards/ai-733.csc extensions/ai733-roceos.sh tools/verify-image-gate.sh
cd factory && sha256sum -c SHA256SUMS
```

> DTB 编译命令与 build.yml 的 dtb job 逐字一致（`cpp -nostdinc ... -D__DTS__` + `dtc -@`）。
> **本闸门全绿只证明离线判据自洽，不等于实机能起**——唯一判定是插卡串口看到 `Reached target multi-user.target`。

## 七、实机验收（有板子的人）

```bash
cat /proc/device-tree/model            # AI733 RK3588 Board
cat /proc/cmdline                      # root=UUID=<p2>，无 PARTUUID 占位
dmesg | grep -iE 'rk-pcie|Missing.*config'   # 必须无 Missing config / rk_pcie_remove Oops
ip link                                # 网口形态（eth0=0003:31:00.0 插线侧 / eth1=0002:21:00.0）
dmesg | grep -i brcmfmac               # AP6398S SDIO WiFi
i2cdetect -y 4                         # MCU @0x40
```

引导失败定位：串口看 u-boot 打点（脚本 → 读 p1 → 内核 → DTB → booti），卡在哪段查哪段。
