#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成一个 Release 的元信息（tag / 标题 / 正文 / 附件清单），不碰网络。

为什么单独成脚本而不是写在 workflow 里拼字符串：
  · 正文里有板名、SoC、镜像字节数、框架 pin、roceos pin、两个 sha 文件名 —— 六个变量，
    写在 YAML 的 heredoc 里既没法测、又会在每次改版式时错位一格；
  · 「每板一个滚动 Release，tag = inextos-<板>-latest」这条规则必须能被**负例钉住**，
    否则某天手抖改回 r<run_id> 导致 Releases 页无限累积也没人发现。

判据（任一不满足即 rc=1，绝不产出半成品 Release）：
  ① dist 下恰好一份 `*.img.xz`（0 份=没压成；2 份=两台机/两次构建混在一起）
  ② 两个校验件齐全：`*.img.xz.sha`、`*.img.sha`（压缩前留档，刷机后用不上但排障要用）
  ③ tag 固定 `inextos-<board>-latest`（滚动覆盖：仓库常驻 Release = 板数）
  ④ 正文必须点名**这一份**镜像与**这两个** sha 文件名（不能出现占位符）

用法：
  python3 tools/mk-release.py --board lyt-t68m --dist dist --run-number 139
  python3 tools/mk-release.py ... --run-url https://github.com/.../runs/139 --out-env rel.env
  python3 tools/mk-release.py --selftest          # 7 例（正 2 / 负 5），无需网络
输出（--out-env FILE 时写入 GitHub Actions 可 source 的 KEY=VALUE）：
  TAG / TITLE / BODY_FILE / ASSETS（空格分隔的绝对路径）
