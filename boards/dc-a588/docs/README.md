# DC A588（`dc-a588`）· iNextOS 板级入口

| 项 | 值 |
|---|---|
| 板 id | `dc-a588` |
| SoC | `rk3588`（RK3588 / LP4x 8G / 64G eMMC，双千兆 + SATA + USB3 + HDMI IN） |
| 板级设备树 | `dts/rk3588-dc-a588.dts` + `dtsi` |
| 编出的 DTB | `rk3588-dc-a588.dtb`（`[build].boot_fdt_file = rockchip/rk3588-dc-a588.dtb`） |
| 内核 | vendor 6.1（`rk35xx-vendor-6.1`），`rk3588-generic_defconfig` |
| 取证基线 | `bsp-source+official-fw`：BSP 源码件 + 5 个官方整机固件提取件（`truth/`） |
| 全树审计 | `factory-parity` |
| 网口 | eth0 = 板载 gmac0 `fe1b0000`（RTL8211F，LAN），eth1 = PCIe RTL8111 `0003:31:00.0` |
| 无线 | AP6275P（PCIe 版；**驱动是 bcmdhd 不是 brcmfmac**，见 `[roceos].note`） |

**本板是全仓的规范蓝本**：六道门 + 取证三件套最完整，新板照它填（但别照抄硬件值）。

## 本板特有件

| 件 | 为什么必须有 |
|---|---|
| `[roceos].note` 里的 bcmdhd 软链 | vendor 6.1 的 `brcmfmac/pcie.c` 固件表没有 `BRCM_CC_43752`，只有 `CONFIG_BCMDHD_PCIE=y` 这条路；bcmdhd 写死 `/lib/firmware/ap6275p/{fw_bcmdhd.bin,nvram.txt}`，与 armbian-firmware 实际文件名不同，不补软链 → probe 报 Direct firmware load failed，且 PCIe 设备已被占住，brcmfmac 也没机会接管 → WiFi 永久不可用。 |
| `nvram.txt` 不能指向 `nvram_ap6275p.txt` | 后者本身只有 20 字节，内容是字符串 `nvram_AP6275P.txt`，bcmdhd 解析必失败。 |

## 本目录文件

（下面是资料与参考件，**不是**硬件真值）

## 资料与参考件

| 文件 | 是什么 | 用途 |
|---|---|---|
| `extracted.dts` | **EVB7 公版 DTB 的反编译**（8448 行，来源 AndroidOL/Archive-DC-A588 @ `dtb-on-board/`）。根节点 `model = "Firefly roc-rk3399-pc PLUS"` —— **不是定昌 DC_A588 的出厂件** | 仅用于查节点路径 / 属性名（RK3588 通用部分）；**不可作引脚、LED、电源轨、status 的依据** |
| `build-t68m.yml` | T68M 线（linyueweia/lyw-OS）CI 工作流母本 | 仅参考；本仓正式工作流是仓库根 `.github/workflows/build.yml` |

## ⚠️ 使用前必读

1. **本板的出厂真值是**：`linyueweia/DC-A588` → `armbian-conf/dc-a588-bsp-dts/`
   下的 `rk3588-dc-a588.dts` + `.dtsi` + `.dtb`（三件套互相印证，重编属性差异 0）。
   详见 `../truth/SOURCE.md` 与 `../truth/README.md`。
2. `extracted.dts` 曾被误当作"板上实际运行 DTB"，据此得出的 LED / 风扇 / 电源轨
   结论**全部是错的**，已逐条回退。教训：反编译件先看根节点 `model` 再谈依据。
3. 反编译产物 phandle 是十六进制、无 label，也不可直接编译；能编译的只有
   `../dts/` 下的 dts/dtsi。
