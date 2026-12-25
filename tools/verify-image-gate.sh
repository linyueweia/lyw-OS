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
#   ⑨ p2: 网口身份（eth_order / udev / interfaces / 默认口 / 驱动黑名单），含死规则反断言
#   ⑩ p2: roceos 收尾（ttyFIQ0 mask / 载荷 / 服务启用 / nginx 站点 / apt 防护 / 空壳包）
#   ⑪ 发行件口径（镜像名 _minimal / rootfs 体积下限 / 8MiB FIT 魔数 / 引导区 DDR 来源 /
#      无 NetworkManager / istorenext 挂接 / smartmontools 包在但不启用 / ethtool 在位）
#   ⑫ p2: 关机路径（契约 [power]：hook 在位可执行 / 解释器在镜像内 / 断电帧逐字节一致 /
#      覆盖 poweroff·halt 且明确排除 reboot）—— 判据空白会让「关机变重启」静默通过
#
# ⑨⑩⑪⑫ 全部由 board.toml 驱动，本脚本内不出现任何一块板的名字。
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
    n.get("bridge_name", "-"),
    # 发行件口径：下面四项决定「装成什么样」。原来只有单板仓各自断言，
    # 收敛后由契约驱动，六板同一套判据。
    "yes" if b.get("minimal") else "no",
    b.get("networking_stack", "-"),
    ",".join(b.get("extensions", [])) or "-",
    w.get("board", {}).get("soc", "-"),
    b.get("release", "-"),
    # ⑫ 关机路径：契约声明了才判（本板 12V 由 MCU 掌权，必须用户态发断电帧）
    w.get("power", {}).get("shutdown_hook", "-"),
    w.get("power", {}).get("shutdown_frame", "-"),
    ",".join(w.get("power", {}).get("shutdown_actions", [])) or "-",
)
PY
)
read -r FDT_REL ETH_ORDER ADMIN_IP ADMIN_IF ADMIN_MASK DEFAULT_IF BLACKLIST ROCEOS_EN \
	BRIDGE_IF MINIMAL NETSTACK EXTS SOC RELEASE \
	SHUTDOWN_HOOK SHUTDOWN_FRAME SHUTDOWN_ACTIONS <<<"$CONTRACT"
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
			pcie:bcmdhd)
				# AP6275P（BCM43752）：vendor 6.1 走 bcmdhd，固件路径编译期写死
				# /lib/firmware/ap6275p/{fw_bcmdhd.bin,nvram.txt,config.txt}。
				# 与 common/roceos-standard.inc 的 roceos__assert 同口径：
				# 三件套齐 + stat -L 解引用验目标体积（fw>100KB、nvram>1KB），
				# 防止软链指向 20 字节的 nvram_ap6275p.txt 转发占位还判绿。
				# 之前缺本分支 → 落到 *) 只查 /lib/firmware 非空 → 镜像门禁对
				# AP6275P 固件零断言，与装机期断言不一致（通用统一标准漏洞）。
				bfail=0
				for f in lib/firmware/ap6275p/fw_bcmdhd.bin \
					lib/firmware/ap6275p/nvram.txt \
					lib/firmware/ap6275p/config.txt; do
					[[ -e "$M2/$f" ]] || { bad "WiFi(bcmdhd) 缺 ${f}"; bfail=1; }
				done
				if [[ -e "$M2/lib/firmware/ap6275p/fw_bcmdhd.bin" ]]; then
					sz=$(stat -Lc %s "$M2/lib/firmware/ap6275p/fw_bcmdhd.bin" 2>/dev/null || echo 0)
					(( sz > 102400 )) && ok "bcmdhd 固件 fw_bcmdhd.bin（${sz} B）" \
						|| { bad "fw_bcmdhd.bin 仅 ${sz}B（软链目标不是固件本体）"; bfail=1; }
				fi
				if [[ -e "$M2/lib/firmware/ap6275p/nvram.txt" ]]; then
					sz=$(stat -Lc %s "$M2/lib/firmware/ap6275p/nvram.txt" 2>/dev/null || echo 0)
					(( sz > 1024 )) && ok "bcmdhd nvram.txt（${sz} B）" \
						|| { bad "nvram.txt 仅 ${sz}B（指向了转发占位文件）"; bfail=1; }
				fi
				(( bfail == 0 )) && ok "AP6275P(bcmdhd) 固件三件套齐且本体有效"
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
		if [[ "$BRIDGE_IF" != "-" ]]; then
			# DSA 桥板（全仓唯一例外 g68-plus）：官方 init-network 首启会抹桥，
			# 所以构建期必须保留桥定义 + 管理地址，且 watchdog 自愈。
			if awk -v i="$ADMIN_IF" -v a="$ADMIN_IP" '
				$1 == "iface" { f = ($2 == i) ; next }
				f && $1 == "address" { print ($2 == a) ? "y" : "n"; exit }' "$IF_F" | grep -qx y; then
				ok "桥板 interfaces: $ADMIN_IF static $ADMIN_IP（官方抹桥，构建期必须给）"
				grep -q "bridge-ports" "$IF_F" \
					&& ok "桥板 interfaces 有 bridge-ports（面板从口在桥内）" \
					|| bad "桥板 interfaces 缺 bridge-ports（面板口不在桥内，首访不可达）"
			elif grep -q "$ADMIN_IP" "$IF_F"; then
				bad "桥板 interfaces 有 $ADMIN_IP 但不在 $ADMIN_IF 段（地址发给没插线的口）"
			else
				bad "桥板 interfaces 无 $ADMIN_IP（官方抹桥且构建期没兜底，首访后台不可达）"
			fi
		else
			# 非桥板：对齐官方 —— 构建期只留 lo，static 100.1 完全由官方
			# istorenext-init-network 首启读 .default-network 写入。绝不写死管理地址。
			if grep -qE "^[[:space:]]*address[[:space:]]+" "$IF_F"; then
				bad "非桥板 interfaces 写死了 static 地址（违背官方：应由 init-network 首启写）"
			elif grep -q "iface lo inet loopback" "$IF_F"; then
				ok "interfaces: 仅 lo 骨架（static 100.1 由官方 init-network 首启写，对齐官方）"
			else
				bad "interfaces 缺 lo 骨架（ifupdown 无合法输入）"
			fi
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
	# 启用链接判「存在」：目标是【镜像内】绝对路径，在宿主上看是悬空的。
	# 单用 -e 会跟随而误判缺失，单用 -L 又漏掉"被换成实文件"的情形，所以两者取或。
	# 构建期 roceos__assert 也判过，这里再判一次是因为「阶段自证通过、最终镜像里丢」
	# 真实发生过（T68M 线 customize-image 阶段建的链接会被后续流程清掉）。
	for _s in roceos roceos-ai roceos-vision; do
		_l="$M2/etc/systemd/system/multi-user.target.wants/${_s}.service"
		if [[ -e "$_l" || -L "$_l" ]]; then
			ok "${_s}.service 已启用（wants 链接）"
		else
			bad "${_s}.service 未启用（multi-user.target.wants 缺链接 ⇒ 开机不启动）"
		fi
	done
	if [[ -e "$M2/etc/nginx/sites-enabled/default" ]]; then
		bad "nginx default 站点仍在（与 roceos.conf 抢 default_server ⇒ nginx 起不来）"
	else
		ok "nginx default 站点已移除"
	fi
	if grep -q '^Pin-Priority: -1' "$M2/etc/apt/preferences.d/10-inextos-firmware-conflict" 2>/dev/null; then
		ok "apt 禁止清单在位（更新流程不能卸掉 armbian-firmware）"
	else
		bad "缺 apt 禁止清单 10-inextos-firmware-conflict（更新会删光固件）"
	fi
	# 空壳包取 2 个代表：全 9 个由构建期 roceos__assert 判，镜像层不重复 9 次，
	# 但也不能一个不判 —— 这两个覆盖 apt 通道与 dpkg 通道各一条。
	for _p in firmware-atheros firmware-iwlwifi; do
		if grep -q "^Package: ${_p}$" "$M2/var/lib/dpkg/status" 2>/dev/null; then
			ok "空壳固件包 ${_p} 已装（依赖检查不会触发危险安装）"
		else
			bad "缺空壳固件包 ${_p}（roceos 更新会尝试装真包 ⇒ 卸载 armbian-firmware）"
		fi
	done
