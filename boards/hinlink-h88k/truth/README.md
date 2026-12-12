# truth/ —— 本板**没有**取证基线（这是登记事实，不是漏搬）

`[truth].kind = "none"`

## 为什么没有

取证件只有三种来路，本板三种都没走通：

| 来路 | 本板情况 |
|---|---|
| 厂方 BSP 源码树里的 DTS/DTB | Hinlink 没有公开发 RK3588 的 6.1 BSP 设备树 |
| 官方整机固件里提取 | 没拿到可拆的出厂固件包 |
| 实机运行中的 DTB（`/sys/firmware/fdt` 或 `/proc/device-tree` 打包） | 尚未在实机上抓取 |

## 这意味着什么（诚实后果）

- `[gates].audit = "none"` —— **全树审计跳过**。跳过不等于通过：本板没有任何
  「编出来的 DTB 与真值逐节点一致」的证据，只有板级判据（
  `tools/boards/hinlink-h88k-parity-check.py`）里人工整理的那几十条断言。
- 后果的具体形状：DTS 里某个节点被误删/写错，只要不在板级判据的断言表里，
  **门禁不会红**，只有实机才会暴露（表现为某个外设不工作）。

## 怎么补（把 kind 从 none 升上去的最小路径）

1. 实机起来后打包运行中的 DTB：
   ```bash
   # 在目标板上
   dtc -I fs -O dts /proc/device-tree > rk3588-hinlink-h88k-truth.dts
   dtc -I dts -O dtb rk3588-hinlink-h88k-truth.dts -o rk3588-hinlink-h88k-truth.dtb
   sha256sum rk3588-hinlink-h88k-truth.dtb > SHA256SUMS
   ```
2. 放进本目录，`board.toml` 改 `kind = "run-capture"`（或 `firmware-extract`，
   看你从哪来），填 `dtb` / `dts` / `sha256sums`，`source` 写清来路与日期；
3. `[gates].audit` 改 `hardware-truth` 或 `factory-parity` —— **只有拿到基线才允许**，
   `tools/framework-lint.py` 会拦住「audit≠none 但没有基线」这种自相矛盾；
4. 跑 `python3 tools/framework-lint.py` 确认取证自洽。

## 现有证据在哪（不是基线，但可查）

- `docs/H88K-适配工作流与判据.md` —— 适配过程、实机 192.168.10.90 的取证记录；
- `LEGACY-README.md` —— 迁移前旧仓 `lyw-hh` 的 README 原文（含实机现象）；
- `board.toml` 的 `[network]` —— 口序铁律（2026-10 实机定案）。
