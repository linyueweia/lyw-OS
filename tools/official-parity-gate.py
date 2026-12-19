#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""official-parity-gate.py —— 官方偏离登记门禁（让"接近官方"可机器审计）。

为什么要有这一道：
  口头上说"对齐官方"没用 —— 六块板各自的历史扩展/钩子/补丁一多，哪些是
  官方也有的、哪些是硬件逼出来的、哪些只是历史遗留，没台账就只能靠记忆。
  2026-12-19 审计就发现 H88K 官方 initrd 固件钩子在迁移到 board.toml 时
  静默漏挂：板还能编、门禁还绿，但产物已经偏离官方。所以把"偏离"本身
  变成必须显式登记、可机器核对的对象：
    · official-deviations.toml 是全仓唯一机器可读台账；
    · 平台自动扫描 extensions / extras.hooks / kernel_patches / overlay /
      admin_ip_watchdog / bridge_name / 分区表，未登记即红；
    · 标准件不算偏离：istorenext、本仓生成的 *-roceos 薄壳；
    · 登记条目若在板上已不存在（失效登记）也红，防止台账腐烂；
    · official_pin 必须等于 last-upstream-sha：官方框架一更新就红，强制复核
      源码与整张表，不允许静默跟版。

用法：
  python3 tools/official-parity-gate.py            # 全仓
  python3 tools/official-parity-gate.py --selftest # 负例自测
