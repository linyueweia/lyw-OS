# FFmpeg 硬编（rkmpp）全仓统一修复说明

> 适用：本仓全部 6 块板（RK3568 / RK3588）的 roceos 后台「运行环境 → 编码能力」。
> 2026-12-15 在 G68 Plus 实机定位并验证通过；AI-733 / DC-A588 原缺同类配置，
> 其余板统一走同一份公共 dtsi，T68M 也纳入同一标准。

## 1. 现象

roceos 后台显示：

```
FFmpeg 7.1.4-Jellyfin · /usr/local/bin/ffmpeg
硬件编码：未检测到，转码将使用 CPU 软编
```

点「重新探测」后编码器明细：

```
Rockchip RKMPP   h264_rkmpp   h264_rkmpp 初始化失败：signal: segmentation fault
Rockchip RKMPP   hevc_rkmpp   hevc_rkmpp 初始化失败：Failed to init MPP context: -1
```

其中 `h264_rkmpp` / `hevc_rkmpp` 本身**已编译进** `/usr/lib/jellyfin-ffmpeg/ffmpeg`
（`--enable-rkmpp --enable-rkrga`），问题不在 FFmpeg 编译，而在设备树。

## 2. 根因（两条必须同时满足）

jellyfin-ffmpeg 的 `librockchip_mpp` 初始化 rkmpp 编码器时要求：

1. **有可用的 DRM 分配器 `/dev/dri/card0`**
   - rockchip-drm 只有在 `display-subsystem` 里存在**可用路由**（对应显示节点
     `status = "okay"` + `hdmiX_in_vpN` okay + `route-hdmiX` okay）时才创建 CRTC、注册 `/dev/dri`；
   - 没有 `/dev/dri` → MPP 报 `Can NOT found allocator in dts, enable both ion and drm`
     → 编码器初始化崩溃（`SIGSEGV`，即 `signal: segmentation fault`）。
   - 之前只把 `route-hdmi` 改成 okay、没同时打开 `hdmi` 与 `hdmi_in_vp0`，vop2 会报
     `No crtc register, please check dts config`，`/dev/dri` 仍不出现。
2. **MPP 设备节点齐全**
   - 内核 `rk356x.dtsi` / `rk3588s.dtsi` 里 `mpp_srv`、`vdpu`、`vepu`、`rkvdec`、`rkvenc`
     默认全部 `disabled`，板级 DTS 必须显式打开；
   - RK3568 的 `h264` 走 VEPU2、`hevc` 走 RKVENC：`rkvenc` 没绑定/
     `/proc/mpp_service/supports-device` 里缺 `RKVENC` 时，`hevc_rkmpp` 直接
     `Failed to init MPP context: -1`。
   - RK3588 编码走 `rkvenc-core`（两块），`vepu` 与 rkvenc 重叠、定昌原厂口径保持 disabled。

### G68 Plus 的额外板级根因（其它板没有）

- G68 的 PMIC（rk808 @0x20）读 chip id 失败 → `vdd_logic` regulator 不存在；
- `rkvenc` 的 `venc-supply` 与 `rk356x.dtsi` 里 `rkvdec` 的 `vdec-supply` 悬空，驱动永久
  `EPROBE_DEFER`，`supports-device` 里没有 `RKVENC` / `RKVDEC`；
- 同时 `rkvenc` 挂 `operating-points-v2`、IOMMU 节点只写孤串 `rockchip,iommu-v2` 也不匹配。
- 处置见 `boards/g68-plus/dts/rk3568-g68-plus.dts` 末尾的 G68 quirk：
  删 `venc-supply`/`vdec-supply`、删 OPP、`rkvdec` 锁频 + `rockchip,disable-auto-freq`、
  IOMMU 改双串 `"rockchip,rk3568-iommu", "rockchip,iommu-v2"`。
  该组合在 G68 实机验证通过；已工作的 T68M/K1 保留原有 supply/OPP，不动。

### 为什么 T68M 一直正常

T68M 的板级 DTS 早就按官方 EVB 手写了完整的媒体块 + HDMI 路由（`&hdmi` / `&hdmi_in_vp0` /
`&route_hdmi { connect = <&vp0_out_hdmi>; }`），且它的 PMIC 正常提供 `vdd_logic`，
两个前提天然都满足。AI-733、DC-A588、G68 之前缺的是这些通用段落。

## 3. 公共框架落点（单一来源）

