#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# tools/verify-all.sh —— 全仓统一自检闸门（推之前必须全绿；CI 的 gate job 同口径）
#
# 为什么存在：7 个兄弟仓各有一份自己的 verify-all.sh / 自检散落在 CI 里，
# 结果同一件事有三种判法、四个版本。这里收敛成**一份**：
#
#   1) 语法     所有板级 csc、板级扩展、tools 下的 shell：bash -n
#               tools 下的 python：py_compile
#   2) 契约     board.toml → csc 生成物一致 + 分区表/公共字段/网口身份/取证件
#   3) 自测     每道门禁的 --selftest（负例不响 = 判据没在干活）
#   4) 真值     各板 truth/SHA256SUMS 逐条校验（由 contract-gate 覆盖）
#   5) 编译     --with-dtb 时：逐板抓 vendor include 链 → cpp+dtc → 通用+专属判据
#   6) 骨架自证 CI 里必须有的边界（分区表断言、-@、fetch 链、pin 唯一）
#
# 诚实约束：本闸门全绿 ≠ 实机能起。唯一判据是插卡/烧录后串口到
#   `Reached target multi-user.target`。DTB 绿只证明语义自洽。
#
# 用法：
#   bash tools/verify-all.sh                 # 离线（无网络，最快）
#   bash tools/verify-all.sh --with-dtb      # 含逐板真实编译（需要网络抓内核头）
#   bash tools/verify-all.sh --board ai-733 --with-dtb   # 只跑一块板
# 退出码 0 = 可 push。
# ══════════════════════════════════════════════════════════════════════════════
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WITH_DTB=0
ONLY_BOARD=""
while [[ $# -gt 0 ]]; do
	case "$1" in
		--with-dtb) WITH_DTB=1 ;;
		--board) ONLY_BOARD="${2:-}"; shift ;;
		-h|--help) sed -n '2,25p' "$0"; exit 0 ;;
		*) echo "未知参数: $1" >&2; exit 2 ;;
	esac
	shift
done

TMPD="$(mktemp -d)"
trap 'rm -rf "$TMPD"' EXIT
PASS=0; FAIL=0; FAILED=()
ok()  { PASS=$((PASS+1)); printf '  \033[32m✓\033[0m %s\n' "$*"; }
bad() { FAIL=$((FAIL+1)); FAILED+=("$*"); printf '  \033[31m✗\033[0m %s\n' "$*"; }
run() { local t="$1"; shift; if "$@" >"$TMPD/o" 2>&1; then ok "$t"; else bad "$t"; sed 's/^/      /' "$TMPD/o" | tail -8; fi; }
runs(){ local t="$1" c="$2"; if bash -c "$c" >"$TMPD/o" 2>&1; then ok "$t"; else bad "$t"; sed 's/^/      /' "$TMPD/o" | tail -8; fi; }

