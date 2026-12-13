# truth/ 基线件来源与证据边界

> 对应 `inextos-adapter` 工作流第 1 步「锁定可信基线」与 pitfalls 第一节「基线溯源三轮翻车」。
> 判据：先看根节点 model；只有 DTS、无内核树上下文不能当唯一真值；自证无效要判出来。

## 基线件

| 文件 | 来源 | 角色 | 可信度 |
|---|---|---|---|
| `rk3568-nsy-g68-plus.dts.factory-spi` | **NSY-G68 原厂 SPI NOR 备份**（`NSY-G68.img`，32 MiB）偏移 `@0x300800` 处的 FDT，`dtc -I dtb -O dts` 反编译所得。SHA256 见 SHA256SUMS | **硬件事实 = 本板唯一真值** | 整机固件里那一份，714 里挑一：全 SPI 6 份 FDT 中唯一的 734 节点完整 SoC 树 |
| `rk3568-roc-k40pro.dtsi.inextos-vendor-6.1` | `jjm2473/armbian-easepi@easepi-v26.02`，路径 `jjm2473/armbian-easepi:patch/kernel/rk35xx-vendor-6.1/dt/rk3568-roc-k40pro.dtsi`（已拷入本目录，指纹见 SHA256SUMS） | **DTS 骨架参照**（同内核树官方完整基线） | 同是 rk35xx-vendor 6.1 树，仅供写法比对，**不再作为本板真值** |
| `rk3568-roc-k40pro.dts.inextos-vendor-6.1` | 同上目录的 `.dts` 子件 | 板级子件写法参考 | 同树官方件，参考用 |

## 真值已升格：设计版 → 固件提取件

`SOURCE.md` 此前把本仓结论标注为**设计版真值**，并列了三条升格条件。第 2 条：

> **整机固件提取的同名 DTB**（多份交叉一致）：用 `tools/reverify-factory.py` 复核，
> 判据若与真件冲突要以真件为准并翻案（skill pitfalls 第一节）。

**该条件已满足**，因此本轮完成翻案：

1. 从 `NSY-G68.img` 全盘扫描出 6 份 FDT，逐份判定归属：

   | 偏移 | 大小 | 节点数 | model | 判定 |
   |---|---|---|---|---|
   | `0x57148` | 14285 B | — | `Rockchip RK3568 Evaluation Board` | u-boot 件 |
   | `0xA7148` | 14285 B | — | 同上 | u-boot 件（另一副本） |
   | `0x2EC800` | 14285 B | — | 同上 | u-boot 件（另一副本） |
   | `0x100000` | 3584 B | — | — | fragment（overlay 片段） |
   | `0x300000` | 1536 B | — | — | fragment |
   | **`0x300800`** | **114007 B** | **734** | `Rockchip RK3568 EVB1 DDR4 V10 Linux SPI NOR Board` | **内核 dtb ← 真值** |

2. **为什么 model 是 EVB1 也认它**：`model` 沿用 Rockchip SDK 的 EVB1 命名是**芯
   片厂 BSP 的常见习惯**，不能作判据。三条硬依据取代它：
   - 全 SPI 6 份 FDT 中**唯一**带完整 SoC 树的一份（734 节点，其余最大 3584 B）；
   - `compatible` 串中含 `mt7916`（本板 WiFi 芯片）；
   - 含 `rtlgsw@0` 节点 —— **RTL8367S 五口交换芯片，Rockchip EVB1 硬件上根本没有这颗件**。

3. **反编译结果已逐行复核**：`dtc` 反编译产物与二进制 dtb 往返比对，
   归一化后 **5193 行 / 5193 行完全一致，零差异**。
   非空行数、`{`/`}` 配平、`property = value;` 计数三路交叉均通过。

4. **本仓 DTS 由它重建，未跨内核抄任何字符串**：原厂件是**完全展开的单一 dts**
   （不含任何 `#include`），所以本板 `dts/` 下只有 `rk3568-g68-plus.dts` 一个文件、
   没有 dtsi、不依赖远端内核树的 include 链。

## 与原仓旧判据的冲突（已按真件翻案）

