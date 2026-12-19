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
# /etc/network/interfaces  非桥板只写 lo 骨架（static 100.1 由官方脚本首启落盘）；
#                          DSA 桥板例外，保留桥定义（官方脚本会整文件覆盖抹掉桥）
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

	if [[ -n "${BOARD_BRIDGE_NAME:-}" ]]; then
		# DSA 交换板（坑库 02.5）：全仓唯一例外（当前仅 g68-plus，用户指定不动）。
		# 官方 init-network 脚本首启会覆盖 interfaces 并抹掉 bridge-ports → 建不出桥 →
		# 面板口全 DOWN、100.1 永不落地。所以桥板必须构建期给桥定义 + 配套 watchdog 自愈。
		# 管理口是包含全部面板从口的桥，地址必须加在桥上（加在成员口会被桥吞掉）。
		# 未声明桥的板（五板）走下面的 lo-only 路径，static 100.1 交给官方脚本首启写。
		local bridge_ports_str
		bridge_ports_str="$(IFS=' '; echo "${BOARD_BRIDGE_PORTS[*]}")"
		cat > "${SDCARD}/etc/network/interfaces" <<- EOF
			auto lo
			iface lo inet loopback
			auto ${BOARD_BRIDGE_NAME}
			iface ${BOARD_BRIDGE_NAME} inet static
			    address ${BOARD_ADMIN_IP}
			    netmask ${BOARD_ADMIN_NETMASK}
			    bridge-ports ${bridge_ports_str}
			    bridge-stp off
			    bridge-fd 0
		EOF
	else
		# 非桥板：完全对齐官方 armbian-easepi —— 构建期不写 static 100.1。
		# 官方 istorenext-init-network.service（Before=networking.service，框架强制 enable）
		# 首启读 /root/.default-network 把 100.1 写到 default 口，写后自禁用并删 .default-network。
		# 这里只留 lo 骨架，保证 ifupdown 有合法输入；管理地址完全由官方脚本首启落盘。
		cat > "${SDCARD}/etc/network/interfaces" <<- EOF
			auto lo
			iface lo inet loopback
		EOF
	fi

	# 构建期回读断言：写进去的东西必须真的在里面（防 heredoc/变量为空等静默失败）
	grep -qx "$order_csv" "${SDCARD}/etc/eth_order" ||
		exit_with_error "eth_order 回读不一致：$(cat "${SDCARD}/etc/eth_order")"
	grep -q "KERNELS==\"${BOARD_ETH_ORDER[0]}\", NAME:=\"eth0\"" "$rule_file" ||
		exit_with_error "udev 规则缺 eth0（${BOARD_ETH_ORDER[0]}）"
	# .default-network 是官方 init-network 首启写 100.1 的唯一输入 —— 必须在位且正确，
	# 否则官方脚本会退回「取最大 ethN」的兜底口，用户已验证的插线口就进不去后台。
	grep -qx "DEFAULT_INTERFACE=${BOARD_DEFAULT_IFACE}" "${SDCARD}/root/.default-network" ||
		exit_with_error ".default-network 回读不一致：$(cat "${SDCARD}/root/.default-network")"
	# 静态地址断言只对桥板做：非桥板对齐官方，static 100.1 由官方脚本首启写入，
	# 构建期 interfaces 只留 lo（镜像门禁按是否有桥分支断言，见 verify-image-gate.sh ⑨）。
	if [[ -n "${BOARD_BRIDGE_NAME:-}" ]]; then
		# 注意：heredoc 用 `<<-` 只剥 tab，行内还留着对齐用的空格 ——
		# 断言必须容忍前导空白，否则会在"内容明明写对了"的情况下 exit_with_error。
		grep -qE "^[[:space:]]*address[[:space:]]+${BOARD_ADMIN_IP}\$" \
			"${SDCARD}/etc/network/interfaces" ||
			exit_with_error "桥板 interfaces 未写入管理地址 ${BOARD_ADMIN_IP}"
	fi
	for dev in "${BOARD_ETH_ORDER[@]}"; do
		[[ "$dev" == *".ethernet" || "$dev" =~ ^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9]$ ]] ||
			exit_with_error "口序元素既不是 <基址>.ethernet 也不是 PCI BDF：$dev"
	done
	return 0
}

