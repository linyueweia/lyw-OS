# common/board-standard.inc —— iNextOS 板级适配标准公共层（唯一一份）
#
# 设计要点：
#   1. 板级事实只写在 boards/<id>/board.toml，csc 由 tools/gen-board-csc.py 生成；
#   2. 所有板共用本文件的钩子实现，板与板之间**不允许**复制这段逻辑；
#   3. 钩子函数名统一前缀 post_family_tweaks__std_，Armbian 框架按前缀遍历调用；
#   4. 任何一条不满足都 exit_with_error —— 宁可构建失败，不出「绿但不可用」的镜像。
#
# 被 csc 依赖的变量（由生成器写入 csc 顶部，勿在本文件重复定义）：
#   BOARD_ETH_ORDER[]        口序（顺序即身份 eth0..ethN）
#   BOARD_ETH_ROLES[]        角色（lan / wan / auto，与口序一一对应）
#   BOARD_ADMIN_IP           管理地址（默认 192.168.100.1）
#   BOARD_ADMIN_NETMASK
#   BOARD_ADMIN_IFACE        管理地址落哪个口
#   BOARD_DEFAULT_IFACE
#   BOARD_BLACKLIST_MODULES[] 需要 install /bin/false 的模块（可空）
#   BOARD_DTB_PKG            dtb 包名（用于 hold）

STD_DTB_PKG="${BOARD_DTB_PKG:-linux-dtb-vendor-rk35xx}"

# ── ① 分区表铁律 ────────────────────────────────────────────────────────────
# 全仓统一 msdos（MBR）：GPT 的备份头/last_usable_lba/保护 MBR count 按**镜像文件
# 大小**算，dd 进更大的卡后三者指向镜像末尾而不是卡末尾 —— U-Boot 宽容仍能引导
# （"能引导"不是判据），内核严格时直接拒表 → 只出 mmcblkX 不出 p1/p2 →
# "Waiting for root device"。MBR 没有这三个字段，任何容量的卡免修补。
# 这条以「构建期断言」形式存在，防止有人在上游把 gpt 改回来。
function post_family_tweaks__std_partition_guard() {
	if [[ "${IMAGE_PARTITION_TABLE}" != "msdos" ]]; then
		exit_with_error "分区表必须统一为 msdos（MBR），当前=${IMAGE_PARTITION_TABLE}；"\
"GPT 会在 dd 到更大介质时因备份头错位被内核拒表（见 common/board-standard.inc 头注释）"
	fi
	if [[ "${BOOTFS_TYPE}" != "fat" ]]; then
		exit_with_error "BOOTFS_TYPE 必须为 fat（U-Boot 只认 FAT 引导分区），当前=${BOOTFS_TYPE}"
	fi
	return 0
}

