# DTS 节点适配通用标准（全仓 + 新增板通用）

> **地位**：本仓所有板（含新增板）设备树适配的**全节点通用标准**。和
> [`新增板通用标准.md`](新增板通用标准.md) 是姊妹篇：那份管"流程与官方口径"，这份管
> "每一类节点怎么写、谁负责、谁守"。
>
> **总纲（先记住）**：板级 DTS 只做两件事——**硬件事实** + **有实机证据的必要增强/关闭**
> （见坑库 [`05 §5.7`](pitfalls/05-DTB与真值.md)）。SoC 通用部分一律由目标内核树 dtsi 打底，
> 媒体/显示等全仓共性由 `common/dts/*.dtsi` 公共层统一打开，新增板只写本板差异。
>
> **节点来源优先级**（坑库 05 §5.1）：原厂 SPI/固件真值 > 实机 `/proc/device-tree` > 厂商 BSP 源码
> > 兄弟板。**绝不**反编译整棵原厂树压进来（K1/G68 静默死亡），**绝不**跨内核线抄属性名/phandle。

---

## 0. 节点全景与本仓分层

从六板 6400 行 DTS + 3 份公共 dtsi 提取的全部节点，按类归为下面 11 类。
"公共层"= `common/dts/*.dtsi` + `common/*.inc` + `roceos-standard.inc` 统一处理，新增板自动继承；
"板级"= 每块板按实测事实填；"可选"= 有需求才开。

| 类 | 主要节点 | 谁负责 |
|---|---|---|
| ① 启动链 | `/chosen`、`uart2`、`fiq-debugger`、`&dmc`、PMIC | 板级（有强通用规则） |
| ② 网络 | `gmac0/1`、`mdio`、`pcie*`、`combphy*`、`usb4g`、WiFi/DSA | 板级事实 + 公共网络钩子 |
| ③ 媒体/硬编 | `mpp_srv`/`vdpu`/`vepu`/`rkvdec`/`rkvenc`/`iep`/`jpegd`/`rga` + mmu | **公共层统一** |
| ④ 显示/路由 | `hdmi*`/`route_hdmi*`/`vop*`/`vp*`/`hdptxphy*` | 公共层 + 可选 HDMI 层 |
| ⑤ 音频 | `i2s*`/`spdif*`/`hdmi*_sound`/声卡命名 | 板级 + 可选钩子 |
| ⑥ 存储 | `sdhci`/`sdmmc*`/`sata*`/`sfc`/`nvme`(PCIe) | 板级事实 |
| ⑦ USB | `usb2phy*`/`u2phy*`/`usbdp_phy*`/`usbdrd*`/`usbhost*` | 板级事实 |
| ⑧ 电源/时钟/IO | `pmu_io_domains`/regulator/`pinctrl`/`i2c*`/`gpio*`/`saradc`/`tsadc` | 板级事实 |
| ⑨ 散热/温度 | `pwm*`/`fan`/`thermal-zones`/`temp_div` | 板级（有实测曲线） |
| ⑩ GPU/NPU/crypto | `gpu`/`rknpu*`/`rga*`/`crypto`/`rng` | 板级（按 SoC 契约） |
| ⑪ 按键/灯/其他 | `gpio-keys`/`adc-keys`/`gpio-leds`/`watchdog`/`reserved-memory` | 板级事实 |

---

## 1. 启动链节点（① —— 错了内核直接静默，最高优先级）

**官方依据**：主线 `rk3588-evb` 等 `/chosen` 只留 `stdout-path`，`bootargs` 交引导器按介质现场生成；
`rk3588.dtsi`（基类）不含 `rk3588-linux.dtsi` 的 dmc/debug/ramoops/fiq-debugger 那套。本仓
`ai-733`/`k1` 实机反复验证（坑库 [`01`](pitfalls/01-启动链.md)）。

