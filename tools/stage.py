#!/usr/bin/env python3
"""把本仓铺成一棵可直接喂给 armbian 框架的 userpatches 树。

为什么需要它：本仓是「六板合一」，而 armbian 框架只认固定布局 ——
  userpatches/config/boards/<id>.csc      板级配置
  userpatches/config/common/*.inc         csc 里 source 的公共层（相对 config/ 解析）
  userpatches/extensions/<name>.sh        板级扩展
  userpatches/kernel/<dir>/dt/*.dts       板级设备树（框架按 dts-directories 拷成裸文件并改 Makefile）
  userpatches/kernel/<dir>/*.patch        板级内核补丁

  ⚠ 路径是 userpatches/kernel/<dir>，**不是** userpatches/patch/kernel/<dir>。
    框架（easepi-v26.02）读的是 {USERPATCHES_PATH}/{PATCH_TYPE}/<dir>，PATCH_TYPE=kernel；
    `userpatches/patch/kernel/` 这个多一层 patch/ 的写法框架**完全不看** ——
    补丁与板级 DTS 会静默不生效，镜像里还是 vendor 默认 DTB / 没有树外驱动。
    （2026-12 真事：六板整机构建全部这样铺错过，K1 的 maxio 扩展断言先炸出来的。）

迁移前这些位置由六个独立仓各自铺；合仓后如果没人铺，DTS 和补丁就只是
"躺在 boards/ 里的文件"，整机构建会用默认 DTB —— 板级适配全丢，而且不报错。
所以这里既铺盘也断言，`--check` 可在不写任何文件的情况下验证布局闭合。

用法：
    python3 tools/stage.py --board kickpi-k1 --dest tmp/stage          # 铺 + 校验
    python3 tools/stage.py --board kickpi-k1 --check                   # 只校验（临时目录）
    python3 tools/stage.py --all --dest out/userpatches                # 六板共铺一棵树
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMEWORK_EXTENSIONS = {"istorenext"}   # 框架/上游自带，本仓不铺


# ────────────────────────────────────────────── 读契约
def load(bid):
    p = os.path.join(ROOT, "boards", bid, "board.toml")
    with open(p, "rb") as f:
        return tomllib.load(f)


def boards():
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, "boards", "*", "board.toml"))):
        out.append(os.path.basename(os.path.dirname(d)))
    return out


# ────────────────────────────────────────────── 铺盘
def stage_one(bid, dest, report):
    cfg = load(bid)
    bdir = os.path.join(ROOT, "boards", bid)
    build = cfg.get("build", {})
    kdir = build.get("kernel_patch_dir", "")

    def put(src, rel):
        dst = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        report.append(("copy", rel, src))

    # 1) 板级配置：genboard 产物（必须是已生成且与 toml 一致的那份）
    csc = os.path.join(bdir, "config", "boards", bid + ".csc")
    put(csc, os.path.join("config", "boards", bid + ".csc"))

    # 2) 公共层：csc 里 source 的是 <csc所在目录>/common/board-standard.inc
    for inc in ("board-standard.inc", "roceos-standard.inc"):
        src = os.path.join(ROOT, "common", inc)
        if os.path.exists(src):
            put(src, os.path.join("config", "common", inc))

    # 3) 扩展（框架自带的 istorenext 跳过）
    want_ext = [e for e in build.get("extensions", []) if e not in FRAMEWORK_EXTENSIONS]
    for e in want_ext:
        hits = sorted(glob.glob(os.path.join(bdir, "extensions", e + ".sh")))
        if not hits:
            report.append(("missing", "extensions/" + e + ".sh", "board.toml 声明但文件不存在"))
            continue
        put(hits[0], os.path.join("extensions", e + ".sh"))

    # 4) 设备树：dts.files 声明的每个文件（.dts 与 .dtsi）都进 dt/
    for rel in cfg.get("dts", {}).get("files", []):
        src = os.path.join(bdir, rel)
        if not os.path.exists(src):
            report.append(("missing", rel, "dts.files 声明但文件不存在"))
            continue
        put(src, os.path.join("kernel", kdir, "dt", os.path.basename(rel)))
    # 4a) 公共 dtsi：common/dts/*.dtsi（媒体/显示等全板共用段落）与板级 dts 同铺进 dt/
    common_dts = os.path.join(ROOT, "common", "dts")
    if os.path.isdir(common_dts):
        for f in sorted(glob.glob(os.path.join(common_dts, "*.dtsi"))):
            put(f, os.path.join("kernel", kdir, "dt", os.path.basename(f)))
    # 4b) dts 里 #include 的仓内 dtsi 必须一起进树（漏一个，dtc 在 CI 才炸）
    dt_dir = os.path.join(dest, "kernel", kdir, "dt")
    for inc in includes_of(dt_dir):
        if not os.path.exists(os.path.join(dt_dir, inc)):
            report.append(("missing", "dt/" + inc, "dts 里 #include 但没进树"))

    # 4c) 板级 overlay：构建期要用到的板级文件（扩展里 ${USERPATCHES_PATH}/overlay/... 引用的）
    for rel in cfg.get("overlay", {}).get("files", []):
        src = os.path.join(bdir, rel)
        if not os.path.exists(src):
            report.append(("missing", rel, "overlay.files 声明但文件不存在"))
            continue
        put(src, rel)

    # 4d) 板级静态件：extras 钩子要装进镜像的文件（[extras].assets）。
    #     钩子被内联进 csc，构建树里没有 boards/<id>/，所以按 userpatches/assets/<id>/
    #     铺；不铺或漏声明，钩子会在 customize-image 阶段 exit_with_error ——
    #     那种失败发生在整机构建末尾，90 分钟才看得见。
    for rel in cfg.get("extras", {}).get("assets", []):
        src = os.path.join(bdir, rel)
        if not os.path.exists(src):
            report.append(("missing", rel, "extras.assets 声明但文件不存在"))
            continue
        put(src, os.path.join("assets", bid, os.path.basename(rel)))

    # 5) 内核补丁：由 board.toml 的 kernel_patches 声明（不按目录通配 ——
    #    六板共用一棵树，铺错一块板的补丁会改掉别人的内核行为）
    for p in build.get("kernel_patches", []):
        src = os.path.join(ROOT, "patch", "kernel", kdir, p)
        if not os.path.exists(src):
            report.append(("missing", "patch/" + p, "kernel_patches 声明但文件不存在"))
            continue
        put(src, os.path.join("kernel", kdir, p))


def includes_of(dt_dir):
    """dt/ 下所有 dts/dtsi 里 #include "xxx" / #include <xxx> 的仓内文件名。"""
    out = set()
    for f in sorted(glob.glob(os.path.join(dt_dir, "*"))):
        try:
            txt = open(f, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for m in re.finditer(r'^\s*#\s*include\s+"([^"]+)"', txt, re.M):
            name = m.group(1)
            if "/" not in name or name.startswith("dt-bindings/"):
                continue          # 内核树内的头文件，本仓不管
            out.add(os.path.basename(name))
    return out


# ────────────────────────────────────────────── 断言（不写盘也能跑）
def verify(bid, dest, shared=False):
    """返回 [(ok:bool, 名称, 细节)]"""
    cfg = load(bid)
    bdir = os.path.join(ROOT, "boards", bid)
    build = cfg.get("build", {})
    kdir = build.get("kernel_patch_dir", "")
    R = []

    def chk(cond, name, detail=""):
        R.append((bool(cond), name, detail))

    csc = os.path.join(dest, "config", "boards", bid + ".csc")
    chk(os.path.exists(csc), "板级配置在 config/boards/", csc)
    if not os.path.exists(csc):
        return R

    # csc 是 bash 源文件，语法错会在构建第一步就炸（且报错位置与真因无关）
    p = subprocess.run(["bash", "-n", csc], capture_output=True, text=True)
    chk(p.returncode == 0, "csc 通过 bash -n", p.stderr.strip()[:200])

    txt = open(csc, encoding="utf-8", errors="replace").read()
    m = re.search(r'source\s+"\$\{BASH_SOURCE\[0\]%/\*\}/([^"]+)"', txt)
    if m:
        want = os.path.join(os.path.dirname(csc), m.group(1))
        chk(os.path.exists(want), "csc 的 source 在树内可解析", want)
    else:
        chk(False, "csc 含可解析的 source 行", "没找到 ${BASH_SOURCE[0]%/*}/xxx 形式")

    # DTB 名字必须真的能在 dt/ 里找到（否则框架编不到，静默用默认 DTB）
    fdt = build.get("boot_fdt_file", "")
    dt_dir = os.path.join(dest, "kernel", kdir, "dt")
    # boot_fdt_file 是 .dtb（框架产物名），dt/ 里存的是同名 .dts 源 —— 比 .dtb 名对不上，
    # 真正的判据是"能编出这个 .dtb 的那个 .dts 在场"。
    want_dts = os.path.splitext(os.path.basename(fdt))[0] + ".dts"
    chk(os.path.exists(os.path.join(dt_dir, want_dts)),
        "boot_fdt_file 在 dt/ 里有对应 .dts", want_dts)
    for inc in includes_of(dt_dir):
        chk(os.path.exists(os.path.join(dt_dir, inc)), "dts 的 #include 已进树", inc)

    # 扩展：声明与文件一一对应，且语法过关
    want = [e for e in build.get("extensions", []) if e not in FRAMEWORK_EXTENSIONS]
    got = sorted(os.path.splitext(os.path.basename(x))[0]
                 for x in glob.glob(os.path.join(dest, "extensions", "*.sh")))
    # --all 是"六板共用一棵 userpatches"（框架的扩展目录本来就是全局的：
    # 构建一块板时只 source 它配置里列的那几个），此时只断言"声明的一个不少"；
    # --board 是单板隔离铺盘，此时必须精确相等，多一个都是铺错了。
    if shared:
        lack = [e for e in want if e not in got]
        chk(not lack, "extensions/ 含全部声明项", "缺 %s" % lack)
    else:
        chk(sorted(want) == got, "extensions/ 与 board.toml 精确一致",
            "声明 %s / 实际 %s" % (sorted(want), got))
    for e in want:
        f = os.path.join(dest, "extensions", e + ".sh")
        if os.path.exists(f):
            p = subprocess.run(["bash", "-n", f], capture_output=True, text=True)
            chk(p.returncode == 0, "扩展语法 %s.sh" % e, p.stderr.strip()[:200])
            # 扩展里 source 的公共层必须真的在树内（少了就是"钩子写了没人调"的镜像版）
            body = open(f, encoding="utf-8", errors="replace").read()
            for m in re.finditer(r'source\s+"\$\{BASH_SOURCE\[0\]%/\*\}/([^"]+)"', body):
                tgt = os.path.normpath(os.path.join(os.path.dirname(f), m.group(1)))
                chk(os.path.exists(tgt), "扩展 %s 的 source 在树内可解析" % e,
                    m.group(1))

    # 扩展引用的静态文件必须真的在树里 —— K1 的 maxio 补丁就是这么丢的：
    # 扩展构建期 [[ -f $patch ]] || exit_with_error，文件不在则整机构建直接失败。
    for e in want:
        f = os.path.join(dest, "extensions", e + ".sh")
        if not os.path.exists(f):
            continue
        body = open(f, encoding="utf-8", errors="replace").read()
        # 用户补丁在 ${USERPATCHES_PATH}/kernel/<dir>/，框架核心补丁才在 ${SRC}/patch/kernel/。
        # 板级扩展去 ${SRC}/patch/... 取自己的补丁 = 构建期必然 "patch not found"，
        # 而这条只有在 90 分钟构建跑进 customize-image 才会炸 —— 静态就能查。
        for m in re.finditer(r'\$\{?SRC\}?/patch/kernel/([A-Za-z0-9._+-]+)', body):
            chk(False, "扩展 %s 把用户补丁当成框架核心补丁读（${SRC}/patch/kernel/…）" % e,
                m.group(1) + " —— 应改成 ${USERPATCHES_PATH}/kernel/…")
        for m in re.finditer(r'\$\{?USERPATCHES_PATH\}?/kernel/([A-Za-z0-9._+-]+)/([A-Za-z0-9._+-]+)', body):
            sub, name = m.group(1), m.group(2)
            chk(os.path.exists(os.path.join(dest, "kernel", sub, name)),
                "扩展 %s 引用的用户补丁在树内" % e, "kernel/%s/%s" % (sub, name))
        # 扩展还会从 userpatches/overlay 读板级文件（roceos-ai 的 server.py/service）。
        # 这类引用在旧仓由 CI 的 cp 步骤补，合仓后若没声明进 [overlay].files，
        # 构建期就是 exit_with_error "官方文件缺失" —— 静态就能查出来。
        for m in re.finditer(r'\$\{?USERPATCHES_PATH\}?/overlay/([^\s"\'`)]+)', body):
            rel = os.path.join("overlay", m.group(1).rstrip("}"))
            # roceos 载荷（几十 MB）不进仓，由 CI 从 release 下载到 overlay；
            # 它由扩展里的 sha256 断言把关，不归本脚本管。
            if os.path.basename(rel).startswith("roceos-payload"):
                continue
            p2 = os.path.join(dest, rel)
            if os.path.isdir(p2):
                chk(any(os.scandir(p2)), "扩展 %s 的 overlay 目录非空" % e, rel)
            else:
                chk(os.path.exists(p2), "扩展 %s 的 overlay 文件在树内" % e, rel)

    for p in build.get("kernel_patches", []):
        chk(os.path.exists(os.path.join(dest, "kernel", kdir, p)),
            "内核补丁在树内", p)

    # 旧布局必须不存在。框架读 {USERPATCHES_PATH}/kernel/<dir>，多一层 patch/ 它完全不看。
    # 只查"新位置有没有文件"是不够的：两种布局可以并存（有人 cp 而不是 mv），此时
    # 新位置的校验照样全绿，而真正被读的也许正是那批陈旧副本。上游框架根本没有
    # userpatches/（404），所以这棵树里出现 patch/ 就一定是铺盘铺错了。
    legacy = os.path.join(dest, "patch", "kernel")
    chk(not os.path.exists(legacy),
        "树内没有旧布局 patch/kernel（框架不读，说明铺错了位置）", legacy)

    # extras 钩子内联在 csc 里，它引用的静态件必须真被铺出来。判据从 csc 正文里
    # 抓 ${USERPATCHES_PATH}/assets/<id>/<file>，与 [extras].assets 双向对上 ——
    # 只查"声明了且文件在"会漏掉"钩子引用了但没声明"（那才是构建末尾才炸的形态）。
    for rel in cfg.get("extras", {}).get("assets", []):
        chk(os.path.exists(os.path.join(dest, "assets", bid, os.path.basename(rel))),
            "extras.assets 已铺到 userpatches/assets/%s/" % bid, rel)
    for m in re.finditer(r'\$\{?USERPATCHES_PATH\}?/assets/([^\s"\'`)]+)', txt):
        ref = m.group(1).rstrip("/").replace("${BOARD}", bid).replace("$BOARD", bid)
        chk(os.path.exists(os.path.join(dest, "assets", ref)),
            "csc 引用的 assets 在树内", ref)
    return R



# ────────────────────────────────────────────── 负例自测
def selftest():
    """每个负例都必须真报红 —— 否则"全绿"只是没人看的绿灯。"""
    import shutil as sh
    bid = "kickpi-k1"
    cfg = load(bid)
    build = cfg["build"]
    kdir = build["kernel_patch_dir"]
    cases = []

    def case(name, mutate, board=None):
        b = board or bid
        d = tempfile.mkdtemp(prefix="stage-neg-")
        try:
            stage_one(b, d, [])
            mutate(d)
            r = verify(b, d)
            red = [x for x in r if not x[0]]
            cases.append((bool(red), name, red[0][1] + " | " + red[0][2][-60:] if red else "没报红"))
        finally:
            sh.rmtree(d, ignore_errors=True)

    def rm(rel):
        def f(d):
            os.remove(os.path.join(d, rel))
        return f

    case("删掉声明的内核补丁",
         rm(os.path.join("kernel", kdir, build["kernel_patches"][0])))
    case("删掉 dt/ 里的板级 dts",
         rm(os.path.join("kernel", kdir, "dt",
                         os.path.splitext(os.path.basename(build["boot_fdt_file"]))[0] + ".dts")))
    case("删掉公共层 inc", rm(os.path.join("config", "common", "board-standard.inc")))

    def break_syntax(d):
        f = os.path.join(d, "extensions", "kickpi-k1-maxio.sh")
        open(f, "a", encoding="utf-8").write("\nif [[ x\n")
    case("扩展语法错", break_syntax)

    def break_ref(d):
        f = os.path.join(d, "extensions", "kickpi-k1-maxio.sh")
        open(f, "a", encoding="utf-8").write(
            '\n[[ -f "${USERPATCHES_PATH}/kernel/rk35xx-vendor-6.1/nonexistent.patch" ]]\n')
    case("扩展引用不存在的用户补丁", break_ref)

    # 2026-12 真事：整棵树按 userpatches/patch/kernel/<dir> 铺，框架读的是
    # userpatches/kernel/<dir> —— 六板补丁与板级 DTS 全部静默不生效。这条负例
    # 就是防它被改回去：整棵 kernel/ 挪到 patch/kernel/ 下，check 必须红。
    def old_layout(d):
        os.makedirs(os.path.join(d, "patch"), exist_ok=True)
        sh.move(os.path.join(d, "kernel"), os.path.join(d, "patch", "kernel"))
    case("树按旧布局铺（userpatches/patch/kernel/*）", old_layout)

    # 上一例是"挪走"，这一例是"并存"：新位置文件齐全、旧位置还留着一份陈旧副本。
    # 只查新位置有没有文件会全绿，但真正被框架读的未必是它们 —— 必须红。
    def old_copy(d):
        os.makedirs(os.path.join(d, "patch"), exist_ok=True)
        sh.copytree(os.path.join(d, "kernel"), os.path.join(d, "patch", "kernel"))
    case("新旧布局并存（旧位置还留着陈旧副本）", old_copy)

    def legacy_ref(d):
        f = os.path.join(d, "extensions", "kickpi-k1-module-selfheal.sh")
        body = open(f, encoding="utf-8").read()
        open(f, "w", encoding="utf-8").write(
            body.replace("${USERPATCHES_PATH}/kernel/", "${SRC}/patch/kernel/"))
    case("扩展用 ${SRC}/patch/kernel/ 读用户补丁（那是框架核心目录）", legacy_ref)

    def wrong_ext(d):
        open(os.path.join(d, "extensions", "ghost.sh"), "w").write(":\n")
    case("铺了未声明的扩展", wrong_ext)

    # ai-733 专属：extras 钩子要装进镜像的静态件（[extras].assets）。
    # 漏铺的后果是 customize-image 阶段 exit_with_error —— 90 分钟构建末尾才炸，
    # 所以必须在静态阶段就拦住。
    def rm_asset(d):
        for f in glob.glob(os.path.join(d, "assets", "ai-733", "*")):
            os.remove(f)
    case("删掉 extras 引用的 assets", rm_asset, board="ai-733")

    # 正向：干净铺出来的树必须零红 —— 新加的旧布局判据不能误杀正常树。
    # （只测负例的门禁，最常见的失效形态是"永远红"，那同样没法用。）
    d = tempfile.mkdtemp(prefix="stage-pos-")
    try:
        stage_one(bid, d, [])
        red = [x for x in verify(bid, d) if not x[0]]
        pos = (not red, "干净铺盘零红（旧布局判据不误杀）",
               "误报：" + "; ".join(x[1] for x in red)[:120] if red else "OK")
    finally:
        sh.rmtree(d, ignore_errors=True)

    print("stage 负例自测")
    bad = 0
    for ok, name, detail in cases:
        print("  %s %-34s %s" % ("✓" if ok else "✗", name, detail))
        bad += 0 if ok else 1
    print("  %s %-34s %s" % ("✓" if pos[0] else "✗", pos[1], pos[2]))
    bad += 0 if pos[0] else 1
    print("  %d/%d 符合预期" % (len(cases) + 1 - bad, len(cases) + 1))
    return 0 if bad == 0 else 1


# ────────────────────────────────────────────── 主
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dest")
    ap.add_argument("--check", action="store_true", help="只校验，产物写临时目录后丢弃")
    ap.add_argument("--check-tree", metavar="DIR",
                    help="校验一棵**已经铺好的树**（CI 里铺进框架之后，验合并结果本身）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()

    ids = boards() if a.all else ([a.board] if a.board else [])
    if not ids:
        print("需要 --board <id> 或 --all", file=sys.stderr)
        return 2

    # 校验别人铺好的树：CI 里把 out/userpatches 并进框架 build/userpatches 之后再跑一遍，
    # 验的是"合并后的真实树"，而不是"我自己的临时目录"。extensions 用共享语义
    # （只断言声明的都在），因为框架树里还有别人的扩展。
    if a.check_tree:
        if len(ids) != 1:
            print("--check-tree 只能配单块板（--board <id>）", file=sys.stderr)
            return 2
        if not os.path.isdir(a.check_tree):
            print("树不存在：%s" % a.check_tree, file=sys.stderr)
            return 2
        v = verify(ids[0], a.check_tree, shared=True)
        red = [x for x in v if not x[0]]
        for ok, name, detail in v:
            if not ok:
                print("   ✗ %s  %s" % (name, detail))
        print("%s 合并树校验：%d 项，红 %d 项" % (ids[0], len(v), len(red)))
        return 0 if not red else 1

    tmp = None
    dest = a.dest
    if a.check or not dest:
        tmp = tempfile.mkdtemp(prefix="stage-")
        dest = tmp
    os.makedirs(dest, exist_ok=True)

    report, results = [], {}
    for bid in ids:
        stage_one(bid, dest, report)
        results[bid] = verify(bid, dest, shared=a.all)

    total = sum(len(v) for v in results.values())
    bad = [(b, r) for b, v in results.items() for r in v if not r[0]]

    if a.json:
        print(json.dumps({"total": total, "failed": len(bad),
                          "boards": {k: [{"ok": x[0], "name": x[1], "detail": x[2]} for x in v]
                                     for k, v in results.items()}}, ensure_ascii=False, indent=1))
    else:
        for bid, v in results.items():
            f = sum(1 for x in v if not x[0])
            print("%-14s %d 项  %s" % (bid, len(v), "✓" if f == 0 else "✗ %d 项红" % f))
            for ok, name, detail in v:
                if not ok:
                    print("   ✗ %s  %s" % (name, detail))
        miss = [x for x in report if x[0] == "missing"]
        if miss:
            print("\n铺盘缺失 %d 处：" % len(miss))
            for _, rel, why in miss:
                print("   ✗ %-52s %s" % (rel, why))
        print("\n合计 %d 项，红 %d 项" % (total, len(bad) + len(miss)))

    if tmp and not a.dest:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if (not bad and not [x for x in report if x[0] == "missing"]) else 1


if __name__ == "__main__":
    sys.exit(main())
