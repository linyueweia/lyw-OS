# =============================================================================
# 本文件由 tools/gen-board-csc.py 从 boards/hinlink-h88k/board.toml 生成，**请勿手改**。
#   - 手改会被 CI 的 contract-gate 判红（重新生成后 git diff 必须为空）
#   - 板级事实唯一真源：boards/hinlink-h88k/board.toml
#   - 公共逻辑唯一实现：common/board-standard.inc（全仓一份，板间不复制）
# =============================================================================
# 板：Hinlink H88K（rk3588 / rockchip-rk3588）
# 上游适配仓（迁移前）：linyueweia/lyw-hh（2026-12-12 已删库）

BOARD_NAME="Hinlink H88K"
BOARD_VENDOR="hinlink"
BOARDFAMILY="rockchip-rk3588"
BOARD_MAINTAINER="lyw"

BOOTCONFIG="rock-5b-rk3588_defconfig"
KERNEL_TARGET="vendor"
BOOT_FDT_FILE="rockchip/rk3588-hinlink-h88k.dtb"
BOOT_SCENARIO="spl-blobs"
BOOT_SOC="rk3588"

# 发行版钉死：框架没有板级默认 RELEASE，漏传会停在交互选择 ——
# 漏一次，本地产物就和 CI 产物不是一个发行版。
declare -g RELEASE="trixie"

FULL_DESKTOP="yes"
BOOT_LOGO="desktop"
BOARD_FIRMWARE_INSTALL=""

# 网络栈：官方标准镜像不带 NetworkManager，用
# ifupdown-ng(networking.service) + istorenext + dnsmasq + roceos。
declare -g NETWORKING_STACK="none"

# 分区表：**统一 msdos（MBR）**，全仓唯一允许值（contract-gate 强制）。
# GPT 的备份头/last_usable_lba/保护 MBR count 按镜像文件大小算，dd 进更大卡后
# 内核严格时拒表 → 只出 mmcblkX、不出 p1/p2 → Waiting for root device。
IMAGE_PARTITION_TABLE="msdos"
BOOTFS_TYPE="fat"

# ── 板级事实：网口身份 ───────────────────────────────────────────────────────
# 顺序即身份：eth0..ethN。PCI 口写 BDF（0003:31:00.0），板载 GMAC 写 <基址>.ethernet。
# 改这里 = 改整机网络身份，必须同时更新 board.toml 并经实机验证。
BOARD_ETH_ORDER=("0004:41:00.0" "0003:31:00.0" "fe1b0000.ethernet")
BOARD_ETH_ROLES=("auto" "auto" "lan")
BOARD_ADMIN_IP="192.168.100.1"
BOARD_ADMIN_NETMASK="255.255.255.0"
BOARD_ADMIN_IFACE="eth2"
BOARD_DEFAULT_IFACE="eth0"
BOARD_BLACKLIST_MODULES=()
BOARD_DTB_PKG="linux-dtb-vendor-rk35xx"
# 管理地址守护（common/board-standard.inc ②b）：默认关（对齐官方口径）。
# 官方 istorenext-init-network 首启写一次 100.1 即自禁用，无常驻补地址守护；
# 仅声明 bridge_name 的 DSA 交换板（当前仅 g68-plus）才允许显式置 yes。
BOARD_ADMIN_WATCHDOG="no"

# ── 无线：登记事实，不参与 eth_order ─────────────────────────────────────────
# wlan0 由驱动（brcmfmac / aic8800 / mt7915e）自建，udev 不改名、interfaces 不配。
# 之所以要显式登记：AI733 实机无线可用，但整合后契约里没有一处提到无线 ——
# "能用的东西在事实源里不存在"会让下一个人以为漏写，也无从写镜像断言。
BOARD_WIRELESS_ENABLED="no"
BOARD_WIRELESS_CHIP="none"
BOARD_WIRELESS_BUS="none"
BOARD_WIRELESS_DRIVER="none"
BOARD_WIRELESS_IFACE="none"
BOARD_WIRELESS_VERIFIED="no"

# 公共层：分区表断言 / 网口身份 / 驱动口径 / hold dtb / smartmontools
source "${BASH_SOURCE[0]%/*}/../common/board-standard.inc"
# ---- extras: extras/audio-naming.sh （源文件 boards/hinlink-h88k/extras/audio-naming.sh）----
# H88K 附加钩子：声卡命名（HDMI0/HDMI1/HDMI-In/DP0/ES8388）
#
# 实机 192.168.10.90 上验证过：默认 udev 把声卡编号成 card0..card4，
# 上层按名字选设备时对不上（HDMI-IN 采集、ES8388 模拟输出）。
# 这里只改 SOUND_DESCRIPTION，不影响驱动与节点。
function post_family_tweaks__hinlink_h88k_naming_audios() {
	display_alert "$BOARD" "H88K: 声卡命名（HDMI0/HDMI1/HDMI-In/DP0/ES8388）" "info"
	mkdir -p "${SDCARD}/etc/udev/rules.d"
	local f="${SDCARD}/etc/udev/rules.d/90-naming-audios.rules"
	: > "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmi0-sound", ENV{SOUND_DESCRIPTION}="HDMI0 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmi1-sound", ENV{SOUND_DESCRIPTION}="HDMI1 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmiin-sound", ENV{SOUND_DESCRIPTION}="HDMI-In Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-dp0-sound", ENV{SOUND_DESCRIPTION}="DP0 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-es8388-sound", ENV{SOUND_DESCRIPTION}="ES8388 Audio"' >> "$f"
	return 0
}

# ---- extras: extras/lcd-fw-initrd.sh （源文件 boards/hinlink-h88k/extras/lcd-fw-initrd.sh）----
# H88K 附加钩子：240x135 SPI LCD 固件打进 initrd（复刻官方 hinlink-h88k.csc）
#
# 来源：官方框架 jjm2473/armbian-easepi @ easepi-v26.02 的 hinlink-h88k 板级配置
# 同名钩子 post_family_tweaks_bsp__hinlink_h88k_bsp_firmware_in_initrd。
# 迁移到 board.toml 时该钩子曾漏挂（audit 发现的真实缺口），这里原样恢复：
#   · 往 bsp-cli 的 /etc/initramfs-tools/hooks/ 装一个 hook；
#   · 把 hinlink-h88k-240x135-lcd.bin 打进 initrd（SPI LCD 首启即需可见）；
#   · 用 add_file_from_stdin_to_bsp_destination 写入并 chmod +x。
# 这是官方行为，不是本仓自造，不需要在偏离登记里当成硬件自定义项。
function post_family_tweaks_bsp__hinlink_h88k_bsp_firmware_in_initrd() {
	display_alert "Adding to bsp-cli" "${BOARD}: firmware in initrd" "info"
	declare file_added_to_bsp_destination # will be filled in by add_file_from_stdin_to_bsp_destination
	add_file_from_stdin_to_bsp_destination "/etc/initramfs-tools/hooks/hinlink-h88k-firmware" <<- 'FIRMWARE_HOOK'
		#!/bin/bash
		[[ "$1" == "prereqs" ]] && exit 0
		. /usr/share/initramfs-tools/hook-functions
		add_firmware "hinlink-h88k-240x135-lcd.bin" # firmware for 240x135 spi lcd
	FIRMWARE_HOOK
	run_host_command_logged chmod -v +x "${file_added_to_bsp_destination}"
}
