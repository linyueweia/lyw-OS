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
