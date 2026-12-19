# ══════════════════════════════════════════════════════════════════════════════
# roceos（iNextOS 网页后台）装机的**唯一实现**
#
# 为什么要有这份公共层：6 块板原来各有一份 165~251 行的扩展，公共骨架逐字相同，
# 差异只有板名和两三段板级逻辑。代价不是"啰嗦"，是**特性漂移**：
#   · G68 的扩展是早期版本 —— 载荷缺失时降级构建（日志说没有 web UI，镜像照样出）、
#     大量 `|| true` 吞错、没有 Flask 回退断言、没有 WiFi 固件断言；
#   · K1/H88K 缺 apt pin 的独立断言、缺 WiFi 固件断言；
#   · T68M 独有"用户态 EEE 关闭件不得存在"的反断言，别的板没有。
# 收敛后所有板共用同一套断言，弱的那几份自动变强，而不是各自慢慢烂掉。
#
# 板级扩展只负责声明变量 + 调这里的函数（见 templates/roceos-extension.sh.tmpl）。
#
# 依赖的框架变量/函数：USERPATCHES_PATH、SDCARD、MOUNT、EXTENSION、
# display_alert、exit_with_error、chroot_sdcard —— 均由 armbian 框架提供。
# ══════════════════════════════════════════════════════════════════════════════

# 载荷指纹：唯一真源是仓根 official-roceos.txt（CI 双向断言）。
# 生成器会把扩展里的 ROCEOS_PAYLOAD_SHA256 与 official-roceos.txt 对齐后渲染；
# 这里只做兜底，避免有人手抄一份进来。
: "${ROCEOS_PAYLOAD_SHA256:?roceos-standard.inc: ROCEOS_PAYLOAD_SHA256 未设置（板级扩展应先赋值）}"

# ── 板级可覆盖项（都有默认值，板级扩展只在需要时改）─────────────────────────
: "${ROCEOS_BOARD_LABEL:=${BOARD_NAME:-board}}"      # 提示语里的板名
: "${ROCEOS_STUB_MAINTAINER:=iNextOS <root@localhost>}"   # 固件空壳包的 Maintainer
: "${ROCEOS_FINAL_MOUNT:=SDCARD}"                    # 晚钩子用哪个变量定位 rootfs
: "${ROCEOS_USE_OVERLAY_AI:=no}"                     # 从 overlay 取官方 roceos-ai（H88K）
: "${ROCEOS_WIRELESS_KIND:=none}"                    # ap6275p|aic8800|brcm|mt7916|none
: "${ROCEOS_STALE_PATHS:=}"                          # 不得存在的用户态旧件（空格分隔）

# roceos-ai 官方新版指纹（server.py 带 sys.exit(3)、service 无 Wants=roceos.service）。
# 旧版后果：无模型时每 5 秒崩溃重启（NRestarts 一路涨）、OTA 假成功。
ROCEOS_AI_SERVER_SHA256="30560d7c925acad92c50784ada936768326ea4cb15ea4825f2b48d8ede8ee36b"
ROCEOS_AI_SERVICE_SHA256="4185abc7fbfea9488739a5e1c81ebc50a3715cddb3ba163a08bd0141140a0ef5"

