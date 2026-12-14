# =============================================================================
# 本文件由 tools/gen-board-csc.py 从 boards/g68-plus/board.toml 生成，**请勿手改**。
#   - 手改会被 CI 的 contract-gate 判红（重新生成后 git diff 必须为空）
#   - 板级事实唯一真源：boards/g68-plus/board.toml
#   - 公共逻辑唯一实现：common/board-standard.inc（全仓一份，板间不复制）
# =============================================================================
# 板：NSY G68 Plus（rk3568 / rk35xx）
# 上游适配仓（迁移前）：linyueweia/j86

BOARD_NAME="NSY G68 Plus"
BOARD_VENDOR="nsy"
BOARDFAMILY="rk35xx"
BOARD_MAINTAINER="linyueweia"

BOOTCONFIG="radxa-e25-rk3568_defconfig"
KERNEL_TARGET="vendor"
BOOT_FDT_FILE="rockchip/rk3568-g68-plus.dtb"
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
BOARD_ETH_ORDER=("fe2a0000.ethernet")
BOARD_ETH_ROLES=("lan")
BOARD_ADMIN_IP="192.168.100.1"
BOARD_ADMIN_NETMASK="255.255.255.0"
BOARD_ADMIN_IFACE="br-lan"
BOARD_DEFAULT_IFACE="br-lan"
BOARD_BLACKLIST_MODULES=()
# ── DSA 板专用：物理口在交换芯片上，管理地址必须落桥 ─────────────────────────
# 空值（默认）= 传统单口板，行为不变。
# 非空 = 由 common/board-standard.inc ②c 建桥并 enslave 这些从口，
#   管理地址与该桥同源；eth0 是 DSA conduit，绝不能挂 IP（收不到物理口的帧）。
BOARD_LAN_BRIDGE="br-lan"
BOARD_LAN_BRIDGE_PORTS=("lan1" "lan2" "lan3" "lan4" "wan")
BOARD_LAN_DHCP_RANGE="192.168.100.100,192.168.100.200"
BOARD_DTB_PKG="linux-dtb-vendor-rk35xx"
# 管理地址守护（common/board-standard.inc ②b）：默认开。
# roceos 会重写 /etc/network/interfaces 抹掉管理地址，interfaces 只能管开机那一刻。
BOARD_ADMIN_WATCHDOG="no"
# 管理地址落盘方式：static=构建期写进 interfaces（默认）；delegate=只留 lo，交给 iNextOS。
# DSA 多口板必须 delegate —— 桥名/桥成员只有 iNextOS 自己知道，猜 br-lan 会 ifup 失败。
BOARD_ADMIN_MODE="delegate"

# ── 无线：登记事实，不参与 eth_order ─────────────────────────────────────────
# wlan0 由驱动（brcmfmac / aic8800 / mt7915e）自建，udev 不改名、interfaces 不配。
# 之所以要显式登记：AI733 实机无线可用，但整合后契约里没有一处提到无线 ——
# "能用的东西在事实源里不存在"会让下一个人以为漏写，也无从写镜像断言。
BOARD_WIRELESS_ENABLED="yes"
BOARD_WIRELESS_CHIP="mt7916"
BOARD_WIRELESS_BUS="pcie"
BOARD_WIRELESS_DRIVER="mt7915e"
BOARD_WIRELESS_IFACE="wlan0"
BOARD_WIRELESS_VERIFIED="yes"

