#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# verify-image-gate.sh —— iNextOS(gg) 镜像「能启动 + 能挂根」闭环自证
#
# 为什么需要它
#   board-parity-check.py 证明 DTB 语义对；但它不回答「把这张卡插进板子，
#   u-boot 能不能找到内核、内核能不能找到根」。GF 线踩过
#   `PARTUUID=614e0000-0000 does not exist → (initramfs)`：DTB 全绿、镜像全绿，
#   板子就是起不来。本脚本把「引导器给的 root ↔ p2 实盘 UUID ↔ fstab」
#   三者钉在一起，任一环对不上直接退出非 0。
#
# 两种用法
#   sudo ./verify-image-gate.sh <img>              # 自己做 losetup + 只读挂载
#   sudo ./verify-image-gate.sh --mounts <p1> <p2> # 复用 CI 里已挂载的目录
#                                                  （不重复挂载同一 loop，避免 ro/rw 混挂）
#
# 检查项（每条失败即 fail，不给假绿）
#   ① 分区表 = msdos（仅 <img> 模式）
#   ② p1: boot.scr 在 + 正文引用 armbianEnv.txt
#   ③ p1: armbianEnv.txt 的 fdtfile 指本板 dtb；rootdev=UUID=<p2 实盘>
#   ④ p1: dtb 在且能读出 model（不是空壳/别的板）
#   ⑤ p1: 内核镜像 + initrd 在
#   ⑥ p2: /sbin/init 可执行；/lib/modules 有内容；/lib/firmware 非空
#   ⑦ p2: /etc/fstab 的 / 项为空或 = UUID=<p2 实盘>
#   ⑧ p2: 无线固件按 board.toml 的 [wireless] 断言（bus×driver 决定找哪套固件）
# ══════════════════════════════════════════════════════════════════════════
set -uo pipefail

# ── ⓪ 契约解析：判据全部由 boards/<id>/board.toml 驱动 ─────────────────────
# 为什么挪到最前：旧版把 p1 的 dtb 路径与 fdtfile 写死成 rk3588-dc-a588.dtb，
# 其余五块板跑这条门禁会直接误判「缺 dtb」；而 AI733 独有的 eth_order 契约
# （口序 = PCI BDF、r8168 必须禁用）则**没有任何镜像级判据**——
# 2026-12-12 那次 90 分钟构建正是栽在这里：镜像是对的，判据写死了另一块板。
# 所以：本脚本里不许再出现任何一块板的私有字符串。
BOARD_ID="${BOARD_ID:-}"
BOARD_TOML="${BOARD_TOML:-$(dirname "$0")/../boards/${BOARD_ID}/board.toml}"
if [[ -z "$BOARD_ID" || ! -f "$BOARD_TOML" ]]; then
	echo "  ❌ 必须指定 BOARD_ID（BOARD_TOML=$BOARD_TOML 不存在）—— 判据由契约驱动，不写死任何一块板"
	exit 2
fi

CONTRACT=$(python3 - "$BOARD_TOML" <<'PY'
import sys, tomllib
w = tomllib.load(open(sys.argv[1], "rb"))
b, n, r = w.get("build", {}), w.get("network", {}), w.get("roceos", {})
print(
    b.get("boot_fdt_file", "-"),
    ",".join(n.get("order", [])) or "-",
    n.get("admin_ip", "-"),
    n.get("admin_interface", "-"),
    n.get("admin_netmask", "-"),
    n.get("default_interface", "-"),
    ",".join(n.get("blacklist_modules", [])) or "-",
    "yes" if r.get("extension") else "no",
)
PY
)
read -r FDT_REL ETH_ORDER ADMIN_IP ADMIN_IF ADMIN_MASK DEFAULT_IF BLACKLIST ROCEOS_EN <<<"$CONTRACT"
[[ "$FDT_REL" == "-" ]] && { echo "  ❌ board.toml 缺 [build].boot_fdt_file"; exit 2; }

FAIL=0
ok()   { echo "  ✅ $*"; }
bad()  { echo "  ❌ $*"; FAIL=1; }
info() { echo "  ·  $*"; }

LOOP=""
TMP1=""; TMP2=""
cleanup() {
	sync
	[[ -n "$TMP1" ]] && sudo umount -q "$TMP1" 2>/dev/null
	[[ -n "$TMP2" ]] && sudo umount -q "$TMP2" 2>/dev/null
	[[ -n "$TMP1" ]] && rmdir "$TMP1" 2>/dev/null
	[[ -n "$TMP2" ]] && rmdir "$TMP2" 2>/dev/null
	[[ -n "$LOOP" ]] && sudo losetup -d "$LOOP" 2>/dev/null
	return 0
}
trap cleanup EXIT

