#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# G68 Plus 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/g68-plus/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# 无线 = MT7916（PCIe，AX3000，mt7915e 驱动）。2026-12-14 实机验收：2.4G(ch6)/5G(ch157)
# 均可 AP-ENABLED（双 wiphy，hostapd 适配层按 hw_mode 切 phy），wlan0 桥进 br-lan1。
# 反断言：overlay 里不得出现用户态 EEE 关闭脚本（1000T EEE 必须由设备树
# 的 eee-broken-1000t 关闭，脚本件会与 PHY 属性打架且掩盖真因）。
# 本板已上板实机验收（2026-12-14 起；DSA 五口 / 双灯 / 原厂 eeprom / FFmpeg 硬编 /
# 首启 br-lan 桥与单 IP 均已实测）；板级入口与验收记录见 boards/g68-plus/docs/README.md。

ROCEOS_BOARD_LABEL="G68 Plus"
ROCEOS_STUB_MAINTAINER="iNextOS G68 Plus <root@localhost>"
ROCEOS_FINAL_MOUNT="SDCARD"
ROCEOS_USE_OVERLAY_AI="no"
ROCEOS_WIRELESS_KIND="mt7916"
ROCEOS_STALE_PATHS=""

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="ce42456640391ee250fc934cddf6894455f96f7a6e91ceaac65a9850b9745b16"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__g68_plus_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (G68 Plus)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__g68_plus_roceos() {
	roceos__final_pass
}
