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