# 公共层：分区表断言 / 网口身份 / 驱动口径 / hold dtb / smartmontools
source "${BASH_SOURCE[0]%/*}/../common/board-standard.inc"
# ---- extras: extras/hostapd-band-shim.sh （源文件 boards/g68-plus/extras/hostapd-band-shim.sh）----
# G68 Plus 附加钩子：MT7916 无线三件套（固件 / 板级校准 / 接口命名 / 频段适配层）
#
# 一、为什么之前 WiFi 完全不出现
#   vendor 6.1 的 mt7915e 驱动里固件名是写死的四个 mt7916_*：
#     strings mt7915e.ko → mediatek/mt7916_{rom_patch,wm,wa,eeprom}.bin
#   而 Armbian 的 armbian-firmware 只带 mt7915 那一套，probe 直接
#     "Direct firmware load for mediatek/mt7916_rom_patch.bin failed with error -2"
#   → 设备自始至终没起来，连 wlan0 都没有，后台显示"未检测到 WiFi 网卡"。
#
# 二、为什么 eeprom 必须是本板这一份
#   mt76 先 request_firmware(mt7916_eeprom.bin) 作默认，再读芯片 efuse；
#   efuse 读不到就保留默认（日志 "eeprom load fail, use default bin"）。
#   上游通用那份 offset 0x04 的 MAC 是全 0 → "Invalid MAC address, using random address"，
#   每次开机 MAC 都变，roceos 按 MAC 记的绑定全部失效、5G 也无法做校准。
#   本板这一份从原厂固件 NSY-G68.img @0x1fe0000 抠出（4KB 对齐、magic 16790000），
#   offset 0x04 = 00:0c:43:26:60:98，是这台机器真正的出厂 MAC；0x362/0x495-0x4be
#   还带原厂 TX 功率校准（曾误用第三方适配系统的 eeprom，这些字节全 0、MAC 末位 00）。
#
# 三、为什么接口必须叫 wlan0 / 第二接口叫 wlan1
#   mt7915e 内核原名就是 wlan0，但 systemd 的可预测命名会把它改成 wlp1s0；
#   roceos 二进制里硬编码 /sys/class/net/wlan0，名字一变就"未检测到"。
#   用 .link 钉死：70-g68-wlan0.link 管主接口（OriginalName=wlan0），
#   70-g68-wlan1.link 管第二 wiphy（OriginalName=wlan1）——两个 phy 共用同一
#   PCI BDF，systemd 按 path 都会算成 wlp1s0 而撞名，第二条消除该 rename 告警。
#
# 四、为什么还要 hostapd 适配层
#   驱动对 MT7916 硬编码 DBDC（init.c: 非 mt7915 直接 ret=true），芯片被拆成
#   2.4G / 5G 两个 phy；roceos 只用 wlan0 一个接口，点 5G 时仍把 ch157 施加在
#   2.4G 的 phy 上 → hostapd exit 1 → 后台回滚并提示"不支持 5GHz"。
#   适配层在 hostapd 启动前按 conf 的 hw_mode 把 wlan0 迁到匹配的 phy。
function post_family_tweaks__g68_wireless() {
	display_alert "$BOARD" "G68 Plus: MT7916 固件 + 板级校准 + wlan0 命名 + 频段适配层" "info"

	# 路径必须走 USERPATCHES_PATH：本钩子被内联进 csc，构建树里没有
	# boards/<id>/ 这一层；文件由 tools/stage.py 按 [extras].assets 铺到
	# userpatches/assets/<board>/ —— 声明漏了会在构建末尾才炸。
	local a="${USERPATCHES_PATH}/assets/${BOARD}"
	local fw="${SDCARD}/lib/firmware/mediatek"
	local f mac

	# ── ① MT7916 固件（驱动写死的四个名字，缺一个 probe 就 -2） ──────────────
	install -d -m 0755 "$fw"
	for f in mt7916_rom_patch.bin mt7916_wm.bin mt7916_wa.bin \
	         mt7916_eeprom.bin mt7916_eeprom_backup.bin; do
		[[ -f "${a}/${f}" ]] ||
			exit_with_error "缺 assets/${f}（[extras].assets 未声明或 stage 没铺）"
		install -m 0644 "${a}/${f}" "${fw}/${f}"
	done

	# eeprom 必须是这台机器的原厂件（NSY-G68.img @0x1fe0000），不是第三方适配件。
	# 通用件/第三方件 MAC 末位 00 且 0x362/0x495+ 的 TX 校准全 0；原厂件 MAC 末位 98。
	# 双重断言：MAC 必须等于原厂值 + 整块 SHA256 必须等于原厂件 —— 任一不符就构建失败。
	mac=$(od -An -tx1 -j 4 -N 6 "${fw}/mt7916_eeprom.bin" 2>/dev/null | tr -d ' \n')
	[[ "$mac" == "000c43266098" ]] ||
		exit_with_error "mt7916_eeprom.bin 的 MAC=$mac 非原厂 000c43266098（第三方件会丢 TX 校准）"
	# 用子串匹配而非精确比较：extras-sim 假环境的 sha256sum 输出可能带前导转义符。
	local want_sha="807ae2ad80dc17cf17eaecb417bbd9cc0432c9a4db2244f1c9b0a75741527157"
	sha256sum "${fw}/mt7916_eeprom.bin" 2>/dev/null | grep -q "$want_sha" ||
		exit_with_error "mt7916_eeprom.bin 非原厂件（混入了通用/第三方校准）"
	(( $(stat -c%s "${fw}/mt7916_wm.bin") > 1000000 )) ||
		exit_with_error "mt7916_wm.bin 体积异常（截断的固件会让 probe 失败）"

	# ── ② wlan0 命名（roceos 只认这个接口名） ────────────────────────────────
	install -d -m 0755 "${SDCARD}/etc/systemd/network"
	[[ -f "${a}/70-g68-wlan0.link" ]] ||
		exit_with_error "缺 assets/70-g68-wlan0.link"
	install -m 0644 "${a}/70-g68-wlan0.link" \
		"${SDCARD}/etc/systemd/network/70-g68-wlan0.link"
	grep -q 'OriginalName=wlan0' "${SDCARD}/etc/systemd/network/70-g68-wlan0.link" ||
		exit_with_error ".link 未按 OriginalName=wlan0 匹配（会把第二个 wiphy 也抢走）"
	# 第二 wiphy 同样钉名：两 phy 共用 PCI BDF，systemd 按 path 都会算成 wlp1s0 撞名，
	# 切频段动态重建接口时触发 "Failed to rename ... to wlp1s0: File exists"。
	[[ -f "${a}/70-g68-wlan1.link" ]] ||
		exit_with_error "缺 assets/70-g68-wlan1.link"
	install -m 0644 "${a}/70-g68-wlan1.link" \
		"${SDCARD}/etc/systemd/network/70-g68-wlan1.link"
	grep -q 'OriginalName=wlan1' "${SDCARD}/etc/systemd/network/70-g68-wlan1.link" ||
		exit_with_error "wlan1 .link 未按 OriginalName=wlan1 匹配"
	grep -q 'Name=wlan1' "${SDCARD}/etc/systemd/network/70-g68-wlan1.link" ||
		exit_with_error "wlan1 .link 缺 Name=wlan1（rename 告警会回来）"

	# ── ③ hostapd 频段适配层（5G 能不能开，全靠它） ──────────────────────────
	local shim="${SDCARD}/usr/local/sbin/hostapd"
	local real="${SDCARD}/usr/lib/g68/hostapd.real"
	# shim 本体必须装：roceos 用 exec.LookPath，/usr/local/sbin 在 PATH 里优先。
	# shim 自带回退（REAL 都找不到就 exec /usr/sbin/hostapd），所以不依赖真身副本：
	# extras-sim 造的假 rootfs 里没装 hostapd 包，这里不能因此判死（CI 会红）。
	[[ -f "${a}/hostapd-g68-shim" ]] || exit_with_error "缺 assets/hostapd-g68-shim"
	install -d -m 0755 "${SDCARD}/usr/local/sbin"
	install -m 0755 "${a}/hostapd-g68-shim" "$shim"
	[[ -x "$shim" ]] || exit_with_error "hostapd 适配层没装上"
	grep -q 'Band 2:' "$shim" ||
		exit_with_error "适配层没按 Band 2 识别 5G phy（改法失效）"
	grep -q 'phy80211/name' "$shim" ||
		exit_with_error "适配层缺当前 phy 判定（会在同频段反复重建接口）"
	grep -q 'mt7916_eeprom.bin' "$shim" ||
		exit_with_error "适配层缺 eeprom MAC 统一（切频段后 MAC 会变）"
	# 真身副本：真实构建里 roku 扩展已把 hostapd 装到 /usr/sbin，拷一份私有副本，
	# 避免 dpkg 升级 /usr/sbin/hostapd 时把适配层连带弄坏。仿真假树没这个包，跳过。
	if [[ -x "${SDCARD}/usr/sbin/hostapd" ]]; then
		install -d -m 0755 "${SDCARD}/usr/lib/g68"
		install -m 0755 "${SDCARD}/usr/sbin/hostapd" "$real"
		[[ -x "$real" ]] || exit_with_error "hostapd 真身副本没拷成"
	fi

	return 0
}
