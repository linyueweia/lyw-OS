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