if [[ "${1:-}" == "--mounts" ]]; then
	M1="${2:?需要 p1 挂载点}"
	M2="${3:?需要 p2 挂载点}"
	if [[ -z "${P2SRC:-}" ]]; then
		P2SRC=$(findmnt -no SOURCE "$M2" 2>/dev/null)
		# -b 只在真设备上成立。自测（tools/verify-image-gate-selftest.sh）显式给
		# P2SRC + ROOT_UUID 走假目录树，不经过这一支，CI 里的真实路径仍是严格的。
		[[ -b "$P2SRC" ]] || { echo "!! 取不到 p2 块设备（$M2）"; exit 1; }
	fi
	echo "==== 镜像启动/挂根闭环自证（复用挂载）：p1=$M1 p2=$M2 ===="
	info "p2 设备: $P2SRC"
else
	IMG="${1:?usage: verify-image-gate.sh <img> | --mounts <p1> <p2>}"
	[[ -f "$IMG" ]] || { echo "!! 镜像不存在: $IMG"; exit 1; }
	echo "==== 镜像启动/挂根闭环自证：$IMG ===="

	# ① 分区表：MBR 四个分区项类型字节在 446/462/478/494 的 +4；任一 0xEE 即保护 MBR
	#    用 od 而非 xxd：xxd 来自 vim-common，部分 runner 未装
	GPT=0
	for off in 450 466 482 498; do
		[[ "$(od -An -tx1 -j "$off" -N1 "$IMG" | tr -d ' \n')" == "ee" ]] && GPT=1
	done
	if [[ "$GPT" == 1 ]]; then bad "分区表是 GPT（保护 MBR 0xEE）—— 本仓必须是 msdos"
	else ok "分区表非 GPT（msdos）"; fi

	LOOP=$(sudo losetup -f --show -P "$IMG") || { echo "!! losetup 失败"; exit 1; }
	info "loop: $LOOP"
	[[ -b "${LOOP}p1" && -b "${LOOP}p2" ]] || { bad "p1/p2 不存在（写卡后只出整盘节点 → Waiting for root device）"; exit 1; }

	TMP1=$(mktemp -d); TMP2=$(mktemp -d)
	sudo mount -o ro "${LOOP}p1" "$TMP1" || { bad "p1 挂载失败"; exit 1; }
	sudo mount -o ro "${LOOP}p2" "$TMP2" || { bad "p2 挂载失败"; exit 1; }
	M1=$TMP1; M2=$TMP2; P2SRC="${LOOP}p2"
	ok "p1(FAT)/p2(rootfs) 均可挂载"
fi

ROOT_UUID="${ROOT_UUID:-$(sudo blkid -s UUID -o value "$P2SRC" 2>/dev/null)}"
[[ -n "$ROOT_UUID" ]] || { bad "p2 无文件系统 UUID"; exit 1; }
ok "p2 UUID = $ROOT_UUID"

# ── ② boot.scr ──────────────────────────────────────────────
if [[ -f "$M1/boot.scr" ]]; then
	ok "boot.scr 在位（$(stat -c %s "$M1/boot.scr") B）"
	if strings "$M1/boot.scr" | grep -q "armbianEnv.txt"; then
		ok "boot.scr 正文引用 armbianEnv.txt（rootdev 会被读到）"
	else
		bad "boot.scr 未引用 armbianEnv.txt —— armbianEnv 里的 rootdev 不生效"
	fi
else
	bad "p1 缺 boot.scr（u-boot 无脚本可跑）"
fi

# ── ③ armbianEnv.txt ────────────────────────────────────────
ENV="$M1/armbianEnv.txt"
if [[ -f "$ENV" ]]; then
	ok "armbianEnv.txt 在位"
	fdt=$(grep -E '^fdtfile=' "$ENV" | head -1 | cut -d= -f2- | tr -d '\r')
	[[ "$fdt" == "$FDT_REL" ]] \
		&& ok "fdtfile = $fdt（与契约同值）" \
		|| bad "fdtfile = '${fdt:-<空>}'（契约要求 $FDT_REL —— 用错板级 DTB 就是另一块板的硬件描述）"

	rd=$(grep -E '^rootdev=' "$ENV" | head -1 | cut -d= -f2- | tr -d '\r')
	case "$rd" in
		UUID=$ROOT_UUID) ok "rootdev = $rd（与 p2 实盘一致）" ;;
		UUID=*)          bad "rootdev = $rd，与 p2 实盘 UUID=$ROOT_UUID 不一致（换介质即挂错）" ;;
		"")              bad "armbianEnv.txt 无 rootdev（引导器没有根设备）" ;;
		*)               bad "rootdev = $rd 不是 UUID= 形式（写死设备名/占位符）" ;;
	esac