fi

# ── ⑪ 发行件口径（契约驱动：minimal / 网络栈 / 扩展）──────────────────────
# 这一段的判据全部来自单板仓的实机事故，收敛进通用门禁前只有 ai-ii 一家在判。
# 缺了它们，镜像「能起但行为不对」，最难查：
#   · BUILD_MINIMAL 没生效 → 装进 958 包（官方 718）：avahi-autoipd 在 DHCP 失败时
#     塞 169.254 链路本地地址、unattended-upgrades 后台升级并重启 dnsmasq
#     ⇒「网口灯亮、下级设备拿不到 IP、用几小时就掉」
#   · NETWORKING_STACK 没置 none → NetworkManager 抢网口，与 ifupdown/roceos 打架
#   · istorenext-init-network 没挂 networking.service → 首启网络初始化不跑，
#     而它第一句就是 systemctl disable 自己，一次性机会用尽就再也不跑
# 脚本里仍然不出现任何板名：全部读 board.toml 的 [build]/[board] 字段。

# ⑪a 镜像名 / 引导区（只在 <img> 模式：--mounts 没有镜像文件可比）
if [[ -n "${IMG:-}" ]]; then
	_imgbase="$(basename "$IMG")"
	if [[ "$MINIMAL" == "yes" ]]; then
		case "$_imgbase" in
		*_minimal*)
			ok "镜像名含 _minimal（BUILD_MINIMAL 真生效，与官方发布件同口径）"
			;;
		*)
			bad "镜像名不含 _minimal（${_imgbase}）—— BUILD_MINIMAL 没传 yes，装的是官方没有的那一整批包"
			;;
		esac
	fi

	# ⑪b 固件名必须是「整合前的标准写法」：
	#     iNextOSA_<版本>_<Board>_<release>_<branch>_<内核>_<变体>.img
	#   Board 段 = board id 首字母大写、其余原样（lyt-t68m → Lyt-t68m）。
	#   用户手上认的就是这个名字（iNextOSA_26.2.1_Lyt-t68m_trixie_vendor_6.1.115_minimal.img.xz）；
	#   框架升级换了模板、或有人动了 board id，都必须当场红 —— 否则镜像内容对、
	#   名字变了，历史教程与脚本里的路径全部失效，而构建一句错都不报。
	if [[ -n "$BOARD_ID" ]]; then
		_want_board="$(printf '%s' "$BOARD_ID" | awk '{print toupper(substr($0,1,1)) substr($0,2)}')"
		if [[ "$_imgbase" =~ ^iNextOSA_([0-9]+\.[0-9]+\.[0-9]+)_([A-Za-z0-9.-]+)_([a-z0-9]+)_([a-z0-9]+)_([0-9][0-9.]*)(_minimal)?\.img$ ]]; then
			_got_board="${BASH_REMATCH[2]}"
			if [[ "$_got_board" == "$_want_board" ]]; then
				ok "固件名符合标准写法（板名段 ${_got_board} 与 ${BOARD_ID} 一致）"
			else
				bad "固件名板名段 '${_got_board}' ≠ '${_want_board}'（board id 首字母大写）—— 与整合前发布件写法不一致：${_imgbase}"
			fi
		else
			bad "固件名不是标准写法（应为 iNextOSA_<版本>_<Board>_<release>_<branch>_<内核>_<变体>.img）：${_imgbase}"
		fi
	else
		info "未给 BOARD_ID，跳过固件名结构判据（板名段无从比对）"
	fi

	# 引导区：rk35xx 的 u-boot.itb 用 FIT 容器，固定落在 8MiB 偏移。
	# 这条抓的是「构建成功但引导区是空的」——那种镜像刷进去零输出，串口一片黑。
	_magic=$(od -An -tx1 -j $((8 * 1024 * 1024)) -N4 "$IMG" | tr -d ' \n')
	if [[ "$_magic" == "d00dfeed" ]]; then
		ok "8MiB 处 = FIT/FDT 魔数（u-boot 载荷已写进引导区）"
	else
		bad "8MiB 处不是 FIT 魔数（读到 '${_magic}'）—— 引导器未就位，刷机后串口不会有任何输出"
	fi
