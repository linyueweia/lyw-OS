# =============================================================================
# 本文件由 tools/gen-board-csc.py 从 boards/ai-733/board.toml 生成，**请勿手改**。
#   - 手改会被 CI 的 contract-gate 判红（重新生成后 git diff 必须为空）
#   - 板级事实唯一真源：boards/ai-733/board.toml
#   - 公共逻辑唯一实现：common/board-standard.inc（全仓一份，板间不复制）
# =============================================================================
# 板：AI733（rk3588 / rockchip-rk3588）
# 上游适配仓（迁移前）：linyueweia/ai-ii（2026-12-12 已删库）

BOARD_NAME="AI733"
BOARD_VENDOR="ai733"
BOARDFAMILY="rockchip-rk3588"
BOARD_MAINTAINER="linyueweia"

BOOTCONFIG="rk3588-generic_defconfig"
KERNEL_TARGET="vendor"
BOOT_FDT_FILE="rockchip/rk3588-ai-733.dtb"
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
BOARD_ETH_ORDER=("0003:31:00.0" "0002:21:00.0")
BOARD_ETH_ROLES=("lan" "auto")
BOARD_ADMIN_IP="192.168.100.1"
BOARD_ADMIN_NETMASK="255.255.255.0"
BOARD_ADMIN_IFACE="eth0"
BOARD_DEFAULT_IFACE="eth0"
BOARD_BLACKLIST_MODULES=("r8168")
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
BOARD_WIRELESS_ENABLED="yes"
BOARD_WIRELESS_CHIP="ap6398s"
BOARD_WIRELESS_BUS="sdio"
BOARD_WIRELESS_DRIVER="brcmfmac"
BOARD_WIRELESS_IFACE="wlan0"
BOARD_WIRELESS_VERIFIED="yes"

# 公共层：分区表断言 / 网口身份 / 驱动口径 / hold dtb / smartmontools
source "${BASH_SOURCE[0]%/*}/../common/board-standard.inc"
# ---- extras: extras/mcu-poweroff.sh （源文件 boards/ai-733/extras/mcu-poweroff.sh）----
# AI733 附加钩子：装 MCU 断电 hook（点关机 → 真正断 12V）
#
# 实机现象（2026-12-12 业主反馈）：iNextOS 里点「关机」，SoC 掉电后整机又自己上电。
#
# 机制：本板 12V 总轨由板载 MCU（innohi mcu_s105，i2c4@0x40）掌权，不是 RK806 说了算。
#   内核 poweroff 只写 PMIC 的 DEVICE_OFF（SoC 掉电）；MCU 没收到「正常关机」帧，
#   把这次掉电判成异常 → 重新拉电。vendor 6.1 内核没有 innohi 驱动，
#   DTS 里写 mcu,system-power-controller / wdt_* 都不会有人消费。
#   正解 = systemd 关机末段由用户态发 i2c 断电帧（帧格式取自 Armbian 侧实证：
#   `i2ctransfer -y 4 w7@0x40 01 00 00 00 ff 00 00`）。
#
# 依赖：CONFIG_I2C_CHARDEV=y（/dev/i2c-4）+ i2c4 引脚复用为 m3（GPIO1_A2/A3，
#       见 boards/ai-733/dts 的 &i2c4 —— 用 dtsi 默认的 m0 会通不到 MCU）。
function post_family_tweaks__ai_733_mcu_poweroff() {
	display_alert "$BOARD" "AI733: 安装 MCU 断电 hook（否则关机后自动重启）" "info"
	# 路径必须走 USERPATCHES_PATH：本钩子被内联进 csc，构建树里没有
	# boards/<id>/ 这一层。文件由 tools/stage.py 按 [extras].assets 铺到
	# userpatches/assets/<board>/ —— 声明漏了会在构建末尾才炸。
	local src="${USERPATCHES_PATH}/assets/${BOARD}/ai733-mcu-poweroff"
	local dst="${SDCARD}/usr/lib/systemd/system-shutdown/ai733-mcu-poweroff"

	if [[ ! -f "$src" ]]; then
		exit_with_error "缺 ${src}（[extras].assets 未声明或 stage 没铺）"
	fi
	install -d -m 0755 "${SDCARD}/usr/lib/systemd/system-shutdown"
	install -m 0755 "$src" "$dst"

	# 构建期回读断言：在位 / 可执行 / 含厂商实证帧 / reboot 必须 return
	[[ -x "$dst" ]] || exit_with_error "MCU 断电 hook 未安装或不可执行：$dst"
	head -1 "$dst" | grep -q "^#!/usr/bin/python3" ||
		exit_with_error "MCU 断电 hook shebang 异常（rootfs 里必须自带 python3）"
	grep -q "0x01, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00" "$dst" ||
		exit_with_error "MCU 断电帧与厂商实证不符（应为 01 00 00 00 ff 00 00）"
	grep -q 'action not in ("poweroff", "halt")' "$dst" ||
		exit_with_error "MCU hook 未排除 reboot/kexec（会把重启变成断电）"
	return 0
}
