# =============================================================================
# 本文件由 tools/gen-board-csc.py 从 boards/kickpi-k1/board.toml 生成，**请勿手改**。
#   - 手改会被 CI 的 contract-gate 判红（重新生成后 git diff 必须为空）
#   - 板级事实唯一真源：boards/kickpi-k1/board.toml
#   - 公共逻辑唯一实现：common/board-standard.inc（全仓一份，板间不复制）
# =============================================================================
# 板：KICKPI K1（rk3568 / rk35xx）
# 上游适配仓（迁移前）：linyueweia/lyw-kk（2026-12-12 已删库）

BOARD_NAME="KICKPI K1"
BOARD_VENDOR="kickpi"
BOARDFAMILY="rk35xx"
BOARD_MAINTAINER="linyueweia"

BOOTCONFIG="radxa-e25-rk3568_defconfig"
KERNEL_TARGET="vendor"
BOOT_FDT_FILE="rockchip/rk3568-kickpi-k1.dtb"
BOOT_SCENARIO="spl-blobs"
BOOT_SOC="rk3568"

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
BOARD_ETH_ORDER=("fe010000.ethernet" "fe2a0000.ethernet")
BOARD_ETH_ROLES=("wan" "lan")
BOARD_ADMIN_IP="192.168.100.1"
BOARD_ADMIN_NETMASK="255.255.255.0"
BOARD_ADMIN_IFACE="eth1"
BOARD_DEFAULT_IFACE="eth0"
BOARD_BLACKLIST_MODULES=()
# ── DSA 板专用：物理口在交换芯片上，管理地址必须落桥 ─────────────────────────
# 空值（默认）= 传统单口板，行为不变。
# 非空 = 由 common/board-standard.inc ②c 建桥并 enslave 这些从口，
#   管理地址与该桥同源；eth0 是 DSA conduit，绝不能挂 IP（收不到物理口的帧）。
BOARD_LAN_BRIDGE=""
BOARD_LAN_BRIDGE_PORTS=()
BOARD_LAN_DHCP_RANGE=""
BOARD_DTB_PKG="linux-dtb-vendor-rk35xx"
# 管理地址守护（common/board-standard.inc ②b）：默认开。
# roceos 会重写 /etc/network/interfaces 抹掉管理地址，interfaces 只能管开机那一刻。
BOARD_ADMIN_WATCHDOG="yes"
# 管理地址落盘方式：static=构建期写进 interfaces（默认）；delegate=只留 lo，交给 iNextOS。
# DSA 多口板必须 delegate —— 桥名/桥成员只有 iNextOS 自己知道，猜 br-lan 会 ifup 失败。
BOARD_ADMIN_MODE="static"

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
# ---- extras: extras/nm-order.sh （源文件 boards/kickpi-k1/extras/nm-order.sh）----
# KICKPI K1 附加钩子：NetworkManager 排在 iStoreNext LAN 初始化之后
#
# 背景（实机 2026-10-13 取证）：K1 的 eth0=WAN(DHCP)、eth1=LAN(192.168.100.1)。
# NM 若在 istorenext-init-network 之前起来，会给 LAN 口跑 DHCP、
# 把 192.168.100.1 抢掉 ⇒「插网线拿不到该有的地址 / 后台进不去」。
# 本板复位后由 roceos 接管，但首启窗口必须钉住顺序。
function post_family_tweaks__kickpi_k1_nm_order() {
	display_alert "$BOARD" "K1: NetworkManager 排在 LAN 初始化之后（gap G1）" "info"
	mkdir -p "${SDCARD}/etc/systemd/system/NetworkManager.service.d"
	cat > "${SDCARD}/etc/systemd/system/NetworkManager.service.d/10-k1-lan-order.conf" <<- 'EOF'
		[Unit]
		After=istorenext-init-network.service networking.service
	EOF
	grep -q '^After=istorenext-init-network.service networking.service$' \
		"${SDCARD}/etc/systemd/system/NetworkManager.service.d/10-k1-lan-order.conf" ||
		exit_with_error "NM 顺序 drop-in 内容异常"
	return 0
}