退出码：0=可以发布；1=判据不过；2=用法错
"""
import glob
import os
import re
import sys

UPSTREAM_DEFAULT = "jjm2473/armbian-easepi@easepi-v26.02"
TAG_RE = re.compile(r"^inextos-[a-z0-9][a-z0-9-]*-latest$")


def die(msg):
    print("✗ " + msg, file=sys.stderr)
    return 1


def read_board(board, root):
    p = os.path.join(root, "boards", board, "board.toml")
    if not os.path.isfile(p):
        raise SystemExit("✗ 找不到契约: " + p)
    try:
        import tomllib
    except ImportError:
        raise SystemExit("✗ 需要 python3.11+（tomllib）")
    cfg = tomllib.load(open(p, "rb"))
    b = cfg.get("board") or cfg
    return b.get("id") or board, b.get("name") or board, b.get("soc") or ""


def roceos_version(root):
    p = os.path.join(root, "official-roceos.txt")
    if not os.path.isfile(p):
        return ""
    for line in open(p, encoding="utf-8"):
        m = re.match(r"^version:\s*(\S+)", line.strip())
        if m:
            return m.group(1)
    return ""


def upstream_pin(root, given):
    if given:
        return given
    pin = ""
    p = os.path.join(root, "last-upstream-sha")
    if os.path.isfile(p):
        pin = open(p, encoding="utf-8").read().strip()
    return UPSTREAM_DEFAULT + ("（快照 `%s`）" % pin[:12] if pin else "")


def collect(board, dist):
    """返回 (xz, xz_sha, img_sha)；缺项抛 ValueError（消息即判据解释）。"""
    if not os.path.isdir(dist):
        raise ValueError("dist 目录不存在: " + dist)
    xzs = sorted(glob.glob(os.path.join(dist, "*.img.xz")))
    if not xzs:
        raise ValueError("dist 里没有 *.img.xz —— 压缩那一步没跑或失败了")
    if len(xzs) > 1:
        raise ValueError("dist 里有 %d 份 *.img.xz（%s）—— 一次构建只许一份，混在一起会发错镜像"
                         % (len(xzs), ", ".join(os.path.basename(x) for x in xzs)))
    xz = xzs[0]
    xz_sha = xz + ".sha"
    img_sha = xz[:-3] + ".sha"          # 去掉 .xz → <name>.img.sha
    miss = [os.path.basename(f) for f in (xz_sha, img_sha) if not os.path.isfile(f)]
    if miss:
        raise ValueError("缺校验件 %s —— 下载后无法 sha256sum -c 校验，不许发布" % ", ".join(miss))
    return xz, xz_sha, img_sha


def make_body(board_id, name, soc, xz, xz_sha, img_sha, upstream, roceos, run_url):
    sz = os.path.getsize(xz)
    rows = [
        ("镜像", "`%s`（%d 字节）" % (os.path.basename(xz), sz)),
        ("构建框架", upstream),
    ]
    if roceos:
        rows.append(("roceos 载荷", "v%s（official-roceos.txt pin）" % roceos))
    rows.append(("自证", "镜像门禁 `tools/verify-image-gate.sh` 全绿（引导链/分区/UUID/fstab/模块/固件/关机路径）；"
                         "板级 DTB 判据见**同一次 run 的 DTB 快验作业**日志"))
    rows.append(("校验", "`%s`（下载后用 `sha256sum -c` 校验 xz）/ `%s`（压缩前 .img 留档，排障用）"
                 % (os.path.basename(xz_sha), os.path.basename(img_sha))))
    if run_url:
        rows.append(("构建 run", run_url))
    out = ["## iNextOS for %s（%s）" % (name, soc.upper() if soc else "?"), "",
           "| 项 | 值 |", "|---|---|"]
    out += ["| %s | %s |" % (k, v) for k, v in rows]
    out += ["", "### 刷机",
            "1. 下载 `%s` 与 `%s`，放同一目录后 `sha256sum -c %s` 校验；"
            % (os.path.basename(xz), os.path.basename(xz_sha), os.path.basename(xz_sha)),
            "2. 解压后写入 TF 卡（≥8G）：`xzcat %s | sudo dd of=/dev/sdX bs=4M status=progress`"
            "（Windows 用 balenaEtcher 直接写 .xz）；" % os.path.basename(xz),
            "3. 插卡上电，浏览器访问 `板子IP` 进入 iNextOS。", ""]
    return "\n".join(out), sz


def build(args, root, today=None):
    board = args["board"]
    bid, name, soc = read_board(board, root)
    xz, xz_sha, img_sha = collect(bid, args["dist"])
    date = args.get("date") or today or "19700101"
    tag = "inextos-%s-latest" % bid
    if not TAG_RE.match(tag):
        raise ValueError("tag 形状不对: %r（要求 inextos-<板>-latest）" % tag)
    body, sz = make_body(bid, name, soc, xz, xz_sha, img_sha,
                         upstream_pin(root, args.get("upstream")),
                         roceos_version(root), args.get("run_url") or "")
    body += ("\n\n---\n**发布方式**：滚动覆盖（固定 tag `%s`，新构建整体替换旧附件；"
             "历史按次 Release 自动清理，仓库常驻 Release = 板数）\n\n**构建日期**：%s\n"
             % (tag, date))
    hashes = (os.path.basename(xz), os.path.basename(xz_sha), os.path.basename(img_sha))
    for h in hashes:
        if h not in body:
            raise ValueError("正文里没点到 %s —— 占位符/变量没替换，发布出来是错的" % h)
    return {
        "tag": tag,
        "title": "iNextOS %s · 最新固件" % name,
        "body": body,
        "assets": [os.path.abspath(xz), os.path.abspath(xz_sha), os.path.abspath(img_sha)],
        "size": sz,
    }


def selftest():
    import gzip
    import shutil
    import tempfile

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    T = tempfile.mkdtemp()
    n = f = 0

    def sp(m):
        nonlocal n
        n += 1
        print("  ✓ 自测：" + m)

    def sf(m):
        nonlocal f
        f += 1
        print("  ✗ 自测：" + m)

    def mkdist(tag, with_xz=True, with_xzsha=True, with_imgsha=True, dup=False):
        d = os.path.join(T, tag)
        os.makedirs(d, exist_ok=True)
        if with_xz:
            for name in (["a.img.xz"] + (["b.img.xz"] if dup else [])):
                open(os.path.join(d, name), "wb").write(b"\xfd7zXZ\x00" + b"\x00" * 64)
        if with_xzsha and with_xz:
            open(os.path.join(d, "a.img.xz.sha"), "w").write("deadbeef  a.img.xz\n")
        if with_imgsha:
            open(os.path.join(d, "a.img.sha"), "w").write("deadbeef  a.img\n")
        return d

    a = {"board": "lyt-t68m", "dist": mkdist("ok"), "run_number": "139", "date": "20261212"}
    # 注意：这里不许写 `cond and sp(...) or sf(...)` —— sp() 返回 None 是假值，
    # 条件为真时也会走到 or 分支（本条自测第一版就是这么错的，正负例同时触发）。
    # 判据代码里任何「短路求值当分支」的写法都同样可疑，宁可多打几行 if。
    try:
        r = build(a, root)
        if TAG_RE.match(r["tag"]) and r["tag"] == "inextos-lyt-t68m-latest":
            sp("tag = inextos-<板>-latest（固定滚动）")
        else:
            sf("tag 形状不对: " + r["tag"])
        if r["tag"] == build(dict(a, run_number="999", date="20991231"), root)["tag"]:
            sp("不同 run/日期 tag 不变（每次构建都覆盖同一个 Release）")
        else:
            sf("tag 随 run/日期变化了")
        if TAG_RE.match("lyt-t68m-20261212-r139") is None:
            sp("旧按次 tag 形状不再接受")
        else:
            sf("旧 tag 形状仍被接受")
        if all(os.path.isfile(x) for x in r["assets"]) and len(r["assets"]) == 3:
            sp("附件 = xz + 双 sha 且都存在")
        else:
            sf("附件清单不对")
        if "sha256sum -c" in r["body"] and os.path.basename(r["assets"][0]) in r["body"]:
            sp("正文含本份镜像名与刷机校验步骤")
        else:
            sf("正文缺关键内容（镜像名或校验命令）")
    except SystemExit as e:
        sf("正例被误判：%s" % e)

    def expect_red(desc, args):
        try:
            build(args, root)
        except (ValueError, SystemExit):
            sp(desc)
            return
        sf(desc + "（没红）")

    expect_red("缺 .img.xz → 红（压缩没跑成）",
               {"board": "lyt-t68m", "dist": mkdist("noxz", with_xz=False, with_xzsha=False),
                "run_number": "1", "date": "20261212"})
    expect_red("缺 .img.xz.sha → 红（无法校验下载件）",
               {"board": "lyt-t68m", "dist": mkdist("noxzsha", with_xzsha=False),
                "run_number": "1", "date": "20261212"})
    expect_red("缺 .img.sha → 红（压缩前留档缺失）",
               {"board": "lyt-t68m", "dist": mkdist("noimgsha", with_imgsha=False),
                "run_number": "1", "date": "20261212"})
    expect_red("两份 .img.xz → 红（会发错镜像）",
               {"board": "lyt-t68m", "dist": mkdist("dup", dup=True),
                "run_number": "1", "date": "20261212"})
    expect_red("不存在的板 → 红（read_board 直接拒）",
               {"board": "no-such-board", "dist": mkdist("ok2"), "run_number": "1", "date": "20261212"})

    shutil.rmtree(T, ignore_errors=True)
    print("  ── 自测：通过 %d 例，失败 %d 例" % (n, f))
    return 0 if f == 0 else 1
    _ = gzip


def main(argv):
    args = {"dist": "dist", "run_number": ""}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--selftest":
            return selftest()
        if a in ("-h", "--help"):
            print(__doc__)
            return 0
        if a in ("--board", "--dist", "--run-number", "--date", "--upstream",
                 "--run-url", "--out-env"):
            if i + 1 >= len(argv):
                print("✗ %s 后面要给值" % a, file=sys.stderr)
                return 2
            args[a.lstrip("-").replace("-", "_")] = argv[i + 1]
            i += 2
            continue
        print("✗ 未知参数: " + a, file=sys.stderr)
        return 2

    if not args.get("board") or not args.get("run_number"):
        print("✗ 需要 --board 与 --run-number", file=sys.stderr)
        return 2
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        r = build(args, root)
    except (ValueError, SystemExit) as e:
        print("✗ %s" % e, file=sys.stderr)
        return 1

    body_file = os.path.join(args["dist"], "RELEASE_BODY.md")
    with open(body_file, "w", encoding="utf-8") as fh:
        fh.write(r["body"])
    print("  镜像 : %s（%.1f MB）" % (os.path.basename(r["assets"][0]), r["size"] / 1048576))
    print("  tag  : %s" % r["tag"])
    print("  标题 : %s" % r["title"])
    out = {"TAG": r["tag"], "TITLE": r["title"], "BODY_FILE": os.path.abspath(body_file),
           "ASSETS": " ".join(r["assets"])}
    if args.get("out_env"):
        with open(args["out_env"], "a", encoding="utf-8") as fh:
            for k, v in out.items():
                fh.write("%s=%s\n" % (k, v))
        print("  → 写入 %s" % args["out_env"])
    else:
        for k, v in out.items():
            print("%s=%s" % (k, v))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
