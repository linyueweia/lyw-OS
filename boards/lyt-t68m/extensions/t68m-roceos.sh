#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# T68M 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/lyt-t68m/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# 无线 = AIC8800（SDIO，宿主 mmc@fe000000）。驱动 =m，固件 /lib/firmware/aic8800
# 由载荷自带、本扩展原样铺进镜像。
# stale_paths 是**不得回流**的用户态网卡修补件清单：它们曾用来补 GMAC 时序、
# 关 EEE、hold PHY，后来证明全该由设备树表达。留着会与 DTS 抢同一件事，
# 表现为「改了 DTS 没效果」—— 这是本板踩过的坑，现在由构建期断言守住。

ROCEOS_BOARD_LABEL="T68M"
ROCEOS_STUB_MAINTAINER="iNextOS LYT T68M <root@localhost>"
ROCEOS_FINAL_MOUNT="SDCARD"
ROCEOS_USE_OVERLAY_AI="no"
ROCEOS_WIRELESS_KIND="aic8800"
ROCEOS_STALE_PATHS="usr/local/sbin/t68m-gmac-delay usr/local/sbin/t68m-eee-off etc/systemd/system/t68m-gmac-delay.service etc/systemd/system/eth-eee-off.service etc/systemd/system/gmac-phy-hold.service etc/modprobe.d/r8125-eee.conf"

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="d71e5e6534ebeb8915ef86a8e468554ebeab410259c44c61c5db0a203ccc24ba"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__t68m_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (T68M)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__t68m_roceos() {
	roceos__final_pass
}