# ══════════════════════════════════════════════════════════════════════════════
# 1) 装机主体
# ══════════════════════════════════════════════════════════════════════════════
function roceos__install() {
	display_alert "Installing roceos web UI (${ROCEOS_BOARD_LABEL})" "$EXTENSION" "info"

	# 载荷必须存在且指纹一致 —— 不降级、不 continue。
	# 早期 G68 版本在载荷缺失时"构建最小可用镜像"，日志一行 warn 就过去了，
	# 出来的是没有网页后台的镜像，事后没人能一眼看出少装了什么。宁可失败。
	local payload="${USERPATCHES_PATH}/overlay/roceos-payload.tar.gz"
	[[ -f "$payload" ]] || exit_with_error "roceos payload not found: ${payload}"
	echo "${ROCEOS_PAYLOAD_SHA256}  ${payload}" | sha256sum -c - \
		|| exit_with_error "roceos payload sha256 mismatch（与 official-roceos.txt 不一致）"

	local stage
	stage="$(mktemp -d)"
	tar xzf "$payload" -C "$stage"
	local f
	for f in opt/roceos/roceos opt/roceos/www/index.html opt/roceos-ai/server.py \
		etc/systemd/system/roceos.service etc/nginx/sites-available/roceos.conf \
		etc/nginx/ssl/roceos.key; do
		[[ -e "${stage}/${f}" ]] || exit_with_error "payload missing ${f}"
	done

	# ── 应用本体 ────────────────────────────────────────────────────────────
	mkdir -p "${SDCARD}/opt" "${SDCARD}/storage"
	rm -rf "${SDCARD}/opt/roceos" "${SDCARD}/opt/roceos-ai"
	cp -a "${stage}/opt/roceos" "${stage}/opt/roceos-ai" "${SDCARD}/opt/"
	mkdir -p "${SDCARD}/opt/roceos/data" "${SDCARD}/opt/roceos/logs"
	chmod +x "${SDCARD}/opt/roceos/roceos" "${SDCARD}/opt/roceos/roceos-vision" 2>/dev/null || true
	local b
	for b in "${SDCARD}"/opt/roceos/bin/*; do [[ -e "$b" ]] && chmod +x "$b"; done
	chown -R root:root "${SDCARD}/opt/roceos" "${SDCARD}/opt/roceos-ai" "${SDCARD}/storage"

	# ── systemd 服务（缺 [Install] 的补上，否则 enable 静默无效）───────────
	# 显式建目录，不依赖 rootfs 预置：cp -a src dir/ 在 dir 不存在时直接失败，
	# 而这种失败在假 rootfs（仿真）里必现、在真 rootfs 里永远看不到 —— 属于
	# "只在没有那个目录的环境里炸"的类型，写死 mkdir 最省事。
	mkdir -p "${SDCARD}/etc/systemd/system"
	local s
	for s in roceos.service roceos-ai.service roceos-vision.service; do
		[[ -e "${stage}/etc/systemd/system/${s}" ]] \
			|| exit_with_error "payload missing etc/systemd/system/${s}"
		cp -a "${stage}/etc/systemd/system/${s}" "${SDCARD}/etc/systemd/system/"
		if ! grep -q '^\[Install\]' "${SDCARD}/etc/systemd/system/${s}"; then
			printf '\n[Install]\nWantedBy=multi-user.target\n' >>"${SDCARD}/etc/systemd/system/${s}"
		fi
		# 官方载荷里只有 roceos.service 是 0666（world-writable），systemd 每次开机
		# 告警 "marked world-writable"——这是实机启动日志里唯一一处非官方基线的错误。
		# cp -a 会原样保留载荷权限，这里统一归一到 0644（与其余三个 service 同档）：
		# 只改权限位、不动文件内容，不改 roceos 的任何运行行为。
		chmod 0644 "${SDCARD}/etc/systemd/system/${s}"
	done

	# ── 官方新版 roceos-ai（按需从 overlay 取，指纹钉死）────────────────────
	# 只有 H88K 开启：它的实测结论是载荷内的 roceos-ai 是旧版（无 exit(3) 语义、
	# 带 Wants=roceos.service），会让 OTA 假成功并造成崩溃循环。
	if [[ "$ROCEOS_USE_OVERLAY_AI" == "yes" ]]; then
		local aifiles="${USERPATCHES_PATH}/overlay/roceos-ai"
		[[ -f "${aifiles}/server.py" && -f "${aifiles}/roceos-ai.service" ]] \
			|| exit_with_error "roceos-ai 官方文件缺失: ${aifiles}"
		echo "${ROCEOS_AI_SERVER_SHA256}  ${aifiles}/server.py" | sha256sum -c - \
			|| exit_with_error "roceos-ai server.py 与官方不一致"
		echo "${ROCEOS_AI_SERVICE_SHA256}  ${aifiles}/roceos-ai.service" | sha256sum -c - \
			|| exit_with_error "roceos-ai.service 与官方不一致"
		install -m 0755 "${aifiles}/server.py" "${SDCARD}/opt/roceos-ai/server.py"
		install -m 0644 "${aifiles}/roceos-ai.service" "${SDCARD}/etc/systemd/system/roceos-ai.service"
	fi

	# ── nginx 站点与证书 ───────────────────────────────────────────────────
	# default 站点必须移除：它与 roceos.conf 抢 default_server，抢到的那个接客。
	mkdir -p "${SDCARD}/etc/nginx/ssl" "${SDCARD}/etc/nginx/sites-available" \
		"${SDCARD}/etc/nginx/sites-enabled"
	cp -a "${stage}/etc/nginx/ssl/roceos.crt" "${stage}/etc/nginx/ssl/roceos.key" "${SDCARD}/etc/nginx/ssl/"
	cp -a "${stage}/etc/nginx/sites-available/roceos.conf" "${SDCARD}/etc/nginx/sites-available/"
	ln -sf /etc/nginx/sites-available/roceos.conf "${SDCARD}/etc/nginx/sites-enabled/roceos.conf"
	rm -f "${SDCARD}/etc/nginx/sites-enabled/default"

	# ── 板级无线固件 ───────────────────────────────────────────────────────
	roceos__wireless_fixup "$stage"

	# ── Flask 栈：apt 优先，失败回退载荷内文件 ─────────────────────────────
	chroot_sdcard apt-get install -y -qq python3-flask python3-werkzeug python3-jinja2 \
		python3-itsdangerous python3-markupsafe python3-blinker || true
	# 坑：框架的 chroot_sdcard 以 "$*" 拼串后交给 bash -c，引号会被吃掉。
	# 必须把整条命令作为一个参数传入，否则 python 只收到 "-c import" → SyntaxError。
	local flask_test="python3 -c 'import flask, werkzeug, jinja2, itsdangerous, markupsafe, blinker'"
	local flask_out
	if ! flask_out=$(chroot_sdcard "$flask_test" 2>&1); then
		display_alert "Flask stack not importable (apt had no DNS): ${flask_out##*$'\n'}" "$EXTENSION" "warn"
		mkdir -p "${SDCARD}/usr/lib/python3/dist-packages"
		cp -a "${stage}/usr/lib/python3/dist-packages/." "${SDCARD}/usr/lib/python3/dist-packages/"
		flask_out=$(chroot_sdcard "$flask_test" 2>&1) \
			|| exit_with_error "Flask stack still not importable after payload fallback: ${flask_out##*$'\n'}"
		display_alert "Flask stack OK after payload fallback" "$EXTENSION" "info"
	fi

	rm -rf "$stage"

	# ── 启用服务 ───────────────────────────────────────────────────────────
	# 不用 chroot_sdcard systemctl enable：构建容器里它不会在镜像内生成
	# multi-user.target.wants 链接（自证因此失败过），直接建链接可靠。
	mkdir -p "${SDCARD}/etc/systemd/system/multi-user.target.wants"
	for s in roceos.service roceos-ai.service roceos-vision.service; do
		ln -sf "/etc/systemd/system/${s}" \
			"${SDCARD}/etc/systemd/system/multi-user.target.wants/${s}"
	done

	# ── 防"更新流程删固件"：apt 禁止清单 + 同名空壳包 ─────────────────────
	# 实机定位（2026-10）：roceos 的"系统更新/安装依赖"会装发行版固件包，而
	# armbian-firmware 的 control 里 Provides 且 Conflicts 了其中一部分 ——
	# apt 为满足冲突会把 armbian-firmware 整个卸载，连带删掉网卡/WiFi 固件。
	mkdir -p "${SDCARD}/etc/apt/preferences.d" "${SDCARD}/tmp"
	cat >"${SDCARD}/etc/apt/preferences.d/10-inextos-firmware-conflict" <<-'EOF'
	# 与 armbian-firmware 互斥（armbian-firmware 已 Provides 其全部内容）。
	# 若被安装，apt 会为满足冲突而卸载 armbian-firmware，连带删除网卡/WiFi 固件。
	Package: linux-firmware firmware-brcm80211 firmware-ralink firmware-samsung firmware-realtek armbian-firmware-full
	Pin: version *
	Pin-Priority: -1
	EOF

	local name ver sdir
	for name in firmware-atheros firmware-ath9k-htc firmware-carl9170 firmware-iwlwifi \
		firmware-libertas firmware-mediatek firmware-misc-nonfree firmware-sof-signed \
		firmware-ti-connectivity; do
		case "$name" in
			firmware-ath9k-htc) ver="1.4.0-110-ge888634+dfsg1-0.1" ;;
			firmware-carl9170)  ver="1.9.9-450-gad1c721+dfsg-0.1" ;;
			firmware-sof-signed) ver="2025.01-1" ;;
			*)                   ver="20250410-2" ;;
		esac
		sdir="$(mktemp -d)/${name}"
		mkdir -p "${sdir}/DEBIAN"
		cat >"${sdir}/DEBIAN/control" <<-EOF
		Package: ${name}
		Version: ${ver}+inextos1
		Architecture: all
		Section: kernel
		Priority: optional
		Maintainer: ${ROCEOS_STUB_MAINTAINER}
		Description: Compatibility stub for ${name}
		 Firmware content is provided by armbian-firmware. This stub only
		 satisfies dependency checks from the vendor update flow so that
		 installing it cannot remove armbian-firmware or its firmware files.
		EOF
		dpkg-deb -b "${sdir}" "${SDCARD}/tmp/stub-${name}.deb" >/dev/null \
			|| exit_with_error "firmware stub build failed: ${name}"
		chroot_sdcard dpkg -i "/tmp/stub-${name}.deb" >/dev/null 2>&1 \
			|| display_alert "firmware stub ${name} install failed (non-fatal)" "$EXTENSION" "warn"
		rm -rf "$(dirname "$sdir")"
	done
	rm -f "${SDCARD}"/tmp/stub-*.deb

	# ── 消掉 ttyFIQ0 报错 ──────────────────────────────────────────────────
	# 框架默认启用 serial-getty@ttyFIQ0；本类板卡设备树把 fiq-debugger 置 disabled
	# （CONFIG_FIQ_DEBUGGER=y，节点一旦 okay 就独占 uart2 注册成 ttyFIQ0，
	# console=ttyS2 静默失效、内核日志全丢），因此 /dev/ttyFIQ0 不会出现；
	# preset 若仍拉起该 getty，只会反复刷 "Timed out waiting for device"。
	ln -sf /dev/null "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service"
}

# ══════════════════════════════════════════════════════════════════════════════
# 2) 板级无线固件
# ══════════════════════════════════════════════════════════════════════════════
function roceos__wireless_fixup() {
	local stage="$1"

	case "$ROCEOS_WIRELESS_KIND" in
	# AP6275P：PCIe 模组，走 bcmdhd（**不是** brcmfmac）。
	#   vendor 6.1 的 brcmfmac/pcie.c 固件表 21 项里没有 BRCM_CC_43752，
	#   即便 PCIe 枚举到也只报 "unsupported chip"；CONFIG_BCMDHD_PCIE=y 才是通道。
	#   bcmdhd 的路径写死 /lib/firmware/ap6275p/{fw_bcmdhd.bin,nvram.txt}，
	#   而 armbian-firmware 里叫 fw_bcm43752a2_pcie_ag.bin / nvram_AP6275P.txt。
	#   不补这两个名字 → probe 报 Direct firmware load failed，且 PCIe 设备已被
	#   它占住，brcmfmac 也没机会接管 → WiFi 永久不可用。
	ap6275p)
		# 载荷里带的 aic8800 目录一并铺上：本板用不到，但同一份载荷给 T68M 用时
		# 就是这个目录在起作用；留着不影响 AP6275P（不同文件名、不同驱动路径）。
		if [[ -d "${stage}/lib/firmware/aic8800" ]]; then
			mkdir -p "${SDCARD}/lib/firmware"
			cp -a "${stage}/lib/firmware/aic8800" "${SDCARD}/lib/firmware/"
		fi
		APFW="${SDCARD}/lib/firmware/ap6275p"
		if [[ -d "$APFW" ]]; then
			[[ -e "$APFW/fw_bcmdhd.bin" ]] || ln -sf fw_bcm43752a2_pcie_ag.bin "$APFW/fw_bcmdhd.bin"
			[[ -e "$APFW/nvram.txt" ]]     || ln -sf nvram_AP6275P.txt          "$APFW/nvram.txt"
		fi
		;;
	# AIC8800：SDIO，载荷里自带固件目录，原样铺进 /lib/firmware。
	aic8800)
		if [[ -d "${stage}/lib/firmware/aic8800" ]]; then
			mkdir -p "${SDCARD}/lib/firmware"
			cp -a "${stage}/lib/firmware/aic8800" "${SDCARD}/lib/firmware/"
		fi
		;;
	# AP6398S：SDIO，标准 brcm 固件由 armbian-firmware 提供，只做存在性告警
	# （warn 不 err：固件缺失不影响整机起，但 WiFi 会不可用，需要人看到）。
	brcm)
		if [[ -d "${SDCARD}/lib/firmware/brcm" ]]; then
			if ! find "${SDCARD}/lib/firmware/brcm" -type f -name '*.bin' | grep -q .; then
				display_alert "brcm 固件目录无 .bin（AP6398S WiFi 可能不可用）" "$EXTENSION" "warn"
			fi
		else
			display_alert "缺 /lib/firmware/brcm（AP6398S 标准固件未随镜像安装）" "$EXTENSION" "warn"
		fi
		;;
	# MT7916：PCIe，固件由 mt76/mediatek 提供；缺了 WiFi 起不来，但板子照常能起。
	mt7916)
		# 驱动里写死的是 mt7916_* 四个名字（`strings mt7915e.ko` 可证：
		# mediatek/mt7916_{rom_patch,wm,wa,eeprom}.bin）。这里早先查的是
		# mt7915_* —— 与 MT7916 无关，等于永远查不到、warn 也永远不响。
		# 「缺任何一个就整机构建失败」由板级 extras 钩子承担（它能控制自己的
		# 安装顺序）；本处只做可见性提示，不与钩子顺序耦合。
		local mt_cnt=0 mtf
		for mtf in mt7916_rom_patch.bin mt7916_wm.bin mt7916_wa.bin mt7916_eeprom.bin; do
			[[ -e "${SDCARD}/lib/firmware/mediatek/$mtf" ]] && mt_cnt=$((mt_cnt + 1))
		done
		if (( mt_cnt != 4 )); then
			display_alert "MT7916 固件不全（${mt_cnt}/4）—— 驱动 probe 会 -2，wlan0 不出现" "$EXTENSION" "warn"
		fi
		;;
	none) ;;
	*)
		exit_with_error "未知 ROCEOS_WIRELESS_KIND: ${ROCEOS_WIRELESS_KIND}"
		;;
	esac
}

# ══════════════════════════════════════════════════════════════════════════════
# 3) 阶段内自证（任一不成立 → 整机构建失败，不留半成品）
# ══════════════════════════════════════════════════════════════════════════════
function roceos__assert() {
	local fail=0 f sz mode

	for f in opt/roceos/roceos opt/roceos/www/index.html \
		opt/roceos-ai/server.py opt/roceos-ai/librkllmrt.so \
		etc/systemd/system/roceos.service \
		etc/nginx/sites-available/roceos.conf etc/nginx/ssl/roceos.crt \
		etc/nginx/ssl/roceos.key; do
		[[ -e "${SDCARD}/${f}" ]] || { display_alert "missing ${f}" "$EXTENSION" "err"; fail=1; }
	done

	# 启用链接必须用 -L 判定：目标是【镜像内】绝对路径，宿主机上不存在，
	# 用 -e 会跟随链接误判为缺失。
	for f in roceos.service roceos-ai.service roceos-vision.service; do
		[[ -L "${SDCARD}/etc/systemd/system/multi-user.target.wants/${f}" ]] \
			|| { display_alert "missing wants link ${f}" "$EXTENSION" "err"; fail=1; }
	done

	# service 权限必须是 0644：官方载荷的 roceos.service 是 0666，会让 systemd
	# 每次启动告警 world-writable（实机 2026-12-19 启动日志里唯一非基线错误）。
	for f in roceos.service roceos-ai.service roceos-vision.service; do
		mode=$(stat -c %a "${SDCARD}/etc/systemd/system/${f}" 2>/dev/null)
		[[ "$mode" == "644" ]] \
			|| { display_alert "bad mode on ${f}: ${mode:-missing} (want 644)" "$EXTENSION" "err"; fail=1; }
	done

	[[ -f "${SDCARD}/etc/apt/preferences.d/10-inextos-firmware-conflict" ]] \
		|| { display_alert "apt pin file missing" "$EXTENSION" "err"; fail=1; }
	grep -q '^Pin-Priority: -1' "${SDCARD}/etc/apt/preferences.d/10-inextos-firmware-conflict" \
		|| { display_alert "apt pin priority wrong" "$EXTENSION" "err"; fail=1; }
	grep -q '^Package: firmware-atheros$' "${SDCARD}/var/lib/dpkg/status" \
		|| { display_alert "firmware stub firmware-atheros not installed" "$EXTENSION" "err"; fail=1; }
	grep -q '^Package: firmware-iwlwifi$' "${SDCARD}/var/lib/dpkg/status" \
		|| { display_alert "firmware stub firmware-iwlwifi not installed" "$EXTENSION" "err"; fail=1; }

	[[ -L "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service" ]] \
		|| { display_alert "ttyFIQ0 getty not masked" "$EXTENSION" "err"; fail=1; }
	[[ -L "${SDCARD}/etc/nginx/sites-enabled/roceos.conf" ]] \
		|| { display_alert "nginx site not enabled" "$EXTENSION" "err"; fail=1; }
	[[ -e "${SDCARD}/etc/nginx/sites-enabled/default" ]] \
		&& { display_alert "default site still present" "$EXTENSION" "err"; fail=1; }

	# ── 无线固件按板级 kind 断言 ─────────────────────────────────────────
	case "$ROCEOS_WIRELESS_KIND" in
	ap6275p)
		for f in lib/firmware/ap6275p/fw_bcmdhd.bin lib/firmware/ap6275p/nvram.txt \
			lib/firmware/ap6275p/config.txt; do
			[[ -e "${SDCARD}/${f}" ]] || { display_alert "WiFi(bcmdhd) 缺 ${f}" "$EXTENSION" "err"; fail=1; }
		done
		if [[ -e "${SDCARD}/lib/firmware/ap6275p/fw_bcmdhd.bin" ]]; then
			sz=$(stat -Lc %s "${SDCARD}/lib/firmware/ap6275p/fw_bcmdhd.bin" 2>/dev/null || echo 0)
			(( sz > 102400 )) || { display_alert "fw_bcmdhd.bin 仅 ${sz}B（软链目标不是固件本体）" "$EXTENSION" "err"; fail=1; }
		fi
		if [[ -e "${SDCARD}/lib/firmware/ap6275p/nvram.txt" ]]; then
			sz=$(stat -Lc %s "${SDCARD}/lib/firmware/ap6275p/nvram.txt" 2>/dev/null || echo 0)
			(( sz > 1024 )) || { display_alert "nvram.txt 仅 ${sz}B（指向了转发占位文件）" "$EXTENSION" "err"; fail=1; }
		fi
		;;
	aic8800)
		[[ -d "${SDCARD}/lib/firmware/aic8800" ]] \
			|| { display_alert "AIC8800 固件目录缺失" "$EXTENSION" "err"; fail=1; }
		;;
	esac

	# ── 官方版 roceos-ai 的三条语义断言（H88K 实测结论，收敛后全板受益）──
	if [[ "$ROCEOS_USE_OVERLAY_AI" == "yes" ]]; then
		grep -q '^RestartPreventExitStatus=3' "${SDCARD}/etc/systemd/system/roceos-ai.service" 2>/dev/null \
			|| { display_alert "roceos-ai 缺 RestartPreventExitStatus=3（无模型时每 5 秒崩溃）" "$EXTENSION" "err"; fail=1; }
		grep -q '^Wants=roceos.service' "${SDCARD}/etc/systemd/system/roceos-ai.service" 2>/dev/null \
			&& { display_alert "roceos-ai 仍有 Wants=roceos.service（官方已移除：会让 OTA 假成功）" "$EXTENSION" "err"; fail=1; }
		grep -q 'sys.exit(3)' "${SDCARD}/opt/roceos-ai/server.py" 2>/dev/null \
			|| { display_alert "roceos-ai server.py 不是官方新版（缺 exit(3) 语义）" "$EXTENSION" "err"; fail=1; }
	fi

	# ── 用户态 EEE 关闭件：只允许 DTS 关 EEE（G68 实测：脚本件与 PHY 属性打架）──
	# 1000T EEE 的正确处置是在 PHY 节点写 eee-broken-1000t。用 ethtool 脚本关 EEE
	# 有两个后果：① 开机早期（脚本还没跑）就已经在 LPI 丢帧；② 换内核/换网卡后
	# 脚本还在，属性没了，故障复现但排查方向被带偏。
	local eee_offenders=""
	if [[ -d "${USERPATCHES_PATH}/overlay" ]]; then
		while IFS= read -r -d '' f; do
			grep -qIE 'ethtool[[:space:]].*(--set-eee|-s[[:space:]].*eee|eee[[:space:]]+off)' "$f" 2>/dev/null \
				&& eee_offenders+="$(basename "$f") "
		done < <(find "${USERPATCHES_PATH}/overlay" -type f ! -name 'roceos-payload.tar.gz' -print0 2>/dev/null)
		if [[ -n "$eee_offenders" ]]; then
			display_alert "用户态 EEE 关闭件存在（应由 DTS 的 eee-broken-1000t 关闭）: ${eee_offenders}" \
				"$EXTENSION" "err"
			fail=1
		fi
	fi

	# ── 已废弃的用户态网卡修补件不得回流（T68M 实测清单）──────────────────
	# 这些文件曾用来补 GMAC 时序、关 EEE、hold PHY；后来证明全该由设备树表达。
	# 留着它们会与 DTS 抢同一件事（表现为"改了 DTS 没效果"）。
	if [[ -n "$ROCEOS_STALE_PATHS" ]]; then
		for f in $ROCEOS_STALE_PATHS; do
			[[ -e "${SDCARD}/${f}" ]] \
				&& { display_alert "stale ${f} must not exist（该由设备树表达）" "$EXTENSION" "err"; fail=1; }
		done
	fi

	[[ $fail == 0 ]] || exit_with_error "${ROCEOS_BOARD_LABEL} roceos customization self-check failed"
}

# ══════════════════════════════════════════════════════════════════════════════
# 4) 晚钩子：框架在 post_post_debootstrap_tweaks 之后还会"启用串口控制台"，
#    会把 serial-getty@ttyFIQ0 重新拉起，所以要再屏蔽一次。
# ══════════════════════════════════════════════════════════════════════════════
function roceos__final_pass() {
	local root="${!ROCEOS_FINAL_MOUNT}"
	display_alert "Final-pass: masking ttyFIQ0 getty (${ROCEOS_BOARD_LABEL})" "$EXTENSION" "info"

	# 不自洽就停：晚钩子拿错挂载点时，ln 会静默建到宿主机上，产出假绿。
	[[ -d "${root}/etc/systemd/system" && -d "${root}/usr" ]] \
		|| exit_with_error "final-pass: ${ROCEOS_FINAL_MOUNT}=${root} 不像 rootfs"

	mkdir -p "${root}/etc/systemd/system"
	ln -sf /dev/null "${root}/etc/systemd/system/serial-getty@ttyFIQ0.service"

	[[ -L "${root}/etc/systemd/system/serial-getty@ttyFIQ0.service" ]] \
		|| exit_with_error "ttyFIQ0 mask missing after final pass"
	[[ "$(readlink "${root}/etc/systemd/system/serial-getty@ttyFIQ0.service")" == "/dev/null" ]] \
		|| exit_with_error "ttyFIQ0 mask does not point to /dev/null"
	return 0
}