fi

# ⑪e 引导区 DDR 固件来源（可选：给了 GATE_RKBIN_DIR 才判）
# 为什么可选：blob 清单来自框架缓存 build/cache/sources/rkbin-tools/rk35，
# 手上只有镜像文件时无从比对。给了就真判，没给就打 info —— 明确跳过，不是假绿。
# 这条抓的是「引导区压根没有 DDR 初始化代码」：dtb 全绿、镜像能压出来，
# 刷进去串口全黑（RK35xx 的 idbloader 必须内嵌 ddr blob 才能拉起 DDR）。
if [[ -n "${GATE_RKBIN_DIR:-}" && -n "${IMG:-}" && -d "${GATE_RKBIN_DIR}" ]]; then
	_ddr=$(python3 - "$IMG" "$GATE_RKBIN_DIR" "$SOC" <<'PY'
import glob, os, sys
img, rkdir, soc = sys.argv[1], sys.argv[2], sys.argv[3]
with open(img, "rb") as f:
    f.seek(0x8000)
    region = f.read(0x36000 - 0x8000)      # 只读引导区，不把整个镜像读进内存
hits = []
for p in sorted(glob.glob(os.path.join(rkdir, "%s_ddr_*.bin" % soc))):
    blob = open(p, "rb").read()
    if blob and region.find(blob) >= 0:
        hits.append(os.path.basename(p))
print(",".join(hits) if hits else "-")
PY
)
	if [[ "$_ddr" == "-" ]]; then
		bad "引导区未找到任何 ${SOC}_ddr_*.bin（引导器没内嵌 DDR 初始化代码 ⇒ 刷机后串口全黑）"
	else
		ok "引导区 DDR 固件：${_ddr}（与框架 rkbin 同源）"
	fi