boards=()
for d in boards/*/; do
	[[ -f "$d/board.toml" ]] && boards+=("$(basename "$d")")
done
[[ -n "$ONLY_BOARD" ]] && boards=("$ONLY_BOARD")

echo "==== 0) 板清单（${#boards[@]} 块：${boards[*]}）===="
for b in "${boards[@]}"; do
	[[ -f "boards/$b/board.toml" ]] && ok "boards/$b/board.toml" || bad "boards/$b 缺 board.toml"
done

echo
echo "==== 1) 语法 ===="
for b in "${boards[@]}"; do
	f="boards/$b/config/boards/$b.c"sc
	[[ -f "$f" ]] && run "bash -n $f" bash -n "$f"
	for s in boards/"$b"/extensions/*.sh; do
		[[ -e "$s" ]] && run "bash -n $s" bash -n "$s"
	done
done
for s in tools/*.sh; do run "bash -n $s" bash -n "$s"; done
for f in tools/*.py tools/boards/*.py tools/lib/*.py; do
	run "py_compile $(basename "$f")" python3 -m py_compile "$f"
done
# 语法过 ≠ 能加载：脚本搬了目录、import 断了，py_compile 全绿、真跑才炸。
run "import-smoke（全部脚本可加载）" python3 tools/import-smoke.py
# 合仓后每个板目录多了一层（boards/<id>/），文档里 ../tools/ ../.github 这类
# 相对引用会静默指向不存在的路径 —— 机械扫一遍，不靠人看。
run "文档相对链接（无断链）" python3 tools/link-audit.py
# link-audit 只管 ./ ../ 这类**相对**写法；文档里"仓根相对"的行内代码路径
# （`tools/verify-image.sh`、`patch/kernel/.../dt/`）是另一类，当年在飞牛仓
# 一次就暴露 60+ 处指空。两条判据各管一半，别指望一条覆盖另一条。
run "文档点名件在位（仓根相对路径）" python3 tools/doc-path-lint.py
run "文档点名件自测（负例不响 = 判据没在干活）" python3 tools/doc-path-lint.py --selftest

# 本仓的目的是「加一块板 = 照骨架填」，所以必须有一条判据判「每块板长得是不是同一副
# 样子」：目录五件套 / 四份说明件 / 文档四事实 / 五个必表态键 / 取证自洽 /
# 不继承别人取证 / 判据真能自测。contract-gate 判字段取值，这条判骨架形态，不重叠。
run "标准板骨架（八条，六板一致）" python3 tools/framework-lint.py
run "标准板骨架自测（负例不响 = 判据没在干活）" python3 tools/framework-lint.py --selftest

# 2026-12 真事：dispatch task=build 时 dtb 被自己的 if 跳过，下游 6 个整机构建
# 被连带 skipped，run 却报 success —— 流水线什么都没干而结论是绿。按 GHA 真实
# 语义把场景全推演一遍，这类「假成功」在本地/CI 都得红。
run "编排推演（依赖 skipped 会静默连带跳过下游）" python3 tools/workflow-plan-lint.py
run "编排推演自测（负例不响 = 判据没在干活）" python3 tools/workflow-plan-lint.py --selftest

# 2026-12 真事：stage.py 改落盘根（patch/kernel → kernel），workflow 里一行"只为打印"
# 的 find build/userpatches/patch 没跟着改，set -e 把六块板 9 秒全按失败终止。
# 布局一改，任何读路径的东西都是消费者 —— 真铺一棵树，逐个核对 workflow 引用的路径。
run "布局消费者（workflow 引用的 userpatches 路径真的存在）" python3 tools/layout-lint.py
run "布局消费者自测（负例不响 = 判据没在干活）" python3 tools/layout-lint.py --selftest

# 策划器决定「跑哪几块板」：单板分片、共享层才全量、boards/ 下漏 board.toml 即红。
run "策划器自测（单板分片/共享层全量/漏板即红）" python3 tools/plan-boards.py --selftest
# 新板接入必须「加配置就能进 CI」：造一块板 → 生成 → 门禁识别 → 策划器纳入。
run "新板接入自测（造板→生成→门禁→策划器）" python3 tools/newboard.py --selftest
# 镜像门禁是「最后一公里」判据：造两棵假树证明 ④/⑨/⑩ 真的会红。
run "镜像门禁自测（含 7 负例）" python3 tools/verify-image-gate-selftest.py

echo
echo "==== 2) 契约（生成物一致 + 分区表统一 + 网口身份 + 取证件）===="
run "genboard --check"        python3 tools/genboard.py --check
run "contract-gate --selftest" python3 tools/contract-gate.py --selftest
run "contract-gate"            python3 tools/contract-gate.py
run "official-parity-gate --selftest" python3 tools/official-parity-gate.py --selftest
run "official-parity-gate（官方偏离登记）" python3 tools/official-parity-gate.py

echo
echo "==== 2b) 板级 DTS 语法门（与 CI 的 dts job 同一条命令）===="
# 之前这里只跑 dts-lint --selftest，没有逐板跑真实文件 —— 结果 CI 上 H88K/DC-A588
# 因为「合法 cells 表达式被判非法」直接红，本地却全绿（假绿比红更贵）。
for b in "${boards[@]}"; do
	f="$(ls boards/"$b"/dts/*.dts 2>/dev/null | head -1)"
	[[ -n "$f" ]] && run "$b dts-lint" python3 tools/dts-lint.py "$f"
done
# 6.1 跨内核契约静态门：新板必须 0 ERROR；历史板只在 kernel-contract-allowlist.toml 逐条豁免
run "kernel-contract-check（6.1 契约 + 历史豁免台账）" python3 tools/kernel-contract-check.py --all

echo
echo "==== 2c) 公共钩子实跑（假 SDCARD，不需要构建/刷机）===="
# 公共层的「构建期断言」只有在真构建时才会执行；钩子自己写错（heredoc 变量被吃掉、
# 断言写反、链接没建）却要等整机镜像跑完才暴露。hooks-sim 直接 source 公共层、
# 把钩子跑在临时根目录上，几秒钟就能证明产物对 —— 与实机无关，也不需要实机。
run "hooks-sim（6 板钩子产物）" python3 tools/hooks-sim.py

echo
echo "==== 2d) 构建树铺盘（DTS/补丁/扩展真的会被框架看到）===="
# 合仓后最容易漏的一环：文件都在 boards/ 里，却没人铺到 armbian 的固定位置。
# 后果是"整机构建成功、但用的是默认 DTB"——板级适配静默失效，没有任何报错。
run "stage --selftest（7 负例必报红）" python3 tools/stage.py --selftest
run "stage 六板布局（--all）"          python3 tools/stage.py --all --check
for b in "${boards[@]}"; do
	run "stage 单板隔离：$b" python3 tools/stage.py --board "$b" --check
done
# extras 钩子被内联进 csc 后，构建树里没有 boards/<id>/ 这一层 —— 钩子取板级
# 静态件必须走 ${USERPATCHES_PATH}/assets/。铺错的话真构建要跑到 customize-image
# 阶段才 exit_with_error（约 90 分钟末尾）。这里把钩子装到假 rootfs 实跑一遍。
run "extras-sim（板级钩子在构建树里真能装成）" python3 tools/extras-sim.py

echo
echo "==== 2e) roceos 扩展实跑（假载荷装到假 rootfs，不构建）===="
# 扩展里的断言只有真构建才执行；写错了要等 90 分钟整机才知道。
# 这一步用最小假载荷把同一段代码跑一遍（Windows 下跳过 [[ -L ]] 类断言，
# 链接语义由 Linux/CI 跑完整钩子验证）。
if [[ "$(uname -s)" == MINGW* || "$(uname -s)" == MSYS* ]]; then
	run "roceos-sim 代表板：dc-a588" python3 tools/roceos-sim.py dc-a588
else
	run "roceos-sim 六板全跑"        python3 tools/roceos-sim.py
fi
# 负例自测：把归一化后的 service 权限打回官方载荷的 0666，断言必须报红。
# Windows 的 chmod 不改 mode，本机只打印跳过并 rc=0；Linux/CI 真执行。
run "roceos-sim 权限负例自测"     python3 tools/roceos-sim.py --selftest

echo
echo "==== 3) 门禁自测（负例不响 = 判据没在干活）===="
for t in dts-lint console-rootfs-gate hardware-truth-gate gpt-fix \
         packages-parity-check factory-parity-audit pin-map-audit \
         spec-pins-crosscheck reverify-factory mk-release \
         dtb-extract factory-facts kernel-contract-check dts-skeleton adapt-board; do
	[[ -f "tools/$t.py" ]] || continue
	if grep -q -- "--selftest" "tools/$t.py"; then
		run "$t --selftest" python3 "tools/$t.py" --selftest
	fi
done
run "publish-release --selftest" bash tools/publish-release.sh --selftest
[[ -f tools/boards/generic-parity-check.py ]] && \
	run "generic-parity-check --selftest" python3 tools/boards/generic-parity-check.py --selftest
for b in "${boards[@]}"; do
	p="tools/boards/$b-parity-check.py"
	[[ -f "$p" ]] && run "$b parity --selftest" python3 "$p" --selftest
done

echo
echo "==== 4) roceos pin 唯一性 ===="
runs "official-roceos.txt 有 version/payload_url/payload_sha256" \
     "grep -q '^version:' official-roceos.txt && grep -q '^payload_url:' official-roceos.txt && grep -q '^payload_sha256:' official-roceos.txt"
runs "last-upstream-sha 为纯 40 位 SHA" \
     "python3 -c \"import re;s=open('last-upstream-sha').read().strip();assert re.fullmatch(r'[0-9a-f]{40}',s),repr(s)\""
if [[ ${#boards[@]} -gt 1 ]]; then
	runs "没有第二份 official-roceos.txt（pin 必须全仓唯一）" \
	     "test \$(find . -name 'official-roceos.txt' -not -path './legacy/*' | wc -l) -eq 1"
fi
for b in "${boards[@]}"; do
	for e in boards/"$b"/extensions/*.sh; do
		[[ -e "$e" ]] || continue
		if grep -q 'ROCEOS_PAYLOAD_SHA256' "$e"; then
			run "$b 扩展 pin 与 txt 同值（$(basename "$e")）" \
				bash -c "grep -qF \"\$(sed -n 's/^payload_sha256:[[:space:]]*//p' official-roceos.txt | head -1)\" '$e'"
		fi
	done