| 节点 | 通用标准 | 门禁/依据 |
|---|---|---|
| `/chosen` | 只写 `stdout-path = "serial2:1500000n8"`，**绝不写 `bootargs`**（写死 `root=PARTUUID=614e0000-0000` 占位值 → 挂根失败进 initramfs） | 坑库 01 §1.2，板级 parity |
| `&uart2` | `status="okay"` + `pinctrl` 用 `uart2m0_xfer`；`stdout-path=serial2` | 坑库 01 §1.1/1.3 |
| `&fiq-debugger` | 必须 `disabled`（iNextOS boot 脚本注入 `console=ttyS2`，从不注入 ttyFIQ0；fiq 抢 uart2 会静默） | 坑库 01 §1.1 |
| include | 只 `#include "rk3568.dtsi"` / `"rk3588.dtsi"`（+ 必要 PMIC dtsi），**不 include `rk3588-linux.dtsi`**（`&dmc okay` 靠 OTP 漏电数据，非参考板烧法会早期拖死 DDR） | 坑库 01 §1.4 |
| 时钟字符串 | `stdout-path` 两种写法（`serial2:1500000n8` / `serial@fe660000:1500000n8`）都要能被 `console-rootfs-gate.py` 认 | 坑库 01 §1.3 |
| PMIC | RK3588 用 `rk3588-rk806-single.dtsi`（a2/r1/r2、ai-733、h88k 一致）；按板实测 | — |

**新增板**：启动链是"抄对骨架"而非"填事实"——严格照上面 6 条。串口先到 `multi-user.target` 是所有后续调试的前提。

---

## 2. 网络节点（② —— 官方 R1/R2/A2 源码实证）

**官方依据**（直接读 `jjm2473/armbian-easepi@easepi-v26.02` 的 a2/r1/r2 板 csc + istorenext 扩展，
见 [`新增板通用标准.md §1.0`](新增板通用标准.md)）：板 csc 的 `udev_network_interfaces()` 写 udev 规则
（每口一条）+ `.default-network` + `eth_order`；通用层 `fix-ifaces-name` 按 `eth_order` 改名；
`istorenext-init-network` 首启写一次 100.1。官方**无 watchdog、无构建期静态 100.1**。

