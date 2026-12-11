# 启动链踩坑档：`Starting kernel ...` 之后零输出

> **用法**：任何板出现启动异常，先按 §1 分诊表定位层级，再按 §5 规则改。
> **不要从"改 console"开始试，也不要从"换 DDR"开始试**——这是兄弟仓真金白银踩过的两条弯路。
>
> 案例：`linyueweia/lyw-kk`（KICKPI K1 / RK3568，2026-10）与本仓（AI733 / RK3588，2026-12）。
> 两仓症状相同，但**根因不完全相同**；共同点是"都在 DTS 层，且都能被删 `-linux.dtsi` 一次消除"。

---

## 1. 分诊表：先定位"死在哪一层"，再动手

| 串口最后一行 | 死在哪 | 首要怀疑 | 不要去查 |
|---|---|---|---|
| 上电后**一个字符都没有**（HDMI 也黑） | DDR 训练 / loader | DDR blob 与本板不匹配、idbloader/u-boot 用错板型 | DTS、内核、rootfs |
| U-Boot 全绿，`Starting kernel ...` 后**零字节** | head.S / setup_arch / console 建立 | `/chosen`、`/memory`、`/reserved-memory`、Image 格式/加载地址、**fiq 抢 console + loglevel 静音** | DDR（这一行已证明它正常） |
| 有内核日志，停在 `Waiting for root device` | 挂根 | rootdev/UUID、分区表、`fdtfile`、initramfs | console、DDR |
| 进 emergency / `Cannot open access to console` | 挂根 | `root=` 写死、PARTUUID、fstab | 内核本身 |
| 正常进系统，某功能不工作 | 驱动/配置 | 父节点未 okay、驱动缺失、固件路径 | 启动链 |

---

## 2. 时序铁律：根因必须能放进这条时间线

```
DDR 训练 → SPL → ATF/BL31 → U-Boot → booti → head.S → setup_arch
   → earlycon 注册并出字 → console_init() → do_initcalls:
        early → postcore → arch → subsys → fs → device → late
   → 挂根 → init → userspace（心跳灯在这里）
```

两条推论，必须记住：

1. **`module_platform_driver()` / `module_init()` = `device_initcall`，排在 `console_init()` 之后。**
   这类驱动不可能造成"一个字节都没有"，最多造成"有大量日志之后 hang/panic"。
   拿到驱动源码先跑一条命令，10 秒排除：
   ```bash
   grep -nE "module_platform_driver|module_init|late_initcall" drivers/**/xxx.c
   ```
2. **earlycon 的输出也受 loglevel 管。** `loglevel=1` 时 INFO 全部不打印，
   看起来就像"内核没起来"。所以必须先 `verbosity=7`，再谈"零输出"。

能在 console 之前生效的 DTB 项，只有这几类：
`/chosen`（bootargs、stdout-path、kaslr-seed）、`/memory`、`/reserved-memory`、
`/psci`、`/cpus`、`/timer`、`/interrupt-controller`。

---

## 3. 案例 A：lyw-kk（RK3568）——先换 DDR，白跑一轮

| 步骤 | 动作 | 结果 |
|---|---|---|
| ① `28f0ede6` | 怀疑 DDR：框架默认 `1560MHz v1.21` → 真机 eMMC 同款 `1056MHz v1.23`（指纹 `03ea844c5d`），完整重建 | **仍然静默，一字不差** |
| ② 排除静音 | 卡上改 `verbosity=7` + `earlycon=on`，确认被 `boot.cmd` 消费 | 仍零输出 |
| ③ `b58126a4` | 真因：DTS 是厂商 5.10 的 **85KB 全量转写**（整棵 SoC 树压在 6.1 dtsi 上），缺 `chosen/stdout-path`，`uart2` 被 `fiq-debugger` 独占。重写为 19.5KB 最小覆盖 | **内核起来了** |
| ④ `481beddd` / `a3c27417` | 之后暴露 NPU panic（实机 15.93s）、NVMe lock failed | 能跑 15 秒再 panic = 启动链已通 |

**教训**：`Starting kernel` 能打印，DDR/SPL/ATF/U-Boot 就已全部正常；那一轮 DDR 重建是纯浪费。

---

## 4. 案例 B：ai-ii（RK3588）——同一动作，不同根因

### 4.1 分层归因（2026-12-11 复核）

