#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# Hinlink H88K 板级扩展：装入 roceos 网页后台
#
# **本文件由 tools/genboard.py 从 boards/hinlink-h88k/board.toml 生成，请勿手改。**
#   手改会被 contract-gate 判红（重新生成后 git diff 必须为空）。
#   装机逻辑的唯一实现是 common/roceos-standard.inc —— 6 块板共用一份；
#   本文件只声明板级事实（板名 / 无线固件种类 / 不得存在的旧件）。
#
# 为什么用 post_post_debootstrap_tweaks：官方 istorenext 扩展就是在这一阶段启用服务。
# 在 customize-image.sh 阶段用 ln -sf 建的 multi-user.target.wants 链接，
# 钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
# ══════════════════════════════════════════════════════════════════════════════
# roceos-ai 用 overlay 里的官方新版（server.py 带 sys.exit(3) 语义、service 无
# Wants=roceos.service）。旧版后果：无模型时每 5 秒崩溃重启（实机 NRestarts=206）、
# OTA 期间旧后端被提前拉起导致升级假成功。
# 晚钩子用 MOUNT（本板框架阶段里 rootfs 挂载点在 MOUNT），公共层会先验证它
# 确实是 rootfs 再动手 —— 拿错挂载点会把 ln 建到宿主机上，产出假绿。

ROCEOS_BOARD_LABEL="Hinlink H88K"
ROCEOS_STUB_MAINTAINER="iNextOS Hinlink H88K <root@localhost>"
ROCEOS_FINAL_MOUNT="MOUNT"
ROCEOS_USE_OVERLAY_AI="yes"
ROCEOS_WIRELESS_KIND="none"
ROCEOS_STALE_PATHS=""

# 载荷指纹：唯一真源是仓根 official-roceos.txt（contract-gate 双向断言同值）。
ROCEOS_PAYLOAD_SHA256="b01b2fc39320a658e664b0bcca8fb78e3a701f14599a26827f0b9eb5b030af53"

source "${BASH_SOURCE[0]%/*}/../config/common/roceos-standard.inc"

function post_post_debootstrap_tweaks__lyw_hh_roceos() {
	roceos__install
	roceos__assert
	display_alert "roceos web UI installed and enabled (Hinlink H88K)" "$EXTENSION" "info"
	return 0
}

# 框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，把 ttyFIQ0 的 getty
# 重新拉起；在 rootfs 仍挂载、框架收尾之后的 pre_umount_final_image 再屏蔽一次。
function pre_umount_final_image__lyw_hh_roceos() {
	roceos__final_pass
}