else
	bad "p1 缺 armbianEnv.txt（fdtfile/rootdev 全丢）"
fi

# ── ④ DTB ───────────────────────────────────────────────────
DTB="$M1/dtb/$FDT_REL"
if [[ -f "$DTB" ]]; then
	ok "dtb 在位（$FDT_REL，$(stat -c %s "$DTB") B）"
	if command -v fdtget >/dev/null 2>&1; then
		model=$(fdtget -t s "$DTB" / model 2>/dev/null)
		[[ -n "$model" ]] && ok "dtb model = $model" || bad "dtb 读不出 model（损坏？）"
	else
		info "无 fdtget，跳过 model 检查"
	fi
else
	bad "p1 缺 dtb/$FDT_REL（契约里的 boot_fdt_file 没有落到镜像）"
fi

# ── ⑤ 内核与 initrd ─────────────────────────────────────────
KERN=$(ls "$M1"/Image* "$M1"/vmlinuz* 2>/dev/null | head -1)
[[ -n "$KERN" ]] && ok "内核镜像 $(basename "$KERN")（$(stat -c %s "$KERN") B）" || bad "p1 无 Image/vmlinuz"
INITRD=$(ls "$M1"/uInitrd* "$M1"/initrd.img* 2>/dev/null | head -1)
[[ -n "$INITRD" ]] && ok "initrd $(basename "$INITRD")（$(stat -c %s "$INITRD") B）" || bad "p1 无 uInitrd/initrd.img（挂根多数靠它）"

# ── ⑥ rootfs 基本可启动性 ───────────────────────────────────
[[ -x "$M2/sbin/init" ]] && ok "/sbin/init 可执行" || bad "/sbin/init 缺失或不可执行"
if compgen -G "$M2/lib/modules/*/kernel" >/dev/null 2>&1; then
	ok "/lib/modules 有内核模块"
else
	bad "/lib/modules 为空（驱动全缺）"
fi
if [[ -d "$M2/lib/firmware" ]] && [[ -n "$(ls -A "$M2/lib/firmware" 2>/dev/null)" ]]; then
	ok "/lib/firmware 非空"
else
	bad "/lib/firmware 为空（WiFi/网卡固件全缺）"
fi

# ── ⑦ fstab 根项 ────────────────────────────────────────────
FS="$M2/etc/fstab"
if [[ -f "$FS" ]]; then
	line=$(awk '$1 !~ /^#/ && $2 == "/" {print $1}' "$FS" | head -1)
	if [[ -z "$line" ]]; then
		ok "fstab 无 / 项（root 只由引导器给，不打架）"
	elif [[ "$line" == "UUID=$ROOT_UUID" ]]; then
		ok "fstab / 项 = UUID=$ROOT_UUID（与 p2 实盘一致）"
	else
		bad "fstab / 项 = $line（写死设备名/占位 UUID，换介质进 emergency）"
	fi
else
	info "无 /etc/fstab（允许，root 由引导器给）"
fi

