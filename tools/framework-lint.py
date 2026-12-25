#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""framework-lint.py —— 「标准板骨架」判据（iNextOS 整机构建线）

本仓的目的不是"把六块板合到一起"，而是**把 iNextOS 适配固化成一副骨架**：
以后来一块新板，照骨架填事实表就能出固件，不需要读别人的板目录去猜该写什么。
所以这里判的不是"某块板能不能编"（那是 contract-gate / dtb / image gate 的事），
而是**每块板长得是不是同一副样子**。

iNextOS 线 = armbian-easepi 整机构建（与飞牛线"官方基镜像 + 三件替换"是两条线，
只共享板级事实、不共享 DTS 字符串与内核）：

  板级事实  boards/<id>/board.toml        —— 唯一事实源
  板级 DTS  boards/<id>/dts/*.dts         —— 编进 linux-dtb-vendor-rk35xx
  板级逻辑  boards/<id>/extensions/*.sh   —— 薄壳，实现收敛在 common/*.inc
  取证基线  boards/<id>/truth/            —— DTB/DTS/指纹/SOURCE，审计凭据
  人读入口  boards/<id>/docs/README.md    —— 这块板是什么、在哪、怎么验
  历史留档  boards/<id>/LEGACY-README.md  —— 迁移前旧仓原文（删库后唯一追溯）

骨架规则（八条，机器可判）：
  ① 目录骨架：dts/ config/ extensions/ docs/ truth/ 五件套每块板都有
  ② 说明在位：board.toml + docs/README.md + truth/README.md + LEGACY-README.md
  ③ 文档四事实：docs/README.md 必须写到「板 id / SoC / DTB 文件名 / 取证状态」
     —— 空壳 README 等于没有入口，新板照抄时抄到的是一张白纸
  ④ 显式表态：truth.kind / gates.audit / gates.parity / board.legacy_repo /
     wireless.enabled 五个键**必须出现**（值可为空，但要写出来）—— 沉默 ≠ 不适用
  ⑤ 取证自洽：kind≠none 必须给 dtb/dts/sha256sums 三件且真在位、SHA256SUMS 有指纹；
     kind=none 不许再声明 dtb（自相矛盾），且 truth/README.md 要说明"为什么没有基线"
  ⑥ 不继承证据：truth/ 下不许出现**别的板 id**命名的件 —— 两块板共用一份取证
     是本仓最危险的假绿（复制一块板，门禁全绿，绿的全是母板的伪影）
  ⑦ 判据自证：`[gates].parity` 指向的脚本必须在位，且必须带 `--selftest`
     （不能自测的判据 = 没人知道它现在还响不响）
  ⑧ 审计有基线：`[gates].audit != none` 时 `[truth].kind` 不能是 none

明确**不判**的东西（否则就是拿判据替代思考）：
  · 判据里写哪几条断言、扩展里写什么逻辑 —— 那是板级自由，判据只管"槽位在不在"
  · 生成物是否最新 —— 由 `tools/genboard.py --check` 与 contract-gate 管（同一件事
    只留一份实现；两份判据必然漂移）
  · 字段取值是否合规 —— 由 contract-gate 管

用法：
  python3 tools/framework-lint.py              # 判全仓
  python3 tools/framework-lint.py --selftest   # 判据自测（正例 1 / 负例 9）
  python3 tools/framework-lint.py --matrix     # 打印全板达标矩阵（贴进文档用）
"""
from __future__ import annotations

import io
import os
import re
import sys

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REQ_DIRS = ("dts", "config", "extensions", "docs", "truth")
REQ_FILES = ("board.toml", "docs/README.md", "truth/README.md", "LEGACY-README.md")
# 必须出现的键（dotted path）。空值可以，键必须在。
STANCE_KEYS = (
    "truth.kind",
    "gates.audit",
    "gates.parity",
    "board.legacy_repo",
    "wireless.enabled",
)
SHA_LINE = re.compile(r"^[0-9a-f]{64}\s", re.M)


def dig(c, dotted):
    cur = c
    for p in dotted.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def has_key(c, dotted):
    """键存在即算表态（值为空串/None 也算——那本身就是一种表态）。"""
    cur = c
    parts = dotted.split(".")
    for p in parts[:-1]:
        if not isinstance(cur, dict) or p not in cur:
            return False
        cur = cur[p]
    return isinstance(cur, dict) and parts[-1] in cur


def selftest_ok(path, timeout=180):
    """判据是否真的能自测：真跑 --selftest（要求 rc=0），再跑一个瞎编参数（要求 rc≠0）。"""
    import subprocess
    try:
        r = subprocess.run([sys.executable, path, "--selftest"],
                           capture_output=True, text=True, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return False, "跑不起来（%s）" % e
    if r.returncode != 0:
        tail = (r.stdout + r.stderr).strip().splitlines()
        return False, "rc=%d %s" % (r.returncode, tail[-1][:160] if tail else "")
    try:
        r2 = subprocess.run([sys.executable, path, "--definitely-not-an-option"],
                            capture_output=True, text=True, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return False, "参数校验跑不起来（%s）" % e
    if r2.returncode == 0:
        return False, ("忽略任何参数都返回 0 —— 它不是判据，是摆设"
                       "（--selftest 有输出并且真的分派参数，才算能自测）")
    return True, ""


def boards_of(root):
    d = os.path.join(root, "boards")
    if not os.path.isdir(d):
        return []
    return sorted(x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x, "board.toml")))


def check_board(bid, root=ROOT):
    """返回 errs（带 [board] 前缀）。"""
    bd = os.path.join(root, "boards", bid)
    errs = []
    p = os.path.join(bd, "board.toml")
    try:
        c = tomllib.load(open(p, "rb"))
    except Exception as e:  # noqa: BLE001
        return ["[%s] board.toml 读不出来：%s" % (bid, e)]

    # ① 目录骨架
    for d in REQ_DIRS:
        if not os.path.isdir(os.path.join(bd, d)):
            errs.append("[%s] 缺目录 %s/ —— 骨架五件套之一" % (bid, d))
    # 生成物所在目录必须是 config/boards/（不是 config/ 根）
    if not os.path.isdir(os.path.join(bd, "config", "boards")):
        errs.append("[%s] 缺 config/boards/ —— 板级配置由 genboard 生成到这里" % bid)

    # ② 说明在位
    for rel in REQ_FILES:
        if not os.path.isfile(os.path.join(bd, rel)):
            errs.append("[%s] 缺 %s" % (bid, rel))

    soc = str(dig(c, "board.soc") or "")
    fdt = os.path.basename(str(dig(c, "build.boot_fdt_file") or ""))
    kind = str(dig(c, "truth.kind") or "").strip()

    # ③ 文档四事实（空壳 README = 没有入口）
    doc = os.path.join(bd, "docs", "README.md")
    if os.path.isfile(doc):
        txt = io.open(doc, encoding="utf-8", errors="replace").read()
        need = [("板 id", bid), ("SoC", soc), ("DTB 文件名", fdt)]
        for label, want in need:
            if want and want not in txt:
                errs.append("[%s] docs/README.md 没写到%s %r —— 空壳文档不算入口"
                            % (bid, label, want))
        if kind and kind != "none" and kind not in txt:
            errs.append("[%s] docs/README.md 没写取证状态 %r" % (bid, kind))
        elif kind == "none" and not any(w in txt for w in
                                        ("none", "未取证", "无取证", "待取证", "没有基线")):
            errs.append("[%s] docs/README.md 没写取证状态（kind=none，应写明"
                        "「未取证/无取证基线」）" % bid)

    # ④ 显式表态
    for k in STANCE_KEYS:
        if not has_key(c, k):
            errs.append("[%s] 契约缺 [%s] —— 必须显式表态（不适用也要写，沉默不是表态）"
                        % (bid, k))

    # ⑤ 取证自洽
    # kind 的语义不同，要求的件也不同 —— 不能一刀切：
    #   run-capture / firmware-extract / bsp-source+official-fw → 有可比 DTB，dtb 必须给；
    #   bsp-source（只有厂商源码件、没提取到 DTB）→ 允许只给 dts + 指纹；
    #   none → 什么都不许声明（自相矛盾会被抓）。
    # dts 是可选元数据：给了就必须在位，没给不算错（板级 DTS 在 dts/ 里）。
    SUM_REQUIRED = ("run-capture", "firmware-extract", "bsp-source+official-fw")
    if kind and kind != "none":
        lit_sums = str(dig(c, "truth.sha256sums") or "")
        if not lit_sums:
            errs.append("[%s] [truth].kind=%r 但没给 truth.sha256sums" % (bid, kind))
        elif not os.path.isfile(os.path.join(bd, lit_sums)):
            errs.append("[%s] [truth].sha256sums=%r 不在位" % (bid, lit_sums))
        else:
            st = io.open(os.path.join(bd, lit_sums), encoding="utf-8",
                         errors="replace").read()
            if not SHA_LINE.search(st):
                errs.append("[%s] %s 里没有任何 sha256 指纹 —— 取证没有凭据就是摆设"
                            % (bid, lit_sums))
        if kind in SUM_REQUIRED:
            lit = str(dig(c, "truth.dtb") or "")
            if not lit:
                errs.append("[%s] [truth].kind=%r 但没有 DTB 基线（truth.dtb）" % (bid, kind))
            elif not os.path.isfile(os.path.join(bd, lit)):
                errs.append("[%s] [truth].dtb=%r 不在位" % (bid, lit))
        for label in ("dts",):
            rel = str(dig(c, "truth." + label) or "")
            if rel and not os.path.isfile(os.path.join(bd, rel)):
                errs.append("[%s] [truth].%s=%r 不在位" % (bid, label, rel))
    elif kind == "none":
        for label in ("dtb", "dts"):
            if dig(c, "truth." + label):
                errs.append("[%s] [truth].kind=\"none\" 却声明了 truth.%s —— 自相矛盾"
                            % (bid, label))

    # ⑥ 不继承证据
    tdir = os.path.join(bd, "truth")
    if os.path.isdir(tdir):
        others = [b for b in boards_of(root) if b != bid]
        for dirpath, _, files in os.walk(tdir):
            for f in files:
                for o in others:
                    if o in f:
                        errs.append("[%s] truth/%s 带着别的板 id（%s）—— 不许继承母板取证"
                                    % (bid, f, o))
                        break

    # ⑦ 判据自证
    # 判据"能不能自测"必须**真跑一次**才算数：h88k / k1 的脚本里根本没有
    # `--selftest` 这个字符串，它们把 argv 交给 tools/lib/paritykit.py 统一分派 ——
    # 按源码 grep 判，会把两条真好用的判据判成"不自测"（判据看得太窄）。
    # 两个条件缺一不可：
    #   (a) `--selftest` 真跑通（负例有效才叫自测）；
    #   (b) 拿一个瞎编的参数跑，必须非 0 —— 否则它只是"忽略任何参数都返回 0"，
    #       不是判据，是摆设。
    parity = str(dig(c, "gates.parity") or "").strip()
    if parity:
        pp = os.path.join(root, parity)
        if not os.path.isfile(pp):
            errs.append("[%s] [gates].parity=%r 指向的脚本不在位" % (bid, parity))
        else:
            good, why = selftest_ok(pp)
            if not good:
                errs.append("[%s] %s 自测跑不通：%s" % (bid, parity, why))

    # ⑧ 审计有基线
    audit = str(dig(c, "gates.audit") or "").strip()
    if audit and audit != "none" and kind in ("", "none"):
        errs.append("[%s] [gates].audit=%r 但没有取证基线（truth.kind=%r）—— 审计无从比"
                    % (bid, audit, kind or ""))

    # ⑨ legacy 留档不是空壳
    leg = os.path.join(bd, "LEGACY-README.md")
    if os.path.isfile(leg):
        n = os.path.getsize(leg)
        if n < 1024:
            errs.append("[%s] LEGACY-README.md 只有 %d 字节 —— 留档要有旧仓原文，空壳等于没留" %
                        (bid, n))
    return errs


def evaluate(root=ROOT):
    errs = []
    for b in boards_of(root):
        errs += check_board(b, root)
    return errs


def matrix(root=ROOT):
    cols = ("目录", "说明件", "文档四事实", "表态", "取证自洽", "判据自证", "legacy留档")
    rows = []
    for b in boards_of(root):
        c = tomllib.load(open(os.path.join(root, "boards", b, "board.toml"), "rb"))
        bd = os.path.join(root, "boards", b)
        kind = str(dig(c, "truth.kind") or "")
        soc = str(dig(c, "board.soc") or "")
        fdt = os.path.basename(str(dig(c, "build.boot_fdt_file") or ""))
        docp = os.path.join(bd, "docs", "README.md")
        doc = io.open(docp, encoding="utf-8", errors="replace").read() if os.path.isfile(docp) else ""
        parity = str(dig(c, "gates.parity") or "").strip()
        ok = [
            all(os.path.isdir(os.path.join(bd, d)) for d in REQ_DIRS)
            and os.path.isdir(os.path.join(bd, "config", "boards")),
            all(os.path.isfile(os.path.join(bd, r)) for r in REQ_FILES),
            bool(doc) and b in doc and bool(soc) and soc in doc and bool(fdt) and fdt in doc,
            all(has_key(c, k) for k in STANCE_KEYS),
            (kind in ("run-capture", "firmware-extract", "bsp-source+official-fw")
             and all(dig(c, "truth." + k) for k in ("dtb", "sha256sums")))
            or (kind == "factory-dtb" and bool(dig(c, "truth.sha256sums")))
            or (kind == "bsp-source" and bool(dig(c, "truth.sha256sums")))
            or (kind == "none" and not dig(c, "truth.dtb")),
            bool(parity) and os.path.isfile(os.path.join(root, parity))
            and selftest_ok(os.path.join(root, parity))[0],
            os.path.isfile(os.path.join(bd, "LEGACY-README.md"))
            and os.path.getsize(os.path.join(bd, "LEGACY-README.md")) >= 1024,
        ]
        rows.append((b, ok))
    w = max((len(r[0]) for r in rows), default=4)
    print("板".ljust(w), " ".join(c.rjust(12) for c in cols), "  取证方式")
    for b, ok in rows:
        c = tomllib.load(open(os.path.join(root, "boards", b, "board.toml"), "rb"))
        print(b.ljust(w), " ".join(("     ✓      " if x else "     ✗      ") for x in ok),
              "  " + str(dig(c, "truth.kind") or "—"))
    return sum(1 for _, ok in rows if not all(ok))


def _stub(bid, model=None, kind="none", audit="none", parity=""):
    return """\
schema = 1

[board]
id = "%s"
name = "测试板"
vendor = "v"
model = "%s"
soc = "rk3588"
family = "rockchip-rk3588"
legacy_repo = ""

[build]
boot_fdt_file = "rockchip/rk3588-%s.dtb"
extensions = ["istorenext"]

[wireless]
enabled = false

[truth]
kind = "%s"

[gates]
audit = "%s"
parity = "%s"
""" % (bid, model or ("MODEL-" + bid), bid, kind, audit, parity)


def selftest():
    import shutil
    import tempfile

    fails = []
    t = tempfile.mkdtemp(prefix="fwl-")
    DOC = ("# %(bid)s\n\n- SoC：rk3588\n- DTB：rk3588-%(bid)s.dtb\n- 取证：未取证（kind=none）\n"
           + "填充" * 200 + "\n")

    def mk(bid, body=None, files=("dts/x.dts", "config/boards/%s.cfg" % "X",
                                  "extensions/x.sh", "LEGACY-README.md")):
        bd = os.path.join(t, "boards", bid)
        for d in REQ_DIRS:
            os.makedirs(os.path.join(bd, d), exist_ok=True)
        for rel in files:
            p = os.path.join(bd, rel.replace("X", bid))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            io.open(p, "w", encoding="utf-8", newline="\n").write("x" * 1200)
        io.open(os.path.join(bd, "board.toml"), "w", encoding="utf-8", newline="\n").write(
            body if body is not None else _stub(bid))
        # docs/README.md 与 truth/README.md 单独写（前者内容要判、后者要是说明）
        io.open(os.path.join(bd, "docs", "README.md"), "w", encoding="utf-8",
                newline="\n").write(DOC % {"bid": bid})
        io.open(os.path.join(bd, "truth", "README.md"), "w", encoding="utf-8",
                newline="\n").write("无取证基线：未取到本板 DTB。\n")
        return bd

    def run(bid):
        return " | ".join(check_board(bid, t))

    try:
        mk("good")
        if run("good"):
            fails.append("正例（完整骨架）被误判：%s" % run("good"))

        def bad(tag, mutate=None, path=None, want=""):
            mk(tag)
            bdp = os.path.join(t, "boards", tag)
            p = os.path.join(bdp, "board.toml")
            if path:
                victim = os.path.join(bdp, path)
                if os.path.isdir(victim):
                    shutil.rmtree(victim)
                else:
                    os.remove(victim)
            if mutate:
                # 先读再开写：`io.open(p,"w").write(mutate(io.open(p).read()))` 会先截断文件，
                # 于是 mutate 读到的是空串 —— 自测会以「全员缺字段」的假红暴露出来。
                old = io.open(p, encoding="utf-8").read()
                new = mutate(old)
                io.open(p, "w", encoding="utf-8", newline="\n").write(new)
            got = run(tag)
            if want not in got:
                fails.append("%s：没抓到（期望含 %r，实得 %r）" % (tag, want, got or "通过"))

        bad("nodoc", path="docs/README.md", want="缺 docs/README.md")
        bad("notruthdoc", path="truth/README.md", want="缺 truth/README.md")
        bad("nolegacy", path="LEGACY-README.md", want="缺 LEGACY-README.md")
        # 空壳文档：删掉 SoC 一行
        mk("emptydoc")
        io.open(os.path.join(t, "boards", "emptydoc", "docs", "README.md"), "w",
                encoding="utf-8", newline="\n").write("# emptydoc\n\n空了。\n")
        if "没写到" not in run("emptydoc"):
            fails.append("空壳 docs/README.md：没抓到")
        # 缺表态键
        bad("nostance", lambda s: s.replace('legacy_repo = ""\n', ""),
            want="契约缺 [board.legacy_repo]")
        # kind=none 却声明 dtb
        bad("contradict", lambda s: s.replace('kind = "none"', 'kind = "none"\ndtb = "truth/x.dtb"'),
            want="自相矛盾")
        # kind≠none 但取证件一件都没给
        bad("nofiles", lambda s: s.replace('kind = "none"', 'kind = "run-capture"'),
            want="没给 truth.sha256sums")
        # 继承别的板证据
        mk("inherit")
        io.open(os.path.join(t, "boards", "inherit", "truth", "rk3588-good.dtb"), "w",
                encoding="utf-8", newline="\n").write("x")
        if "带着别的板 id" not in run("inherit"):
            fails.append("truth/ 里有别的板 id 的件：没抓到")
        # parity 真能自测（正例）：分派参数 + 自测退出 0 —— 不许误判
        mk("goodparity", body=_stub("goodparity",
                                    parity="tools/boards/goodparity-parity-check.py"))
        gp = os.path.join(t, "tools", "boards", "goodparity-parity-check.py")
        os.makedirs(os.path.dirname(gp), exist_ok=True)
        io.open(gp, "w", encoding="utf-8", newline="\n").write(
            "import sys\n"
            "if '--selftest' in sys.argv[1:]:\n    print('[selftest] 1/1')\n    sys.exit(0)\n"
            "sys.exit(2)\n")
        if run("goodparity"):
            fails.append("会自测的 parity 被误判：%s" % run("goodparity"))

        # parity 不能自测（负例）：忽略任何参数都退 0 = 摆设，必须抓
        mk("noselftest", body=_stub("noselftest",
                                    parity="tools/boards/noselftest-parity-check.py"))
        pp = os.path.join(t, "tools", "boards", "noselftest-parity-check.py")
        os.makedirs(os.path.dirname(pp), exist_ok=True)
        io.open(pp, "w", encoding="utf-8", newline="\n").write("print('no selftest')\n")
        if "自测跑不通" not in run("noselftest"):
            fails.append("parity 不能自测：没抓到（实得 %r）" % (run("noselftest") or "通过"))
        # 审计有基线才允许 audit≠none
        bad("auditnobase", lambda s: s.replace('audit = "none"', 'audit = "factory-parity"'),
            want="审计无从比")
        # 缺骨架目录
        bad("nodir", path="truth", want="缺目录 truth/")
    finally:
        shutil.rmtree(t, ignore_errors=True)

    for f in fails:
        print("✗ " + f, file=sys.stderr)
    if fails:
        return 1
    print("✓ framework-lint 自测通过（正例 1 / 负例 9）")
    return 0


def main(argv):
    if tomllib is None:
        print("✗ 需要 Python 3.11+（tomllib）", file=sys.stderr)
        return 2
    if "--selftest" in argv:
        return selftest()
    if "--matrix" in argv:
        return 1 if matrix() else 0
    errs = evaluate()
    for e in errs:
        print("✗ " + e, file=sys.stderr)
    if errs:
        print("\n%d 处偏离标准骨架 —— 新板照抄时会不知道该抄哪个板" % len(errs),
              file=sys.stderr)
        return 1
    print("✅ 全部 %d 块板骨架一致（目录 / 说明件 / 文档四事实 / 表态 / 取证 / 判据自证 / 留档）"
          % len(boards_of(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
