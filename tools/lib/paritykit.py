# -*- coding: utf-8 -*-
"""板级判据的公共骨架（跑真 DTB + 判据自测）。

为什么单独一层：`tools/lib/fdtlib.py` 是 FDT 解析/序列化的**唯一实现**，
但「怎么跑、怎么证明判据不是摆设」在 6 块板里被抄了 6 遍（g68-plus 一份、
ai-733 一份、dc-a588 用的是 fdtlib 自带一份）。这里把跑法与自测收成一份，
板级脚本只声明 GROUPS（断言表）+ 合成正例树。

判据自测（`--selftest`）的铁律（前提不成立就是假绿）：
  ① 合成树必须全绿 —— 否则判据与夹具已不一致，后面的负例毫无意义；
  ② 每条判据都要**至少存在一处单点篡改能让它精确报红**；
     找不到说明这条判据没在干活（典型：只写了 r_has 而属性永远在）。
  ③ 篡改来源：删属性 / 删节点 / 加属性 三类全自动生成，
     否定型判据（断言"不得有 X"）自动由"加属性"那一类覆盖；
     `r_absent`（断言"节点不得存在"）与"值翻错"两类自动生成不了，
     由板级脚本用 extra_variants 显式补，**不允许静默跳过**。

用法（板级脚本）：
    import paritykit as pk
    ...
    def main(argv): return pk.main(argv, BOARD, GROUPS, synth_tree, extra_variants)
    python3 tools/boards/<id>-parity-check.py <dtb>
    python3 tools/boards/<id>-parity-check.py --selftest
"""
import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

_spec = importlib.util.spec_from_file_location("fdtlib", os.path.join(HERE, "fdtlib.py"))
fdt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fdt)

_p32, _s = fdt._p32, fdt._s
build_dtb, parse_fdt, cells, as_str, hx = (
    fdt.build_dtb, fdt.parse_fdt, fdt.cells, fdt.as_str, fdt.hx)

# 判据工厂全部转出，板级脚本只写断言不写解析
r_status = fdt.r_status
r_cells = fdt.r_cells
r_cells_all = fdt.r_cells_all
r_str = fdt.r_str
r_gpio = fdt.r_gpio
r_gpio_not = fdt.r_gpio_not
r_ph = fdt.r_ph
r_has = fdt.r_has
r_has_bool = fdt.r_has_bool
r_not_has = fdt.r_not_has
r_str_any = fdt.r_str_any
r_str_none = fdt.r_str_none
r_off = fdt.r_off
r_absent = fdt.r_absent

# 自动生成"加属性"变体时用的候选属性名：判据里禁止出现的那些属性必须在这里
# 至少出现一次，否则对应的否定型判据会被判成「负例无效」而红出来（这是有意的，
# 逼着人把新禁令登记进来，别指望它自己生效）。
EXTRA_PROP_CANDIDATES = [
    "bootargs", "phy-handle", "data-lanes", "num-lanes", "extcon",
    "vpcie3v3-supply", "wifi_chip_type", "snps,reset-gpio", "reset-gpios",
    "vmmc-supply", "regulator-always-on", "system-power-controller",
    "mcu,system-power-controller", "wdt_timeout", "wdt_auto",
    "mmc-hs400-enhanced-strobe",
]


def _parse_tree(tree):
    fd, path = tempfile.mkstemp(suffix=".dtb")
    try:
        os.write(fd, build_dtb(tree))
        os.close(fd)
        return parse_fdt(path)[:2]
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _run(nodes, ph, groups, verbose):
    """跑断言并返回 [(组, 名, 错误)]；断言自身抛异常也算红（不许吞）。"""
    fdt.set_symbols(fdt.symbols_of(nodes))
    fdt.apply_symbols(nodes)
    out = []
    for gname, items in groups:
        if verbose:
            print("── %s" % gname)
        for name, rule in items:
            try:
                err = rule(nodes, ph)
            except Exception as exc:
                err = "判据执行异常: %r" % (exc,)
            out.append((gname, name, err))
            if verbose:
                print(("  ✅ " if not err else "  ❌ ") + name + ("" if not err else " —— %s" % err))
    return out


def check(dtb_path, board, groups):
    try:
        nodes, ph, _ = parse_fdt(dtb_path)
    except Exception as exc:
        print("DTB 解析失败: %s" % exc, file=sys.stderr)
        return 3
    res = _run(dict(nodes), ph, groups, verbose=True)
    red = [x for x in res if x[2]]
    print("=== %s 板级判据：%d 条，红 %d 条 ===" % (board, len(res), len(red)))
    if red:
        return 1
    print("全部通过（%d/%d）" % (len(res), len(res)))
    return 0


def selftest(board, groups, synth_tree, extra_variants=()):
    base = synth_tree()

    # ① 正例必须全绿
    nodes, ph = _parse_tree(base)
    res = _run(dict(nodes), ph, groups, verbose=False)
    bad = [x for x in res if x[2]]
    if bad:
        print("[selftest] 正例未全绿 —— 判据与夹具不一致，先修这里（负例无意义）：")
        for g, n, e in bad:
            print("   [RED] %s :: %s -> %s" % (g, n, e))
        return 1

    # ② 生成变体池
    variants = [("extra: " + d, _parse_tree(t)) for d, t in extra_variants]
    for p in list(base):
        variants.append(("删节点 %s" % p,
                         _parse_tree({k: dict(v) for k, v in base.items() if k != p})))
        for prop in list(base[p]):
            t = {k: dict(v) for k, v in base.items()}
            del t[p][prop]
            variants.append(("删属性 %s:%s" % (p, prop), _parse_tree(t)))
    for prop in EXTRA_PROP_CANDIDATES:
        t = {k: dict(v) for k, v in base.items()}
        for p in t:
            t[p][prop] = b""
        variants.append(("加属性 %s（全树）" % prop, _parse_tree(t)))

    # ③ 每条判据都必须被某处篡改精确打红
    total = passed = 0
    for gname, items in groups:
        for name, rule in items:
            total += 1
            hit = None
            for desc, (nv, pv) in variants:
                fdt.set_symbols(fdt.symbols_of(nv))
                fdt.apply_symbols(nv)
                try:
                    if rule(nv, pv) is not None:
                        hit = desc
                        break
                except Exception:
                    hit = desc + "（判据异常）"
                    break
            if hit:
                passed += 1
            else:
                print("  [负例无效] %s :: %s —— 任何单点篡改都仍绿，判据是摆设"
                      % (gname, name))
    print("[selftest] %s：%d/%d 条判据负例有效（变体 %d 个）"
          % (board, passed, total, len(variants)))
    return 0 if passed == total else 1


def main(argv, board, groups, synth_tree, extra_variants=()):
    if "--selftest" in argv[1:]:
        return selftest(board, groups, synth_tree, extra_variants)
    if len(argv) != 2:
        print("用法: python3 %s <dtb> | --selftest" % os.path.basename(argv[0]),
              file=sys.stderr)
        return 2
    return check(argv[1], board, groups)


# ---------------------------------------------------------------- 合成树小工具
def syms(pairs):
    """{label: 真实路径} → /__symbols__ 节点的属性 dict（dtc -@ 的产物形态）。"""
    return {label: _s(path) for label, path in pairs.items()}
