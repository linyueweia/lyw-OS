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
#   本板这一份来自原厂 iStoreOS rootfs（lib/firmware/mediatek/mt7916_eeprom.bin），
#   offset 0x04 = 00:0c:43:26:60:00，是这台机器真正的出厂 MAC 与校准。
#
# 三、为什么接口必须叫 wlan0
#   mt7915e 内核原名就是 wlan0，但 systemd 的可预测命名会把它改成 wlp1s0；
#   roceos 二进制里硬编码 /sys/class/net/wlan0，名字一变就"未检测到"。
#   用 .link 钉死（只匹配 OriginalName=wlan0，第二 wiphy 的 wlan1 不受影响）。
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

	# 通用 eeprom 的 MAC 全 0，会让驱动随机生成地址 —— 必须在构建期就证伪。
	mac=$(od -An -tx1 -j 4 -N 6 "${fw}/mt7916_eeprom.bin" 2>/dev/null | tr -d ' \n')
	[[ -n "$mac" && "$mac" != "000000000000" ]] ||
		exit_with_error "mt7916_eeprom.bin 的 MAC 全 0（放成上游通用件了，会导致 MAC 随机）"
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
