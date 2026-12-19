#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dtb-extract.py —— 从原厂固件/整机镜像里扫描并拆分候选 DTB（S1 一步到位）。

为什么需要它：
  新板适配的第一步（S0→S1）原本要手工找分区、手扫 FDT 魔数、手抄偏移。
  原厂 .img 是一整盘，里面常有多份 FDT（u-boot 小树、fragment、内核完整树），
  只取第一份极容易把 u-boot 件误当真值。本脚本一次扫描全镜像，
  按节点数/完整度排序，给出"哪一份最可能是内核真值"的建议与 JSON 清单。

用法：
  python3 tools/dtb-extract.py 原厂.img                    # 扫全部候选，写到 ./factory-dtb/
  python3 tools/dtb-extract.py 原厂.img -o out/ --json out/candidates.json
  python3 tools/dtb-extract.py 原厂.dtb                    # 单个 dtb 也可（输出 1 条）
  python3 tools/dtb-extract.py --selftest

退出码：0=找到候选；1=没找到；2=用法/读取错误。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "tools", "lib", "fdtlib.py")
_spec = importlib.util.spec_from_file_location("fdtlib", LIB)
fdt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fdt)

FDT_MAGIC = 0xD00DFEED
HEADER_FMT = ">10I"


def _cstr(val: bytes) -> str:
    if not val:
        return ""
    return val.split(b"\x00")[0].decode("utf-8", "replace")


def _looks_like_fdt(data: bytes, pos: int):
    """返回 totalsize（合法）或 None。只做头部范围校验，解析交给 fdtlib。"""
    if pos + 40 > len(data):
        return None
    hdr = struct.unpack(HEADER_FMT, data[pos:pos + 40])
    magic, totalsize, off_struct, off_strings, off_rsv, ver, last_comp, boot_cpu, size_strings, size_struct = hdr
    if magic != FDT_MAGIC:
        return None
    if totalsize < 40 or pos + totalsize > len(data):
        return None
    if off_struct < 40 or off_struct + size_struct > totalsize:
        return None
    if off_strings < 40 or off_strings + size_strings > totalsize:
        return None
    return totalsize


def scan_bytes(data: bytes):
    """扫描内存/文件字节流，返回候选清单（按节点数降序）。"""
    candidates = []
    pos = 0
    while True:
        pos = data.find(struct.pack(">I", FDT_MAGIC), pos)
        if pos < 0:
            break
        # 跳过已被上一份 FDT 覆盖的位置（避免把树内部偶然出现的魔数当新树）
        if candidates and pos < candidates[-1]["offset"] + candidates[-1]["size"]:
            pos += 4
            continue
        totalsize = _looks_like_fdt(data, pos)
        if totalsize is None:
            pos += 4
            continue
        blob = data[pos:pos + totalsize]
        rec = {
            "offset": pos,
            "offset_hex": "0x%x" % pos,
            "size": totalsize,
            "sha256": hashlib.sha256(blob).hexdigest(),
            "nodes": 0,
            "model": "",
            "compatible": "",
            "complete": False,
            "error": None,
        }
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(suffix=".dtb")
            os.close(fd)
            with open(tmp, "wb") as f:
                f.write(blob)
            nodes, phandles, _ = fdt.parse_fdt(tmp)
            rec["nodes"] = len(nodes)
            rec["model"] = _cstr(nodes.get("/", {}).get("model", b""))
            rec["compatible"] = " | ".join(
                x for x in _cstr(nodes.get("/", {}).get("compatible", b"")).split("\x00") if x)
        except Exception as e:  # 头部合法但结构损坏：留档并标注，不当真值
            rec["error"] = str(e)
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        rec["complete"] = rec["error"] is None and rec["nodes"] >= 100
        rec["kind"] = "kernel-candidate" if rec["complete"] else "fragment/uboot"
        candidates.append(rec)
        pos += 4

    candidates.sort(key=lambda c: (-c["nodes"], c["offset"]))
    for i, c in enumerate(candidates):
        c["rank"] = i + 1
    return candidates


def recommend(candidates):
    """按『完整度 + 节点数』给出最可能的内核真值；同分按偏移靠前者。"""
    if not candidates:
        return None
    good = [c for c in candidates if c["complete"]]
    pool = good or candidates
    return max(pool, key=lambda c: (c["nodes"], -c["offset"]))


