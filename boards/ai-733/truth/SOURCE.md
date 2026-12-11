# 真值件来源档案（SOURCE）

本文件记录 `factory/` 真值件的确切来处。**换件必须改这里**，否则下一轮审计就没有可比对的锚点。

## 一、采用决策（2026-12-11 重建后口径）

业主 2026-12-11 最终裁定：**唯一硬件真值 = `linyueweia/ai-ff` 仓库（已在实机完美启动系统，
业主确认的可信真值）**。具体两件：

1. **板级 DTS 硬件事实来源**：`ai-ff/dts/rk3588-ai-733.dts`（**6096 行 dtc 反编译展开树**，
   0 个 `#include`、0 个 `&label`，不是源码形态）。本仓 `patch/kernel/rk35xx-vendor-6.1/dt/rk3588-ai-733.dts`
   以其硬件事实（节点/物理基址/status/GPIO）为蓝本，但**按 iNextOS vendor 6.1 树重写为 580 行
   `#include rk3588.dtsi` + label 覆盖的源码形态**（PCIe `config` 段从基类继承，根治反编译树缺段
   导致的 Oops），内核属性按 vendor 6.1 裁定（GPU=mali-bifrost、NPU=rknpu、console=ttyS2、
   WiFi 供电口径）。**不照抄 ai-ff 的文件形态**。
2. **fnOS 硬件真值树**：`ai-ff/refs/rk3588-ai-733-fnos-hardware-truth.dtb`（来自实机启动的
   fnOS 6.18.18 固件，880 节点）。本仓 `factory/rk3588-ai-733-fnos-hardware-truth.dtb`
   与之字节同源（sha256 `a22bbf2bb99fa8be6e5ca2e90d601cc6e36376d36948595ea64ff0b505959c7d`）。

**不再引用 `linyueweia/ai` 仓库的任何取证件**——该仓库 EVB7 反编译树资料有问题，是实机
PCIe Oops 的根因（见下）。

| 项 | 值 |
|---|---|
| 真值仓库 | `github.com/linyueweia/ai-ff` |
| 源码 DTS | `dts/rk3588-ai-733.dts` |
| 硬件真值树 | `refs/rk3588-ai-733-fnos-hardware-truth.dtb` |
| 真值固件 | `fnnas_rockchip_ai-733_k6.18.18_2026.09.23.zip`（实机启动成功） |
| 本仓归档 DTB sha256 | `a22bbf2bb99fa8be6e5ca2e90d601cc6e36376d36948595ea64ff0b505959c7d` |
| 本仓归档 DTS sha256 | `79a5860f85f76335736769ce749ceac41dc8798ed1cb74fd9ccdcfaab9e0c115` |

## 二、为什么弃用旧取证件（实机事故）

旧板级 DTS 来自 `linyueweia/ai` 那颗 `boot-fdt.dtb` 的 11719 行反编译树（该来源已弃用），PCIe 节点只有
`pcie-apb`/`pcie-dbi` 两段 reg、缺第 3 段 `config`。实机串口 `uart-aiii.log`：

```
rk-pcie fe170000.pcie: Missing *config* reg space
rk-pcie fe170000.pcie: failed to initialize host
Internal error: Oops ... rk_pcie_remove+0x98/0x1d0
... Kernel panic - not syncing: Attempted to kill init!
```

虽然后来在反编译树上手工补了 config 段（旧"重建⑤"），但整棵树仍是硬凑的，新件
（`uart-aiii-new.log`，291457B DTB）变成 `Starting kernel` 后完全零输出。根治办法是整棵
丢弃反编译树，改源码形态从 `rk3588.dtsi` 基类继承正确定义——基类 PCIe 节点原生就有
`reg-names = "pcie-apb", "pcie-dbi", "config"`（已实证）。

## 三、使用规则

1. 硬件事实一律以 fnOS 真值树（ai-ff 同源）裁定；内核属性按 iNextOS vendor 6.1 树裁定。
2. **本目录只读**。板级改动发生在 `../patch/kernel/rk35xx-vendor-6.1/dt/rk3588-ai-733.dts`。
3. 换真值件必须同时：改本文件 → 重算 `SHA256SUMS` → 更新 `README.md` → 重跑四道门禁。
