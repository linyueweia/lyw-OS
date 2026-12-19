#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# AI733 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/ai-733/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# 无线 = AP6398S（SDIO，宿主 mmc@fe2d0000，brcmfmac）。
# 固件走标准 brcm/ 目录（armbian-firmware 已带），本扩展只做存在性告警 ——
# 缺固件不影响整机启动，但 wlan0 不会出现，必须让人在构建日志里看见。
# ``实机 wlan0 可连``，这条已由 [wireless].verified=true 记录。

ROCEOS_BOARD_LABEL="AI733"
ROCEOS_STUB_MAINTAINER="iNextOS AI733 <root@localhost>"
ROCEOS_FINAL_MOUNT="SDCARD"
ROCEOS_USE_OVERLAY_AI="no"
ROCEOS_WIRELESS_KIND="brcm"
ROCEOS_STALE_PATHS=""

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="6db222cc6f006d3f462f6e4d34d4b6b3a62891a32a1a817323ad483e07addb09"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__ai733_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (AI733)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__ai733_roceos() {
	roceos__final_pass
}