done

echo
echo "==== 5) CI 骨架自证（防本地/CI 口径漂移）===="
WF=".github/workflows/build.yml"
# 先解析再断言：workflow 一旦不是合法 YAML，GitHub 侧根本不会生成 job
# （run=failure 但 /jobs 返回 total_count:0），后面的字符串匹配全都会在
# 一个坏文件上"部分通过"，把解析错误伪装成别的毛病。顺序不能颠倒。
runs "CI 文件可被 YAML 解析（否则 GitHub 侧 0 个 job）" \
	"python3 -c 'import yaml,sys;yaml.safe_load(sys.stdin)' < '$WF'"
for j in gate upstream roceos dtb build publish; do
	runs "CI 含 job: $j" "grep -qE '^  ${j}:' '$WF'"
done
# roceos 跟版 job 在 9203589d 合仓时整段被漏掉，官方 3.0.20 十几天没跟上而没人发现。
# 这两条把它钉死：版本核对 + 自动跟版都必须真的接在 CI 里。
runs "CI 跑 roceos 版本核对（check-roceos.py）" "grep -q 'tools/check-roceos.py' '$WF'"
# 2026-12-20：合仓版 build.needs 漏了 roceos，#231 出现 roceos 还没跑完整机构建
# 就开跑了。判据：全仓与每板工作流的 build 都必须等 roceos + DTB 成功才跑。
runs "CI 整机构建等 roceos+DTB 通过（全仓+每板）" \
	'for f in .github/workflows/build.yml .github/workflows/board-*.yml; do grep -q "needs: \[gate, upstream, roceos, dtb\]" "$f" && grep -q "needs.roceos.result == .success. && needs.dtb.result == .success." "$f" || exit 1; done'
