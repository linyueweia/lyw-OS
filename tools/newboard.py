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


def scaffold(root: str, bid: str, donor: str, name: str | None = None,
             blank_dts: bool = False) -> str:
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

    # 4) docs/README.md 与 truth/README.md 的**骨架**（不是母板原文）
    #    以前这两件不生成，于是新板天生缺「板级入口」与「取证说明」——
    #    实测本仓 6 块板里有 4 块至今没有 docs/README.md，正是这么来的。
    #    这里只给空壳 + TODO：framework-lint ③ 会因为它缺四事实而红，
    #    红到人把事实填进去为止（空壳不算入口，别让它静默过关）。
    os.makedirs(os.path.join(dst, "docs"), exist_ok=True)
    os.makedirs(os.path.join(dst, "truth"), exist_ok=True)
    _write_if_absent(os.path.join(dst, "docs", "README.md"),
                     "# {nm}（`{bid}`）· iNextOS 板级入口\n\n"
                     "> TODO 这篇没写完之前，`python3 tools/framework-lint.py` 会一直红。\n\n"
                     "| 项 | 值 |\n|---|---|\n"
                     "| 板 id | `{bid}` |\n"
                     "| SoC | TODO（rk3568 / rk3588） |\n"
                     "| 板级设备树 | `dts/` 下的本板 DTS |\n"
                     "| 编出的 DTB | TODO（`[build].boot_fdt_file` 的 basename） |\n"
                     "| 内核 | vendor 6.1（`rk35xx-vendor-6.1`） |\n"
                     "| 取证基线 | TODO（有：kind + 三件；没有：写「未取证」） |\n"
                     "| 网口 | TODO（顺序 + 角色 + 管理口） |\n"
                     "| 无线 | TODO（有/无都要写） |\n\n"
                     "## 本板特有件（换了别的板就不存在）\n\n"
                     "TODO：真正让这块板成立的那几件（关机帧 / 独占补丁 / 固件软链 / 灯…）。\n\n"
                     "## 目录索引\n\n"
                     "TODO：dts / extensions / extras / truth / docs 各自是什么。\n\n"
                     "## 验收判据（实机）\n\n"
                     "TODO：串口到 multi-user.target / 口序 / 打流 / 无线 / 电源行为。\n"
                     .format(nm=name or bid, bid=bid))
    if blank_dts:
        # 不继承母板硬件事实：dts 从零生成 6.1 正确骨架（SoC 基类 + chosen + media-drm），
        # 其余留 TODO 等事实表填（dts-skeleton.py，纯函数调用，不写母板任何节点）。
        import importlib.util as _iu
        _spec = _iu.spec_from_file_location(
            "dts_skeleton", os.path.join(ROOT, "tools", "dts-skeleton.py"))
        _sk = _iu.module_from_spec(_spec)
        _spec.loader.exec_module(_sk)
        soc_m = re.search(r'^soc\s*=\s*"([^"]+)"', t, re.M)
        fdt_m = re.search(r'^boot_fdt_file\s*=\s*"[^"]*?([^"/]+)\.dtb"', t, re.M)
        soc = soc_m.group(1) if soc_m else "rk3568"
        dts_base = fdt_m.group(1) if fdt_m else "%s-%s" % (soc, bid)
        dts_dir = os.path.join(dst, "dts")
        if os.path.isdir(dts_dir):
            for fn in os.listdir(dts_dir):
                if fn.endswith((".dts", ".dtsi")):
                    os.unlink(os.path.join(dts_dir, fn))
        os.makedirs(dts_dir, exist_ok=True)
        body = _sk.render(soc, bid, name or bid, "vendor")
        open(os.path.join(dts_dir, dts_base + ".dts"), "w", encoding="utf-8", newline="\n").write(body)

    _write_if_absent(os.path.join(dst, "truth", "README.md"),
                     "# truth/ —— 本板取证状态\n\n"
                     "`[truth].kind = \"none\"`（脚手架默认值，必须改成事实）\n\n"
                     "## 为什么现在没有\n\n"
                     "TODO：三种来路（厂方 BSP / 出厂固件提取 / 实机 `/proc/device-tree`）\n"
                     "各自为什么没走通。没有就诚实写没有 —— 假装有比没有更糟。\n\n"
                     "## 怎么补\n\n"
                     "```bash\n"
                     "# 在目标板上\n"
                     "dtc -I fs -O dts /proc/device-tree > rk-{bid}-truth.dts\n"
                     "dtc -I dts -O dtb rk-{bid}-truth.dts -o rk-{bid}-truth.dtb\n"
                     "sha256sum rk-{bid}-truth.dtb > SHA256SUMS\n```\n\n"
                     "放进本目录，改 `board.toml` 的 `[truth]`，`[gates].audit` 才能从 `none` 升上去。\n"
                     .format(bid=bid))
    return dst


