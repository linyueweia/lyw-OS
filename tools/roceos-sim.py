#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""roceos 扩展实跑仿真：不构建、不刷机，把扩展装到一棵假 rootfs 上验证产物。

为什么需要：扩展里的断言（wants 链接在、apt pin 在、mask 指向 /dev/null、
固件软链目标够大）只有真构建才会执行。改一次公共层就要等 90 分钟整机构建
才知道有没有写错 —— 而写错的代价是"镜像出来了、网页后台没了"。
本脚本用最小假载荷在 3 秒内跑完同一段代码。

它验证的是**扩展自身的逻辑**（拷贝/链接/断言），不是框架行为：
  · ROCEOS_PAYLOAD_SHA256 用假载荷的 sha 覆盖（真载荷 60MB 不在仓里）
  · apt-get / dpkg / chroot 全部用 stub（宿主机没有目标架构的包管理器）

用法：
    python3 tools/roceos-sim.py                 # 六板全跑
    python3 tools/roceos-sim.py dc-a588 --keep  # 单板并保留现场
"""
import argparse
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

PAYLOAD_FILES = {
    # 路径: (内容, 是否可执行)
    "opt/roceos/roceos": ("#!/bin/sh\nexit 0\n", True),
    "opt/roceos/roceos-vision": ("#!/bin/sh\nexit 0\n", True),
    "opt/roceos/bin/helper": ("#!/bin/sh\nexit 0\n", True),
    "opt/roceos/www/index.html": ("<html>roceos</html>\n", False),
    "opt/roceos-ai/server.py": ("print('ai')\n", False),
    "opt/roceos-ai/librkllmrt.so": ("BIN" * 64, False),
    "etc/systemd/system/roceos.service": ("[Unit]\nDescription=roceos\n", False),
    "etc/systemd/system/roceos-ai.service": ("[Unit]\nDescription=ai\n", False),
    "etc/systemd/system/roceos-vision.service": ("[Unit]\nDescription=vis\n", False),
    "etc/nginx/sites-available/roceos.conf": ("server { listen 80; }\n", False),
    "etc/nginx/ssl/roceos.crt": ("CERT", False),
    "etc/nginx/ssl/roceos.key": ("KEY", False),
    "usr/lib/python3/dist-packages/flask/__init__.py": ("", False),
}

# 假载荷里不带 roceos-ai 官方新版（那是 overlay 的活），但要能被 USE_OVERLAY_AI 覆盖
H88K_AI = os.path.join(ROOT, "boards", "hinlink-h88k", "overlay", "roceos-ai")


def make_payload(path, wireless_kind):
    d = tempfile.mkdtemp(prefix="payload-")
    for rel, (body, ex) in PAYLOAD_FILES.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(body)
        if ex:
            os.chmod(p, 0o755)
    # 无线固件（按板的 kind 造出"已经装好"的状态）
    fw = os.path.join(d, "lib", "firmware")
    os.makedirs(fw, exist_ok=True)
    if wireless_kind == "ap6275p":
        os.makedirs(os.path.join(fw, "ap6275p"), exist_ok=True)
        open(os.path.join(fw, "ap6275p", "fw_bcm43752a2_pcie_ag.bin"), "wb").write(b"F" * 120000)
        open(os.path.join(fw, "ap6275p", "nvram_AP6275P.txt"), "wb").write(b"N" * 2048)
        open(os.path.join(fw, "ap6275p", "nvram_ap6275p.txt"), "w").write("nvram_AP6275P.txt")
        open(os.path.join(fw, "ap6275p", "config.txt"), "w").write("cfg\n")
    elif wireless_kind == "aic8800":
        os.makedirs(os.path.join(fw, "aic8800"), exist_ok=True)
        open(os.path.join(fw, "aic8800", "fw.bin"), "wb").write(b"A" * 1024)
    elif wireless_kind == "brcm":
        os.makedirs(os.path.join(fw, "brcm"), exist_ok=True)
        open(os.path.join(fw, "brcm", "brcmfmac43455-sdio.bin"), "wb").write(b"B" * 1024)
    elif wireless_kind == "mt7916":
        os.makedirs(os.path.join(fw, "mediatek"), exist_ok=True)
        for f in ("mt7915_wa.bin", "mt7915_wm.bin", "mt7915_rom_patch.bin"):
            open(os.path.join(fw, "mediatek", f), "wb").write(b"M" * 512)
    def _official_mode(ti):
        # 官方载荷里只有 roceos.service 是 0666（world-writable，实机开机告警的唯一
        # 非基线错误）。仿真必须原样复现这一位，才能证明装机归一化（chmod 0644）真的
        # 把它消除了；用 tar 成员 mode 显式钉死，避免依赖宿主 umask / Windows chmod。
        if ti.name == "etc/systemd/system/roceos.service":
            ti.mode = 0o666
        return ti

    with tarfile.open(path, "w:gz") as tf:
        for rel in PAYLOAD_FILES:
            tf.add(os.path.join(d, rel), arcname=rel, filter=_official_mode)
        tf.add(fw, arcname="lib/firmware")
    shutil.rmtree(d, ignore_errors=True)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


HARNESS = r'''
set -u
source "{ext}"
ROCEOS_PAYLOAD_SHA256="{sha}"

SDCARD="{sdcard}"
USERPATCHES_PATH="{up}"
EXTENSION="{extname}"
BOARD_NAME="{bid}"

display_alert() {{ printf '[alert] %s: %s\n' "$1" "$2" >&2; }}
exit_with_error() {{ printf '[EXIT_WITH_ERROR] %s\n' "$*" >&2; exit 9; }}

# apt/dpkg/chroot 的 stub：宿主没有目标架构的包管理器，只模拟副作用。
chroot_sdcard() {{
	local cmd="$*"
	case "$cmd" in
	apt-get*) return 0 ;;
	dpkg\ -i*)  # 把包名写进 dpkg status，供扩展的 Package 断言命中
		local deb; deb=$(printf '%s' "$cmd" | sed 's/.*-i "\(.*\)".*/\1/')
		local base; base=$(basename "$deb" .deb); base="${{base#stub-}}"
		mkdir -p "$SDCARD/var/lib/dpkg"
		printf 'Package: %s\nStatus: install ok installed\n\n' "$base" >>"$SDCARD/var/lib/dpkg/status"
		return 0 ;;
	python3*) return 0 ;;
	*) return 0 ;;
	esac
}}

# dpkg-deb 产出一个假 .deb（扩展只关心"构建成功 + 后续安装"）
# 只有 Windows 需要替身：非特权进程建不了原生符号链接（"Operation not permitted"），
# 用「文件内容 = 链接目标」代替，检查侧读同一个语义。
# **Linux/CI 必须走真 ln** —— 无条件覆盖会让扩展里的 [[ -L ]] 断言全红
# （第一次上线 CI 就是这么红的：明明是真 Linux，却用了替身）。
if [[ "${{ROCEOS_SIM_TEXT_LINKS:-0}}" == "1" ]]; then
ln() {{
	local force=0 tgt link
	while [[ "$1" == -* ]]; do [[ "$1" == *f* ]] && force=1; shift; done
	tgt="$1"; link="$2"
	if [[ -e "$link" && $force -eq 0 ]]; then echo "ln: $link exists" >&2; return 1; fi
	rm -f "$link"; mkdir -p "$(dirname "$link")"
	printf '%s' "$tgt" >"$link"
}}
fi

dpkg_deb_stub() {{
	local args=("$@"); local out="${{args[-1]}}"
	mkdir -p "$(dirname "$out")"; printf 'deb' >"$out"
}}
dpkg-deb() {{ dpkg_deb_stub "$@"; }}
chown() {{ :; }}   # 仿真无 root:/etc/passwd，chown 只影响属主、不影响后续断言

# 跑哪段由 Python 按平台决定（见 run_board 的 tail）：
#   · Linux/CI：post_post_debootstrap_tweaks__<fn>（装机 + 全部断言，含权限位）
#   · 本机 Windows：只跑 roceos__install（建不了原生符号链接，断言语义交给 CI）
#   · --selftest 负例：装机后故意把权限打回 0666，再跑断言，必须报红。
{tail}
'''


def _safe_extract(t, dest):
    """解 tar 并防路径穿越。

    Python 3.12 起 `extractall(filter="data")` 才有；3.11 及更早传这个参数
    直接 TypeError，整个仿真在 3.11 机器上崩掉 —— verify-all 得到一条假红，
    看起来像"roceos 六板全跑"坏了，其实是宿主解释器版本（docs/pitfalls/06）。
    这里先自己做同样的越界校验，再按可用 API 解包。
    """
    base = os.path.realpath(dest)
    for m in t.getmembers():
        target = os.path.realpath(os.path.join(base, m.name))
        if target != base and not target.startswith(base + os.sep):
            raise RuntimeError("tar 成员越界：%s" % m.name)
        if m.issym() or m.islnk():
            link = os.path.realpath(os.path.join(os.path.dirname(target), m.linkname))
            if link != base and not link.startswith(base + os.sep):
                raise RuntimeError("tar 链接越界：%s -> %s" % (m.name, m.linkname))
    try:
        t.extractall(base, filter="data")
    except TypeError:          # Python < 3.12
        t.extractall(base)


def run_board(bid, keep=False, tail_override=None):
    """把扩展装到假 rootfs 并跑断言。

    tail_override 仅供 --selftest 负例注入：传进去的 shell 会替换 HARNESS 末尾的
    "跑 install / 跑完整钩子" 分支。正常仿真一律走 None（按平台自动选）。
    """
    import stage as stage_mod  # noqa: E402  tools/stage.py

    cfg = stage_mod.load(bid)
    ro = cfg.get("roceos", {})
    if not ro:
        return None
    kind = ro.get("wireless_kind") or stage_mod.__dict__.get("_x", "none")
    # 与生成器同口径推导
    wl = cfg.get("wireless", {})
    kind = ro.get("wireless_kind") or {
        "ap6275p": "ap6275p", "aic8800": "aic8800", "ap6398s": "brcm", "mt7916": "mt7916"
    }.get((wl.get("chip") or "").lower(), "none")
    if not wl.get("enabled"):
        kind = "none"

    base = tempfile.mkdtemp(prefix="roceos-sim-%s-" % bid)
    try:
        up = os.path.join(base, "userpatches")
        sdcard = os.path.join(base, "sdcard")
        os.makedirs(os.path.join(up, "overlay"), exist_ok=True)
        os.makedirs(sdcard, exist_ok=True)
        # 按 stage 布局铺一棵树（extensions/ 与 common/ 同级）
        stage_mod.stage_one(bid, up, [])
        payload = os.path.join(up, "overlay", "roceos-payload.tar.gz")
        sha = make_payload(payload, kind)
        # 真实镜像里无线固件由 armbian-firmware 提供（不在载荷里）；
        # 扩展只负责建软链/校验。仿真要先把这层"已装好"的状态摆出来。
        if kind in ("ap6275p", "brcm", "mt7916"):
            import tarfile as _tf
            with _tf.open(payload) as t:
                _safe_extract(t, sdcard)
        # H88K：overlay roceos-ai
        if ro.get("use_overlay_ai"):
            dst = os.path.join(up, "overlay", "roceos-ai")
            os.makedirs(dst, exist_ok=True)
            for f in ("server.py", "roceos-ai.service"):
                shutil.copyfile(os.path.join(H88K_AI, f), os.path.join(dst, f))

        ext = os.path.join(up, "extensions", ro["extension"] + ".sh")
        fn = ro["extension"].replace("-", "_")
        def posix(x):
            """Windows 路径 → MSYS 风格（/c/Users/...）。

            两个真实存在的坑，只有在本机仿真时才遇到，CI 的 Linux 上无此问题：
              · 反斜杠会让 ${BASH_SOURCE[0]%/*} 失效（整串被当成命令名）；
              · GNU tar 看到 C:/... 会当成远程主机（"Cannot connect to C:"）。
            """
            x = x.replace("\\", "/")
            if len(x) > 1 and x[1] == ":":
                x = "/" + x[0].lower() + x[2:]
            return x

        # Windows 无 SeCreateSymbolicLinkPrivilege → 链接类断言必须交给 Linux 跑。
        # Linux/CI 上 auto 会走完整钩子（含 roceos__assert），本机走 install-only。
        native = os.name != "nt"
        if tail_override is None:
            tail = ('post_post_debootstrap_tweaks__%s' % fn) if native else 'roceos__install'
        else:
            tail = tail_override
        script = HARNESS.format(ext=posix(ext), sha=sha, sdcard=posix(sdcard),
                                up=posix(up), extname=ro["extension"], bid=bid,
                                fn=fn, fn_alt=fn + "_roceos", tail=tail)
        env = {**os.environ, "LC_ALL": "C",
               "ROCEOS_SIM_SKIP_ASSERT": "0" if native else "1",
               "ROCEOS_SIM_TEXT_LINKS": "0" if native else "1"}
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                           cwd=base, env=env)

        # 装机后的产物断言（与扩展内断言互补：这里验的是"文件真的落到位"）
        checks = []
        skips = []
        s = sdcard

        def target_of(p):
            """返回链接目标；Windows 仿真下是替身文件的内容。"""
            if os.path.islink(p):
                return os.readlink(p)
            if os.path.isfile(p):
                try:
                    body = open(p, encoding="utf-8").read()
                except (OSError, UnicodeDecodeError):
                    return None
                # 替身文件的全部内容就是链接目标（可能是 /etc/... 也可能是相对文件名）
                return body if len(body) < 200 and "\n" not in body else None
            return None

        def chk(cond, name, detail=""):
            checks.append((bool(cond), name, detail))

        chk(r.returncode == 0, "扩展退出码" + ("" if native else "（install-only）"),
            (r.stderr or "")[-300:])
        chk(os.path.isfile(os.path.join(s, "opt/roceos/roceos")), "应用本体落盘")
        chk(os.path.isdir(os.path.join(s, "opt/roceos/data")), "data 目录")
        chk(os.path.isfile(os.path.join(s, "opt/roceos-ai/server.py")), "roceos-ai 落盘")
        for svc in ("roceos.service", "roceos-ai.service", "roceos-vision.service"):
            u = os.path.join(s, "etc/systemd/system", svc)
            chk(os.path.isfile(u), "unit 落盘 %s" % svc)
            if os.path.isfile(u):
                chk("[Install]" in open(u, encoding="utf-8").read(),
                    "unit 有 [Install] %s" % svc)
                # 权限位对外补：官方 644 口径。Windows 的 chmod/stat 不改 mode
                # （实测 open() 建出来永远 0666），本机判它必假红 —— 交给 Linux/CI。
                if native:
                    mode = stat.S_IMODE(os.stat(u).st_mode)
                    chk(mode == 0o644, "unit 权限 0644 %s" % svc, oct(mode))
                else:
                    skips.append("unit 权限 0644 %s（Linux 验证）" % svc)
            chk(target_of(os.path.join(
                s, "etc/systemd/system/multi-user.target.wants", svc)) is not None,
                "wants 链接 %s" % svc)
        chk(target_of(os.path.join(s, "etc/nginx/sites-enabled/roceos.conf")) is not None,
            "nginx 站点已启用")
        chk(not os.path.exists(os.path.join(s, "etc/nginx/sites-enabled/default")),
            "default 站点已移除")
        pf = os.path.join(s, "etc/apt/preferences.d/10-inextos-firmware-conflict")
        chk(os.path.isfile(pf), "apt pin 落盘")
        if os.path.isfile(pf):
            chk("Pin-Priority: -1" in open(pf, encoding="utf-8").read(), "apt pin 优先级")
        st = os.path.join(s, "var/lib/dpkg/status")
        chk(os.path.isfile(st) and "Package: firmware-atheros" in open(st, encoding="utf-8").read(),
            "固件空壳包已安装")
        mask = os.path.join(s, "etc/systemd/system/serial-getty@ttyFIQ0.service")
        chk(target_of(mask) == "/dev/null", "ttyFIQ0 已 mask")

        if kind == "ap6275p":
            fw = os.path.join(s, "lib/firmware/ap6275p")
            for name, tgt in (("fw_bcmdhd.bin", "fw_bcm43752a2_pcie_ag.bin"),
                              ("nvram.txt", "nvram_AP6275P.txt")):
                p = os.path.join(fw, name)
                chk(target_of(p) == tgt, "bcmdhd 软链 %s" % name)
                if native:
                    chk(os.path.getsize(p) > (102400 if "fw_" in name else 1024),
                        "bcmdhd 软链目标够大 %s" % name)
                else:
                    skips.append("bcmdhd 软链目标够大 %s（Linux 验证）" % name)
        elif kind == "aic8800":
            chk(os.path.isdir(os.path.join(s, "lib/firmware/aic8800")), "aic8800 固件目录")
        if ro.get("use_overlay_ai"):
            ai_p = os.path.join(s, "etc/systemd/system/roceos-ai.service")
            chk(os.path.isfile(ai_p), "roceos-ai.service 落盘")
            if os.path.isfile(ai_p):
                ai = open(ai_p, encoding="utf-8").read()
                chk("RestartPreventExitStatus=3" in ai, "roceos-ai 有 RestartPreventExitStatus=3")
                # 只判有效指令行：官方 service 的注释里就写着「Wants=roceos.service 会让…」，
                # 全文匹配必然误报（这正是本项第一次跑就红的原因）。
                eff = [l for l in ai.splitlines() if not l.lstrip().startswith("#")]
                chk(not any(l.startswith("Wants=roceos.service") for l in eff),
                    "roceos-ai 无 Wants=roceos.service")
        return checks, skips, r, base
    finally:
        if not keep:
            pass  # base 在调用方删除


def selftest():
    """负例自测：证明 0644 权限断言不是装饰（判据失效要报红）。

    仓库惯例（contract-gate/dts-lint/... 的 --selftest）：每条门禁都要能自证
    "负例不响 = 判据没在干活"。这里造一棵假 rootfs、正常装机后，把 service
    权限改回官方载荷的 0666，再单跑 roceos__assert —— 必须 exit_with_error。

    权限位只在 Linux/CI 可验（Windows chmod 不改 mode，stat 恒读 0666），故本机
    只验装机主体，负例跳过并显式说明，交给 Linux/CI 完整钩子（同一份脚本）。
    """
    if os.name == "nt":
        print("[selftest] 本机（Windows）chmod 不改 mode，权限位负例跳过；")
        print("[selftest] 由 Linux/CI 跑完整钩子 + 本用例验证（本脚本同一份，无 skip 变量）。")
        return 0

    import stage as stage_mod
    ids = [b for b in stage_mod.boards() if stage_mod.load(b).get("roceos")]
    if not ids:
        print("[selftest] 没有带 roceos 的板，跳过")
        return 0

    # 负例 tail：装机照常，但把归一化后的 0644 打回 0666，再跑断言。
    # 若 common/roceos-standard.inc 的 mode 断言被删/写反，这一步会绿 —— 那就是要抓的。
    neg_tail = r'''
roceos__install
chmod 0666 "${SDCARD}/etc/systemd/system/roceos.service"
roceos__assert
'''
    bad = 0
    for bid in ids:
        checks, skips, r, base = run_board(bid, tail_override=neg_tail)
        try:
            err = r.stderr or ""
            # 负例必须报红，且红在权限这一条（不是别的断言碰巧挂了）。
            hit = r.returncode != 0 and "bad mode on roceos.service" in err
            print("%-14s 负例(0666→红) %s" % (bid, "✓" if hit else "✗"))
            if not hit:
                bad += 1
                print("   rc=%s stderr: %s" % (r.returncode, err.strip().splitlines()[-1][:200]
                                               if err.strip() else "(empty)"))
        finally:
            shutil.rmtree(base, ignore_errors=True)
    print("\n[selftest] 权限负例 %d 板，红 %d" % (len(ids), bad))
    return 0 if bad == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="权限断言负例自测（0666 必须报红；仅 Linux 真正执行）")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    import stage as stage_mod
    ids = [a.board] if a.board else stage_mod.boards()
    total = bad = 0
    for bid in ids:
        res = run_board(bid, a.keep)
        if res is None:
            print("%-14s （无 [roceos] 段，跳过）" % bid)
            continue
        checks, skips, r, base = res
        f = sum(1 for c in checks if not c[0])
        total += len(checks)
        bad += f
        print("%-14s %2d 项  %s" % (bid, len(checks), "✓" if f == 0 else "✗ %d 红" % f))
        if f:
            for ok, name, detail in checks:
                if not ok:
                    print("   ✗ %s  %s" % (name, detail.strip()[:200]))
            if r.stderr:
                print("   stderr: " + r.stderr.strip().splitlines()[-1][:200])
        for name in skips:
            print("   – %s" % name)
        if a.keep:
            print("   现场: " + base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    print("\n合计 %d 项，红 %d 项" % (total, bad))
    if os.name == "nt":
        print("注意：本机（Windows）建不了原生符号链接，扩展内的 [[ -L ]] 断言未在此验证；")
        print("      链接与断言语义由 Linux/CI 跑完整钩子（本脚本同一份，不加 skip 变量）。")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
