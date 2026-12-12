# truth/ —— 回归夹具（`run-capture`），**不是**硬件真值

`[truth].kind = "run-capture"`

## 这里面是什么

| 文件 | 是什么 |
|---|---|
| `rk3568-lyt-t68m-run73.dtb` | lyw-OS CI run73 在实机构建流程里产出的 DTB |
| `SHA256SUMS` | 上面那份的指纹（门禁每次校验） |

`source = "lyw-OS CI 实机构建产物（run73）"`。

## 它能证明什么，不能证明什么

**能**：DTS 改动后编出来的 DTB 与原 run73 逐节点比较 —— 任何"不该动的节点被动到了"
都会当场红。这是**回归夹具**，防的是「改 A 顺手把 B 改坏」。

**不能**：它和 `dts/rk3568-lyt-t68m.dts` 是**同源**的（同一份 DTS 编出来的），
拿它当「硬件真值」是循环论证 —— 编错了，基线也一起错。
所以 `[gates].audit = "none"`：没有独立的第三方真值，全树审计没有意义。

真正的硬件真值在这块板的历史里：2026-10~11 的实机验收记录（四口打流、丢包、
EEE、AIC8800），散见 `docs/README.md` 与 `LEGACY-README.md`。

## 什么时候该换掉它

- 拿到出厂固件并拆出 DTB → 换成 `firmware-extract`，同时把 `[gates].audit` 改
  `hardware-truth` / `factory-parity`（有独立基线才允许审计）；
- 夹具 DTB 随 DTS 大改而更新时 → 必须**同时**改 `SHA256SUMS`，并在 `source` 里写清新 run 号
  —— 否则门禁会红（这正是我们要的：换了基线不登记 = 悄悄改判据）。
