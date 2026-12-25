# =============================================================================
# 本文件由 tools/gen-board-csc.py 从 boards/aiot-3588ied/board.toml 生成，**请勿手改**。
#   - 手改会被 CI 的 contract-gate 判红（重新生成后 git diff 必须为空）
#   - 板级事实唯一真源：boards/aiot-3588ied/board.toml
#   - 公共逻辑唯一实现：common/board-standard.inc（全仓一份，板间不复制）
# =============================================================================
# 板：视美泰 AIoT-3588IED（RK3588J）（rk3588 / rockchip-rk3588）
# 上游适配仓（迁移前）：linyueweia/lyw-fn

BOARD_NAME="视美泰 AIoT-3588IED（RK3588J）"
BOARD_VENDOR="smdt"
BOARDFAMILY="rockchip-rk3588"
BOARD_MAINTAINER="linyueweia"

BOOTCONFIG="rk3588-generic_defconfig"
KERNEL_TARGET="vendor"
BOOT_FDT_FILE="rockchip/rk3588-aiot-3588ied.dtb"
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
BOARD_ETH_ORDER=("fe1c0000.ethernet" "0004:41:00.0")
BOARD_ETH_ROLES=("lan" "auto")
BOARD_ADMIN_IP="192.168.100.1"
BOARD_ADMIN_NETMASK="255.255.255.0"
BOARD_ADMIN_IFACE="eth0"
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
BOARD_WIRELESS_ENABLED="yes"
BOARD_WIRELESS_CHIP="ap6275p"
BOARD_WIRELESS_BUS="pcie"
BOARD_WIRELESS_DRIVER="bcmdhd"
BOARD_WIRELESS_IFACE="wlan0"
BOARD_WIRELESS_VERIFIED="yes"

# 公共层：分区表断言 / 网口身份 / 驱动口径 / hold dtb / smartmontools
source "${BASH_SOURCE[0]%/*}/../common/board-standard.inc"
# ---- extras: extras/board-services.sh （源文件 boards/aiot-3588ied/extras/board-services.sh）----
# AIoT-3588IED 板级附加钩子：SMDT MCU 看门狗喂狗 + 有线口稳定 MAC
#
# 为什么必须有（硬件事实来自原厂 5.10 DTB 与旧 lyw-fn 适配记录，尚未上板复验，
# 已按 pending-verify 在 official-deviations.toml 登记）：
#   · 原厂 i2c6 上有 mcu@62（smdtmcu,STM8S00K3）：板载 SMDT MCU 承担看门狗；
#     vendor 6.1 没有该驱动，必须由用户态每 10s 发喂狗帧，否则 MCU 超时会复位整机。
#   · 两个有线口（GMAC1 + YT6801）主线读不到 MCU 里的出厂 MAC，会每次启动随机；
#     roceos 按 MAC 认口 → 每次重启重建口身份。按 serial-number + 设备路径派生
#     稳定的 02: 本地管理 MAC（按设备路径而非 ethN，枚举换序也不会漂）。
#
# 路径必须走 USERPATCHES_PATH：本钩子被内联进 csc，构建树里没有 boards/<id>/ 这一层；
# 静态件由 stage.py 按 [extras].assets 铺到 userpatches/assets/<board>/。
function post_family_tweaks__aiot_3588ied_board_services() {
	display_alert "$BOARD" "AIOT-3588IED: SMDT 喂狗 + 有线口稳定 MAC 服务" "info"
	local a="${USERPATCHES_PATH}/assets/${BOARD}"
	local src dst

	install -d -m 0755 "${SDCARD}/usr/local/bin" "${SDCARD}/usr/local/sbin" \
		"${SDCARD}/etc/systemd/system"

	# ── ① SMDT MCU 看门狗喂狗（i2c-6 0x62）────────────────────────────────
	src="${a}/smdt_wdt"
	dst="${SDCARD}/usr/local/bin/smdt_wdt"
	[[ -f "$src" ]] || exit_with_error "缺 ${src}（[extras].assets 未声明或 stage 没铺）"
	install -m 0755 "$src" "$dst"
	[[ -x "$dst" ]] || exit_with_error "smdt_wdt 未安装或不可执行：$dst"
	# ELF magic 校验：必须是 aarch64 可执行本体，不是 LFS 指针/文本占位
	[[ "$(od -An -tx1 -N4 "$dst" | tr -d ' \n')" == "7f454c46" ]] ||
		exit_with_error "smdt_wdt 不是 ELF 可执行文件：$dst"

	src="${a}/smdt-wdt.service"
	dst="${SDCARD}/etc/systemd/system/smdt-wdt.service"
	[[ -f "$src" ]] || exit_with_error "缺 ${src}"
	install -m 0644 "$src" "$dst"
	grep -q '^ExecStart=/usr/local/bin/smdt_wdt' "$dst" ||
		exit_with_error "smdt-wdt.service ExecStart 与安装路径不一致"

	# ── ② 有线口稳定 MAC（GMAC1 + YT6801）────────────────────────────────
	src="${a}/aiot-3588ied-set-mac.sh"
	dst="${SDCARD}/usr/local/sbin/aiot-3588ied-set-mac.sh"
	[[ -f "$src" ]] || exit_with_error "缺 ${src}"
	install -m 0755 "$src" "$dst"
	sh -n "$dst" || exit_with_error "aiot-3588ied-set-mac.sh 有 shell 语法错误"

	src="${a}/aiot-3588ied-fix-macs.service"
	dst="${SDCARD}/etc/systemd/system/aiot-3588ied-fix-macs.service"
	[[ -f "$src" ]] || exit_with_error "缺 ${src}"
	install -m 0644 "$src" "$dst"
	grep -q '^ExecStart=/usr/local/sbin/aiot-3588ied-set-mac.sh' "$dst" ||
		exit_with_error "fix-macs.service ExecStart 与安装路径不一致"

	# ── ③ 启用两个服务（构建容器里 systemctl enable 不落实，直接建链接）──
	mkdir -p "${SDCARD}/etc/systemd/system/multi-user.target.wants"
	ln -sf /etc/systemd/system/smdt-wdt.service \
		"${SDCARD}/etc/systemd/system/multi-user.target.wants/smdt-wdt.service"
	ln -sf /etc/systemd/system/aiot-3588ied-fix-macs.service \
		"${SDCARD}/etc/systemd/system/multi-user.target.wants/aiot-3588ied-fix-macs.service"
	[[ -L "${SDCARD}/etc/systemd/system/multi-user.target.wants/smdt-wdt.service" ]] ||
		exit_with_error "smdt-wdt.service 未启用（wants 链接缺失）"
	[[ -L "${SDCARD}/etc/systemd/system/multi-user.target.wants/aiot-3588ied-fix-macs.service" ]] ||
		exit_with_error "aiot-3588ied-fix-macs.service 未启用（wants 链接缺失）"
	return 0
}