`rk3588-linux.dtsi`（3067 B，Rockchip 参考整机配置）带进来三样东西，**必须分开算账**：

```dts
chosen { bootargs = "earlycon=uart8250,mmio32,0xfeb50000 console=ttyFIQ0
        irqchip.gicv3_pseudo_nmi=0 root=PARTUUID=614e0000-0000 rw rootwait ..."; };
fiq_debugger: fiq-debugger { rockchip,serial-id = <2>; pinctrl-0 = <&uart2m0_xfer>;
                             status = "okay"; };
&dmc { status = "okay"; center-supply = <&vdd_ddr_s0>; mem-supply = <&vdd_log_s0>; };
```

内核 config：`CONFIG_FIQ_DEBUGGER=y`、`CONFIG_FIQ_DEBUGGER_CONSOLE=y`、
**`CONFIG_FIQ_DEBUGGER_CONSOLE_DEFAULT_ENABLE=y`**、`CONFIG_SERIAL_8250_CONSOLE=y`，
**没有** `CONFIG_CMDLINE_FORCE`。

| 项 | 生效时机 | 能否解释"零字节" | 说明 |
|---|---|---|---|
| `/chosen/bootargs`：`console=ttyFIQ0`、`root=PARTUUID=614e0000-0000` | setup_arch（console 之前） | 通常不（U-Boot 覆盖），但属隐患 | `fdt_chosen` 会用 `setenv bootargs` 覆盖；覆盖失效的那次就是挂根黑屏，必须删 |
| `fiq-debugger` 节点 okay（serial-id=2） | console 阶段 | **能** | 配 `FIQ_DEBUGGER_CONSOLE_DEFAULT_ENABLE=y` 默认接管 uart2，ttyS2 被压掉 |
| 旧镜像 `verbosity=1` | 全程 | **能** | loglevel=1 压掉所有 INFO，earlycon 也不出字 |
| `&dmc { okay }` | **device_initcall** | **不能** | `rockchip_dmc.c` 末行就是 `module_platform_driver()`；OTP 不匹配只在有日志后 hang/panic |
| `ramoops@110000` / `cma` / `drm-logo` | setup_arch（仅 reg 重叠时） | 一般不 | 只有与 `kernel_addr_r`/`ramdisk_addr_r` 重叠才踩内存 |

**结论**：AI733 的"零字节"= **fiq-debugger 接管 uart2 + loglevel=1 静音** 两件事叠加，不是 dmc。
这也解释了"改 console 参数无效"：cmdline 里的 `console=ttyS2` 是对的，但端口被 fiq 占着。
删 `-linux.dtsi` 一次性去掉 fiq 节点与脏 bootargs；`verbosity=7`+`earlycon=on` 是第二重保险。
关掉 dmc 是**稳定性收益**，不是零输出的修复。

**与 kk 的差别**：kk 的 DTS 让 `uart2` 保持 disabled（被 fiq 独占），8250 连端口都没有，
所以它调高 loglevel 也无声；本仓 `uart2` 是 okay 的，缺的是"拿掉 fiq + 放开日志级别"。

### 4.2 修法与判据

```dts
#include "rk3588.dtsi"                 // 基类：dmc/dfi 默认 disabled
#include "rk3588-rk806-single.dtsi"    // 只补 PMIC/regulator
// 不 include rk3588-linux.dtsi；不写 &fiq_debugger / &optee 覆盖块
```

产物侧判据：

```bash
fdtget -t s <dtb> /dmc status 2>/dev/null || echo absent   # 只接受 disabled / absent
fdtget -t s <dtb> /chosen stdout-path                     # serial2:1500000n8
fdtget -t s <dtb> /chosen bootargs 2>/dev/null | grep -E 'ttyFIQ0|614e0000' && echo RISK
```

---

## 5. 五分钟判死（不要靠记性）

```bash
python3 tools/boot-silence-triage.py --dtb <dtb> \
    --config <linux-rk35xx-vendor.config> --env <armbianEnv.txt>
# rc=0 → DTS/引导参数层有可解释项，先清 RISK
# rc=2 → 这层已清；仍零输出 ⇒ 转 Image 格式 / 加载地址 / reserved-memory 重叠
```

判据自测：干净 DTB 必须 rc=2；脏 DTB（fiq + ttyFIQ0 + dmc）必须报 3 项 RISK，
且 `dmc` 只能出 NOTE（`device_initcall` 永远不可能是零输出根因）。

