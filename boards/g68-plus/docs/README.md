# NSY G68 Plus（`g68-plus`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `g68-plus` |
| SoC | `rk3568`（RK3568 / AX3000 路由器：2×GMAC → RTL8367S 五口交换 + MT7916 WiFi6） |
| 板级设备树 | `dts/rk3568-g68-plus.dts`（2026-12-13 重写为**官方最小覆盖**：`#include "rk3568.dtsi"` + 板级差异，894 行；板级数值全部取原厂 SPI 真值） |
| 编出的 DTB | `rk3568-g68-plus.dtb`（`[build].boot_fdt_file = rockchip/rk3568-g68-plus.dtb`，实测 1021 节点） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`radxa-e25-rk3568_defconfig` |
| 取证基线 | `factory-dtb`：原厂 SPI NOR 备份 `@0x300800` 的内核 dtb（114007 B / 734 节点 / 5193 行），反编译件见 `truth/rk3568-nsy-g68-plus.dts.factory-spi`（**硬件事实唯一来源**） |
| 全树审计 | `none`（走本板专属 **115 条**判据 `tools/boards/g68-plus-parity-check.py`，绑 6.1 树真实路径 + 原厂硬件事实；`--selftest` 115/115 负例有效） |
| 网口 | eth0/eth1 = 两路 GMAC `fe2a0000` / `fe010000`；gmac0→`mdio0/switch@29`（RTL8367S 走 6.1 标准 DSA `realtek,rtl8365mb`），port@0-4=lan1-4/wan + port@7 CPU 口 → Linux 识别 5 口可配 VLAN；gmac1→板载真 PHY 独立口 |
| 无线 | MT7916（PCIe，AX3000，mt7915e）；**未上板**（接哪个 slot 待 lspci 确认） |
| 实机状态 | **本板是六块板里唯一没上过板的** —— 有产物、有判据，但没有实机验收 |

## 本板特有件

| 件 | 为什么必须有 |
|---|---|
| `eth_order`（必须写） | 迁移前只写了 udev 规则，istorenext 找不到口；两 GMAC 经交换芯片扩五口，顺序即身份。 |
| ~~`WL_REG_ON = GPIO3_PD5` + `keep_wifi_power_on`~~ | **已按原厂件删掉这条**：原厂 dtb 里 `wireless-wlan` 是 `status="disabled"` 的 `ap6398s`(SDIO) 模板位，既无 `WL_REG_ON` 也无 `keep_wifi_power_on`。本板 WiFi 是 **PCIe MT7916**，供电随 PCIe slot，不在设备树里。 |
| 反断言：overlay 里不得出现用户态 EEE 关闭脚本 | 1000T EEE 必须由设备树 `eee-broken-1000t` 关；脚本件会与 PHY 属性打架并掩盖真因。 |
| 双 GMAC 拓扑必须按真值 | gmac0 `RGMII + fixed-link → RTL8367S`（tx 0x3c/rx 0x2f）；gmac1 `RGMII + phy-handle → mdio/phy@0`（tx 0x4f/rx 0x26）。旧稿把 gmac1 写成 SGMII+xpcs 是错的（EVB1 模板残留）。 |
| RTL8367S 必须走 6.1 标准 DSA（2026-12-13 修正） | 原厂 4.19 私有节点 `rtlgsw@0 { compatible="realtek,rtl8367s"; realtek,id; cpu_port; extif }` 在 6.1 vendor 树**无驱动认领**（`realtek-smi.c`/`realtek-mdio.c` 的 of_match 只认 `rtl8366rb`/`rtl8365mb`；`realtek.yaml` binding 明列 RTL8367S 归 `rtl8365mb`）。已改为 `mdio0/switch@29 { compatible="realtek,rtl8365mb"; ports port@0-4=lan1-4/wan + port@7 CPU→gmac0 }`，与飞牛 6.18 同板 DTS 同构。这样 Linux 才能识别 5 个独立口、配 VLAN；否则交换芯片是死节点、多网口不成立。 |
| DTS 骨架必须是 `#include "rk3568.dtsi"` | 全量展开树（原 6000 行）是 K1 同款失败模式（厂商全量树压住 6.1 dtsi → Starting kernel 静默死亡）。SoC 通用部分交给 6.1 树，板级只写差异。 |
| 不绑实机日志倒逼的伪接口适配 | pwm `interrupts`、thermal `trips`、combphy 改名 `ref/apb/pipe` 均被 6.1 内核源码实证为非必需/违反契约，已从判据删除；不拿旧实机日志当移植依据。 |

## 本目录文件

（下面两份是同 SoC 官方/路由板的参考配置，**不是**本板硬件真值）

## 参考资料（非基线）

- `9tripod-x3568-v4.csc.reference` —— 同 SoC（RK3568）官方 csc，U-Boot 钩子/udev 写法参考
- `hinlink-h68k.csc.reference` —— 同 SoC 路由板，BOOTCONFIG=radxa-e25-rk3568_defconfig 来源

这些只作框架写法参考，**不是 G68plus 的硬件真值**，不得抄硬件相关值进本仓板级文件。
