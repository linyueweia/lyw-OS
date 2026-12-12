# NSY G68 Plus（`g68-plus`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `g68-plus` |
| SoC | `rk3568`（RK3568 / AX3000 路由器：2×GMAC → RTL8367S 五口交换 + MT7916 WiFi6） |
| 板级设备树 | `dts/rk3568-g68-plus.dts` + `dtsi` |
| 编出的 DTB | `rk3568-g68-plus.dtb`（`[build].boot_fdt_file = rockchip/rk3568-g68-plus.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`radxa-e25-rk3568_defconfig` |
| 取证基线 | `bsp-source`：只有厂商源码件（`truth/` 里是 .dts 源件，没有可比 DTB） |
| 全树审计 | `none`（没有 DTB 基线，审计无从比） |
| 网口 | eth0/eth1 = 两路 GMAC `fe2a0000` / `fe010000`，经 RTL8367S 扩五口 |
| 无线 | MT7916（PCIe，AX3000，mt7915e）；**未上板**（接哪个 slot 待 lspci 确认） |
| 实机状态 | **本板是六块板里唯一没上过板的** —— 有产物、有判据，但没有实机验收 |

## 本板特有件

| 件 | 为什么必须有 |
|---|---|
| `eth_order`（必须写） | 迁移前只写了 udev 规则，istorenext 找不到口；两 GMAC 经交换芯片扩五口，顺序即身份。 |
| `WL_REG_ON = GPIO3_PD5` + `keep_wifi_power_on` | MT7916 上电时序；缺固件时 WiFi 起不来但整机照常，所以只 warn 不 err。 |
| 反断言：overlay 里不得出现用户态 EEE 关闭脚本 | 1000T EEE 必须由设备树 `eee-broken-1000t` 关；脚本件会与 PHY 属性打架并掩盖真因。 |

## 本目录文件

（下面两份是同 SoC 官方/路由板的参考配置，**不是**本板硬件真值）

## 参考资料（非基线）

- `9tripod-x3568-v4.csc.reference` —— 同 SoC（RK3568）官方 csc，U-Boot 钩子/udev 写法参考
- `hinlink-h68k.csc.reference` —— 同 SoC 路由板，BOOTCONFIG=radxa-e25-rk3568_defconfig 来源

这些只作框架写法参考，**不是 G68plus 的硬件真值**，不得抄硬件相关值进本仓板级文件。