# ── ⑧ 无线固件（按 board.toml 的 [wireless] 判，不再写死某块板的私有路径）──
# 为什么改成通用：旧版只断言 A588 的 /lib/firmware/ap6275p（bcmdhd 点名路径），
# 但 A588 现在走 brcmfmac PCIe；AI733（AP6398S/SDIO）与 T68M（AIC8800）根本没有这一段。
# 结果就是「有无线、实机能用，但镜像门禁一个字都不提」—— 与契约里漏登记是同一类错。
{
	WL=$(python3 -c 'import sys,tomllib
w=tomllib.load(open(sys.argv[1],"rb")).get("wireless",{})
print("yes" if w.get("enabled") else "no", w.get("bus","none"), w.get("chip","none"), w.get("driver","none"), w.get("iface","none"))' "$BOARD_TOML" 2>/dev/null)
	read -r WL_EN WL_BUS WL_CHIP WL_DRV WL_IFACE <<<"$WL"
	if [[ "$WL_EN" != "yes" ]]; then
		info "本板声明无线 enabled=false（chip=$WL_CHIP），跳过固件断言"
	else
		info "无线：chip=$WL_CHIP bus=$WL_BUS driver=$WL_DRV iface=$WL_IFACE"
		case "$WL_BUS:$WL_DRV" in
			sdio:brcmfmac)
				FW=$(compgen -G "$M2/lib/firmware/brcm/brcmfmac*-sdio*.bin" | head -1 || true)
				if [[ -n "$FW" ]]; then
					sz=$(stat -Lc %s "$FW" 2>/dev/null || echo 0)
					(( sz > 10240 )) && ok "brcmfmac SDIO 固件 $(basename "$FW")（${sz} B）" \
						|| bad "$(basename "$FW") 仅 ${sz}B（软链目标不是固件本体）"
				else
					bad "缺 brcm/brcmfmac*-sdio*.bin（$WL_CHIP 加载必失败 → 无线不可用）"
				fi
				;;
			sdio:aic8800)
				n=$(find "$M2/lib/firmware/aic8800" -type f -name '*.bin' 2>/dev/null | wc -l)
				(( n > 0 )) && ok "aic8800 固件 ${n} 个" || bad "缺 /lib/firmware/aic8800/*.bin"
				;;
			pcie:brcmfmac)
				FW=$(compgen -G "$M2/lib/firmware/brcm/brcmfmac*-pcie*.bin" | head -1 || true)
				if [[ -n "$FW" ]]; then
					sz=$(stat -Lc %s "$FW" 2>/dev/null || echo 0)
					(( sz > 10240 )) && ok "brcmfmac PCIe 固件 $(basename "$FW")（${sz} B）" \
						|| bad "$(basename "$FW") 仅 ${sz}B"
				else
					bad "缺 brcm/brcmfmac*-pcie*.bin（$WL_CHIP 加载必失败）"
				fi
				;;
			pcie:mt7915e)
				n=$(find "$M2/lib/firmware/mediatek" -type f \( -name 'mt7916*' -o -name 'mt7915*' \) 2>/dev/null | wc -l)
				(( n > 0 )) && ok "MT7916 固件 ${n} 个" || bad "缺 /lib/firmware/mediatek/mt7916*（mt7915e 加载必失败）"
				;;
			*)
				info "未知无线组合 bus=$WL_BUS driver=$WL_DRV，只做目录非空检查"
				[[ -n "$(ls -A "$M2/lib/firmware" 2>/dev/null)" ]] && ok "/lib/firmware 非空" \
					|| bad "/lib/firmware 为空"
				;;
		esac
	fi
}

# ── ⑨ 网口身份（契约驱动：eth_order / udev / interfaces / 默认口 / 驱动黑名单）──
# 事实链（2026-12-11 实机）：口名不对 → istorenext 的 `grep ^eth` 找不到口 →
# 它开头就 disable 自己（一次性机会用尽）→ 管理地址从未落地 → 网卡灯亮但
# 192.168.100.1 永远进不去。DTB 全绿、镜像"能启动"与这个症状完全同形，
# 所以判据必须落在 rootfs 实体上，且断言值只能来自 board.toml ——
# 写死过一次就必然漂：AI733 的旧断言写的是 fe1b0000.ethernet（出厂 disabled 的 gmac），
# 而那两个口实际是 PCIe 上的两颗 RTL8168h。
if [[ "$ETH_ORDER" == "-" ]]; then
	info "本板未声明 [network].order，跳过网口身份断言"
