#!/usr/bin/env python3
"""把板级 extras 钩子装到假 rootfs 里实跑一遍。

为什么必须有：`[extras].hooks` 的钩子会被 genboard 内联进生成的 csc，构建时
它面对的是「框架树 + 铺好的 userpatches」，**没有 boards/<id>/ 这一层**。
钩子若还写 `${SRC}/boards/<id>/...` 取源件，真构建会在 customize-image 阶段
exit_with_error —— 那一步在整机构建末尾，90 分钟才看得见失败。

这个仿真做的事：stage 铺树 → 造假 SRC/SDCARD → source 生成的 csc → 调钩子 →
断言钩子声明的每个 ${SDCARD}/... 都真被装出来。再跑一遍负例（抽掉 assets），
证明它真会红。

用法：python3 tools/extras-sim.py [--board ai-733]
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HARNESS = r'''
set -uo pipefail
CSC="$1"; UP="$2"; FAKE_SRC="$3"; SDCARD="$4"; BID="$5"
mkdir -p "$SDCARD" "$FAKE_SRC"
SRC="$FAKE_SRC"
USERPATCHES_PATH="$UP"
BOARD="$BID"
display_alert() { :; }
exit_with_error() { echo "EXIT_WITH_ERROR: $*" >&2; exit 9; }
# 框架 bsp 阶段钩子（post_family_tweaks_bsp__*）可用函数的最小桩：
#   add_file_from_stdin_to_bsp_destination <镜像内目标路径> 从 stdin 收内容、
#   写盘并回填全局 file_added_to_bsp_destination；run_host_command_logged 直接执行。
# 有了桩，H88K 官方 initrd 固件钩子能在假 rootfs 上真跑一遍（否则 command not found）。
add_file_from_stdin_to_bsp_destination() {
  file_added_to_bsp_destination="$SDCARD$1"
  mkdir -p "$(dirname "$file_added_to_bsp_destination")"
  cat > "$file_added_to_bsp_destination"
}
run_host_command_logged() { "$@"; }
run_hook() {
  local fn="$1"
  # shellcheck disable=SC1090
  source "$CSC" >/dev/null 2>&1 || { echo "SOURCE_FAIL"; exit 8; }
  declare -F "$fn" >/dev/null || { echo "NO_FUNC $fn"; exit 7; }
  "$fn"
}
run_hook "$6"
'''


def boards_with_extras():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "boards", "*", "board.toml"))):
        bid = os.path.basename(os.path.dirname(p))
        with open(p, "rb") as f:
            cfg = tomllib.load(f)
        hooks = cfg.get("extras", {}).get("hooks", [])
        if hooks:
            out.append((bid, hooks))
    return out


def func_name(bid, hook_rel):
    """extras/mcu-poweroff.sh → 找文件里定义的函数名（只取 post_family_tweaks__*）。

    hook_rel 是【相对板目录】的路径（契约里就这么写），实际文件在 boards/<id>/ 下。
    """
    body = open(os.path.join(ROOT, "boards", bid, hook_rel),
                encoding="utf-8", errors="replace").read()
    m = re.search(r'^\s*(?:function\s+)?(post_family_tweaks(?:_bsp)?__\w+)\s*\(\s*\)',
                  body, re.M)
    return m.group(1) if m else None


def dst_paths(bid, hook_rel):
    """钩子里的 dst="${SDCARD}/..." 目标（相对 rootfs 的路径）。"""
    body = open(os.path.join(ROOT, "boards", bid, hook_rel),
                encoding="utf-8", errors="replace").read()
    out = []
    for m in re.finditer(r'dst="\$\{?SDCARD\}?/([^"]+)"', body):
        out.append(m.group(1))
    return out


def run_board(bid, hooks, tmp, drop_assets=False):
    """返回 (rc, stdout+stderr, 假 SDCARD 路径, [(钩子, dst 列表)])。"""
    up = os.path.join(tmp, "userpatches")
    stage = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "stage.py"),
                            "--board", bid, "--dest", up],
                           capture_output=True, text=True)
    if stage.returncode != 0:
        return 1, "stage 失败:\n" + stage.stdout + stage.stderr, None, []

    if drop_assets:
        for f in glob.glob(os.path.join(up, "assets", bid, "*")):
            os.remove(f)

    csc = os.path.join(up, "config", "boards", bid + ".csc")
    fsrc = os.path.join(tmp, "framework")
    sdcard = os.path.join(tmp, "rootfs")
    jobs = []
    for hk in hooks:
        fn = func_name(bid, hk)
        if not fn:
            return 1, f"{hk} 里找不到 post_family_tweaks__* 函数", None, []
        jobs.append((hk, fn, dst_paths(bid, hk)))

    last = (0, "", sdcard)
    for hk, fn, _ in jobs:
        p = subprocess.run(["bash", "-c", HARNESS, "_", csc, up, fsrc, sdcard, bid, fn],
                           capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        last = (p.returncode, out, sdcard)
        if p.returncode != 0:
            break
    return last[0], last[1], last[2], jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board")
    a = ap.parse_args()

    pairs = boards_with_extras()
    if a.board:
        pairs = [x for x in pairs if x[0] == a.board]
    if not pairs:
        print("没有声明 [extras].hooks 的板（跳过）")
        return 0

    total = fail = 0
    for bid, hooks in pairs:
        tmp = tempfile.mkdtemp(prefix="extras-sim-")
        try:
            rc, out, sdcard, jobs = run_board(bid, hooks, tmp)
            print(f"== {bid} ==")
            total += 1
            if rc != 0:
                fail += 1
                print(f"  ✗ 钩子执行失败 rc={rc}")
                print("\n".join("     " + x for x in out.strip().splitlines()[-6:]))
                continue
            print("  ✓ 钩子执行成功（无 exit_with_error）")
            for hk, fn, dsts in jobs:
                for rel in dsts:
                    total += 1
                    p = os.path.join(sdcard, rel)
                    if os.path.isfile(p):
                        print(f"  ✓ {os.path.basename(rel)} 已装进假 rootfs")
                    else:
                        fail += 1
                        print(f"  ✗ {os.path.basename(rel)} 未装出（{p}）")
                # bsp 阶段钩子：产物通过 add_file_from_stdin_to_bsp_destination 落盘，
                # 不在 ${SDCARD}/... 的 dst 列表里 —— 单独断言 hooks 目录下有可执行 hook。
                if fn.startswith("post_family_tweaks_bsp__"):
                    hdir = os.path.join(sdcard, "etc", "initramfs-tools", "hooks")
                    hooks = sorted(glob.glob(os.path.join(hdir, "*"))) if os.path.isdir(hdir) else []
                    total += 1
                    if hooks and all(os.access(h, os.X_OK) for h in hooks):
                        print(f"  ✓ bsp 钩子装出 {len(hooks)} 个可执行 initramfs hook"
                              f"（{os.path.basename(hooks[0])}）")
                    else:
                        fail += 1
                        print(f"  ✗ bsp 钩子没装出可执行 initramfs hook（{hdir}）")
                # 装出来的文件必须与仓内源件逐字节一致（防抄错/被截断）
                for rel in dsts:
                    src = glob.glob(os.path.join(ROOT, "boards", bid, "assets", "*"))
                    p = os.path.join(sdcard, rel)
                    hit = [s for s in src if os.path.basename(s) == os.path.basename(rel)]
                    if hit and os.path.isfile(p):
                        total += 1
                        if open(hit[0], "rb").read() == open(p, "rb").read():
                            print(f"  ✓ {os.path.basename(rel)} 与源件逐字节一致")
                        else:
                            fail += 1
                            print(f"  ✗ {os.path.basename(rel)} 与源件不一致")

            # 负例：抽掉 assets → 钩子必须红（证明这条判据不是装饰）。
            # 只对"真的声明了 assets 的板"成立：h88k/k1 的钩子不装静态件，
            # 抽 assets 对它们是空操作，硬判红就是假红。
            if not os.path.isdir(os.path.join(ROOT, "boards", bid, "assets")):
                print("  — 本板钩子不装静态件，跳过 assets 负例")
                continue
            tmp2 = tempfile.mkdtemp(prefix="extras-neg-")
            try:
                rc2, out2, _, _ = run_board(bid, hooks, tmp2, drop_assets=True)
                total += 1
                if rc2 != 0 and ("EXIT_WITH_ERROR" in out2 or rc2 == 9):
                    print("  ✓ 负例：抽掉 assets ⇒ 钩子报红（漏声明会被拦住）")
                else:
                    fail += 1
                    print(f"  ✗ 负例：抽掉 assets 仍然通过 rc={rc2} —— 判据失效")
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n合计 {total} 项，红 {fail} 项")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