"""
import glob
import os
import re
import shutil
import sys
import tempfile

try:
    import tomllib
except ImportError:  # pragma: no cover
    sys.exit("需要 Python 3.11+（tomllib）")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = "official-deviations.toml"

RED, GRN, YEL, RST = "\033[31m", "\033[32m", "\033[33m", "\033[0m"

KINDS = {
    "partition_table", "firmware", "admin_ip_watchdog", "network_bridge",
    "extension", "extras_hook", "kernel_patch", "overlay", "kernel_target",
}
CLASSES = {"official-parity", "hardware-required", "repo-policy", "pending-verify"}
REQUIRED = ("id", "scope", "kind", "subject", "official", "ours",
            "classification", "reason", "evidence")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def standard_extension(name):
    """标准件：官方 istorenext + 本仓生成的 <id>-roceos 薄壳。"""
    return name == "istorenext" or name.endswith("-roceos")


def load_boards(root):
    out = {}
    for p in sorted(glob.glob(os.path.join(root, "boards", "*", "board.toml"))):
        bid = os.path.basename(os.path.dirname(p))
        with open(p, "rb") as f:
            out[bid] = tomllib.load(f)
    return out


def load_registry(root):
    p = os.path.join(root, REGISTRY)
    if not os.path.isfile(p):
        return None, [f"缺少偏离登记台账 {REGISTRY}"]
    try:
        with open(p, "rb") as f:
            return tomllib.load(f), []
    except Exception as e:  # noqa: BLE001
        return None, [f"{REGISTRY} 解析失败：{e}"]


def _has_entry(entries, kind, scope, subject):
    for e in entries:
        if e.get("kind") != kind or e.get("subject", "") != subject:
            continue
        es = e.get("scope")
        if es == "*" or es == scope:
            return e
    return None


def validate(root=ROOT):
    errs = []
    bmap = load_boards(root)
    if not bmap:
        return ["boards/ 下没有任何 board.toml"]

    data, rerrs = load_registry(root)
    errs += rerrs
    if data is None:
        return errs

    if data.get("schema") != 1:
        errs.append(f"{REGISTRY}: schema 必须为 1（当前={data.get('schema')!r}）")

    # 官方 pin 与 last-upstream-sha 对齐：官方升级必须人工复核台账
    pin = str(data.get("official_pin", "")).strip()
    if not SHA_RE.match(pin):
        errs.append(f"{REGISTRY}: official_pin 不是 40 位 SHA（{pin!r}）")
    else:
        up = os.path.join(root, "last-upstream-sha")
        if os.path.isfile(up):
            cur = open(up, encoding="utf-8").read().strip()
            if cur != pin:
                errs.append(
                    f"官方框架 pin 已更新（last-upstream-sha={cur}，登记表仍为 {pin}）："
                    "请对照官方源码复核 official-deviations.toml 后同步 official_pin")
        else:
            errs.append("缺少 last-upstream-sha，无法核对 official_pin")

    entries = data.get("deviation", [])
    if not isinstance(entries, list) or not entries:
        errs.append(f"{REGISTRY}: 没有任何 [[deviation]] 条目")
        entries = []

    seen_ids = set()
    for i, e in enumerate(entries):
        tag = e.get("id") or f"#{i + 1}"
        for k in REQUIRED:
            if k not in e:
                errs.append(f"登记条目 {tag}: 缺字段 {k}")
        if "id" in e:
            if e["id"] in seen_ids:
                errs.append(f"登记条目 id 重复：{e['id']}")
            seen_ids.add(e["id"])
        kind = e.get("kind")
        if kind not in KINDS:
            errs.append(f"登记条目 {tag}: 未知 kind={kind!r}（允许：{sorted(KINDS)}）")
        cls = e.get("classification")
        if cls not in CLASSES:
            errs.append(f"登记条目 {tag}: 未知 classification={cls!r}（允许：{sorted(CLASSES)}）")
        scope = e.get("scope")
        if scope != "*" and scope not in bmap:
            errs.append(f"登记条目 {tag}: scope={scope!r} 不是 * 也不是现有板 id")
        ev = e.get("evidence")
        if not isinstance(ev, list) or not ev:
            errs.append(f"登记条目 {tag}: evidence 必须是非空路径数组")
        else:
            for rel in ev:
                if not isinstance(rel, str) or not os.path.exists(os.path.join(root, rel)):
                    errs.append(f"登记条目 {tag}: evidence 路径不存在：{rel!r}")

    # ── 自动扫描：每处可发现的偏离都必须有登记 ──────────────────────────────
    for bid, cfg in bmap.items():
        build = cfg.get("build", {})
        net = cfg.get("network", {})
        extras = cfg.get("extras", {}) or {}
        overlay = cfg.get("overlay", {}) or {}

        def need(kind, subject, shown):
            if not _has_entry(entries, kind, bid, subject):
                errs.append(f"[{bid}] 未登记的官方偏离：{shown}")

        pt = build.get("partition_table")
        if pt != "gpt":
            if not _has_entry(entries, "partition_table", bid, pt):
                errs.append(f"[{bid}] 分区表 {pt!r} 与官方 gpt 不同，但偏离登记表没有声明")

        if net.get("admin_ip_watchdog"):
            need("admin_ip_watchdog", "true",
                 "admin_ip_watchdog=true（官方无常驻补地址守护）")

        bridge = net.get("bridge_name")
        if bridge:
            need("network_bridge", bridge, f"bridge_name={bridge}（官方无桥机制）")

        for ext in build.get("extensions", []):
            if not standard_extension(ext):
                need("extension", ext, f"自定义扩展 {ext}")

        for hk in extras.get("hooks", []):
            need("extras_hook", hk, f"板级钩子 {hk}")

        for pat in build.get("kernel_patches", []) or []:
            need("kernel_patch", pat, f"内核补丁 {pat}")

        for ov in overlay.get("files", []) or []:
            need("overlay", ov, f"overlay 文件 {ov}")

    # ── 反向检查：登记了但板上已没有 = 失效登记（台账必须跟代码走）────────────
    for e in entries:
        tag = e.get("id", "?")
        kind, scope, sub = e.get("kind"), e.get("scope"), e.get("subject", "")
        cands = [scope] if scope != "*" else list(bmap.keys())
        if scope != "*" and scope not in bmap:
            continue  # 已在上文报过
        alive = False
        for bid in cands:
            cfg = bmap[bid]
            build = cfg.get("build", {})
            net = cfg.get("network", {})
            extras = cfg.get("extras", {}) or {}
            overlay = cfg.get("overlay", {}) or {}
            if kind == "partition_table":
                alive = build.get("partition_table") == sub
            elif kind == "firmware":
                alive = str(build.get("firmware", "")) == sub
            elif kind == "admin_ip_watchdog":
                alive = bool(net.get("admin_ip_watchdog")) is True and sub == "true"
            elif kind == "network_bridge":
                alive = net.get("bridge_name") == sub
            elif kind == "extension":
                alive = sub in build.get("extensions", [])
            elif kind == "extras_hook":
                alive = sub in extras.get("hooks", [])
            elif kind == "kernel_patch":
                alive = sub in (build.get("kernel_patches", []) or [])
            elif kind == "overlay":
                alive = sub in (overlay.get("files", []) or [])
            elif kind == "kernel_target":
                alive = build.get("kernel_target") == sub
            if alive:
                break
        if not alive:
            errs.append(
                f"失效登记 {tag}：kind={kind} scope={scope} subject={sub!r} "
                "在对应板上已不存在，请删除或更新该条")
    return errs


def main():
    if "--selftest" in sys.argv:
        return selftest()
    errs = validate(ROOT)
    if errs:
        print(RED + f"✗ 官方偏离门禁：{len(errs)} 条红" + RST)
        for e in errs:
            print("   -", e)
        return 1
    data, _ = load_registry(ROOT)
    entries = data.get("deviation", [])
    byc = {}
    for e in entries:
        byc[e.get("classification")] = byc.get(e.get("classification"), 0) + 1
    summary = " / ".join(f"{k}={v}" for k, v in sorted(byc.items()))
    print(GRN + f"✓ 官方偏离门禁通过：{len(entries)} 条已登记（{summary}），"
                "无未登记偏离、无失效登记" + RST)
    return 0


# ── 负例自测 ────────────────────────────────────────────────────────────────
PIN = "a" * 40
BASE_BOARD = """
schema = 1
[board]
id = "testb"
name = "Test B"
vendor = "t"
model = "TEST B"
compatible = ["t,testb"]
soc = "rk3588"
family = "rockchip-rk3588"
[build]
kernel_target = "vendor"
bootconfig = "x"
boot_fdt_file = "rockchip/t.dtb"
release = "trixie"
minimal = true
desktop = false
firmware = ""
partition_table = "msdos"
bootfs_type = "fat"
networking_stack = "none"
extensions = ["istorenext", "testb-roceos"]
kernel_patches = []
[network]
admin_ip = "192.168.100.1"
admin_interface = "eth0"
default_interface = "eth0"
admin_ip_watchdog = false
order = ["fe2a0000.ethernet"]
"""


def _base_registry():
    return f'''
schema = 1
official_pin = "{PIN}"

[[deviation]]
id = "pt"
scope = "*"
kind = "partition_table"
subject = "msdos"
official = "gpt"
ours = "msdos"
classification = "repo-policy"
reason = "r"
evidence = ["docs/x.md"]
'''


def _mk(tmp, board_extra="", reg=None, drop_doc=False):
    root = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(root, "boards", "testb"), exist_ok=True)
    os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    if not drop_doc:
        open(os.path.join(root, "docs", "x.md"), "w").write("x")
    open(os.path.join(root, "last-upstream-sha"), "w").write(PIN + "\n")
    open(os.path.join(root, "boards", "testb", "board.toml"), "w").write(
        BASE_BOARD + board_extra)
    open(os.path.join(root, REGISTRY), "w").write(reg if reg is not None else _base_registry())
    return root


def selftest():
    cases = []

    def case(name, expect_ok, board_extra="", reg=None, mutate=None):
        tmp = tempfile.mkdtemp(prefix="parity-")
        try:
            root = _mk(tmp, board_extra=board_extra, reg=reg)
            if mutate:
                mutate(root)
            errs = validate(root)
            if expect_ok:
                cases.append((name, not errs, "" if not errs else "; ".join(errs)))
            else:
                cases.append((name, bool(errs), "门禁没有报红"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    case("正例：只有标准件 + 全局已登记 msdos", True)

    def add_ext(root):
        p = os.path.join(root, "boards", "testb", "board.toml")
        s = open(p).read().replace('extensions = ["istorenext", "testb-roceos"]',
                                   'extensions = ["istorenext", "testb-roceos", "my-ext"]')
        open(p, "w").write(s)
    case("负例：未登记自定义扩展 my-ext", False, mutate=add_ext)

    def add_hook(root):
        p = os.path.join(root, "boards", "testb", "board.toml")
        open(p, "a").write('\n[extras]\nhooks = ["extras/foo.sh"]\n')
    case("负例：未登记 extras 钩子", False, mutate=add_hook)

    def add_patch(root):
        p = os.path.join(root, "boards", "testb", "board.toml")
        s = open(p).read().replace("kernel_patches = []",
                                   'kernel_patches = ["foo.patch"]')
        open(p, "w").write(s)
    case("负例：未登记内核补丁", False, mutate=add_patch)

    def add_watchdog(root):
        p = os.path.join(root, "boards", "testb", "board.toml")
        s = open(p).read().replace("admin_ip_watchdog = false",
                                   "admin_ip_watchdog = true")
        open(p, "w").write(s)
    case("负例：未登记 watchdog=true", False, mutate=add_watchdog)

    reg_stale = _base_registry() + '''
[[deviation]]
id = "ghost"
scope = "testb"
kind = "extras_hook"
subject = "extras/ghost.sh"
official = "o"
ours = "u"
classification = "hardware-required"
reason = "r"
evidence = ["docs/x.md"]
'''
    case("负例：失效登记（板上已无该钩子）", False, reg=reg_stale)

    reg_nodoc = _base_registry().replace('docs/x.md', 'docs/missing.md')
    case("负例：evidence 路径不存在", False, reg=reg_nodoc)

    reg_pin = _base_registry().replace(PIN, "b" * 40)
    case("负例：official_pin 与 last-upstream-sha 不一致", False, reg=reg_pin)

    reg_kt = _base_registry() + '''
[[deviation]]
id = "kt"
scope = "testb"
kind = "kernel_target"
subject = "vendor,edge"
official = "vendor,edge"
ours = "vendor"
classification = "repo-policy"
reason = "r"
evidence = ["docs/x.md"]
'''
    case("负例：登记的 kernel_target 与板上实际不符（失效）", False, reg=reg_kt)

    def add_full_ok(root):
        p = os.path.join(root, "boards", "testb", "board.toml")
        s = open(p).read()
        s = s.replace('extensions = ["istorenext", "testb-roceos"]',
                      'extensions = ["istorenext", "testb-roceos", "my-ext"]')
        s = s.replace("kernel_patches = []", 'kernel_patches = ["foo.patch"]')
        open(p, "w").write(s)
        open(p, "a").write('\n[extras]\nhooks = ["extras/foo.sh"]\n')
        reg = open(os.path.join(root, REGISTRY)).read() + '''
[[deviation]]
id = "e1"
scope = "testb"
kind = "extension"
subject = "my-ext"
official = "o"
ours = "u"
classification = "hardware-required"
reason = "r"
evidence = ["docs/x.md"]

[[deviation]]
id = "e2"
scope = "testb"
kind = "extras_hook"
subject = "extras/foo.sh"
official = "o"
ours = "u"
classification = "pending-verify"
reason = "r"
evidence = ["docs/x.md"]

[[deviation]]
id = "e3"
scope = "testb"
kind = "kernel_patch"
subject = "foo.patch"
official = "o"
ours = "u"
classification = "hardware-required"
reason = "r"
evidence = ["docs/x.md"]
'''
        open(os.path.join(root, REGISTRY), "w").write(reg)
    case("正例：全部偏离已登记 → 通过", True, mutate=add_full_ok)

    ok = sum(1 for _, good, _ in cases if good)
    for name, good, why in cases:
        print(("  " + GRN + "✓" + RST + " " + name) if good
              else ("  " + RED + "✗" + RST + " " + name + "  —— " + why))
    print(GRN + f"selftest 全过（{ok}/{len(cases)}）" + RST if ok == len(cases)
          else RED + "selftest 有遗漏" + RST)
    return 0 if ok == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
