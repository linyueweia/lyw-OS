#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# Hinlink H88K 板级扩展：前面板 LED 触发器
#
# 全部在用户实机 192.168.10.90 上跑通、量过（2026-10-17），不是推演：
#   · /proc/device-tree/leds 里只有 work 带 linux,default-trigger=default-on，
#     net/sata/user 三颗没有默认触发器 → 开机一直是灭的；本扩展负责设置触发器
#   · 两颗 2.5G 口（RTL8125）的 RJ45 灯只在链路 ≥1G 点亮，100M 不亮 —— 这是 PHY
#     行为，DTS 管不到、驱动也没开关，不要在这里"修"
#
# 地址守护（每 20s 补 192.168.100.1，跟随 br-lan1）已收敛到公共层：
#   common/board-standard.inc → post_family_tweaks__std_admin_ip_watchdog
#   本板 board.toml 未关（admin_ip_watchdog 默认 yes），行为与原扩展一致。
# ══════════════════════════════════════════════════════════════════════════

function post_family_tweaks__lyw_hh_leds() {
	display_alert "Installing H88K front-panel LED daemon" "$EXTENSION" "info"

	install -d -m 0755 "${SDCARD}/usr/local/sbin" "${SDCARD}/etc/systemd/system"

	cat > "${SDCARD}/usr/local/sbin/h88k-leds.sh" <<'EOS'
#!/bin/sh
# H88K: 前面板 LED 触发器（net/user/sata 三颗出厂无默认触发器）
SYSFS=${H88K_SYSFS:-/sys}
L=$SYSFS/class/leds
echo netdev >$L/blue:net/trigger 2>/dev/null
echo heartbeat >$L/green:user/trigger 2>/dev/null
echo disk-activity >$L/amber:sata/trigger 2>/dev/null
echo eth0 >$L/blue:net/device_name 2>/dev/null
echo 1 >$L/blue:net/link 2>/dev/null

# roceos 会建 br-lan1 并接管 LAN；net 灯跟随实际承载流量的口
while :; do
	if [ -d "$SYSFS/class/net/br-lan1" ]; then
		[ "$(cat $L/blue:net/device_name 2>/dev/null)" != br-lan1 ] && echo br-lan1 >$L/blue:net/device_name
		for x in link rx tx; do echo 1 >$L/blue:net/$x; done
	fi
	sleep 20
done
EOS
	chmod 0755 "${SDCARD}/usr/local/sbin/h88k-leds.sh"

	cat > "${SDCARD}/etc/systemd/system/h88k-leds.service" <<-'EOU'
	[Unit]
	Description=H88K front-panel LED triggers
	After=network.target
	[Service]
	ExecStart=/usr/local/sbin/h88k-leds.sh
	Restart=always
	RestartSec=3
	[Install]
	WantedBy=multi-user.target
	EOU

	install -d -m 0755 "${SDCARD}/etc/systemd/system/multi-user.target.wants"
	ln -sf ../h88k-leds.service "${SDCARD}/etc/systemd/system/multi-user.target.wants/h88k-leds.service"

	return 0
}

function post_customize_image__lyw_hh_leds_selfcheck() {
	display_alert "Self-check H88K LED wiring" "$EXTENSION" "info"

	local fail=0
	local s="${SDCARD}/usr/local/sbin/h88k-leds.sh"
	[[ -x "$s" ]] || { display_alert "LED script missing/not executable" "$EXTENSION" "err"; fail=1; }
	[[ -L "${SDCARD}/etc/systemd/system/multi-user.target.wants/h88k-leds.service" ]] \
		|| { display_alert "LED service not enabled (wants link missing)" "$EXTENSION" "err"; fail=1; }
	grep -q 'blue:net/trigger' "$s" || { display_alert "script does not drive blue:net" "$EXTENSION" "err"; fail=1; }
	grep -q 'amber:sata/trigger' "$s" || { display_alert "script does not drive amber:sata" "$EXTENSION" "err"; fail=1; }
	grep -q 'green:user/trigger' "$s" || { display_alert "script does not drive green:user" "$EXTENSION" "err"; fail=1; }
	sh -n "$s" 2>/dev/null || { display_alert "LED script has shell syntax error" "$EXTENSION" "err"; fail=1; }

	# 反断言：地址守护必须在公共层，不允许在本板扩展里再实现一份（两份会互相抢口）
	if grep -q '192\.168\.100\.1' "$s"; then
		display_alert "LED script 又管起管理地址了（应只在 common/board-standard.inc）" "$EXTENSION" "err"; fail=1
	fi

	[[ $fail == 0 ]] || exit_with_error "H88K LED self-check failed"
	return 0
}
