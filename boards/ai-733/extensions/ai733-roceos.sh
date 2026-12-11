#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# AI733 板级扩展：装入 roceos 网页后台（iNextOS 网页管理界面）
#
# 移植自 iNextOS 标准线（已实机验证），改动仅三处：
#   ① 函数名/提示换 ai733 前缀；② WiFi 固件段改为 AI733 口径（本板 WiFi 为
#      AP6398S = SDIO 模组，走内核标准 brcmfmac + CONFIG_BRCMFMAC_SDIO=y，固件
#      由 armbian-firmware 提供在 /lib/firmware/brcm/，不做任何私有软链 —— 这与
#      DC-A588 的 AP6275P PCIe + bcmdhd 私有固件是两套，不可混用）；
#   ③ 其余逻辑（服务启用手法、更新防护、ttyFIQ0 收尾）逐行同源。
#
# 为什么用扩展 + post_post_debootstrap_tweaks 这个早期钩子：
#   官方 istorenext 扩展就是在这一阶段启用服务的。T68M 线实测在
#   customize-image.sh 阶段用 `ln -sf` 建的 multi-user.target.wants 链接，
#   钩子内自检通过、但最终镜像里链接消失（被后续流程清掉）。
#   改用官方同款阶段后链接可留存。
#
# 装的东西（与官方 EasePi 镜像逐项一致）：
#   /opt/roceos、/opt/roceos-ai、roceos{,-ai,-vision}.service（并启用）、
#   nginx 站点+证书（移除 default 站点）、Flask 栈
# ══════════════════════════════════════════════════════════════════════════

# 载荷 sha256（必须与 official-roceos.txt 的 payload_sha256 同值，CI 有断言）
ROCEOS_PAYLOAD_SHA256="d71e5e6534ebeb8915ef86a8e468554ebeab410259c44c61c5db0a203ccc24ba"

