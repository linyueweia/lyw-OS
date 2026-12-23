# 05 DTB 与真值：改 DTS 反而更糟，以及该信哪份树

## 5.1 真值的优先级（从高到低）

| 级别 | 来源 | 强度 | 例 |
|---|---|---|---|
| 1 | **实机固件提取树**（能启动的系统的 `/sys/firmware/fdt`） | 最高：flash 里那一份 | AI733 的 `ai-ff` fnOS 6.18 提取件 |
| 2 | 厂商 BSP **完整内核树**里的板级文件 | 高：设计版真值 | DC-A588 的 `yifengyou @6990a20` |
| 3 | 官方整机固件反解件（多机型交叉） | 中：多方收敛 | `GG-DTB` 的 5 个官方固件 |
| 4 | 第三方适配仓的 DTS 片段 | 低：不知哪些是原厂、哪些是适配者改的 | — |
| 5 | EVB/公版参考树 | **不可作本板依据** | `rk3588-evb7` 是另一台机器 |

**铁律**：任何"出厂件"先看根节点 `model` / `compatible`，板型不对立刻作废。
DC-A588 有过实例：拿 EVB7 公版的反编译树当出厂真值，`model` 甚至是
`Firefly roc-rk3399-pc PLUS` —— 连 SoC 都不对。

**判据落点**：`tools/boards/generic-parity-check.py` 第①②条（model/compatible 必须与
`board.toml` 一致）+ `tools/reverify-factory.py`（输入=基线时先比 SHA，直接判"自证无效"）。

## 5.2 编译 DTB 必须带 `-@`

**现象**：与出厂件一比就是成片红（350 条），本地同命令却 0 条。

**根因**：vendor 树的 pinctrl 组带 `/omit-if-no-ref/`，`dtc` 不加 `-@` 会把没被 label
引用的组整段丢弃：**1537 → 1189 节点，少 348 个 `/pinctrl/*`**。
RK 内核 Makefile 的 `dtc_cmd` 自带 `-@`；手写快验漏了这个参数就会自造假红。

**处置**：所有 DTB 编译（CI dtb job、`verify-all.sh --with-dtb`）统一
`dtc -@`；`generic-parity-check.py` 用**节点数下限**兜底（RK3588≈1500、RK3568≈980）。

## 5.3 「一致」不能靠自己跟自己比

**现象**：`reverify-factory.py` 输出"可升格为真值"，但其实输入就是那份基线。

**根因**：工具没有先校验输入 SHA。输入即基线时，"与基线一致"当然成立。

**处置**：先比 SHA-256，输入=基线直接判"自证无效"。

**判据落点**：`tools/reverify-factory.py`。

## 5.4 PCIe 控制器缺 `config` 段 → `rk_pcie_remove` 空指针 Oops

**现象**：启动后期 panic / Oops，栈里有 `rk_pcie_remove`；或 `Missing *config* reg space`。

**根因**：旧反编译树里的 PCIe 节点缺 `reg-names` 里的 `config` 段，驱动在 remove/probe
路径上访问空指针。

**处置**：PCIe 的 `reg-names` 必须含 `config`（`pcie-apb / pcie-dbi / config`），
从 vendor 6.1 基类继承，不要自己拼。

**判据落点**：`tools/boards/ai-733-parity-check.py`（reg-names 含 config，两条 PCIe 都查）。
这条是实机串口铁证换来的，别删。

## 5.5 属性名是内核版本的函数，不是"统一口径"

同一块板，fnOS 6.18 与 iNextOS vendor 6.1 的属性名**本来就不同**，互抄会出事：

| 项 | fnOS 6.18 | vendor 6.1（iNextOS） |
|---|---|---|
| RK860 电压选择器 | `fcs,suspend-voltage-selector` | `rockchip,suspend-voltage-selector` |
| GPU | `rockchip,rk3588-mali-csf` + `arm,mali-valhall`（panthor） | `arm,mali-bifrost`（kbase） |
| WiFi 上电 | regulator-fixed | `keep_wifi_power_on`（rfkill-wlan 驱动） |
| 风扇温标 | 用户态 pwm 写 hwmon | `rockchip,temp-trips`（vendor 私有） |
| PWM 控制器 pinctrl 状态名 | `pinctrl-names = "default"`（主线走默认态） | `pinctrl-names = "active"`（vendor 6.1 `rockchip-pwm` 显式 lookup） |

**实例**：AI733 曾照抄 `fcs,suspend-voltage-selector`，vendor 6.1 的 rk860 驱动不认这个
属性名 → 电压选择器不生效 → 整机冻结 / `nputop` panic。改回 `rockchip,` 前缀即好。

**实例 2（2026-12-23 实机 dmesg）**：AI733 的 `&pwm1` 曾写主线写法
`pinctrl-names = "default"`；vendor 6.1 的 `rockchip-pwm` 只 lookup `"active"`：
`rockchip-pwm fd8b0010.pwm: No active pinctrl state` → pwm1 不注册 pwmchip →
`pwm-fan: supplier fd8b0010.pwm not ready` 永远 deferred probe pending →
`/sys/devices/platform/pwm-fan` 不出现，风扇任何温度都不转。改回 `"active"`（原厂
vendor DTB 同款，pin 组仍 `pwm1m1_pins` = GPIO1_D3）即恢复；判据落点：AI733
parity ⑨（pwm1 status/pinctrl-names/pinctrl-0 + pwm-fan pwms/cooling-levels/temp-trips 全表）。

**判据落点**：AI733 parity ⑪（电压选择器属性名必须是 vendor 口径）与 ⑨（pwm1 pinctrl-names / pwm-fan 全表）；`factory-parity-audit.py`
的属性白名单逐条注明"这是内核线差异，不是错"。

## 5.6 白名单要写理由，不写"忽略"

`factory-parity-audit.py` 的每一条白名单都必须能回答："为什么允许与基线不同？"
写不出理由的差异 = 还没查清的差异，应判红。

现有白名单的三类正当理由：
1. **有意增强**（如 `eee-broken-1000t`，静默丢包加固）；
2. **有意关闭**（`fiq-debugger`、蓝牙 —— 会抢占 console/引脚）；
3. **内核线差异**（GPU compatible、风扇温标 —— 两个内核的 `of_match`/驱动实现不同）。

## 5.7 DTS 只做两件事：事实 + 必要增强

板级 DTS 不要变成"补丁集散地"。允许的只有：
① 硬件事实（引脚、电源轨、控制器状态，来自 5.1 的真值）；
② 有实机证据的必要增强/关闭（每条在注释里写现象 + 依据）。

禁止：为了"让它起来"而堆延时、堆 regulator、堆常驻服务 ——
那些属于 `03-分区表与镜像.md` 与用户态，不属于设备树。