| 文件 | 作用 |
|---|---|
| `common/dts/rk3568-media-drm.dtsi` | RK3568 公共层：打开 mpp_srv / vdpu / vepu / rkvdec / rkvenc / iep / jpegd / rk_rga；打开官方 EVB 口径 HDMI 显示路由（hdmi + hdmi_in_vp0 + route-hdmi connect vp0_out_hdmi） |
| `common/dts/rk3588-media-drm.dtsi` | RK3588 公共层：打开 mpp_srv / vdpu / iep / jpegd / rkvdec0-1 / rkvenc0-1（**不打开 vepu**，保持原厂 disabled 口径）；打开 hdmi0/1 + 对应 in_vp + route-hdmi0/1 |
| `common/dts/rk3588-hdmi-display.dtsi` | RK3588 **可选**显示输出层（按板 include，不强制全板）：打开 `hdptxphy_hdmi0/1` 与 `vop`/`vop_mmu`，让 HDMI 口真正出画面；要求板级关掉同寄存器窗的 `hdptxphy0/1`（见第 8 节） |
| `tools/stage.py` | 铺盘时把 `common/dts/*.dtsi` 与板级 DTS 一起铺进 `kernel/<dir>/dt/`，`#include` 闭合校验 |
| `templates/workflow-board.yml.tmpl` | 单板 CI 的 DTS 预置步骤增加 `cp common/dts/*.dtsi kern/arch/arm64/boot/dts/rockchip/` |
| `.github/workflows/build.yml` | 全仓 CI 的 DTS 预置步骤同上 |
| `.github/workflows/board-*.yml` | 由模板重新生成（`python3 tools/genboard.py`） |
| `tools/verify-all.sh` | `--with-dtb` 本地六板编译前同样拷贝公共 dtsi |
| `tools/boards/generic-parity-check.py` | 公共断言：HDMI TX PHY（`hdptxphy_hdmi0/1`）与 DP PHY（`hdptxphy0/1`）不得同时 `okay`（互斥负例）；媒体节点底线 |
| `boards/<id>/dts/*.dts` | 每块板末尾统一 `#include` 对应 SoC 家族的公共 dtsi；T68M 也加入（其产物 DTB 逐字节零变化） |

### 各板接入情况

| 板 | SoC | 接入方式 | 修复前 DTB 状态 | 修复后 |
|---|---|---|---|---|
| `boards/g68-plus` | RK3568 | include + G68 quirk | 路由全 disabled、无 hdmi 路由；rkvenc/rkvdec supply 悬空 | 已实机验证 |
| `boards/kickpi-k1` | RK3568 | include（幂等） | 已有完整手写块 | DTB 实质无变化（仅纳入统一标准） |
| `boards/lyt-t68m` | RK3568 | include（幂等） | 已有完整手写块 | DTB 逐字节零变化（sha256 一致） |
| `boards/ai-733` | RK3588 | include（+ 可选 hdmi-display） | 路由全 disabled、hdmi0/1 disabled、mpp_srv/vepu/jpegd/iep/rkvenc/rkvdec 全 disabled | 硬编 + HDMI 显示均已实机验证 |
| `boards/dc-a588` | RK3588 | include | 路由全 disabled（hdmi0/1 与 vepu 原已按原厂口径正确） | 编译 + 门禁通过，待实机 |
| `boards/hinlink-h88k` | RK3588 | include（幂等） | 已有完整手写块 | 编译 + 门禁通过 |

## 4. 实机验证（G68 Plus，2026-12-15）

- `/dev/dri/card0`、`/dev/dri/renderD128` 出现；dmesg：
  `rockchip-drm display-subsystem: bound fe040000.vop`、`bound fe0a0000.hdmi`；
- `/proc/mpp_service/supports-device` 同时出现 `DEVICE[9]:RKVDEC`、`DEVICE[16]:RKVENC`；
- 编码实测：
  - `testsrc=size=320x240:rate=1 -frames:v 1 -vf format=yuv420p -c:v h264_rkmpp -f null -` → rc=0
  - `... -c:v hevc_rkmpp ...` → rc=0
  - `testsrc2=size=1280x720:rate=25 -frames:v 30 -c:v h264_rkmpp` → rc=0
  - （修复前：所有组合 `rc=139` SIGSEGV；或 hevc `Failed to init MPP context: -1`）
- roceos 后台「编码能力」页点「重新探测」后显示：
  `硬件编码：h264_rkmpp hevc_rkmpp`。

AI-733 已单独实机验证（`h264_rkmpp` / `hevc_rkmpp` rc=0、`/dev/dri/card0` 由
display-subsystem 注册）。其余四块板（kickpi-k1 / lyt-t68m / dc-a588 / hinlink-h88k）：
DTB 已在本地按 CI 同款 `cpp + dtc -@` 编译通过，通用判据 / 专属判据 / 控制台门禁 /
全树审计全部通过；**尚未逐板刷机做 UI 复验**。

## 5. 排障命令（现场快速核对）

```sh
ls -la /dev/dri                              # 必须存在 card0 / renderD128
cat /proc/mpp_service/supports-device        # RK3568 需同时有 RKVDEC 与 RKVENC
for p in fdf40000.rkvenc fdf80200.rkvdec; do readlink /sys/devices/platform/$p/driver; done
dmesg | grep -iE 'rockchip-drm|bound fe.(40|0a)'
/usr/bin/ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc=size=320x240:rate=1 \
  -frames:v 1 -vf format=yuv420p -c:v h264_rkmpp -f null -
/usr/bin/ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc=size=320x240:rate=1 \
  -frames:v 1 -vf format=yuv420p -c:v hevc_rkmpp -f null -
```