旧 `tools/boards/g68-plus-parity-check.py` 的 92 条判据来自主线 6.6 设计稿，
与固件真值冲突 22 处。按 pitfalls 第一节「以真件为准并翻案」，已整份重写为
**108 条**全部基于原厂件的判据（地址路径口径，因原厂 dtb 无 `__symbols__`）。
其中 6 条（三控制器 × reg/reg-names）是本轮由**启动实测**倒逼新增的：详见下表末行。
典型翻案项：

| 项 | 旧判据（错） | 原厂真值（对） | 后果 |
|---|---|---|---|
| gmac1 | SGMII + `rockchip,xpcs` | **RGMII + `phy-handle`** → `/ethernet@fe010000/mdio/phy@0`，且**无** fixed-link | 按旧判据会写出一个连不上 PHY 的网口 |
| gpio bank 路径 | `/pinctrl/gpio@fdd60000` | `/pinctrl/gpio0@fdd60000`（带 bank 号） | 按旧判据定位不到节点，pinctrl 判据全假红 |
| `rtlgsw@0` | `realtek,id = 0x1d`(29) | **`realtek,id = 0x00`** | 交换芯片 ID 判错，RTL8367S 认不出 |
| PCIe bus-range | 三控制器同段 | 必须错开 `0x00-0x0f` / `0x10-0x1f` / `0x20-0x2f` | 同段会导致后两个控制器 probe 失败 |
| `usb2-phy@fe8b0000` | disabled | **okay** | USB 口全灭 |
| `dwmmc@fe2b0000` / `dwmmc@fe000000` | disabled | **okay** | eMMC/SD 全灭 |
| `i2c@fe5a0000`(i2c1) | disabled | **okay** | 挂 i2c1 的器件（含部分供电/温控）掉线 |
| `vcc5v0-otg` | 常开 | **不**常开（受 OTG 检测控制） | OTG 供电逻辑反了 |
| `/leds/work` | led-power / PC4 / `default-state=on` | **GPIO0 PC0 + `linux,default-trigger="heartbeat"`** | 心跳灯不闪，上板看不到"活着"的证据 |
| `/pwm@fdd70010`(PWM1) | 原样沿用原厂 `okay` | **必须 `disabled`** | 它的 `pwm1m0-pins` = `<0 0x10 1>` 就是 work 灯的 `GPIO0_C0`，同一根 pad；而该 PWM 通道无 phandle、全树无消费者 —— 不关掉，灯脚的 mux 归属就不确定 |
| `/wireless-wlan` | 启用并配 AP6398S | **disabled + `wifi_chip_type="ap6398s"`**（模板位，本板 WiFi 走 PCIe MT7916） | 会去 probe 一颗不存在的 SDIO WiFi |
| PCIe `reg-names` | 未判 | 原厂是 4.19 私有 `"pcie-dbi","pcie-apb"`（**两段**），本仓必须改成 6.1 要求的 `"dbi","apb","config"`（**三段**），`config` 段取官方 iNextOS 件的 `0xf4000000/0xf2000000/0xf0000000` 各 `0x100000` | 两段名会让 6.1 的 `dw-rockchip` 报 `Missing *config* reg space` → probe 失败 → `rk_pcie_remove` 空指针 Oops（实测三控制器各崩一次） |

## 仍待补的真值（不影响当前判据）

- **厂商完整 BSP 内核树**：拿到后可交叉核对 5.10/6.1 双树写法。
  但注意本轮已证明**原厂 dts 完全展开**，故"没有内核树上下文"这一顾虑对本板不成立。
- **规格书 PDF**：作「该有哪些功能」的独立判据（第④道门）。

修订记录：
- v2：真值由设计版升格为 SPI `@0x300800` 固件提取件；判据 102 条全部重写；
  本仓 DTS 按真件整份重建。基线由 `rk3568-nsy-g68-plus.dts.vendor-mainline-6.6`
  换为 `rk3568-nsy-g68-plus.dts.factory-spi`。
- v3（本轮）：上板实测抓出 PCIe Oops（`Missing *config* reg space`），
  三控制器 `reg/reg-names` 按官方 iNextOS 件补 `config` 段；DTS 差异由 7 处升至 8 处，
  判据 102 → **108 条**（新增 6 条），二进制层差异断言 8 → **14 项**全 PASS。