function post_post_debootstrap_tweaks__ai733_roceos() {
	display_alert "Installing roceos web UI (AI733)" "$EXTENSION" "info"

	local payload="${USERPATCHES_PATH}/overlay/roceos-payload.tar.gz"
	[[ -f "$payload" ]] || exit_with_error "roceos payload not found: ${payload}"
	# 指纹固定断言：不留"以为改了其实没改"的余地
	echo "${ROCEOS_PAYLOAD_SHA256}  ${payload}" | sha256sum -c - || exit_with_error "roceos payload sha256 mismatch"

	local stage
	stage="$(mktemp -d)"
	tar xzf "$payload" -C "$stage"
	for f in opt/roceos/roceos opt/roceos/www/index.html opt/roceos-ai/server.py \
		etc/systemd/system/roceos.service etc/nginx/sites-available/roceos.conf \
		etc/nginx/ssl/roceos.key; do
		[[ -e "${stage}/${f}" ]] || exit_with_error "payload missing ${f}"
	done

	# ── 应用本体 ────────────────────────────────────────────────
	mkdir -p "${SDCARD}/opt" "${SDCARD}/storage"
	rm -rf "${SDCARD}/opt/roceos" "${SDCARD}/opt/roceos-ai"
	cp -a "${stage}/opt/roceos" "${stage}/opt/roceos-ai" "${SDCARD}/opt/"
	mkdir -p "${SDCARD}/opt/roceos/data" "${SDCARD}/opt/roceos/logs"
	chmod +x "${SDCARD}/opt/roceos/roceos" "${SDCARD}/opt/roceos/roceos-vision" 2>/dev/null || true
	for b in "${SDCARD}"/opt/roceos/bin/*; do [[ -e "$b" ]] && chmod +x "$b"; done
	chown -R root:root "${SDCARD}/opt/roceos" "${SDCARD}/opt/roceos-ai" "${SDCARD}/storage"

	# ── systemd 服务 ───────────────────────────────────────────
	for s in roceos.service roceos-ai.service roceos-vision.service; do
		cp -a "${stage}/etc/systemd/system/${s}" "${SDCARD}/etc/systemd/system/"
		if ! grep -q '^\[Install\]' "${SDCARD}/etc/systemd/system/${s}"; then
			printf '\n[Install]\nWantedBy=multi-user.target\n' >> "${SDCARD}/etc/systemd/system/${s}"
		fi
	done

	# ── nginx 站点与证书（default 站点必须移除：它与 roceos.conf 抢 default_server）──
	mkdir -p "${SDCARD}/etc/nginx/ssl" "${SDCARD}/etc/nginx/sites-available" "${SDCARD}/etc/nginx/sites-enabled"
	cp -a "${stage}/etc/nginx/ssl/roceos.crt" "${stage}/etc/nginx/ssl/roceos.key" "${SDCARD}/etc/nginx/ssl/"
	cp -a "${stage}/etc/nginx/sites-available/roceos.conf" "${SDCARD}/etc/nginx/sites-available/"
	ln -sf /etc/nginx/sites-available/roceos.conf "${SDCARD}/etc/nginx/sites-enabled/roceos.conf"
	rm -f "${SDCARD}/etc/nginx/sites-enabled/default"

	# ── 载荷内置固件目录（如有）──────────────────────────────────
	# AI733 WiFi = 板载 AP6398S（SDIO 模组，wifi_chip_type="ap6398s"，宿主 mmc@fe2d0000）。
	# 驱动走内核标准 brcmfmac + CONFIG_BRCMFMAC_SDIO=y（ai-ff fnOS 真值实证），
    # 不是 A588 那种 PCIe bcmdhd 私有固件。固件由 armbian-firmware 直接提供
	# （brcm/brcmfmac4398a0-sdio.*），无需建任何软链 —— 不套 A588 的 ap6275p 手法。
	if [[ -d "${stage}/lib/firmware/aic8800" ]]; then
		mkdir -p "${SDCARD}/lib/firmware"
		cp -a "${stage}/lib/firmware/aic8800" "${SDCARD}/lib/firmware/"
	fi

	# ── Flask 栈（roceos-ai 用）：apt 优先，失败回退载荷内文件 ────
	chroot_sdcard apt-get install -y -qq python3-flask python3-werkzeug python3-jinja2 \
		python3-itsdangerous python3-markupsafe python3-blinker || true
	# 注意：框架的 chroot_sdcard 以 "$*" 拼串后交给 bash -c，引号会被吃掉，
	# 因此必须把「整条命令」作为一个参数传入（否则 python 只收到 -c import → SyntaxError）。
	local flask_test="python3 -c 'import flask, werkzeug, jinja2, itsdangerous, markupsafe, blinker'"
	local flask_out
	if ! flask_out=$(chroot_sdcard "$flask_test" 2>&1); then
		display_alert "Flask stack not importable (apt had no DNS): ${flask_out##*$'\n'}" "$EXTENSION" "warn"
		mkdir -p "${SDCARD}/usr/lib/python3/dist-packages"
		cp -a "${stage}/usr/lib/python3/dist-packages/." "${SDCARD}/usr/lib/python3/dist-packages/"
		flask_out=$(chroot_sdcard "$flask_test" 2>&1) || \
			exit_with_error "Flask stack still not importable after payload fallback: ${flask_out##*$'\n'}"
		display_alert "Flask stack OK after payload fallback" "$EXTENSION" "info"
	fi

	rm -rf "$stage"

	# ── 网卡：全部走设备树（官方写法），扩展不装任何网卡运行时服务 ──
	# AI733 双 GMAC（fe1b0000 / fe1c0000）在 ai-ff fnOS 真值树里均 status=disabled、无 phy-mode，
	# 没有使能方式与 PHY 时序的真值依据；按「以 ai-ff 真值为准」口径不编造运行时补丁。
	# 与 iNextOS 官方板级（easepi-r1/r2/h88k）一致：**没有任何网卡运行时服务**。

	# ── 启用服务 ──────────────────────────────────────────────────────
	# 不用 chroot_sdcard systemctl enable：T68M 线实测在构建容器里
	# 它不会在镜像内生成 multi-user.target.wants 链接——自证因此失败。直接建链接可靠。
	mkdir -p "${SDCARD}/etc/systemd/system/multi-user.target.wants"
	for s in roceos.service roceos-ai.service roceos-vision.service; do
		ln -sf "/etc/systemd/system/${s}" "${SDCARD}/etc/systemd/system/multi-user.target.wants/${s}"
	done

	# ── 防"更新流程删固件"：apt 禁止清单 + 同名空壳包 ──────────────
	# T68M 线实机定位（2026-10）：roceos 的"系统更新/安装依赖"会去装发行版固件包，
	# 而 armbian-firmware 的 control 里 Provides 且 Conflicts 了其中一部分 ——
	# apt 为满足冲突会把 armbian-firmware 整个卸载，连带删掉它管理的固件文件。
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
		Maintainer: iNextOS AI733 <root@localhost>
		Description: Compatibility stub for ${name}
		 Firmware content is provided by armbian-firmware. This stub only
		 satisfies dependency checks from the vendor update flow so that
		 installing it cannot remove armbian-firmware or its firmware files.
		EOF
		dpkg-deb -b "${sdir}" "${SDCARD}/tmp/stub-${name}.deb" >/dev/null
		chroot_sdcard dpkg -i "/tmp/stub-${name}.deb" >/dev/null 2>&1 || \
			display_alert "firmware stub ${name} install failed (non-fatal)" "$EXTENSION" "warn"
		rm -rf "$(dirname "$sdir")"
	done
	rm -f "${SDCARD}"/tmp/stub-*.deb

	# ── 消掉 ttyFIQ0 报错 ──────────────────────────────────────
	# 框架默认启用了 serial-getty@ttyFIQ0。本板设备树自 2026-11-30 起把
	# fiq-debugger 置为 disabled（内核 CONFIG_FIQ_DEBUGGER=y，节点一旦使能就独占
	# uart2 注册成 ttyFIQ0，使 console=ttyS2 静默失效、内核日志全丢），因此
	# /dev/ttyFIQ0 不会出现；若 preset 仍拉起该 getty，只会反复刷
	# "Timed out waiting for device dev-ttyFIQ0.device"。
	# 建 mask 链接（等价 systemctl mask，不依赖 chroot 里跑 systemd）——
	# 现在它是防御性的：设备树若被误改回 okay，也只是没有 ttyFIQ0 而已。
	ln -sf /dev/null "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service"

	# ── 阶段内自证 ────────────────────────────────────────────
	local fail=0
	for f in opt/roceos/roceos opt/roceos/www/index.html \
		opt/roceos-ai/server.py opt/roceos-ai/librkllmrt.so \
		etc/systemd/system/roceos.service \
		etc/nginx/sites-available/roceos.conf etc/nginx/ssl/roceos.crt etc/nginx/ssl/roceos.key; do
		[[ -e "${SDCARD}/${f}" ]] || { display_alert "missing ${f}" "$EXTENSION" "err"; fail=1; }
	done
	# 启用链接必须用 -L 判定：链接目标是【镜像内】绝对路径，宿主机上不存在，
	# 用 -e 会跟随链接而误判为缺失。
	for f in roceos.service roceos-ai.service roceos-vision.service; do
		[[ -L "${SDCARD}/etc/systemd/system/multi-user.target.wants/${f}" ]] || \
			{ display_alert "missing wants link ${f}" "$EXTENSION" "err"; fail=1; }
	done
	for f in etc/apt/preferences.d/10-inextos-firmware-conflict; do
		[[ -f "${SDCARD}/${f}" ]] || { display_alert "missing ${f}" "$EXTENSION" "err"; fail=1; }
	done
	grep -q '^Pin-Priority: -1' "${SDCARD}/etc/apt/preferences.d/10-inextos-firmware-conflict" || { display_alert "apt pin priority wrong" "$EXTENSION" "err"; fail=1; }
	grep -q '^Package: firmware-atheros$' "${SDCARD}/var/lib/dpkg/status" || { display_alert "firmware stub firmware-atheros not installed" "$EXTENSION" "err"; fail=1; }
	[[ -L "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service" ]] || { display_alert "ttyFIQ0 getty not masked" "$EXTENSION" "err"; fail=1; }
	[[ -L "${SDCARD}/etc/nginx/sites-enabled/roceos.conf" ]] || { display_alert "nginx site not enabled" "$EXTENSION" "err"; fail=1; }
	[[ -e "${SDCARD}/etc/nginx/sites-enabled/default" ]] && { display_alert "default site still present" "$EXTENSION" "err"; fail=1; }
	# ── WiFi 固件：AP6398S 走标准 brcmfmac SDIO（CONFIG_BRCMFMAC_SDIO=y）──
	# 固件由 armbian-firmware 提供在 /lib/firmware/brcm/ 下（brcmfmac4398a0-sdio.bin
	# 等，随固件包版本可能有差异）。这里只做「真值可用」的宽松校验：brcm 固件目录
	# 存在且非空即可；具体文件名以 armbian-firmware 实装为准，不写死具体名字
	# （避免像 A588 那样把私有软链名写死导致升级后失效）。
	if [[ -d "${SDCARD}/lib/firmware/brcm" ]]; then
		if ! find "${SDCARD}/lib/firmware/brcm" -type f -name '*.bin' | grep -q .; then
			display_alert "brcm 固件目录无 .bin（AP6398S WiFi 可能不可用）" "$EXTENSION" "warn"
		fi
	else
		display_alert "缺 /lib/firmware/brcm 目录（AP6398S 标准固件未随镜像安装，实机 WiFi 待验）" "$EXTENSION" "warn"
	fi
	[[ $fail == 0 ]] || exit_with_error "ai733 roceos customization self-check failed"

	display_alert "roceos web UI installed and enabled (AI733)" "$EXTENSION" "info"
	return 0
}

# ══════════════════════════════════════════════════════════════════════════
# 晚钩子：框架在 post_post_debootstrap_tweaks 之后还会做"启用串口控制台"等收尾动作，
# 会把 serial-getty@ttyFIQ0 重新启用。因此在 rootfs 仍挂载、框架收尾之后的
# pre_umount_final_image 再施加一次屏蔽（T68M 线同款，已验证链接可留存到最终镜像）。
# ══════════════════════════════════════════════════════════════════════════
function pre_umount_final_image__ai733_roceos() {
	display_alert "Final-pass: masking ttyFIQ0 getty (AI733)" "$EXTENSION" "info"

	# 只建立 mask，指向 /dev/null；框架建的 getty.target.wants 链接不动 ——
	# mask 的存在即足以让该 getty 无法启动（systemd 对 masked 单元拒绝启动）。
	mkdir -p "${SDCARD}/etc/systemd/system"
	ln -sf /dev/null "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service"

	# 最终态断言：mask 必须是符号链接且指向 /dev/null
	[[ -L "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service" ]] || \
		exit_with_error "ttyFIQ0 mask missing after final pass"
	[[ "$(readlink "${SDCARD}/etc/systemd/system/serial-getty@ttyFIQ0.service")" == "/dev/null" ]] || \
		exit_with_error "ttyFIQ0 mask does not point to /dev/null"
	return 0
}
