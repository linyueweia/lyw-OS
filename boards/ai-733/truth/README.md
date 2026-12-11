# factory/ — 硬件真值件与 fnOS 启动链

**唯一真值来源 = `linyueweia/ai-ff` 仓库**（已在实机完美启动系统，业主确认的可信真值；
本目录归档其 fnOS 6.18.18 硬件真值树，与 ai-ff `refs/` 字节同源）。

| 文件 | 来源 | 用途 |
|---|---|---|
| `rk3588-ai-733-fnos-hardware-truth.dtb/.dts` | 实机启动的 fnOS 6.18.18 固件提取树（与 ai-ff `refs/` 字节同源，sha256 `a22bbf2b...`） | **硬件事实最高仲裁真值**：身份/关键节点/物理基址/status |
| `fnos-boot/`（boot.cmd + armbianEnv.txt） | 同一实机启动的 fnOS 固件 | 启动链参照 |

## 清理记录（2026-12-11）

原 `linyueweia/ai` 仓库的取证件（`rk3588-ai-733.dtb/.dts`、`rk3588-ai-733-vendor.dtb/.dts`、
`official-fw/` 的 idbloader/u-boot、`ohos-crosscheck/`、`docs-ref/extracted.dts`）已从本仓**删除**：

- 那套 EVB7 反编译树资料有问题；
- 它的 PCIe 节点只有 `pcie-apb`/`pcie-dbi` 两段 reg、缺第 3 段 `config`，是实机
  `rk_pcie_remove` 空指针 Oops → systemd panic 的根因（串口铁证 `uart-aiii.log`）；
- 旧门禁把它逐属性固化成"正确值"，门禁止了纠错。

板级 DTS 已改为 `#include "rk3588.dtsi"` 源码形态，从基类继承正确的 PCIe `config` 段、
时钟、电源域，不再需要反编译取证件。

## 使用规则

1. 硬件事实一律以本目录 fnOS 真值件（ai-ff 同源）裁定，不引入任何其他仓库的取证件。
2. **本目录只读**。板级改动发生在 `../dts/rk3588-ai-733.dts`（合仓后源文件在 `boards/ai-733/dts/`，
   构建时由 `tools/stage.py` 铺到 `userpatches/patch/kernel/rk35xx-vendor-6.1/dt/`）。
3. 换真值件必须同时：重算 `SHA256SUMS` → 更新本文件 → 重跑四道门禁。

## DV 层门禁

- `verify-ai733-source-dts.py`：源码形态 DTB 硬门禁（含 PCIe config Oops 根因），零外部依赖，负例自测
- `console-rootfs-gate.py`：`/chosen` 无 bootargs + `stdout-path=serial2:1500000n8` + uart2 okay(uart2m0) + fiq-debugger disabled
- `hardware-truth-gate.py`：以 fnOS 真值裁定身份/关键节点/物理基址/status
- `verify-image-gate.sh`：镜像启动/挂根闭环