else
	info "未给 GATE_RKBIN_DIR（或不在 <img> 模式），跳过引导区 DDR 固件来源比对"
fi

# ⑪a2 rootfs 体积下限：判**目录实际占用**，不判镜像文件大小。
# 为什么不判 .img：残缺件压出来的 .img 也可能 >500MiB（xz 压缩比 3~4 倍，
# 189MB 的 .xz 对应约 600MB 的 .img），判了也拦不住；判 .xz 才准，但门禁跑在
# 压缩之前。所以直接看 rootfs 里到底装了多少东西。
# 阈值可用 GATE_MIN_ROOTFS_MIB 覆盖 —— 自测造的是空壳假树，必须能调低，
# 否则这条永远红、只能被人无视（"红到没人看"等于没有这条判据）。
_minrootfs="${GATE_MIN_ROOTFS_MIB:-1000}"
_rootmib=$(du -sm "$M2" 2>/dev/null | cut -f1)
if (( ${_rootmib:-0} >= _minrootfs )); then
	ok "rootfs 实际占用 ${_rootmib} MiB ≥ ${_minrootfs} MiB（未见 rootfs 残缺）"
else
	bad "rootfs 仅 ${_rootmib:-0} MiB < ${_minrootfs} MiB —— apt DNS 故障装不全的典型症状，禁止发布"
fi

# ⑪b 网络栈（契约 networking_stack=none ⇒ 官方标准镜像口径：无 NM）
if [[ "$NETSTACK" == "none" ]]; then
	if [[ -e "$M2/usr/sbin/NetworkManager" || -e "$M2/usr/bin/nmcli" ]]; then
		bad "NetworkManager 二进制仍在（契约 networking_stack=none：官方标准镜像不含）"
	else
		ok "无 NetworkManager 二进制（与官方标准镜像一致）"
	fi
	if [[ -e "$M2/etc/systemd/system/multi-user.target.wants/NetworkManager.service" ]]; then
		bad "NetworkManager.service 仍被启用（会接管网口，与 ifupdown/roceos 打架）"
	else
		ok "NetworkManager 未启用"
	fi
	if [[ -e "$M2/etc/NetworkManager/NetworkManager.conf" || -d "$M2/etc/netplan" ]]; then
		bad "NM/netplan 配置残留（官方标准镜像不含）"
	else
		ok "无 NM/netplan 配置残留"
	fi
	_eth=0
	for _e in usr/sbin/ethtool usr/bin/ethtool; do
		[[ -e "$M2/$_e" ]] && { _eth=1; break; }
	done
	if (( _eth == 1 )); then
		ok "ethtool 在位（官方 minimal 基线含它）"
	else
		bad "缺 ethtool（与官方基线不一致；roceos 查链路/关 EEE 会用到）"
	fi
