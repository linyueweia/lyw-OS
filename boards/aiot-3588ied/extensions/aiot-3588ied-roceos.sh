#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# AIOT-3588IED 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/aiot-3588ied/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# 无线 = AP6275P（PCIe 版，宿主 pcie2x1l0）。**驱动是 bcmdhd，不是 brcmfmac**：
# vendor 6.1 的 brcmfmac/pcie.c 固件表里没有 BRCM_CC_43752；bcmdhd 路径写死
# /lib/firmware/ap6275p/{fw_bcmdhd.bin,nvram.txt}，与 armbian-firmware 实际文件名
# （fw_bcm43752a2_pcie_ag.bin / nvram_AP6275P.txt）不同，由 roceos-standard.inc
# 建软链补齐；config.txt 由 armbian-firmware 提供。
# 2026-12-25 实机验收完毕（用户确认通过，verified=true）。

ROCEOS_BOARD_LABEL="AIOT-3588IED"
ROCEOS_STUB_MAINTAINER="iNextOS AIOT-3588IED <root@localhost>"
ROCEOS_FINAL_MOUNT="SDCARD"
ROCEOS_USE_OVERLAY_AI="no"
ROCEOS_WIRELESS_KIND="ap6275p"
ROCEOS_STALE_PATHS=""

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="ce42456640391ee250fc934cddf6894455f96f7a6e91ceaac65a9850b9745b16"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__aiot_3588ied_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (AIOT-3588IED)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__aiot_3588ied_roceos() {
	roceos__final_pass
}