---

## 6. 通用规则与禁止清单

**规则**

1. 板级 DTS 只 include 基类 `<soc>.dtsi` + 必需 PMIC/封装 dtsi；**绝不 include `<soc>-linux.dtsi`**。
2. 先求"能起"（基类 + uart + chosen），再逐项加外设；一次只加一类。
3. 用"能启动的真值 DTB"做节点差集，差异节点回溯到"哪个 dtsi 带进来的"。
4. 判据绑产物：`fdtget` 读镜像内 DTB，不看源码自嗨。
5. 任何根因先过一遍 §2 时序 + `grep initcall`，站不住就换。

| 禁止 | 为什么 |
|---|---|
| 看到串口静默就先改 console | fiq 仍占 uart2、loglevel 仍压着，改参数永远无效 |
| 看到 `Starting kernel` 静默就换 DDR | kk 用一轮完整构建证明无效；这一行就是 DDR 正常的证据 |
| 把 `dmc` 当零输出根因 | 它是 `device_initcall`，排在 console 之后，时序上不成立 |
| include `rk35xx-linux.dtsi` 图省事 | 带进 ttyFIQ0 bootargs、fiq 节点、dmc、ramoops/cma |
| 抄 `root=PARTUUID=…` / `ramoops@110000` / `local-mac-address` | 分别导致挂根黑屏、内存布局冲突、MAC 被写死 |
| 只改源码不看产物 DTB | DTS 没进内核或被覆盖时，源码 grep 全绿也白搭 |

---

## 7. 坐标

- kk 现场：`lyw-kk:docs/K1-启动链诊断-20261013.md`、`…-续.md`、`docs/K1-适配工作流与判据.md`
- kk 关键 commit：`28f0ede6`（DDR，无效）、`b58126a4`（DTS 重写，收案）、
  `481beddd`（15.93s panic，证明内核已起）、`a3c27417`（NVMe）
- 本站：`README.md` §二、`tools/boot-silence-triage.py`、`tools/verify-all.sh`、
  `tools/console-rootfs-gate.py`、`tools/hardware-truth-gate.py`
- 驱动证据：`drivers/devfreq/rockchip_dmc.c` 末行 `module_platform_driver(rockchip_dmcfreq_driver)`
- 真值：`ai-ff`（实机完美启动）、`factory/` 下的 fnOS 硬件真值件

---

## 附：release r6（commit `0cf9650`）产物 DTB 实测 —— 零输出的物证

用户在 `Starting kernel ...` 后零字节的那一版，把 DTB 从源码形态重新编出来逐项读：

```text
$ fdtget -t s r6.dtb /serial@feb50000 status     → disabled
$ fdtget -t s r6.dtb /fiq-debugger status        → okay
$ fdtget -t x r6.dtb /fiq-debugger rockchip,serial-id → 2
$ fdtget -p    r6.dtb /chosen                    → phandle（无 stdout-path、无 bootargs）
```

而 `boot-rk35xx.cmd` 只注入 `console=ttyS2,1500000 console=tty1`、`loglevel=1`、`earlycon=off`，
从不注入 `console=ttyFIQ0`。于是：

- 8250 看到 uart2 disabled → **不注册 ttyS2**；cmdline 的 `console=ttyS2` 指向不存在的设备；
- fiq-debugger 注册的 `ttyFIQ0` 因为不在 cmdline 里，也不是 console；
- 无 stdout-path + earlycon=off + loglevel=1 → earlycon 与 INFO 都没有出口。

**四个 printk 出口全堵死。内核在跑，但一个字节也打不出来。** 这是"机器像死了"的物理原因，
也解释了为什么反复改 `console=` 参数毫无作用。

修复版（`b66ca85`）产物实测：`uart2=okay`、`pinctrl-0=uart2m0`、`stdout-path=serial2:1500000n8`、
`fiq-debugger` 节点不存在、`dmc=disabled`。四元组齐备。

**判据（缺一条就是零输出）**：

```bash
fdtget -t s <dtb> /serial@feb50000 status            # okay
fdtget -t s <dtb> /chosen stdout-path                # serial2:1500000n8
fdtget -t s <dtb> /fiq-debugger status 2>/dev/null   # 不存在或 disabled
grep -E 'console=|earlycon=|verbosity=' <armbianEnv.txt>
```