fi

# ⑪c istorenext 首启网络初始化必须真正挂上（契约 [build].extensions 声明了才判）
case ",$EXTS," in
*",istorenext,"*)
	_l="$M2/etc/systemd/system/networking.service.wants/istorenext-init-network.service"
	if [[ -e "$_l" || -L "$_l" ]]; then
		ok "istorenext-init-network 挂接 networking.service（首启会跑网络初始化）"
	else
		bad "istorenext-init-network 未挂 networking.service —— 它第一句就 disable 自己，这次没跑就永远不跑"
	fi
	;;
esac

# ⑪d smartmontools：包在、不启用（六板公共层同口径：只允许 disable，不允许卸载）
if grep -q "^Package: smartmontools$" "$M2/var/lib/dpkg/status" 2>/dev/null; then
	ok "smartmontools 包在（官方发行该包）"
else
	bad "smartmontools 包缺失（官方发行该包，只许禁用、不许卸载）"
fi
if [[ -e "$M2/etc/systemd/system/multi-user.target.wants/smartmontools.service" ]]; then
	bad "smartmontools.service 被启用（eMMC 不支持 SMART ⇒ systemctl --failed 长期挂红）"
else
	ok "smartmontools 未启用（包在、不启用）"
fi

# ⑪f 包集合对等（可选：给了 GATE_BUILD_TREE 才判）
# 比「镜像名含 _minimal」精确：不只判文件名，而是把镜像里**每一个多出来的包**
# 逐一回溯来源（框架 rootfs 清单 / 扩展 add_packages_to_image / 依赖闭包 /
# apt auto-installed），任何无来源的都判红。判据实现在 packages-parity-check.py，
# 它自己的 --selftest 由 verify-all 每轮跑。
# 必须传 --extension：不传就会把扩展带入的包（git/unzip/smartmontools…）当成多余。
if [[ -n "${GATE_BUILD_TREE:-}" && -d "${GATE_BUILD_TREE}" ]] \
	&& [[ -f "$(dirname "$0")/packages-parity-check.py" ]]; then
	_ext_args=()
	for _ef in "${GATE_BUILD_TREE}"/extensions/*.sh \
		"${GATE_BUILD_TREE}"/userpatches/extensions/*.sh; do
		[[ -f "$_ef" ]] && _ext_args+=(--extension "$_ef")
	done
	_plog="${TMPDIR:-/tmp}/pkg-parity.$$.log"
	if python3 "$(dirname "$0")/packages-parity-check.py" \
		--root "$M2" --build-tree "$GATE_BUILD_TREE" --release "$RELEASE" \
		--arch arm64 ${_ext_args[@]+"${_ext_args[@]}"} >"$_plog" 2>&1; then
		ok "包集合与官方 minimal 口径对等（多出的包都有合法来源）"
	else
		bad "包集合与官方 minimal 口径不一致（多出的包无任何合法来源）"
		grep -E '❌|✗|违规' "$_plog" 2>/dev/null | head -12 | sed 's/^/      /'
	fi
	rm -f "$_plog"
else
	info "未给 GATE_BUILD_TREE，跳过包集合对等检查（判据自身的 selftest 仍由 verify-all 跑）"
fi

# ⑫ 关机路径（契约 [power]）：本板 12V 由 MCU 掌权，必须用户态发 i2c 断电帧
#
# 2026-12-12 实机反馈：刷了 ai-ii 最新件，点「关机」整机自己重新上电。查下来那份
# 镜像里**连关机 hook 都没有**，而当时的镜像门禁一条也不看它 —— 判据空白，
# 装漏了照样全绿。这条段的存在理由就是：关机能不能成立，必须由镜像自己证明。
if [[ "$SHUTDOWN_HOOK" != "-" ]]; then
	_hook="$M2/usr/lib/systemd/system-shutdown/$SHUTDOWN_HOOK"
	if [[ ! -f "$_hook" ]]; then
		bad "关机 hook 不在位（usr/lib/systemd/system-shutdown/$SHUTDOWN_HOOK）—— 「点关机」会变成自动重启"
	elif [[ ! -x "$_hook" ]]; then
		bad "关机 hook 不可执行（systemd 只执行可执行文件，权限丢了等于没装）"
	else
		ok "关机 hook 在位且可执行（$SHUTDOWN_HOOK）"
		_shebang=$(head -1 "$_hook")
		_interp=${_shebang#\#!}
		_interp=${_interp%% *}
		# 用 python 判可执行，而不是 [[ -x ]]：镜像里读的是 ext4，Linux 上两者等价；
		# 但本地（Windows/NTFS）没有 POSIX 权限位，[[ -x ]] 恒假，会让正例假红。
		if [[ -n "$_interp" ]] && python3 -c "import os,sys; sys.exit(0 if os.access(sys.argv[1], os.X_OK) else 1)" "$M2$_interp" 2>/dev/null; then
			ok "关机 hook 的解释器在镜像内（$_interp）"
		else
			bad "关机 hook 的 shebang 指向 $_interp，但镜像里没有这个解释器 —— 关机时会静默不执行"
		fi
		# 帧必须逐字节一致（抄错一位 i2c 上就是另一个寄存器，照样没反应）
		_fre=$(python3 - "$SHUTDOWN_FRAME" <<'PY'
import re, sys
toks = re.split(r"[,\s]+", sys.argv[1].strip())
# 允许 0x01 / 0X1 / 01 等写法，但字节顺序与值必须完全一致。
# 只比对"这一串帧"是否连续出现 —— 抄错一位 i2c 上就是另一个寄存器。
out = []
for t in toks:
    h = t.lower()
    if h.startswith("0x"):
        h = h[2:]
    h = h.lstrip("0") or "0"
    out.append("0[xX]0*" + h)
print("[^0-9a-fA-F]+".join(out))
PY
)
		if grep -Eqi "$_fre" "$_hook"; then
			ok "关机帧与契约一致（$SHUTDOWN_FRAME）"
		else
			bad "关机帧与契约不符（应为 $SHUTDOWN_FRAME）—— 帧错了 MCU 不会断轨"
		fi
		# reboot 绝不能发帧，否则「重启」会变成「断电」
		if [[ "$SHUTDOWN_ACTIONS" != "-" ]]; then
			_missing=""
			IFS=',' read -ra _acts <<<"$SHUTDOWN_ACTIONS"
			for _a in "${_acts[@]}"; do
				[[ -n "$_a" ]] && ! grep -q "$_a" "$_hook" && _missing="$_missing $_a"
			done
			if [[ -n "$_missing" ]]; then
				bad "关机 hook 没有覆盖契约要求的动作：$_missing"
			else
				ok "关机 hook 覆盖契约动作（$SHUTDOWN_ACTIONS）"
			fi
			# 只要 hook 关心 poweroff/halt，就必须同样显式拦掉 reboot/kexec：
			# 少了这一步，reboot 也会被断轨。
			if grep -q "reboot" "$_hook"; then
				ok "关机 hook 明确排除了 reboot/kexec"
			else
				bad "关机 hook 没有提到 reboot —— 重启会被当成关机断轨"
			fi
		fi
	fi
else
	info "契约未声明 [power].shutdown_hook，跳过关机路径检查"
fi

echo
if [[ "$FAIL" == 0 ]]; then
	echo "==== ✅ 启动/挂根闭环自证全过 ===="
	exit 0
else
	echo "==== ❌ 有失败项，见上 ===="
	exit 1
fi