# ── ② 网口身份：一份事实 → 四个文件 ─────────────────────────────────────────
# /etc/eth_order         istorenext-init-network 用它决定「哪些口、什么顺序」
# 70-persistent-net.rules  udev 按设备路径/BDF 改名 eth0..ethN
# /root/.default-network   默认口（istorenext 首启找 LAN 的依据）
# /etc/network/interfaces  兜底：即使 istorenext/roceos 都没跑，后台 IP 也必须可访问
#
# 事实链（实机定案）：接口名不对 → istorenext 找不到口 → 它 disable 自己 →
# 地址从未落地 → 「网卡灯亮、192.168.100.1 永远进不去」。所以四个文件必须同源。
function post_family_tweaks__std_network() {
	local order_csv iface dev i rule_file
	display_alert "$BOARD" "标准网口身份：eth_order + udev + default-network + interfaces" "info"

	if [[ ${#BOARD_ETH_ORDER[@]} -eq 0 ]]; then
		exit_with_error "BOARD_ETH_ORDER 为空：每块板必须声明口序（否则镜像无网络身份）"
	fi
	if [[ ${#BOARD_ETH_ROLES[@]} -ne ${#BOARD_ETH_ORDER[@]} ]]; then
		exit_with_error "BOARD_ETH_ROLES 与 BOARD_ETH_ORDER 长度不一致"
	fi

	order_csv="$(IFS=,; echo "${BOARD_ETH_ORDER[*]}")"

	mkdir -p "${SDCARD}/etc/udev/rules.d" "${SDCARD}/etc/network" "${SDCARD}/root"
	rule_file="${SDCARD}/etc/udev/rules.d/70-persistent-net.rules"

	# 旧规则一律清除：历史仓里出现过指向不存在节点（fe1b0000.ethernet）的死规则，
	# 表现为「改名不生效、但没人报错」，是最难查的一类故障。
	rm -f "$rule_file"
	i=0
	for dev in "${BOARD_ETH_ORDER[@]}"; do
		printf 'SUBSYSTEM=="net", ACTION=="add", KERNELS=="%s", NAME:="eth%d"\n' \
			"$dev" "$i" >> "$rule_file"
		i=$((i + 1))
	done

	printf '%s\n' "$order_csv" > "${SDCARD}/etc/eth_order"
	echo "DEFAULT_INTERFACE=${BOARD_DEFAULT_IFACE}" > "${SDCARD}/root/.default-network"

	cat > "${SDCARD}/etc/network/interfaces" <<- EOF
		auto lo
		iface lo inet loopback
		auto ${BOARD_ADMIN_IFACE}
		iface ${BOARD_ADMIN_IFACE} inet static
		    address ${BOARD_ADMIN_IP}
		    netmask ${BOARD_ADMIN_NETMASK}
	EOF

	# 构建期回读断言：写进去的东西必须真的在里面（防 heredoc/变量为空等静默失败）
	grep -qx "$order_csv" "${SDCARD}/etc/eth_order" ||
		exit_with_error "eth_order 回读不一致：$(cat "${SDCARD}/etc/eth_order")"
	grep -q "KERNELS==\"${BOARD_ETH_ORDER[0]}\", NAME:=\"eth0\"" "$rule_file" ||
		exit_with_error "udev 规则缺 eth0（${BOARD_ETH_ORDER[0]}）"
	grep -q "^address ${BOARD_ADMIN_IP}$" "${SDCARD}/etc/network/interfaces" ||
		exit_with_error "interfaces 未写入管理地址 ${BOARD_ADMIN_IP}"
	for dev in "${BOARD_ETH_ORDER[@]}"; do
		[[ "$dev" == *".ethernet" || "$dev" =~ ^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9]$ ]] ||
			exit_with_error "口序元素既不是 <基址>.ethernet 也不是 PCI BDF：$dev"
	done
	return 0
}

# ── ③ 网卡驱动口径 ──────────────────────────────────────────────────────────
# r8168 私有驱动读不到 EEPROM MAC（Invalid ether addr 00:00:00:00:00:00 → 随机地址），
# 每次重启 MAC 都变 ⇒ roceos 按 MAC 认口 ⇒ 每次重启重建口身份 ⇒「越来越乱」。
# 统一口径：这类板一律走内核 r8169（ethtool -P 有稳定 permanent address）。
function post_family_tweaks__std_nic_driver() {
	local m
	[[ ${#BOARD_BLACKLIST_MODULES[@]} -eq 0 ]] && return 0
	display_alert "$BOARD" "网卡驱动口径：禁用 ${BOARD_BLACKLIST_MODULES[*]}" "info"
	mkdir -p "${SDCARD}/etc/modprobe.d"
	for m in "${BOARD_BLACKLIST_MODULES[@]}"; do
		echo "install ${m} /bin/false" >> "${SDCARD}/etc/modprobe.d/board-nic.conf"
	done
	return 0
}

# ── ④ dtb 包 hold ───────────────────────────────────────────────────────────
# armbian-upgrade 会把发行版 dtb 包升成上游版本，覆盖掉板级 dtb ⇒ 刷机后"以前好的"变坏。
function post_family_tweaks__std_hold_dtb() {
	display_alert "$BOARD" "hold ${STD_DTB_PKG}（禁止升级覆盖板级 dtb）" "info"
	chroot_sdcard apt-mark hold "${STD_DTB_PKG}" || true
	return 0
}

# ── ⑤ smartmontools：包在、不启用 ───────────────────────────────────────────
# 官方发布件口径：包存在但 multi-user.target.wants 里没有启用链接。
# Debian trixie preset 会在构建期自动 enable，eMMC 不支持 SMART → smartd 退出码 17
# ⇒ systemctl --failed 长期挂红。修法＝只删链接、保留包（官方也发行该包）。
function post_family_tweaks__std_disable_smartmontools() {
	display_alert "$BOARD" "smartmontools 与官方口径对齐（包在、不启用）" "info"
	rm -f "${SDCARD}/etc/systemd/system/multi-user.target.wants/smartmontools.service"
	rm -f "${SDCARD}/etc/systemd/system/smartd.service"
	if [[ -e "${SDCARD}/etc/systemd/system/multi-user.target.wants/smartmontools.service" ]]; then
		exit_with_error "smartmontools 启用链接仍存在（官方：包在、不启用）"
	fi
	if ! grep -q "^Package: smartmontools$" "${SDCARD}/var/lib/dpkg/status" 2>/dev/null; then
		exit_with_error "smartmontools 包缺失；官方镜像发行该包，只允许禁用、不允许卸载"
	fi
	return 0
}