def cmd_scan(path: str, out_dir: str, json_path: str | None, quiet=False) -> int:
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        print("✗ 读不到文件：%s" % e, file=sys.stderr)
        return 2
    cands = scan_bytes(data)
    if not cands:
        print("✗ 没有找到任何合法 FDT（魔数 0xD00DFEED）——确认这是整机镜像/DTB，或先解压（如 .img.xz）", file=sys.stderr)
        return 1

    os.makedirs(out_dir, exist_ok=True)
    for c in cands:
        name = "dtb-%02d-%s.dtb" % (c["rank"], c["offset_hex"])
        dst = os.path.join(out_dir, name)
        with open(dst, "wb") as f:
            f.write(data[c["offset"]:c["offset"] + c["size"]])
        c["file"] = os.path.abspath(dst)

    rec = recommend(cands)
    result = {
        "source": os.path.abspath(path),
        "source_size": len(data),
        "count": len(cands),
        "recommended": rec["file"] if rec else None,
        "candidates": cands,
    }
    if json_path:
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    if not quiet:
        print("扫描 %s（%d B）：找到 %d 份 FDT" % (path, len(data), len(cands)))
        print("%-4s %-12s %10s %8s %-18s %s" % ("排名", "偏移", "大小", "节点数", "类别", "model"))
        for c in cands:
            flag = " ★推荐" if rec and c["file"] == rec["file"] else ""
            print("%-4d %-12s %10d %8d %-18s %s%s" % (
                c["rank"], c["offset_hex"], c["size"], c["nodes"], c["kind"],
                (c["model"] or "-")[:48], flag))
        print("\n真值判定提醒：model 常沿用公版名，不能靠 model 判归属。"
              "用节点数 + 本板独有芯片节点综合判断（见标准 S2）。")
        if rec:
            print("建议首选：%s（%d 节点）" % (rec["file"], rec["nodes"]))
        print("候选已写出到：%s" % os.path.abspath(out_dir))
    return 0


def selftest() -> int:
    fails = []
    pad = b"\x00" * 4096
    small = fdt.build_dtb({
        "/": {"model": b"EVB U-Boot\x00", "compatible": b"rockchip,rk3568-evb\x00"},
        "/chosen": {"stdout-path": b"serial2:1500000n8\x00"},
        "/uart@fe660000": {"status": b"okay\x00"},
    })
    big_tree = {
        "/": {"model": b"RK3568 EVB1\x00",
              "compatible": b"rockchip,rk3568-evb1\x00"},
        "/chosen": {"stdout-path": b"serial2:1500000n8\x00"},
        "/ethernet@fe2a0000": {"status": b"okay\x00", "phy-mode": b"rgmii-rxid\x00"},
        "/leds": {"compatible": b"gpio-leds\x00"},
    }
    for i in range(160):
        big_tree["/soc@0/ip%d@%x" % (i, 0x10000 + i * 0x100)] = {"status": b"okay\x00"}
    big = fdt.build_dtb(big_tree)

    img = pad + small + pad + big + pad
    cands = scan_bytes(img)
    if len(cands) != 2:
        fails.append("应扫出 2 份 FDT，实得 %d" % len(cands))
    else:
        if not cands[0]["complete"] or cands[0]["nodes"] < 100:
            fails.append("大树的节点数/complete 未识别：%r" % cands[0])
        if cands[1]["complete"]:
            fails.append("小树不应被判为 kernel-candidate：%r" % cands[1])
        if cands[0]["offset"] != len(pad) + len(small) + len(pad):
            fails.append("偏移算错：%r" % cands[0]["offset"])
        rec = recommend(cands)
        if rec is None or rec["nodes"] != cands[0]["nodes"]:
            fails.append("推荐项不是节点最多的一份")
        if cands[0]["sha256"] != hashlib.sha256(big).hexdigest():
            fails.append("sha256 与源块不一致")
    # 负例：没有魔数必须返回空
    if scan_bytes(b"not a dtb" * 100) != []:
        fails.append("无魔数文件应扫出 0 份")
    # 负例：头部损坏（totalsize 越界）不得被当作合法候选
    broken = struct.pack(">10I", FDT_MAGIC, 0xFFFFFF, 40, 40, 0, 17, 16, 0, 0, 0) + b"\x00" * 64
    if scan_bytes(broken) != []:
        fails.append("totalsize 越界的坏头应被拒绝")

    for f in fails:
        print("✗ " + f)
    if not fails:
        print("✓ dtb-extract 自测通过：多候选扫描 / 排序 / 推荐 / 坏头负例 全过")
        return 0
    print("dtb-extract 自测失败")
    return 1


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()
    args = [a for a in argv[1:]]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src = args[0]
    out_dir, json_path, quiet = None, None, False
    i = 1
    while i < len(args):
        if args[i] in ("-o", "--out") and i + 1 < len(args):
            out_dir = args[i + 1]; i += 2
        elif args[i] == "--json" and i + 1 < len(args):
            json_path = args[i + 1]; i += 2
        elif args[i] == "--quiet":
            quiet = True; i += 1
        else:
            print("未知参数：%s" % args[i], file=sys.stderr)
            return 2
    if not os.path.isfile(src):
        print("找不到文件：%s" % src, file=sys.stderr)
        return 2
    if out_dir is None:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(src)), "factory-dtb")
    return cmd_scan(src, out_dir, json_path, quiet)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
