# truth/ —— 本板**没有**取证基线（这是登记事实，不是漏搬）

`[truth].kind = "none"`

## 为什么没有

取证件只有三种来路，本板三种都没走通：

| 来路 | 本板情况 |
|---|---|
| 厂方 BSP 源码树里的 DTS/DTB | KICKPI 只给 5.10 厂商树（那份 85KB 全量 DTS 已被证明不可用：整机在 `Starting kernel` 后静默死亡，见 `docs/K1-启动链诊断-20261013.md`），没有 6.1 的 |
| 官方整机固件里提取 | 没拿到可拆的出厂固件包 |
| 实机运行中的 DTB | 当时整机起不来，`/proc/device-tree` 拿不到；后来跑通用的是本仓自己的 DTS |

所以本板是**从零重写**的 DTS（2026-10-13），没有「真值」可比。

## 这意味着什么（诚实后果）

- `[gates].audit = "none"` —— **全树审计跳过**。跳过不等于通过：没有基线，
  就没有「编出来的 DTB 与真值逐节点一致」这条证据。
- 本板安全网是另外三层，别把它们当成等价替代：
  1. `tools/boards/kickpi-k1-parity-check.py`（66 条断言，每条对应一次实机事故）；
  2. `docs/K1-实机取证.md` 里的实机事实（口序、MAC、NVMe、SATA）；
  3. `docs/K1-启动链诊断-20261013*.md` 的失败模式记录。

## 怎么补（把 kind 从 none 升上去的最小路径）

实机起来后（`Reached target multi-user.target`）打包运行中的 DTB：

```bash
# 在目标板上
dtc -I fs -O dts /proc/device-tree > rk3568-kickpi-k1-truth.dts
dtc -I dts -O dtb rk3568-kickpi-k1-truth.dts -o rk3568-kickpi-k1-truth.dtb
sha256sum rk3568-kickpi-k1-truth.dtb > SHA256SUMS
```

放进本目录，`board.toml` 改 `kind = "run-capture"`，填三个路径与 `source`（含日期），
`[gates].audit` 改 `hardware-truth`，再跑 `python3 tools/framework-lint.py`。

**注意**：如果基线 DTB 是「本仓 DTS 编出来的」，那它只能防**回归**，不能证明硬件真值
（同源件互证是循环论证）——这种情况 `source` 必须写明，别让它看起来像出厂真值。
