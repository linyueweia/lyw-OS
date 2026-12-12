#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""newboard.py —— 新板接入脚手架：加一块板 = 加配置，CI 自动就会跑它。

做的事（全部机械、无人工编码）：
  1. 从一块成熟板 clone 目录骨架（dts/ assets/ extras/），**不含** truth/、config/、
     extensions/、docs/、legacy.csc.orig —— 那些是「别人的取证和别人的生成物」，
     照抄进来会造成两块板共用一份证据的假绿；
  2. 文件名与文本里的母板 id 全部替换成新板 id；
  3. tree 级改写：truth.kind="none"（等你自己取证）、gates.audit="none"、
     gates.parity=""（等你自己写判据）、legacy_repo="" ；
  4. 跑 genboard.py 生成 csc / roceos 扩展 / **每板手动工作流**；
  5. 跑 contract-gate 只验这一块板，把「还差什么」直接打印成 TODO。

之后不需要改任何 workflow / 脚本：策划器按 boards/*/board.toml 发现板，
CI 的 dtb/build matrix 由它驱动（push 侧），而 `.github/workflows/board-<id>.yml`
由生成器出（手动侧：Actions 侧栏点这块板的名字即构建它）。
两条路都有自测钉着：plan-boards.py --selftest / 本文件 --selftest。

用法：
  python3 tools/newboard.py r5s-lite --from dc-a588 --name "NanoPi R5S Lite"
  python3 tools/newboard.py --selftest
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SKIP = ("truth", "config", "extensions", "docs", "legacy.csc.orig")
TEXT_EXT = (".toml", ".dts", ".dtsi", ".sh", ".md", ".txt", ".conf")


def board_dir(root: str, bid: str) -> str:
    return os.path.join(root, "boards", bid)


def _rewrite_section(text: str, section: str, new_body: str) -> str:
    """把 TOML 里整段 [section] 替换掉（到下一个顶格 '[' 或文件尾）。"""
    pat = re.compile(r"^\[" + re.escape(section) + r"\]\s*$.*?(?=^\[|\Z)",
                     re.M | re.S)
    if not pat.search(text):
        return text
    return pat.sub(new_body.rstrip() + "\n\n", text, count=1)


def scaffold(root: str, bid: str, donor: str, name: str | None = None) -> str:
    """在 root 下造出 boards/<bid>/。返回新板目录。失败抛 SystemExit。"""
    if not ID_RE.match(bid):
        raise SystemExit(f"板 id 只能是小写字母/数字/连字符：{bid!r}")
    src, dst = board_dir(root, donor), board_dir(root, bid)
    if not os.path.isfile(os.path.join(src, "board.toml")):
        raise SystemExit(f"母板不存在：boards/{donor}/board.toml")
    if os.path.exists(dst):
        raise SystemExit(f"boards/{bid}/ 已存在，不覆盖")

    os.makedirs(dst)
    for entry in os.listdir(src):
        if entry in SKIP:
            continue
        s, d = os.path.join(src, entry), os.path.join(dst, entry)
        if os.path.isdir(s):
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)

    # 1) 文件名里的母板 id → 新板 id（dts/truth 都是按板名命名的）
    for dirpath, _, files in os.walk(dst):
        for fn in files:
            if donor in fn:
                os.rename(os.path.join(dirpath, fn),
                          os.path.join(dirpath, fn.replace(donor, bid)))

    # 2) 文本内容里的母板 id → 新板 id
    for dirpath, _, files in os.walk(dst):
        for fn in files:
            p = os.path.join(dirpath, fn)
            if not p.endswith(TEXT_EXT):
                continue
            try:
                t = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                continue
            if donor in t:
                open(p, "w", encoding="utf-8", newline="\n").write(t.replace(donor, bid))

    # 3) 别人的证据/判据不能继承 —— 继承 = 两块板共用一份取证，是最危险的假绿
    tp = os.path.join(dst, "board.toml")
    t = open(tp, encoding="utf-8").read()
    t = _rewrite_section(t, "truth",
                         "[truth]\n"
                         "# TODO 取证：取到本板的 DTB/DTS 后填回来，并生成 truth/SHA256SUMS\n"
                         'kind = "none"\n')
    t = _rewrite_section(t, "gates",
                         "[gates]\n"
                         "# TODO 取证后选择审计方式：factory-parity | hardware-truth | none\n"
                         'audit = "none"\n'
                         "# TODO 写本板判据：python3 tools/board/<id>-parity-check.py（带 --selftest）\n"
                         'parity = ""\n'
                         "console_rootfs = true\n"
                         "image_gate = true\n")
    t = re.sub(r'^legacy_repo\s*=.*$', 'legacy_repo = ""', t, count=1, flags=re.M)
    if name:
        t = re.sub(r'^name\s*=.*$', f'name = "{name}"', t, count=1, flags=re.M)
        # model 是「这台机器到底是谁」的唯一人读标识，沿用母板会被克隆判据直接抓红；
        # 给了 --name 就先按它落，真值等取证后再校准。
        t = re.sub(r'^model\s*=.*$', f'model = "{name}"', t, count=1, flags=re.M)
    open(tp, "w", encoding="utf-8", newline="\n").write(t)
    return dst


def genboard(root: str) -> int:
    return subprocess.run([sys.executable, os.path.join(root, "tools", "genboard.py")],
                          cwd=root).returncode


def gate_one(root: str, bid: str) -> tuple[int, str]:
    r = subprocess.run([sys.executable, os.path.join(root, "tools", "contract-gate.py"), bid],
                       cwd=root, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    bid = argv[0]
    donor, name = "dc-a588", None
    if "--from" in argv:
        donor = argv[argv.index("--from") + 1]
    if "--name" in argv:
        name = argv[argv.index("--name") + 1]

    scaffold(ROOT, bid, donor, name)
    print(f"✓ 已生成 boards/{bid}/（骨架来自 {donor}，未继承它的 truth/ 与生成物）")
    if genboard(ROOT) != 0:
        print("✗ 生成器失败：先修 board.toml", file=sys.stderr)
        return 1
    rc, out = gate_one(ROOT, bid)
    print(out.strip())
    print(f"""
下一步（做完这些，push 上去 CI 就会自动带上 boards/{bid}/）：
  1. boards/{bid}/dts/ 里放本板真实 DTS/DTSI（别留母板内容）；
  2. 改 [network].order / admin_ip / admin_interface 为本板实测值；
  3. 取到本板 DTB/DTS 后填回 [truth]（kind / dtb / dts / sha256sums），
     并在 boards/{bid}/truth/SHA256SUMS 里落 hash；
  4. 写 boards/{bid}/ 之外的判据：tools/board/{bid}-parity-check.py（带 --selftest），
     填回 [gates].parity 与 [gates].audit；
  5. 反复跑：python3 tools/contract-gate.py {bid} → 直到 0 条红。
     现在还剩 {out.count('✗')} 条红，就是上面这些待办。
""")
    return 0


def selftest() -> int:
    """在临时仓里真造一块板，证明「加配置 → 生成 → 门禁识别 → 策划器纳入」这条链是通的。"""
    fails: list[str] = []
    tmp = tempfile.mkdtemp(prefix="newboard-")
    try:
        os.makedirs(os.path.join(tmp, "boards"))
        shutil.copytree(os.path.join(ROOT, "boards", "dc-a588"),
                        os.path.join(tmp, "boards", "dc-a588"),
                        ignore=shutil.ignore_patterns("truth", "config", "extensions",
                                                      "docs", "legacy.csc.orig"))
        for d in ("templates", "common"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d))
        os.makedirs(os.path.join(tmp, "tools"))
        for f in ("genboard.py", "plan-boards.py", "contract-gate.py"):
            shutil.copy2(os.path.join(ROOT, "tools", f), os.path.join(tmp, "tools", f))
        for f in ("official-roceos.txt",):
            if os.path.exists(os.path.join(ROOT, f)):
                shutil.copy2(os.path.join(ROOT, f), os.path.join(tmp, f))

        dst = scaffold(tmp, "zz-new", "dc-a588", "ZZ New Board")
        cases = [
            ("生成 board.toml", os.path.isfile(os.path.join(dst, "board.toml"))),
            ("id 已换成新板", 'id = "zz-new"' in open(os.path.join(dst, "board.toml"),
                                                     encoding="utf-8").read()),
            ("不继承母板 truth/", not os.path.exists(os.path.join(dst, "truth"))),
            ("名字按 --name 落盘", 'name = "ZZ New Board"' in open(os.path.join(dst, "board.toml"),
                                                               encoding="utf-8").read()),
        ]
        for n, ok in cases:
            if not ok:
                fails.append(n)

        if genboard(tmp) != 0:
            fails.append("genboard 跑不通")
        csc = os.path.join(dst, "config", "boards", "zz-new.csc")
        if not os.path.isfile(csc):
            fails.append("生成物 boards/zz-new/config/boards/zz-new.csc 不存在")
        wf = os.path.join(tmp, ".github", "workflows", "board-zz-new.yml")
        if not os.path.isfile(wf):
            fails.append("生成物 .github/workflows/board-zz-new.yml 不存在（新板在侧栏点不到）")
        elif "构建 · ZZ New Board（zz-new）" not in open(wf, encoding="utf-8").read():
            fails.append("新板工作流的 name 没换成新板名（工作流模板占位符没替换）")

        from importlib import util as _util
        spec = _util.spec_from_file_location("pb", os.path.join(tmp, "tools", "plan-boards.py"))
        pb = _util.module_from_spec(spec)
        spec.loader.exec_module(pb)
        old = pb.ROOT
        pb.ROOT = tmp
        try:
            got = pb.all_boards(pb.boards_dir())
            if "zz-new" not in got:
                fails.append(f"策划器没发现新板（实得 {got}）")
            sel = pb.parse_want("zz-new", got)
            if sel != ["zz-new"]:
                fails.append(f"单板 dispatch 没选中新板（实得 {sel}）")
            changed = pb.select_push(["boards/zz-new/board.toml"], got)
            if changed != ["zz-new"]:
                fails.append(f"push 只改新板时没分片（实得 {changed}）")
        finally:
            pb.ROOT = old

        rc, out = gate_one(tmp, "zz-new")
        if "没有 board.toml" in out:
            fails.append("门禁把新板当成漏板")
        if "未写板级判据" not in out:
            fails.append("门禁没提示「新板缺板级判据」—— 克隆板会被当成合格板放过")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for f in fails:
        print("✗ " + f)
    print("✓ newboard 自测通过：造板 → 生成 → 门禁识别 → 策划器纳入，全链通"
          if not fails else "newboard 自测失败")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
