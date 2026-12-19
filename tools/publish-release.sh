#!/usr/bin/env bash
#==========================================================================
# tools/publish-release.sh <board> [--dist DIR] [--selftest]
#
# 每板固定一个滚动 Release（tag: inextos-<board>-latest）：
#   - 用 mk-release.py 生成元信息（硬约束：恰好一份 img.xz + 双 sha 校验）
#   - 清理本板历史按次 Release（<board>-<YYYYMMDD>-r<N>），只动本板
#   - 删除同名旧大 Release 后整体重建（资产全量替换，不残留旧文件）
# 仓库常驻 Release 数量 = 板数（每板 1 个），不随构建次数累积；
# 每次构建的 run 链接 / 校验和 / 日期写进 Release 正文留痕。
#
# 环境变量：GH_TOKEN（必填）、GH_BIN（自测 mock）、DIST（默认 dist）、
#           GITHUB_RUN_NUMBER / GITHUB_RUN_URL
#==========================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GH="${GH_BIN:-gh}"

if [ "${1:-}" = "--selftest" ]; then
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    DIST="$TMP/dist"
    mkdir -p "$DIST"
    echo fake > "$DIST/fake.img.xz"
    echo "deadbeef  fake.img.xz" > "$DIST/fake.img.xz.sha"
    echo "deadbeef  fake.img" > "$DIST/fake.img.sha"
    LOG="$TMP/gh.log"
    MOCK="$TMP/mock-gh"
    cat > "$MOCK" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_GH_LOG"
case "$1 $2" in
  "release list")
    printf '%s\n' lyt-t68m-20261209-r139 lyt-t68m-20261212-r140 ai-733-20261212-r7 inextos-lyt-t68m-latest roceos-payload
    ;;
  "release view")
    [ "${MOCK_HAS_LATEST:-1}" = "1" ]
    ;;
  "release delete"|"release create"|"release upload"|"release delete-asset")
    exit 0
    ;;
  *)
    exit 0
    ;;
esac
EOF
    chmod +x "$MOCK"

    run_mock() {
        : > "$LOG"
        GH_BIN="$MOCK" MOCK_GH_LOG="$LOG" GH_TOKEN="dummy" DIST="$DIST" \
        GITHUB_RUN_NUMBER="99" GITHUB_RUN_URL="https://github.com/x/y/actions/runs/1" \
        MOCK_HAS_LATEST="$1" bash "$ROOT/tools/publish-release.sh" lyt-t68m --dist "$DIST"
    }

    fail=0
    check() { if ! eval "$1"; then echo "  ✗ 自测失败: $2"; fail=1; else echo "  ✓ $2"; fi; }
    run_mock 1
    check "grep -q 'release delete lyt-t68m-20261209-r139 --yes --cleanup-tag' '$LOG'" "清理历史 09 日 Release"
    check "grep -q 'release delete lyt-t68m-20261212-r140 --yes --cleanup-tag' '$LOG'" "清理历史 12 日 Release"
    check "! grep -q 'ai-733-20261212-r7' '$LOG'" "不碰其他板的 Release"
    check "grep -q 'release delete inextos-lyt-t68m-latest --yes --cleanup-tag' '$LOG'" "同名滚动 Release 先删后建"
    check "grep -q 'release create inextos-lyt-t68m-latest --latest=false' '$LOG'" "固定滚动 tag 创建且不抢 Latest"
    check "grep -q 'release create.*fake.img.xz' '$LOG' && grep -q 'fake.img.xz.sha' '$LOG' && grep -q 'fake.img.sha' '$LOG'" "三个附件齐全"
    check "grep -q 'fake.img.xz' '$DIST/RELEASE_BODY.md'" "正文点名本份镜像"
    run_mock 0
    check "! grep -q 'release delete inextos-lyt-t68m-latest' '$LOG'" "首次发布不删不存在的滚动 Release"
    check "grep -q 'release create inextos-lyt-t68m-latest' '$LOG'" "首次发布正常创建"
    if [ "$fail" = 0 ]; then echo "✓ publish-release 自测通过"; exit 0; fi
    exit 1
fi

BOARD="${1:-}"
if [ -z "$BOARD" ]; then
    echo "用法: $0 <board> [--dist DIR]" >&2
    exit 2
fi
shift
DIST="dist"
while [ $# -gt 0 ]; do
    case "$1" in
        --dist)
            [ $# -ge 2 ] || { echo "✗ --dist 后缺目录" >&2; exit 2; }
            DIST="$2"; shift 2 ;;
        *) echo "✗ 未知参数: $1" >&2; exit 2 ;;
    esac
done
if [ -z "${GH_TOKEN:-}" ]; then
    echo "✗ 需要 GH_TOKEN" >&2
    exit 2
fi

ENV_FILE="$(mktemp)"
trap 'rm -f "$ENV_FILE"' EXIT
python3 "$ROOT/tools/mk-release.py" \
    --board "$BOARD" \
    --dist "$DIST" \
    --run-number "${GITHUB_RUN_NUMBER:-0}" \
    --date "${RELEASE_DATE:-$(date -u +%Y%m%d)}" \
    --run-url "${GITHUB_RUN_URL:-}" \
    --out-env "$ENV_FILE"

TAG=""; TITLE=""; BODY_FILE=""; ASSETS=""
while IFS='=' read -r k v; do
    case "$k" in
        TAG) TAG="$v" ;;
        TITLE) TITLE="$v" ;;
        BODY_FILE) BODY_FILE="$v" ;;
        ASSETS) ASSETS="$v" ;;
    esac
done < "$ENV_FILE"
[ -n "$TAG" ] && [ -n "$TITLE" ] && [ -f "$BODY_FILE" ] || {
    echo "✗ mk-release 输出不完整" >&2; exit 1;
}
read -r -a ASSET_ARR <<< "$ASSETS"
for f in "${ASSET_ARR[@]}"; do
    [ -f "$f" ] || { echo "✗ 附件不存在: $f" >&2; exit 1; }
done

# 1) 清理本板历史按次 Release（<board>-<YYYYMMDD>-r<N>），只删本板
while IFS= read -r old; do
    [ -n "$old" ] || continue
    echo "  清理旧 release: $old"
    "$GH" release delete "$old" --yes --cleanup-tag >/dev/null 2>&1 || \
        echo "  ⚠ 清理失败（继续）: $old" >&2
done < <("$GH" release list --limit 1000 --json tagName --jq '.[].tagName' 2>/dev/null \
         | grep -E "^${BOARD}-[0-9]{8}-r[0-9]+$" || true)

# 2) 同名滚动 Release 先整体删再建（资产整体替换，避免旧文件残留）
if "$GH" release view "$TAG" >/dev/null 2>&1; then
    echo "  替换滚动 release: $TAG"
    "$GH" release delete "$TAG" --yes --cleanup-tag >/dev/null
fi
"$GH" release create "$TAG" \
    --latest=false \
    --title "$TITLE" \
    --notes-file "$BODY_FILE" \
    "${ASSET_ARR[@]}"
echo "✓ 已滚动发布 $TAG（每板常驻 1 个 Release）"