def _write_if_absent(path: str, body: str) -> None:
    """只补缺，不覆盖：重复 scaffold 到已有目录时不许把人写的说明冲掉。"""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8", newline="\n").write(body)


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
    donor, name, blank_dts = "dc-a588", None, False
    if "--from" in argv:
        donor = argv[argv.index("--from") + 1]
    if "--name" in argv:
        name = argv[argv.index("--name") + 1]
    blank_dts = "--blank-dts" in argv

    scaffold(ROOT, bid, donor, name, blank_dts)
    print(f"✓ 已生成 boards/{bid}/（骨架来自 {donor}，未继承它的 truth/ 与生成物）")
    if genboard(ROOT) != 0:
        print("✗ 生成器失败：先修 board.toml", file=sys.stderr)
        return 1
    rc, out = gate_one(ROOT, bid)
    print(out.strip())
    print(f"""
下一步（标准九步，第 1 步已完成；全流程体检用 tools/adapt-board.py）：
  2. 提事实：拆原厂固件 → 真值 DTB → 事实表（命令见 docs/从原厂固件到板级适配.md）：
       python3 tools/dtb-extract.py 原厂.img -o boards/{bid}/truth/factory
       python3 tools/factory-facts.py boards/{bid}/truth/factory/<真值.dtb> -o boards/{bid}/truth/facts.md --json boards/{bid}/truth/facts.json
  3. 填 board.toml 事实表（硬事实不继承母板）+ 写 DTS：
       python3 tools/dts-skeleton.py --id {bid} --soc rk3588 --name "..." --facts boards/{bid}/truth/facts.json -o boards/{bid}/dts/<板>.dts --force
       （或重起骨架时直接加 --blank-dts）
  4. 定取证：truth/ 归档真值 DTB/DTS + SHA256SUMS，改 [truth]；
     没有就保持 kind="none"，把 truth/README.md 的 TODO 写成"为什么没有、怎么补"；
  5. 写判据：tools/boards/{bid}-parity-check.py（必须带可跑的 --selftest）；
  6. 写入口：boards/{bid}/docs/README.md 的四事实（板 id / SoC / DTB / 取证状态）；
  7. 一键体检 → 红了按提示逐条修：
       python3 tools/adapt-board.py {bid} --with-dtb --full
     提交前四条门禁：
       python3 tools/contract-gate.py {bid}
       python3 tools/framework-lint.py
       python3 tools/genboard.py --check
       bash tools/verify-all.sh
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
            # 「不继承」= 不继承**取证件**，不是「不建目录」：目录与 README 必须有
            # （否则新板天生缺板级入口与取证说明 —— 本仓 4/6 块板就是这么缺的），
            # 但 truth/ 里一件母板的 DTB/DTS 都不许带过来。
            ("不继承母板取证件", not [f for f in os.listdir(os.path.join(dst, "truth"))
                                      if not f.endswith(".md")]),
            ("truth/README.md 已生成", os.path.isfile(os.path.join(dst, "truth", "README.md"))),
            ("docs/README.md 已生成", os.path.isfile(os.path.join(dst, "docs", "README.md"))),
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

        # --blank-dts：不继承母板 dts，只留 6.1 空白骨架
        dstb = scaffold(tmp, "zz-blank", "dc-a588", "ZZ Blank", blank_dts=True)
        bdts = os.listdir(os.path.join(dstb, "dts"))
        if len(bdts) != 1 or not bdts[0].endswith(".dts"):
            fails.append("blank-dts 应只生成 1 份 dts，实得 %r" % bdts)
        else:
            body = open(os.path.join(dstb, "dts", bdts[0]), encoding="utf-8").read()
            if "dts-skeleton.py 生成" not in body or "media-drm.dtsi" not in body:
                fails.append("blank-dts 生成内容不是 6.1 空白骨架")
            if "dc-a588" in body:
                fails.append("blank-dts 仍残留母板 id")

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
