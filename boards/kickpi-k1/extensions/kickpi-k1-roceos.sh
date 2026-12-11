#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# KICKPI K1 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/kickpi-k1/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# 本板无无线（Seekwave SWT6621S 的驱动/固件/DT 支持已于 2026-10-14 移除），
# 所以无线固件段为空；这不是遗漏，[wireless].enabled=false 已登记事实。
# 两个千兆口靠自建 Maxio MAE0621A PHY 驱动，属于内核补丁（kernel_patches），
# 不归本扩展管。

ROCEOS_BOARD_LABEL="KICKPI K1"
ROCEOS_STUB_MAINTAINER="iNextOS KICKPI K1 <root@localhost>"
ROCEOS_FINAL_MOUNT="SDCARD"
ROCEOS_USE_OVERLAY_AI="no"
ROCEOS_WIRELESS_KIND="none"
ROCEOS_STALE_PATHS=""

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="d71e5e6534ebeb8915ef86a8e468554ebeab410259c44c61c5db0a203ccc24ba"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__kickpi_k1_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (KICKPI K1)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__kickpi_k1_roceos() {
	roceos__final_pass
}