else
	IFS=, read -ra ORDER_ARR <<<"$ETH_ORDER"
	ORDER_F="$M2/etc/eth_order"
	if [[ -f "$ORDER_F" ]]; then
		got=$(tr -d '\r' <"$ORDER_F" | head -1)
		[[ "$got" == "$ETH_ORDER" ]] \
			&& ok "eth_order = $got（与契约同值，共 ${#ORDER_ARR[@]} 口）" \
			|| bad "eth_order = '$got'（契约要求 $ETH_ORDER —— 顺序变了就是 eth0 换了另一颗网卡）"
	else
		bad "缺 /etc/eth_order（改名脚本无输入，PCIe 口停留在 enP* 名）"
	fi

	RULE="$M2/etc/udev/rules.d/70-persistent-net.rules"
	if [[ -f "$RULE" ]]; then
		i=0
		for dev in "${ORDER_ARR[@]}"; do
			grep -q "KERNELS==\"$dev\", NAME:=\"eth$i\"" "$RULE" \
				&& ok "udev: $dev → eth$i" \
				|| bad "udev 缺「$dev → eth$i」（改名不生效且不报错）"
			i=$((i + 1))
		done
		# 反向断言：规则里不许出现契约没声明的口（典型是已 disabled 的 gmac 遗留死规则）
		while read -r dev; do
			[[ -z "$dev" ]] && continue
			case ",$ETH_ORDER," in
				*",$dev,"*) ;;
				*) bad "udev 规则引用了契约未声明的口 $dev（永不 probe 成功 ⇒ 死规则）" ;;
			esac
		done < <(grep -o 'KERNELS=="[^"]*"' "$RULE" 2>/dev/null | cut -d'"' -f2 | sort -u)
	else
		bad "缺 /etc/udev/rules.d/70-persistent-net.rules（PCIe 口不会变成 eth0/eth1）"
	fi

	IF_F="$M2/etc/network/interfaces"
	if [[ -f "$IF_F" ]]; then
		if awk -v i="$ADMIN_IF" -v a="$ADMIN_IP" '
			$1 == "iface" { f = ($2 == i) ; next }
			f && $1 == "address" { print ($2 == a) ? "y" : "n"; exit }' "$IF_F" | grep -qx y; then
			ok "interfaces: $ADMIN_IF static $ADMIN_IP（首访地址落在契约声明的口）"
		elif grep -q "$ADMIN_IP" "$IF_F"; then
			bad "interfaces 有 $ADMIN_IP 但不在 $ADMIN_IF 段（地址发给没插线的口）"
		else
			bad "interfaces 无 $ADMIN_IP（首访后台不可达）"
		fi
	else
		bad "缺 /etc/network/interfaces"
	fi

	DNF="$M2/root/.default-network"
	if [[ -f "$DNF" ]] && grep -qx "DEFAULT_INTERFACE=$DEFAULT_IF" "$DNF"; then
		ok ".default-network = DEFAULT_INTERFACE=$DEFAULT_IF"
	else
		bad ".default-network 不是 DEFAULT_INTERFACE=$DEFAULT_IF（首启会选错口）"
	fi

	# 驱动黑名单：私有驱动读不到 EEPROM MAC 时每次 probe 生成随机地址 ⇒ roceos 按 MAC
	# 认口 ⇒ 每次重启口序错乱。契约里声明的，必须真的被 install … /bin/false 拦住。
	if [[ "$BLACKLIST" != "-" ]]; then
		IFS=, read -ra BL_ARR <<<"$BLACKLIST"
		for m in "${BL_ARR[@]}"; do
			if grep -qsE "^[[:space:]]*install[[:space:]]+$m[[:space:]]+/bin/false" "$M2"/etc/modprobe.d/*.conf; then
				ok "驱动黑名单：$m 已被 install /bin/false 拦住"
			else
				bad "$m 未被拦（/etc/modprobe.d 缺 install $m /bin/false）—— 随机 MAC ⇒ 重启口序错乱"
			fi
		done
	fi
fi

# ── ⑩ roceos 平台收尾（仅契约声明了 roceos 扩展时判）────────────────
if [[ "$ROCEOS_EN" == "yes" ]]; then
	MASK="$M2/etc/systemd/system/serial-getty@ttyFIQ0.service"
	if [[ -L "$MASK" && "$(readlink "$MASK")" == "/dev/null" ]]; then
		ok "ttyFIQ0 getty 已 mask（fiq-debugger disabled ⇒ 该设备永不出现，不 mask 开机空等 90s）"
	else
		bad "serial-getty@ttyFIQ0.service 未 mask（开机 90s 超时，且 console=ttyS2 有被抢风险）"
	fi
	if [[ -d "$M2/opt/roceos" && -n "$(ls -A "$M2/opt/roceos" 2>/dev/null)" ]]; then
		ok "roceos 载荷已就位（/opt/roceos）"
	else
		bad "缺 /opt/roceos 或为空（web 后台起不来）"
	fi
	[[ -f "$M2/etc/systemd/system/roceos.service" ]] \
		&& ok "roceos.service 在位" \
		|| bad "缺 etc/systemd/system/roceos.service"
	if [[ -f "$M2/etc/nginx/sites-available/roceos.conf" ]]; then
		ok "nginx 站点 roceos.conf 在位"
	else
		bad "缺 etc/nginx/sites-available/roceos.conf（后台 80/443 无站点）"
	fi
fi

echo
if [[ "$FAIL" == 0 ]]; then
	echo "==== ✅ 启动/挂根闭环自证全过 ===="
	exit 0
else
	echo "==== ❌ 有失败项，见上 ===="
	exit 1
fi