runs "CI 跑 roceos 跟版（roceos-sync.py）"     "grep -q 'tools/roceos-sync.py' '$WF'"
# 2026-12-20：核对已一致后 sync 仍二次打官方接口，runner 瞬时不可达 4 次超时把整条
# 构建链判红（run #229）。两条钉死：一致时跳过跟版、落后时复用核对结果不重复查询。
runs "CI roceos 一致时跳过跟版（need_sync 门控）" "grep -q 'steps.ver.outputs.need_sync' '$WF'"
runs "CI roceos 跟版复用核对结果（--latest-json）" "grep -q -- '--latest-json' '$WF' && grep -q -- '--emit-latest' '$WF'"
runs "CI 跑 contract-gate"            "grep -q 'tools/contract-gate.py' '$WF'"
runs "CI 跑 official-parity-gate"     "grep -q 'tools/official-parity-gate.py' '$WF'"
runs "CI 跑 link-audit（文档断链）"    "grep -q 'tools/link-audit.py' '$WF'"
runs "CI 跑编排推演"                "grep -q 'workflow-plan-lint.py' '$WF'"
runs "CI 跑布局消费者"              "grep -q 'layout-lint.py' '$WF'"
runs "CI 跑 extras-sim（板级钩子）"     "grep -q 'tools/extras-sim.py' '$WF'"
runs "CI 跑镜像门禁自测"              "grep -q 'verify-image-gate-selftest.py' '$WF'"
runs "CI 跑 gen --check"              "grep -q 'genboard.py --check' '$WF'"
runs "CI dtb 用 dtc -@"               "grep -q 'dtc -@' '$WF'"
runs "CI 用 fetch_dts_chain（不拉 250MB 全仓）" "grep -q 'fetch_dts_chain.py' '$WF'"
runs "CI 整机构建前先 stage 铺树"      "grep -q 'tools/stage.py' '$WF'"
runs "CI 传 ENABLE_EXTENSIONS（不串板）" "grep -q 'ENABLE_EXTENSIONS' '$WF'"
runs "CI 编译后跑镜像自证"             "grep -q 'verify-image-gate.sh' '$WF'"
runs "CI 有发布环节（调用 tools/publish-release.sh）" "grep -q 'tools/publish-release.sh' '$WF'"
runs "发布脚本真建 Release（release create）" "grep -q 'release create' tools/publish-release.sh && grep -q 'gh' tools/publish-release.sh"
runs "发布脚本滚动覆盖（固定 latest + cleanup-tag）" "grep -q -- '--latest=false' tools/publish-release.sh && grep -q 'cleanup-tag' tools/publish-release.sh"
runs "CI 发布前先压 xz + 双 sha"        "grep -q 'xz -T0' '$WF' && grep -q '\.xz\.sha' '$WF'"
# 注意下面这条的引号层级：外层是双引号，写 \"\$f\" 会被外层**先展开成空串**，
# 于是判据变成 `grep -q '...' ""`，任何仓都必然红 ——
# 「判据永远红」和「判据永远绿」一样坏，都会训练人忽略它。用单引号，让 $f 活到内层。
runs "每板工作流也带发布（不是只有 build.yml 有）" \
	'for f in .github/workflows/board-*.yml; do grep -q "tools/publish-release.sh" "$f" || exit 1; done'