## 6. 判据与门禁

- `python3 tools/dts-lint.py boards/<id>/dts/*.dts`：DTS 语法门；
- 各板专属判据 `tools/boards/<id>-parity-check.py`：断言媒体节点（`mpp-srv` /
  `rkvenc` / `rkvdec` / `vepu` / `vdpu` 等）为 `okay`；T68M 另断言 `route-hdmi okay` 与
  `connect == hdmi_in_vp0`；DC-A588 断言 `vepu` 保持 `disabled`；
- `tools/boards/generic-parity-check.py`、`tools/console-rootfs-gate.py`：身份/启动链底线；
- `tools/stage.py --all --check`：公共 dtsi 与 `#include` 必须一起铺进构建树；
- `bash tools/verify-all.sh --with-dtb`：六板真实编译 + 以上判据全跑。

## 7. 回归提醒

- 新增 RK3568 / RK3588 板时：在 `boards/<id>/dts/*.dts` 末尾加对应
  `#include "rk3568-media-drm.dtsi"` 或 `#include "rk3588-media-drm.dtsi"` 即可，
  不需要复制节点段落；若板子 PMIC 缺 `vdd_logic`，参考 G68 quirk 单独写删 supply/OPP。
- 不要把 `vepu` 加进 RK3588 公共层（与 `rkvenc` 重叠，dc-a588 判据有负例）。
- DTS 里出现 `can NOT found any allocator` / `No crtc register` 时，先查显示路由，
  不要先怀疑 FFmpeg 或内核 ABI。

## 8. 可选 HDMI 显示输出（AI-733 实机已验证）

`media-drm.dtsi` 打开显示路由，只是为了 vop2 能注册 `/dev/dri/card0` 给 MPP 当 DMA
分配器 —— 这时 HDMI 口通常仍无画面（官方 iNextOS 设备默认就是无头配置）。
需要 HDMI 口真正出画面时，按板 include `common/dts/rk3588-hdmi-display.dtsi`：

```dts
#include "rk3588-media-drm.dtsi"
#include "rk3588-hdmi-display.dtsi"   /* 仅在需要 HDMI 输出的板加 */
```

- **PHY 互斥（关键）**：`hdmiphy@fed60000/70000`（`hdptxphy_hdmi0/1`）与
  `phy@fed60000/70000`（`hdptxphy0/1`，在 6.1 vendor 树里是 DP PHY）共用同一寄存器窗。
  include 该 dtsi 的板必须把 `&hdptxphy0/1` 设 `disabled`，否则一方申请寄存器 EBUSY，
  `display-subsystem` 永远 deferred、`/sys/class/drm` 只有 NPU 的 card0。
  `tools/boards/generic-parity-check.py` 已有通用断言（两者同时 okay 即红）。
- **AI-733 板级事实**：物理 HDMI OUT 走 HDMI1（`fdea0000`），`enable-gpios = <&gpio3 RK_PC7 GPIO_ACTIVE_HIGH>`；
  6.1 树里 `&hdptxphy0/1` 置 disabled。改完编译产物与实机已验证 DTB 逐字节一致。
- **实机现象**：dmesg 出现 `rockchip-drm … Initialized rockchip 4.0.0 … display-subsystem on minor 0`、
  `dwhdmi-rockchip fdea0000.hdmi: use tmds mode`、`final tmdsclk = 148500000`，出现 `/dev/fb0`，
  接显示器出登录界面；硬编同时仍为 `h264_rkmpp rc=0`。
  该板 DDC 读 EDID 超时（`i2c read time out` → `failed to get edid`），因此退回 1080p60 兜底时序、
  `card0-HDMI-A-1/2` 状态仍显示 disconnected —— 画面可用，但分辨率不自适应，EDID/DDC 属后续可选项。

## 9. 变更记录与验证边界

- `2947f0c`（2026-12-15）：新增 `rk3568-media-drm.dtsi` / `rk3588-media-drm.dtsi`，六板 dts 末尾 include，
  `stage.py` / workflow / `verify-all.sh` 铺盘同步，`docs/FFmpeg硬编统一修复.md` 初版。
- `79982b5`（2026-12-15）：新增 `rk3588-hdmi-display.dtsi`（仅 AI-733 include），
  `generic-parity-check.py` 加 PHY 互斥断言；AI-733 HDMI 实机出画面、硬编仍 rc=0。
- 实机验证覆盖：G68 Plus（硬编，12-15）、AI-733（硬编 + HDMI，12-15）；
  其余四板（DC-A588 / H88K / K1 / T68M）为编译 + 全部门禁通过，**未逐板刷机做 UI 复验**，如实标注。
- 新板接入只需末尾 include 本 SoC 的公共 dtsi（+ 必要板级 quirk）；G68 的 PMIC 无 `vdd_logic`
  属个例，不要把它抄到别的板。