| 节点 | 通用标准 | 谁守 |
|---|---|---|
| `&gmac0/1` | `phy-mode`（rgmii/rgmii-id/**rgmii-rxid**）、`phy-handle`/`fixed-link`、`tx_delay`/`rx_delay`、`snps,reset-gpio` 全部来自真值；`rgmii-id` 在 vendor 6.1 会清延迟位致 65~90% 丢包 → 必须 `rgmii-rxid` + MAC 侧 delay（坑库 02 §2.4） | 板级 parity PHY 断言 |
| 千兆 EEE | 静默丢包（carrier up、错误不涨）→ PHY 节点加 `eee-broken-1000t`（只关 1000BASE-T）；h88k 官方写法 | 坑库 02 §2.4 |
| `&mdio0/1` | 挂 PHY/`switch`，地址来自真值；r8168 私有驱动读不到 EEPROM MAC → 黑名单 `install r8168 /bin/false`，走内核 r8169（坑库 02 §2.3） | `board.toml[network].blacklist_modules` + 镜像门禁 |
| `&pcie*` | **缺第 3 段 `config` reg → `rk_pcie_remove` 空指针 Oops**（坑库 05 §5.4）；必须 `#include` 基类拿全 `reg-names`（6.1 是 `pcie-dbi/pcie-apb/config`，不是原厂 4.19 两段私有名）；`bus-range`/`ranges` 多组错开；**6.1 vendor 板级启用节点把 `compatible` 覆写为只留 `"rockchip,rk3588-pcie"`（去掉 fallback `"snps,dw-pcie"`）**：内核同时内建通用 `pcie-designware-plat`（match `snps,dw-pcie`，按 `dbi/config` 取资源）与 `rk-pcie`（match `rockchip,rk3588-pcie`，按 `pcie-dbi/pcie-apb` 取资源），基类双串会让通用驱动先绑失败报 `dw-pcie ... invalid resource / Failed to initialize host`；`compatible` 属内核契约不属原厂事实（`docs/框架标准.md §0.1`），rk-pcie 不依赖 fallback（aiot-3588ied iNextOS 实机日志实证，2026-12-25，判据双向锁定） | 板级 parity（含禁 `snps,dw-pcie` 负例）+ 通用判据 |
| `&combphy*` | 名字按 6.1 内核树（rk3568 是 `combphy0_us/1_usq/2_psq`，rk3588 是 `combphy0_ps/1_ps/2_psu`）；**不跨内核抄名**（坑库 05 §5.5） | 编译判据 |
| DSA 交换（如 G68 RTL8367S） | 6.1 标准 `realtek,rtl8365mb` + `port@0-4` + CPU `port@7`→conduit；原厂 4.19 私有 `rtlgsw@0` 6.1 无驱动认领 | 板级真值 + 首启例外（见通用标准 §5） |
| WiFi | 走 PCIe/SDIO 按真值；固件名/模组型号按板登记 `[wireless]`；**必须用本机原厂 eeprom**（MAC 唯一 + TX 校准，通用件 MAC 全 0 → 5G 无法校准，坑库 02 红线 8） | `roceos__wireless_fixup` + `contract-gate` ④b |
| 口序/身份 | `eth_order` 顺序即身份；udev 规则条数 = 网口数；`DEFAULT_INTERFACE` 填实测管理口（官方 R1/R2 是 eth3，不必 eth0）；四文件同源 | `contract-gate` ④ + 镜像门禁（见通用标准 §1 第4项） |

**新增板**：网络设备是"事实最多"的一类。每个 GMAC/PHY/PCIe/WiFi 的基址、phy-mode、延迟、reset 脚、
BDF 都从真值逐项抄；不要从日志倒推（坑库 05 §5.5、红线 3）。

---

## 3. 媒体/硬编节点（③ —— 公共层统一，新增板自动继承）

**官方依据**：RK3568/RK3588 内核 dtsi 里 mpp_srv/vdpu/vepu/rkvdec/rkvenc/iep/jpegd 默认全 disabled；
官方 EVB 把显示路由 + 解码节点打开。本仓把它们抽成公共 dtsi，全板共用（见
[`FFmpeg硬编统一修复.md §3`](FFmpeg硬编统一修复.md)）。

| 公共 dtsi | 打开的节点 | 关键点 |
|---|---|---|
| `common/dts/rk3568-media-drm.dtsi` | mpp_srv / vdpu(+mmu) / vepu(+mmu) / rkvdec(+mmu) / rkvenc(+mmu) / iep(+mmu) / jpegd(+mmu) / rk_rga；hdmi + hdmi_in_vp0 + route_hdmi→vp0 | 末尾 `#include` 即接入；T68M/K1 已有同源手写块，include 幂等（DTB 逐字节不变） |
| `common/dts/rk3588-media-drm.dtsi` | mpp_srv / vdpu / iep / jpegd / rkvdec0-1 / rkvenc0-1(+各自 ccu/mmu)；hdmi0→vp0、hdmi1→vp1 路由 | **不打开 vepu**（RK3588 vepu 与 rkvenc 重叠，原厂 dc-a588 明确保持 disabled，有负例断言） |

**为什么必须开**：没有启用的 display-subsystem 路由 → vop2 无 CRTC → 无 `/dev/dri/card0` →
MPP 无 DMA 分配器 → `h264_rkmpp`/`hevc_rkmpp` 初始化 SIGSEGV。硬编和显示是同一套底层。

**新增板**：只需要在板级 dts **末尾** `#include "rk3568-media-drm.dtsi"` 或
`"rk3588-media-drm.dtsi"`（按 SoC）；公共层由 `stage.py`/CI/`verify-all` 自动铺进内核树，
`#include` 闭合有门禁校验。不要各自手写一遍（会漂移）。

---

## 4. 显示/路由节点（④ —— 公共层 + 可选 HDMI 层）

| 节点 | 通用标准 | 门禁 |
|---|---|---|
| `&hdmi*`、`&hdmi*_in_vp*`、`&route_hdmi*`、`&vp*` | 由公共 media-drm dtsi 统一打开（见 §3） | — |
| `&vop`/`&vop_mmu` + `&hdptxphy_hdmi0/1` | **可选** `common/dts/rk3588-hdmi-display.dtsi`，仅需要 HDMI 真正出画面的板 include；**6.1 基类 `vop` 带 `vop_opp_table`（单 supply `vop`），板级必须给 `vop-supply` 指向真值真实电源轨**（如 RK3588 EVB/本仓 `vdd_log_s0`），否则 `_opp_set_regulators: no regulator (vop)` 且 `Unsupported VOP aclk dvfs`（iNextOS 实测，2026-12-25） | `generic-parity-check.py` 互斥断言 + 板级 parity |
| **互斥铁律** | include hdmi-display 的板必须把 `&hdptxphy0/&hdptxphy1`（DP PHY）置 `disabled`——它们与 hdmi PHY 共用 `fed60000/70000` 寄存器窗，同时 okay 会 EBUSY、display-subsystem 永不绑定、无 `/dev/dri`（AI-733 踩过） | 通用判据负例（红线 9） |
| EDID/DDC 超时 | 实机出画面异常时按 1080p60 兜底（AI-733 经验） | 板级实测 |

**新增板**：无显示需求只 include media-drm dtsi；有 HDMI 画面再叠加 hdmi-display dtsi 并关 DP PHY。

---

## 5. 音频节点（⑤ —— 板级事实 + 可选命名钩子）

| 节点 | 通用标准 |
|---|---|
| `&i2s0_8ch`/`i2s1`/`i2s5-7`、`&spdif_tx2`、`&hdmi*_sound` | 按真值开；音频路径（Codec/amps）来自原厂 DTS |
| 声卡命名 | 有"多个 HDMI/声卡顺序固定"需求的板用 `extras/audio-naming.sh` 写 udev 规则（如 h88k 的 `90-naming-audios.rules`）；官方 R2 板 csc 也有同类 `naming_audios()` |
| 无线蓝牙 | `&wireless_bluetooth`/`&wireless_wlan` 按模组登记；**UART 与蓝牙 pin 归属必须按真值互斥**：`&uart9` pinctrl-0 只放 xfer+ctsn，`uart9m0_rtsn`（如 RK3588 GPIO4_C4）归 `wireless-bluetooth` pinctrl-0（两处同声明会 `pin already requested by febc0000.serial` → `rfkill_bt` 应用 pinctrl -22）；模组的 `wifi_poweren_gpio` 组归对应 PCIe 控制器 `pinctrl-0`（如 pcie2x1l0），不重复挂到 `wireless-wlan`（iNextOS/6.1 日志实证，2026-12-25） |

**新增板**：音频不是"能出声就行"，顺序/命名要对齐用户可识别的名字；照 h88k 钩子模式。

---

## 6. 存储节点（⑥ —— 板级事实）

| 节点 | 通用标准 |
|---|---|
| `&sdhci`（eMMC）、`&sdmmc0/2`（SD/SDIO WiFi）、`&sfc`（SPI NOR）、`&sata0/2`、`&nvme`（走 PCIe） | 按真值开；无卡的控制器（如 G68 `sdmmc2` 无卡无 pinctrl）要 `disabled` 并删多余 alias/pwrseq，否则启动告警 |
| 分区表 | 镜像层统一 `msdos`（MBR），**与官方 gpt 不同**——官方 gpt 按镜像大小算备份头，dd 进大卡内核拒表（坑库 [`03 §3.1`](pitfalls/03-分区表与镜像.md)）；生成器写死 + 契约 + 镜像门禁三道守 |
| 双 eMMC/SDIO 属性 | 多控制器 eMMC 板按 truth 逐属性对齐：`mmc-hs400-enhanced-strobe` 只属真正启用的控制器节点，另一颗若 truth 无该属性不得照抄；`keep-power-in-suspend` 等也以 truth 为准（iNextOS 日志核对整改，2026-12-25） |
| hold dtb | 公共钩子 `apt-mark hold linux-dtb-vendor-rk35xx`（官方 a2/r1/r2 都有），防升级覆盖板级 dtb |

---

## 7. USB 节点（⑦ —— 板级事实，名字按内核树）

| SoC | 节点命名（必须按目标内核树，不跨线抄） |
|---|---|
| RK3568 | `usb2phy0/1`、`u2phy0/1_otg`/`_host`、`usbdrd30`、`usbdrd_dwc3`、`usbhost30`、`usbhost_dwc3` |
| RK3588 | `u2phy0-3`、`usbdp_phy0/1`(+`_dp`/`_u3`)、`usbdrd3_0/1`、`usbdrd_dwc3_0/1`、`usb_host0/1_ehci/ohci` |

**新增板**：otg/host 角色、PHY 供电按真值；USB 4G 模组（如 R2 的 `usb4g`）纳入 udev 命名。

---

## 8. 电源/时钟/IO 节点（⑧ —— 板级事实）

| 节点 | 通用标准 |
|---|---|
| `&pmu_io_domains` | IO 电压域按真值（RK3568 板常见） |
| regulator（`vcc_*`/`avdd_*`/`vdd_*`） | 电压/使能脚来自真值；**不要为"让它起来"堆 regulator**（坑库 05 §5.7） |
| `&i2c0-7`、`&gpio0-4`、`&saradc`、`&tsadc` | 按真值开；按键走 gpio-keys 或 adc-keys（照真值，见 T68M 双键并存教训） |
| `&pinctrl` | 每组 pinctrl 对应一个功能；`dtc -@` 必带，否则 `/pinctrl/*` 整段丢失、节点数从 ~1000 掉到几百、判据成片假红（坑库 05 §5.2） |

---

## 9. 散热/温度节点（⑨ —— 有实测曲线才写）

| 节点 | 通用标准 |
|---|---|
| `&pwm*`/`fan`/`thermal-zones` | 风扇曲线按**实机温度 vs PWM 实测**定：起转温度/占空比、满速温度必须实测；PWM 周期按控制器数据手册（鲁班猫4 曾 50000ns 周期修正 16℃ 像满速的问题，见 lyw-fn）；**6.1 `pwm-rockchip` 只查 `pinctrl-names = "active"`**（写 `"default"` 会 `No active pinctrl state` 且引脚复用不落地），组仍按真值（如 truth 的 `pwm3m3_pins`） |
| `temp_div` | 温度除数按传感器数据手册，**不靠猜**；错误会 10 倍偏差（lyw-fn 踩过并回滚） |
| 原则 | 温度/曲线是板级事实，不进公共层；不写"加了这个就能起"的伪 trips（坑库 05 §5.5，G68 翻案） |

---

## 10. GPU/NPU/crypto 节点（⑩ —— 按 SoC 契约）

| 节点 | 通用标准 |
|---|---|
| `&gpu` | RK3588 基类已绑 `arm,mali-bifrost`（kbase），**不写 compatible**；供电走 `mali-supply`/`mem-supply`（不是飞牛 6.18 的 power-off-delay + mali-csf）；truth 单电源轨时两者同引用同一 regulator |
| `&rknpu`+`&rknpu_mmu` | 供电 `rknpu-supply` + `mem-supply`；名字/契约按 6.1，**不跨内核抄**（ai-733 教训） |
| `&cpu_l0/&cpu_b0/&cpu_b2` OPP | 6.1 cluster `opp-microvolt` 每档为双 3 元组 → 每簇首核（cpu@0/400/600）必须 `cpu-supply` + `mem-supply`（truth 同轨则同引用），从核与 6.1 EVB 一致不写 supply；缺 mem-supply → `opp_parse_supplies: Invalid number of elements (6) with supplies (1)` + `OPP table can't be empty` |
| `&rkvenc*` OPP | 6.1 `venc_opp_table` 同样双元组 → `&rkvenc0/1` 必须 `venc-supply` + `mem-supply`（truth 单轨 `vdd_vdenc_s0` 时两 label 同指 DCDC_REG4，对齐 EVB）；缺 → `_opp_set_regulators: no regulator (venc) -ENODEV` + `failed to add venc devfreq`（iNextOS 日志实证，2026-12-25） |
| `&rga*`/`&rkvdec*`/`&rkvenc*`/`&av1d`/`&crypto`/`&rng` | 解码类由公共 media dtsi 统一；其余按真值 + SoC 契约 |
| 禁止 | 不 include `rk3588-linux.dtsi` 引入的 dmc/cspmu/debug/ramoops/fiq-debugger/optee 那套（见 §1） |

---

## 11. 按键/灯/其他节点（⑪ —— 板级事实）

| 节点 | 通用标准 |
|---|---|
| `gpio-keys`/`adc-keys` | 按键走哪条按真值；两类可并存（T68M 复位键 GPIO + recovery 键 ADC）；不要互相替换（坑库 02 前车） |
| `gpio-leds` | 电源灯/work 灯按真值 GPIO + trigger（G68 PC4 常亮 + PC0 heartbeat）；aliases 的 led-boot/running 等指向对应灯 |
| `&wdt` | 按板；与首启 watchdog 守护是两回事（前者硬件看门狗，后者用户态补地址） |
| `&can*` | 按实板接口与板级确认：实板无 CAN 端子/收发器时，OS 侧可见的无用接口（注意内核按启用顺序排号：`&can0`/`&can2` 可能对应 OS `can0`/`can1`，无 aliases 时别只看 DTS 标签）板级 `disabled`；若确认全关则 `&can0/&can1/&can2` 三路全 disabled。不因原厂 truth 为 okay 就保留无用接口。truth 取证原件不回写，差异登记在 `truth/README.md`“板级覆盖”与板级文档 |
| `&reserved_memory`/`&dmc`/`&fiq-debugger` | **不写**（厂商全量树遗留，见 §1） |

---

## 12. 门禁全景（每类节点谁守、负例证明它真会红）

| 门禁 | 守什么 |
|---|---|
| `tools/dts-lint.py` | DTS 语法 + include 闭合 |
| `tools/fetch_dts_chain.py` | 抓目标内核树完整 include 链（cpp + dtc `-@`） |
| `tools/boards/<id>-parity-check.py` | 板级硬件事实 + 踩过的坑（节点路径用 6.1 真实路径，如 `/pinctrl/gpio@fdd60000`），必须 `--selftest` 且负例真红 |
| `tools/boards/generic-parity-check.py` | 公共底线：HDMI TX PHY 与 DP PHY 互斥、媒体节点底线、console |
| `tools/console-rootfs-gate.py` | 串口 console 与挂根判据 |
| `tools/gates/…factory-parity-audit.py` | 全树审计，属性级白名单须写理由（坑库 05 §5.6） |
| `tools/contract-gate.py` | 字段/口序/取证件/克隆板/首启网络对齐（④a） |
| `tools/kernel-contract-check.py` | 6.1 跨内核契约 14 条（bootargs/`*-linux.dtsi`/fiq/PCIe config/combphy/HDMI 互斥/dmc/rgmii-id…）；历史板逐条豁免台账，新板 0 ERROR |
| `tools/dts-skeleton.py` | 从零生成 6.1 正确空白 DTS 骨架（不继承母板事实），生成结果直接过契约检查 |
| `tools/adapt-board.py` | 单板一键体检：骨架/契约/判据/偏离/真编译全流程 + 下一步导航 |
| `tools/verify-all.sh` | 上面全部 + 语法 + 钩子实跑 + 镜像门禁自测 + 适配工具链自测 |
| `bash tools/verify-all.sh --board <id> --with-dtb` | 真编译（抓链 → cpp + dtc -@ → 通用/专属判据） |

> **全绿 ≠ 实机能起**：门禁守的是口径自洽与产物等价；唯一实机判据是串口到 `Reached target multi-user.target`
> 再逐项核网口/WiFi/显示/硬编/电源（见 [`从原厂固件到板级适配.md §9`](从原厂固件到板级适配.md)）。

---

## 13. 红线（血泪，逐条对应本仓真实翻车）

1. 整棵抄原厂 DTB → K1/G68 静默死亡。用 `#include` + 最小覆盖。
2. 跨内核线抄字符串/数字 phandle → 抢绑定、悬空引用。属性名以目标树源码为准。
3. 拿实机日志倒推接口属性（pwm 中断 / thermal trips / combphy 改名）→ 源码实证后翻案。
4. 判据绑官方默认值 → 内核升版成片假红。只绑板级事实 + 踩过的坑。
5. 靠 model 判固件归属 → model 沿用公版名，用独有芯片节点判。
6. `/chosen` 写死 bootargs → 挂根失败进 initramfs；include `rk3588-linux.dtsi` → dmc 早期拖死 DDR。
7. `dtc` 漏 `-@` → pinctrl 整段丢失。
8. HDMI PHY 与 DP PHY 同时 okay → 抢寄存器窗，无 `/dev/dri`，硬编也不可用。
9. WiFi 用通用 eeprom → MAC 全 0 / TX 校准缺失，5G 无法校准。
10. r8168 私有驱动 → MAC 漂移 → 口身份反复重建；`rgmii-id` 在 vendor 6.1 → 静默丢包。
11. `pcie` 缺 `config` reg 段 → 空指针 Oops；为"让它起来"堆 regulator/延时/常驻服务。
12. 自造首启网络机制（非桥板 watchdog / 构建期静态 100.1）→ WAN 口双 IP（契约 ④a 强制）。
13. 手改生成物（`.csc`/扩展薄壳/工作流）→ 下次生成即丢，门禁红。

---

## 14. 与其他文档的关系（不重复，只分工）

| 文档 | 管什么 |
|---|---|
| [`新增板通用标准.md`](新增板通用标准.md) | 唯一入口：官方对齐锚点 + 九步流程 + 强制矩阵 + 例外 + 红线 |
| **本文** | 全节点适配矩阵：11 类节点的官方依据 / 公共层 vs 板级 / 门禁 / 新增板做法 |
| [`框架标准.md`](框架标准.md) | 骨架字段、门禁三层、六板矩阵 |
| [`从原厂固件到板级适配.md`](从原厂固件到板级适配.md) | 九步的逐命令实操 |
| [`原厂固件跨内核适配标准.md`](原厂固件跨内核适配标准.md) | 原厂内核与 6.1 不一致：差异地图 / 四查法 / 驱动四条路 / S0–S12 / DoD |
| 坑库 [`01`](pitfalls/01-启动链.md) [`02`](pitfalls/02-网络与网口身份.md) [`03`](pitfalls/03-分区表与镜像.md) [`05`](pitfalls/05-DTB与真值.md) | 各类节点的症状→根因→处置→判据落点 |
| [`FFmpeg硬编统一修复.md`](FFmpeg硬编统一修复.md) | 媒体/显示公共层的完整推导与实机验证 |
| [`改动说明.md`](改动说明.md) | 历史台账（144 提交 + G68 专章） |

> **一句话**：新增板 = 照 [`新增板通用标准.md`](新增板通用标准.md) 走流程，照本文写每一类节点，
> 公共层自动继承、板级只填实测事实，门禁全绿后再上板实机验收。