runs "CI matrix 按板展开"             "grep -q 'matrix:' '$WF' && grep -q 'fromJSON' '$WF'"
runs "CI plan 传 GITHUB_BEFORE（push 只构改动板）" "grep -q 'GITHUB_BEFORE' '$WF'"
runs "无任何 actions/cache（worktree 指针会悬空）" "! grep -q 'actions/cache' '$WF'"

echo
if [[ "$WITH_DTB" -eq 1 ]]; then
	echo "==== 6) 逐板真实编译 + 判据 ===="
	for b in "${boards[@]}"; do
		kd="$TMPD/kern-$b"
		mkdir -p "$kd/arch/arm64/boot/dts/rockchip"
		if ! cp boards/"$b"/dts/*.dts* "$kd/arch/arm64/boot/dts/rockchip/" 2>/dev/null; then
			bad "$b 缺 dts 文件"; continue
		fi
		cp common/dts/*.dtsi "$kd/arch/arm64/boot/dts/rockchip/" 2>/dev/null || true
		dts="$(ls boards/"$b"/dts/*.dts | head -1)"
		base="$(basename "$dts")"
		if ! python3 tools/fetch_dts_chain.py "$kd" "$dts" >"$TMPD/f-$b.log" 2>&1; then
			bad "$b include 链抓取失败"; sed 's/^/      /' "$TMPD/f-$b.log" | tail -4; continue
		fi
		ok "$b include 链（$(grep -c '^  +' "$TMPD/f-$b.log") 个文件）"
		if ( cd "$kd" && cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
				-I scripts/dtc/include-prefixes -I arch/arm64/boot/dts/rockchip \
				-I include/dt-bindings -I include \
				"arch/arm64/boot/dts/rockchip/$base" -o b.prev ) >"$TMPD/c-$b.log" 2>&1; then
			ok "$b cpp"
		else
			bad "$b cpp 失败"; sed 's/^/      /' "$TMPD/c-$b.log" | tail -6; continue
		fi
		if ( cd "$kd" && dtc -@ -I dts -O dtb -o b.dtb b.prev ) >"$TMPD/d-$b.log" 2>&1; then
			ok "$b dtc -@（$(stat -c%s "$kd/b.dtb") B）"
		else
			bad "$b dtc 失败"; grep -vi warning "$TMPD/d-$b.log" | tail -6 | sed 's/^/      /'; continue
		fi
		BOARD_ID="$b" run "$b 通用判据" python3 tools/boards/generic-parity-check.py "$kd/b.dtb"
		p="tools/boards/$b-parity-check.py"
		[[ -f "$p" ]] && run "$b 专属判据" python3 "$p" "$kd/b.dtb"
		run "$b 控制台/挂根门禁" python3 tools/console-rootfs-gate.py "$kd/b.dtb"
		# 全树审计按 gates.audit 选工具：跨内核线的基线不能拿 vendor 口径硬比
		audit="$(python3 -c "import tomllib;print(tomllib.load(open('boards/$b/board.toml','rb'))['gates'].get('audit','none'))")"
		truth="$(python3 -c "import tomllib;print(tomllib.load(open('boards/$b/board.toml','rb'))['truth'].get('dtb',''))")"
		if [[ "$audit" == "factory-parity" && -n "$truth" && -f "boards/$b/$truth" ]]; then
			run "$b 全树审计（factory-parity）" python3 tools/factory-parity-audit.py "boards/$b/$truth" "$kd/b.dtb"
		elif [[ "$audit" == "hardware-truth" && -n "$truth" && -f "boards/$b/$truth" ]]; then
			run "$b 全树审计（hardware-truth，跨内核线）" \
				python3 tools/hardware-truth-gate.py "boards/$b/$truth" "$kd/b.dtb" --console ttyS2
		else
			printf '  \033[33m–\033[0m %s 无同线基线（gates.audit=%s），跳过全树审计\n' "$b" "$audit"
		fi
	done
else
	echo "==== 6) 逐板真实编译：跳过（加 --with-dtb 开启）===="
fi

echo
echo "=============================================="
if [[ "$FAIL" -eq 0 ]]; then
	printf '\033[32m✓ 全绿：%d 项 —— 可 push（覆盖契约/判据/钩子产物；整机镜像由 B2 负责）\033[0m\n' "$PASS"
	exit 0
fi
printf '\033[31m✗ %d 失败 / %d 通过 —— 不许 push\033[0m\n' "$FAIL" "$PASS"
for f in "${FAILED[@]}"; do printf '   - %s\n' "$f"; done
exit 1
