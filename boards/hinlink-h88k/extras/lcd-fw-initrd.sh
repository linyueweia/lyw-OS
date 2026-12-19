# H88K 附加钩子：240x135 SPI LCD 固件打进 initrd（复刻官方 hinlink-h88k.csc）
#
# 来源：官方框架 jjm2473/armbian-easepi @ easepi-v26.02 的 hinlink-h88k 板级配置
# 同名钩子 post_family_tweaks_bsp__hinlink_h88k_bsp_firmware_in_initrd。
# 迁移到 board.toml 时该钩子曾漏挂（audit 发现的真实缺口），这里原样恢复：
#   · 往 bsp-cli 的 /etc/initramfs-tools/hooks/ 装一个 hook；
#   · 把 hinlink-h88k-240x135-lcd.bin 打进 initrd（SPI LCD 首启即需可见）；
#   · 用 add_file_from_stdin_to_bsp_destination 写入并 chmod +x。
# 这是官方行为，不是本仓自造，不需要在偏离登记里当成硬件自定义项。
function post_family_tweaks_bsp__hinlink_h88k_bsp_firmware_in_initrd() {
	display_alert "Adding to bsp-cli" "${BOARD}: firmware in initrd" "info"
	declare file_added_to_bsp_destination # will be filled in by add_file_from_stdin_to_bsp_destination
	add_file_from_stdin_to_bsp_destination "/etc/initramfs-tools/hooks/hinlink-h88k-firmware" <<- 'FIRMWARE_HOOK'
		#!/bin/bash
		[[ "$1" == "prereqs" ]] && exit 0
		. /usr/share/initramfs-tools/hook-functions
		add_firmware "hinlink-h88k-240x135-lcd.bin" # firmware for 240x135 spi lcd
	FIRMWARE_HOOK
	run_host_command_logged chmod -v +x "${file_added_to_bsp_destination}"
}