# ── ②b 管理地址守护（可选，默认关；仅 DSA 桥板例外）──────────────────────
# 对齐官方口径（docs/首启网络对齐官方口径-通用指导.md）：官方 istorenext-init-network
# 只在首启写一次管理地址后自禁用，**没有**「每 20s 补地址」的常驻守护。
# 本钩子默认关（BOARD_ADMIN_WATCHDOG 缺省 no）；只有声明 bridge_name 的 DSA 桥板
# （当前仅 g68-plus，官方脚本会覆盖 interfaces 抹掉 bridge-ports）才显式开。
# 板级与生成器不得再把缺省当打开 —— 否则 WAN 口会与 100.1 双 IP。
#
# 为什么 DSA 桥板仍需它（G68 实机链）：官方首启脚本整文件覆盖 interfaces 会抹掉
# bridge-ports → 建不出 br-lan → 面板口全 DOWN、100.1 永不落地；所以桥板保留
# 桥定义 + 守护自愈（建桥/撤桥）。实现有两个实机坑：
#   1) 管理口经常是某个桥（br-lan1 等）的成员，地址必须加在**桥**上；
#      加在成员口上会被桥吞掉（实测静默失败）。
#   2) 取 master 不能写 `m=$(readlink -f /sys/class/net/$t/master)` 再判非空 ——
#      readlink -f 对不存在的路径也会输出，于是 "$t" 变成 "master"，
#      `ip addr add` 静默失败、地址永远加不上（口不在桥里时必现）。
#      必须先 `[ -e .../master ]`。
function post_family_tweaks__std_admin_ip_watchdog() {
	[[ "${BOARD_ADMIN_WATCHDOG:-no}" == "yes" ]] || {
		display_alert "$BOARD" "管理地址守护：本板关闭（使用既有机制）" "$EXTENSION" "info"
		return 0
	}
	display_alert "$BOARD" "管理地址守护：${BOARD_ADMIN_IP} @ ${BOARD_ADMIN_IFACE}（跟随桥）" "$EXTENSION" "info"

	local s="${SDCARD}/usr/local/sbin/board-admin-ip.sh"
	install -d -m 0755 "${SDCARD}/usr/local/sbin" "${SDCARD}/etc/systemd/system"

	# 2026-12-15 实机（G68 首启不进后台）根因：
	#   istorenext-init-network.service 在首启读 /root/.default-network 后，用自己的
	#   简单模板**覆盖** /etc/network/interfaces（只剩 auto <iface> + address/netmask，
	#   把 bridge-ports/bridge-stp/bridge-fd 全抹掉）→ ifup 建不出 br-lan →
	#   `Cannot find device "br-lan"` → DSA 五口全 DOWN → 192.168.100.1 永不落地。
	#   镜像门禁 ⑪ 要求该服务必须挂在 networking.service 上（不能简单 disable 了事），
	#   所以守护脚本要能自愈：桥不在就建桥、成员口不在桥里就 ensalve、口没 up 就 up，
	#   最后把管理地址落到桥上。非桥板保持原脚本逐字节不变。
	#
	# 2026-12-16 实机二次定案（G68）：上面的「自愈建桥 + 死循环补 100.1」仍会双 IP。
	#   完整时序（/var/log/roceos.log）：开机 ifupdown 依 interfaces 建 br-lan+100.1 →
	#   用户在向导设新 IP → 后台自建 br-lan1 + 新 IP、把 lan1-4 迁过去、重写 interfaces
	#   移除 br-lan（只改文件、不删运行时桥）→ 旧守护每 20s 又把 100.1 补回 br-lan →
	#   两个 IP 并存直到重启。且后台建桥可能早至开机 60s，落在任何「首启等待窗口」内。
	#   正解：单一常驻循环（不分段、不提前 hang）——
	#     · 发现「非本桥的 br-* 桥持有 IPv4」（= 后台已接管）→ 先 nomaster 全部 slave
	#       （带成员的桥删不掉，wan 口常被后台留在旧桥）→ flush/down/delete 本桥；
	#     · 否则确保 br-lan + 100.1 在位（首启进向导）。
	#   该分支只对声明 bridge_name 的板（目前仅 g68-plus）生效；非桥板脚本逐字节不变。
	if [[ -n "${BOARD_BRIDGE_NAME:-}" ]]; then
		local bp_str
		bp_str="$(IFS=' '; echo "${BOARD_BRIDGE_PORTS[*]}")"
		cat > "$s" <<- EOS
	#!/bin/sh
	# 由 common/board-standard.inc 生成（勿手改）：首启保 ${BOARD_ADMIN_IP}，后台接管后撤桥
	S=\${BOARD_SYSFS:-/sys}; B="${BOARD_BRIDGE_NAME}"; D="${BOARD_ADMIN_IP}"; M="${BOARD_ADMIN_NETMASK}"
	BRIDGE_PORTS="${bp_str}"
	ip4(){ ip -4 addr show dev "\$1" 2>/dev/null|grep -qE 'inet '; }
	# 后台已接管 LAN：除本桥外存在任何带 IPv4 的 br-* 桥（docker0 等非 br-* 不计）
	owned(){ for x in "\$S"/class/net/br-*; do [ -e "\$x" ]||continue; n=\${x##*/}; [ "\$n" = "\$B" ]&&continue; ip4 "\$n"&&return 0; done; return 1; }
	build(){
		[ -e "\$S/class/net/\$B" ]||ip link add name "\$B" type bridge 2>/dev/null
		ip link set "\$B" up 2>/dev/null
		for p in \$BRIDGE_PORTS; do
			[ -e "\$S/class/net/\$p" ]||continue
			ip link set "\$p" up 2>/dev/null
			m=\$(readlink -f "\$S/class/net/\$p/master" 2>/dev/null)
			[ "\$(basename "\$m" 2>/dev/null)" = "\$B" ]||ip link set "\$p" master "\$B" 2>/dev/null
		done
		ip4 "\$B"||ip addr add "\$D/\$M" dev "\$B" 2>/dev/null
	}
	remove(){
		# 带成员的桥删不掉：先把所有 slave 解绑（wan 口常被后台留在旧桥）
		for x in "\$S/class/net/\$B/brports/"*; do
			[ -e "\$x" ]||continue; ip link set "\$(basename "\$x")" nomaster 2>/dev/null
		done
		ip -4 addr flush dev "\$B" 2>/dev/null
		ip link set "\$B" down 2>/dev/null
		ip link delete "\$B" 2>/dev/null
	}
	while :; do
		if owned; then
			[ -e "\$S/class/net/\$B" ]&&remove
		else
			build
		fi
		sleep 5
	done
	EOS
	else
		local bp_decl="" bridge_fn="" bridge_call=""
		bp_decl=""
		bridge_fn=""
		bridge_call=""
		cat > "$s" <<- EOS
	#!/bin/sh
	# 由 common/board-standard.inc 生成（勿手改）：保持 ${BOARD_ADMIN_IP} 在位
	SYSFS=\${BOARD_SYSFS:-/sys}
	ADMIN_IP="${BOARD_ADMIN_IP}"
	ADMIN_MASK="${BOARD_ADMIN_NETMASK}"
	ADMIN_IFACE="${BOARD_ADMIN_IFACE}"

	# 管理口在桥里 → 返回桥名；否则返回自己。必须先判 -e（见 board-standard.inc 注释）。
	pick_iface() {
		if [ -e "\$SYSFS/class/net/\$1/master" ]; then
			readlink -f "\$SYSFS/class/net/\$1/master" | sed 's#.*/##'
		else
			echo "\$1"
		fi
	}

	while :; do
		t=\$(pick_iface "\$ADMIN_IFACE")
		if ! ip -4 addr show dev "\$t" 2>/dev/null | grep -q "\$ADMIN_IP/"; then
			ip link set "\$t" up 2>/dev/null
			ip addr add "\$ADMIN_IP/\$ADMIN_MASK" dev "\$t" 2>/dev/null
		fi
		sleep 20
	done
	EOS
	fi
	chmod 0755 "$s"

	cat > "${SDCARD}/etc/systemd/system/board-admin-ip.service" <<- EOU
	[Unit]
	Description=Board admin IP (${BOARD_ADMIN_IP}) watchdog
	After=network.target istorenext-init-network.service
	[Service]
	ExecStart=/usr/local/sbin/board-admin-ip.sh
	Restart=always
	RestartSec=3
	[Install]
	WantedBy=multi-user.target
	EOU

	install -d -m 0755 "${SDCARD}/etc/systemd/system/multi-user.target.wants"
	ln -sf ../board-admin-ip.service \
		"${SDCARD}/etc/systemd/system/multi-user.target.wants/board-admin-ip.service"

	# 构建期回读断言：内容必须在、语法必须过、启用链接必须真在（vfat/symlink 坑）
	[[ -x "$s" ]] || exit_with_error "管理地址守护脚本缺失或不可执行"
	grep -q 'while :' "$s" || exit_with_error "守护脚本不是常驻循环"
	if [[ -n "${BOARD_BRIDGE_NAME:-}" ]]; then
		# DSA 桥板（目前仅 g68-plus）：首启保管理地址 + 后台接管后撤桥（单一循环）
		grep -q "D=\"${BOARD_ADMIN_IP}\"" "$s" ||
			exit_with_error "桥板守护脚本没接管理地址"
		grep -q 'owned()' "$s" ||
			exit_with_error "桥板守护脚本缺后台接管判据 owned()"
		grep -q 'ip link delete' "$s" ||
			exit_with_error "桥板守护脚本缺撤桥逻辑（后台接管后不清旧桥会双 IP）"
		grep -q 'nomaster' "$s" ||
			exit_with_error "桥板守护脚本撤桥前未解绑 slave（带成员的桥删不掉）"
		grep -q "BRIDGE_PORTS=\"${bp_str}\"" "$s" ||
			exit_with_error "DSA 桥板守护脚本 BRIDGE_PORTS 与 board.toml 不一致"
	else
		# 非桥板：原脚本逐字节不变，断言也保持原样
		grep -q "\$ADMIN_IP" "$s" || exit_with_error "守护脚本没接 BOARD_ADMIN_IP 变量"
		grep -q 'class/net/\$1/master' "$s" ||
			exit_with_error "pick_iface 没先判 master 是否存在（历史坑：readlink -f 会把口名变成 master）"
	fi
	sh -n "$s" 2>/dev/null || exit_with_error "守护脚本有 shell 语法错误"
	# 用 -e 而不是 -L：目标 unit 一定在，两者在真机上等价；-e 还能让 hooks-sim.py
	# （Windows 上无法建真 symlink，用复制件模拟）跑同一段断言，不必为仿真开分支。
	[[ -e "${SDCARD}/etc/systemd/system/multi-user.target.wants/board-admin-ip.service" ]] ||
		exit_with_error "守护服务未启用（wants 链接缺失）"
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
