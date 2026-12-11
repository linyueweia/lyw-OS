# H88K 附加钩子：声卡命名（HDMI0/HDMI1/HDMI-In/DP0/ES8388）
#
# 实机 192.168.10.90 上验证过：默认 udev 把声卡编号成 card0..card4，
# 上层按名字选设备时对不上（HDMI-IN 采集、ES8388 模拟输出）。
# 这里只改 SOUND_DESCRIPTION，不影响驱动与节点。
function post_family_tweaks__hinlink_h88k_naming_audios() {
	display_alert "$BOARD" "H88K: 声卡命名（HDMI0/HDMI1/HDMI-In/DP0/ES8388）" "info"
	mkdir -p "${SDCARD}/etc/udev/rules.d"
	local f="${SDCARD}/etc/udev/rules.d/90-naming-audios.rules"
	: > "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmi0-sound", ENV{SOUND_DESCRIPTION}="HDMI0 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmi1-sound", ENV{SOUND_DESCRIPTION}="HDMI1 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-hdmiin-sound", ENV{SOUND_DESCRIPTION}="HDMI-In Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-dp0-sound", ENV{SOUND_DESCRIPTION}="DP0 Audio"' >> "$f"
	echo 'SUBSYSTEM=="sound", ENV{ID_PATH}=="platform-es8388-sound", ENV{SOUND_DESCRIPTION}="ES8388 Audio"' >> "$f"
	return 0
}
