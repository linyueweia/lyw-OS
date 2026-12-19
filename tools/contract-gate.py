#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""contract-gate —— 全仓"标准化"机器门禁（CI 与本地同一份）。

它守的不是某块板的功能，而是**多板同仓之后最容易烂掉的东西**：
  ① board.toml 与生成的 csc 必须一致（禁止手改生成物造成事实双写）
  ② 分区表全仓唯一：msdos（MBR）—— 7 仓时代 3 板 gpt / 3 板 msdos，dd 到更大卡
     后 GPT 备份头错位会被内核拒表；统一后任何容量免修补
  ③ 公共字段全仓同值：RELEASE / NETWORKING_STACK / BOOTFS_TYPE / KERNEL_TARGET /
     BOOT_SCENARIO / FULL_DESKTOP / BOOT_LOGO —— 不同值意味着"同一个系统其实不是同一个"
  ④ 网口身份四文件同源：BOARD_ETH_ORDER 必须是唯一输入，且元素合法
     （<基址>.ethernet 或 PCI BDF），历史死值（fe1b0000.ethernet 出现在无该节点的板上）由
     板级 parity 判据负责，本门只保证"声明一致"
  ⑤ extensions 声明的每个板级 .sh 必须真实存在；istorenext 由框架提供，不要求本仓有
  ⑥ truth 件存在；有 SHA256SUMS 就逐条校验（取证基线不许被悄悄改动）
  ⑦ dts 文件存在，且与 boot_fdt_file 对得上
  ⑧ 每板工作流双向清单：boards/<id>/ ⟷ .github/workflows/board-<id>.yml
     （孤儿工作流会挂在侧栏里，一点就炸；缺工作流则这块板手动点不到）

用法：
  python3 tools/contract-gate.py            # 全部板
  python3 tools/contract-gate.py ai-733     # 单板
  python3 tools/contract-gate.py --selftest # 负例自测（证明门禁真的会红）
"""
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = os.path.join(ROOT, "boards")
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")

try:
    import tomllib
except ImportError:  # pragma: no cover
    sys.exit("需要 Python 3.11+（tomllib）")

# ── 全仓统一值（多板同仓的"同一套系统"定义）────────────────────────────────
UNIFIED = {
    "IMAGE_PARTITION_TABLE": "msdos",
    "BOOTFS_TYPE": "fat",
    "NETWORKING_STACK": "none",
    "RELEASE": "trixie",
    "KERNEL_TARGET": "vendor",
    "BOOT_SCENARIO": "spl-blobs",
    "FULL_DESKTOP": "yes",
    "BOOT_LOGO": "desktop",
}
FRAMEWORK_EXTENSIONS = {"istorenext"}   # 由 armbian-easepi 框架自带
BDF_RE = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9]$")

RED, GRN, YEL, RST = "\033[31m", "\033[32m", "\033[33m", "\033[0m"


class Gate:
    def __init__(self):
        self.errs = []
        self.warns = []
        self.checks = 0

    def ok(self):
        self.checks += 1

    def err(self, board, msg):
        self.checks += 1
        self.errs.append(f"[{board}] {msg}")

    def warn(self, board, msg):
        self.warns.append(f"[{board}] {msg}")

    def report(self):
        for w in self.warns:
            print(f"{YEL}⚠ {w}{RST}")
        for e in self.errs:
            print(f"{RED}✗ {e}{RST}")
        if self.errs:
            print(f"\n{RED}contract-gate 失败：{len(self.errs)} 条红 / {self.checks} 项检查{RST}")
            return 1
        print(f"{GRN}✓ contract-gate 通过：{self.checks} 项检查，"
              f"{len(self.warns)} 条提醒{RST}")
        return 0


def read_csc(path):
    """读生成的 csc，抽出 `NAME="..."` / `NAME=(...)` 形式的事实。"""
    txt = open(path, encoding="utf-8").read()
    vals, arrays = {}, {}
    for m in re.finditer(r'^(?:declare -g\s+)?([A-Z_0-9]+)="([^"]*)"', txt, re.M):
        vals[m.group(1)] = m.group(2)
    for m in re.finditer(r'^(?:declare -g\s+)?([A-Z_0-9]+)=\(([^)]*)\)', txt, re.M):
        arrays[m.group(1)] = re.findall(r'"([^"]*)"', m.group(2))
    return vals, arrays, txt


def check_board(bid, g):
    bdir = os.path.join(BOARDS, bid)
    toml_p = os.path.join(bdir, "board.toml")
    if not os.path.exists(toml_p):
        g.err(bid, "缺 board.toml")
        return
    cfg = tomllib.load(open(toml_p, "rb"))
    g.ok()

    # ① 生成物一致
    gen = os.path.join(bdir, "config", "boards", bid + ".c" + "sc")
    if not os.path.exists(gen):
        g.err(bid, "缺生成的板级配置（跑 tools/genboard.py）")
        return
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "genboard.py"),
                        "--check", bid], capture_output=True, text=True)
    if r.returncode != 0:
        g.err(bid, "board.toml 与生成物不一致（手改过生成物？）:\n" +
              "\n".join("      " + l for l in (r.stderr or r.stdout).splitlines()[:6]))
    else:
        g.ok()

    vals, arrays, txt = read_csc(gen)

    # ② 分区表统一
    pt = vals.get("IMAGE_PARTITION_TABLE")
    if pt != UNIFIED["IMAGE_PARTITION_TABLE"]:
        g.err(bid, f"分区表={pt!r}，全仓必须 msdos（{UNIFIED['IMAGE_PARTITION_TABLE']}）")
    else:
        g.ok()

    # ③ 公共字段同值
    for k, want in UNIFIED.items():
        if k in ("IMAGE_PARTITION_TABLE",):
            continue
        got = vals.get(k)
        if got != want:
            g.err(bid, f"{k}={got!r}，全仓统一值={want!r}")
        else:
            g.ok()

    # ④c 发行件口径：固件名必须与整合前一致（iNextOSA_…_minimal.img）。
    #     [build].minimal=false ⇒ 文件名少 _minimal，且装的是官方没有的那一整批包
    #     （avahi-autoipd 塞 169.254、unattended-upgrades 后台重启 dnsmasq）。
    #     名字变了 + 包多了，两件坏事一起发生，所以在这里钉死，而不是等门禁事后判。
    if cfg.get("build", {}).get("minimal") is not True:
        g.err(bid, "[build].minimal 必须为 true —— 否则固件名少 _minimal，"
                   "与整合前发布件（iNextOSA_26.2.1_Lyt-t68m_…_minimal.img）不一致")
    else:
        g.ok()

    # ④ 网口身份
    order = arrays.get("BOARD_ETH_ORDER", [])
    roles = arrays.get("BOARD_ETH_ROLES", [])
    if not order:
        g.err(bid, "BOARD_ETH_ORDER 为空（镜像将无网络身份）")
    else:
        g.ok()
    if len(roles) != len(order):
        g.err(bid, f"角色数 {len(roles)} ≠ 口数 {len(order)}")
    else:
        g.ok()
    for dev in order:
        if not (dev.endswith(".ethernet") or BDF_RE.match(dev)):
            g.err(bid, f"口序元素非法：{dev!r}（要 <基址>.ethernet 或 PCI BDF）")
        else:
            g.ok()
    if order:
        want = list(cfg.get("network", {}).get("order", []))
        if order != want:
            g.err(bid, f"csc 口序 {order} ≠ board.toml {want}")
        else:
            g.ok()
    for key in ("BOARD_ADMIN_IP", "BOARD_ADMIN_IFACE", "BOARD_DEFAULT_IFACE"):
        if not vals.get(key):
            g.err(bid, f"{key} 为空")
        else:
            g.ok()

    # ④a 首启网络对齐官方口径（docs/首启网络对齐官方口径-通用指导.md）：
    # 官方 istorenext-init-network 无常驻补地址守护 → 默认关 watchdog。
    # 只有声明 bridge_name 的 DSA 交换板（当前仅 g68-plus）才允许开，且必须显式声明。
    # 这道断言抓的是「以后新板照模板手滑开 watchdog」和「桥板忘了开导致首启进不了后台」。
    net_cfg = cfg.get("network", {})
    want_wd = "yes" if net_cfg.get("admin_ip_watchdog", False) else "no"
    got_wd = vals.get("BOARD_ADMIN_WATCHDOG")
    if got_wd != want_wd:
        g.err(bid, f"BOARD_ADMIN_WATCHDOG 与 board.toml 不一致（csc={got_wd}, toml={want_wd}）")
    else:
        g.ok()
    is_bridge = bool(net_cfg.get("bridge_name"))
    if is_bridge and want_wd != "yes":
        g.err(bid, "DSA 桥板（bridge_name 已声明）必须 admin_ip_watchdog=true，"
                   "否则官方脚本抹掉桥定义后首启进不了后台")
    elif not is_bridge and want_wd != "no":
        g.err(bid, "非桥板必须 admin_ip_watchdog=false（对齐官方口径；"
                   "开 watchdog 会造成 WAN 口双 IP，仅 DSA 桥板可例外）")
    else:
        g.ok()

    # ④b 无线：有/无都必须显式登记（AI733 实机无线可用，整合后契约里却没有一处
    #     提到无线 —— "能用的东西在事实源里不存在"，等于漏写，也无从写镜像断言）
    if "wireless" not in cfg:
        g.err(bid, "缺 [wireless] 段：即使没有无线也要写 enabled=false")
    else:
        en = vals.get("BOARD_WIRELESS_ENABLED")
        want = "yes" if cfg["wireless"].get("enabled") else "no"
        if en != want:
            g.err(bid, f"wireless.enabled 与生成物不一致（csc={en}，toml={want}）")
        elif en == "yes":
            for k in ("CHIP", "BUS", "DRIVER", "IFACE"):
                if vals.get("BOARD_WIRELESS_" + k) in (None, "", "none"):
                    g.err(bid, f"有无线但 BOARD_WIRELESS_{k} 为空")
                else:
                    g.ok()
            if vals.get("BOARD_WIRELESS_BUS") not in ("sdio", "pcie"):
                g.err(bid, f"wireless.bus={vals.get('BOARD_WIRELESS_BUS')!r}（sdio|pcie）")
            else:
                g.ok()
            if not str(vals.get("BOARD_WIRELESS_IFACE", "")).startswith("wlan"):
                g.err(bid, f"wireless.iface={vals.get('BOARD_WIRELESS_IFACE')!r} 不像无线接口名")
            else:
                g.ok()
        else:
            g.ok()

    # ⑤ extensions 存在性
    for ext in cfg.get("build", {}).get("extensions", []):
        if ext in FRAMEWORK_EXTENSIONS:
            g.ok()
            continue
        cand = glob.glob(os.path.join(bdir, "extensions", ext + ".sh"))
        if not cand:
            g.err(bid, f"声明的扩展 {ext}.sh 不存在于 boards/{bid}/extensions/")
        else:
            g.ok()

    # ⑤b 管理地址守护：只允许公共层一份
    # 收敛口径（2026-12-12）：补管理地址的逻辑在 common/board-standard.inc 的
    # post_family_tweaks__std_admin_ip_watchdog，板级扩展里不允许再出现第二份实现
    # —— 两份会各自挑口/挑桥，互相抢地址，表现为「地址在、但隔一会儿换口」。
    for ext in cfg.get("build", {}).get("extensions", []):
        if ext in FRAMEWORK_EXTENSIONS:
            continue
        for p in glob.glob(os.path.join(bdir, "extensions", ext + ".sh")):
            body = open(p, encoding="utf-8", errors="replace").read()
            code = "\n".join(l for l in body.splitlines()
                             if not l.lstrip().startswith("#"))
            if "192.168.100.1" in code and "ip addr add" in code:
                g.err(bid, f"{ext}.sh 里又实现了一份管理地址守护；"
                            "只允许 common/board-standard.inc 的 std_admin_ip_watchdog")
            else:
                g.ok()

    # ⑤f roceos 扩展：只允许薄壳，装机逻辑必须来自公共层
    # 6 块板原来是 6 份 165~251 行的手写扩展，公共骨架逐字相同却已经漂移
    # （G68 那份停在早期版本：载荷缺失降级构建、大量 || true 吞错）。
    # 收敛后板级扩展只剩声明，出现第二份装机实现就是回潮。
    ro = cfg.get("roceos", {})
    if ro.get("extension"):
        extf = os.path.join(bdir, "extensions", ro["extension"] + ".sh")
        if not os.path.exists(extf):
            g.err(bid, f"roceos.extension 指向的 {ro['extension']}.sh 不存在（跑 genboard.py）")
        else:
            body = open(extf, encoding="utf-8", errors="replace").read()
            if "roceos-standard.inc" not in body:
                g.err(bid, f"{ro['extension']}.sh 没有 source common/roceos-standard.inc")
            else:
                g.ok()
            code = "\n".join(l for l in body.splitlines() if not l.lstrip().startswith("#"))
            if "tar xzf" in code or "sha256sum -c" in code:
                g.err(bid, f"{ro['extension']}.sh 里又写了一份装机实现；"
                           "只允许薄壳 + common/roceos-standard.inc")
            else:
                g.ok()
            # 载荷指纹必须与 official-roceos.txt 同值（唯一真源）
            pin = ""
            pin_file = os.path.join(ROOT, "official-roceos.txt")
            # selftest 夹具是临时目录里的精简仓，不一定带 pin 文件；带了才比。
            if os.path.exists(pin_file):
                for line in open(pin_file, encoding="utf-8"):
                    if line.startswith("payload_sha256:"):
                        pin = line.split(":", 1)[1].strip()
            if pin and pin not in body:
                g.err(bid, f"{ro['extension']}.sh 的 ROCEOS_PAYLOAD_SHA256 与 "
                           f"official-roceos.txt 不同值（pin={pin[:12]}…）")
            else:
                g.ok()

    # ⑤c 生成物必须真的引用公共钩子（否则钩子写了没人调，属于"静默不生效"）
    if "board-standard.inc" not in txt:
        g.err(bid, "生成物没有 source common/board-standard.inc")
    else:
        g.ok()

    # ⑤d 内核补丁：声明过的必须真的在仓里
    # 六板共用一棵 patch 树，所以只校验"声明即存在"，不按目录通配 ——
    # 通配会把 K1 的 maxio 驱动铺到 AI733/GG 的内核上，改掉别人的网络行为。
    build = cfg.get("build", {})
    kdir = build.get("kernel_patch_dir", "")
    for kp in build.get("kernel_patches", []):
        pf = os.path.join(ROOT, "patch", "kernel", kdir, kp)
        if os.path.exists(pf):
            g.ok()
        else:
            g.err(bid, f"kernel_patches 声明的 {kp} 不存在（构建期扩展会 exit_with_error）")

    # ⑤e 设备树闭包：dts 里 #include "x.dtsi" 的仓内件必须也在 dts.files 里
    # 漏一个 → 本地 lint 过、CI dtc 过（CI 会自己抓链），但铺盘后 dtc 找不到 dtsi。
    declared = {os.path.basename(x) for x in cfg.get("dts", {}).get("files", [])}
    for rel in cfg.get("dts", {}).get("files", []):
        fp = os.path.join(bdir, rel)
        if not os.path.exists(fp):
            continue
        body = open(fp, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r'^\s*#\s*include\s+"([^"]+)"', body, re.M):
            inc = m.group(1)
            if inc.startswith("dt-bindings/"):
                continue
            name = os.path.basename(inc)
            # 只对"本仓 dts/ 目录里真的有这个文件"的 include 提要求：
            # rk3588.dtsi / rk3568.dtsi 是内核树自带 SoC 基础件，铺盘时不该由本仓提供。
            if not os.path.exists(os.path.join(bdir, "dts", name)):
                continue
            if name in declared:
                continue
            g.err(bid, f"{rel} #include 了 {name}，但本仓有该 dtsi 却没写进 dts.files"
                       "（铺盘后 dtc 找不到）")
            break
        else:
            g.ok()

    # ⑤g extras：钩子与它要装进镜像的静态件
    # 钩子会被内联进生成的 csc，构建树里随之没有 boards/<id>/ 这一层 —— 所以
    # 钩子引用的文件必须走 ${USERPATCHES_PATH}/assets/<id>/，且必须在
    # [extras].assets 里声明（stage.py 才铺）。漏了 = customize-image 阶段
    # exit_with_error，90 分钟构建跑到末尾才炸。
    extras = cfg.get("extras", {})
    for hk in extras.get("hooks", []):
        hp = os.path.join(bdir, hk)
        if not os.path.exists(hp):
            g.err(bid, f"extras.hooks 声明的 {hk} 不存在")
            continue
        hbody = open(hp, encoding="utf-8", errors="replace").read()
        declared_assets = {os.path.basename(x) for x in extras.get("assets", [])}
        for m in re.finditer(r'\$\{?SRC\}?/(boards/[^\s"\'`)]+)', hbody):
            g.err(bid, f"{hk} 用 ${{SRC}}/{m.group(1)} 取板级文件 —— 钩子内联进 csc 后"
                       "构建树里没有 boards/<id>/，必须改用 ${USERPATCHES_PATH}/assets/…"
                       " 并写进 [extras].assets")
            break
        for m in re.finditer(r'\$\{?USERPATCHES_PATH\}?/assets/[^\s"\'`)]*?/([^\s"\'`)/]+)',
                             hbody):
            name = m.group(1)
            if name in declared_assets:
                g.ok()
            else:
                g.err(bid, f"{hk} 引用 assets/{name}，但 [extras].assets 没声明"
                           "（stage 不会铺 → 构建末尾才炸）")
    for rel in extras.get("assets", []):
        ap = os.path.join(bdir, rel)
        if os.path.exists(ap):
            g.ok()
        else:
            g.err(bid, f"extras.assets 声明的 {rel} 不存在")

    # ⑤h 面板指示灯：[leds] 声明的 label / trigger 必须真的写在 DTS 源里。
    # 只写在契约里等于没写 —— 内核不认识 board.toml，它只认 dtb。
    # 实机反馈（2026-12-12）：AI733「开机红灯、系统起来还是红灯，绿灯不亮」，
    # 根因就是 DTS 里根本没有 leds 节点；当时契约层与判据层都不问这件事。
    leds = cfg.get("leds", {})
    if leds:
        dbody = ""
        for rel in cfg.get("dts", {}).get("files", []):
            fp = os.path.join(bdir, rel)
            if os.path.exists(fp):
                dbody += open(fp, encoding="utf-8", errors="replace").read()
        if "gpio-leds" not in dbody:
            g.err(bid, "[leds] 已声明，但 DTS 里没有 gpio-leds 节点 —— "
                       "内核接管不到面板灯（红灯长亮 / 绿灯不亮）")
        else:
            miss = [f"{k}={v}" for k, v in (("green", leds.get("green")),
                                            ("red", leds.get("red")))
                    if v and f'"{v}"' not in dbody]
            if miss:
                g.err(bid, "[leds] 声明的 label 在 DTS 里找不到：" + ", ".join(miss))
            else:
                g.ok()
            trig = leds.get("green_trigger")
            if trig and f'"{trig}"' not in dbody:
                g.err(bid, f"[leds].green_trigger={trig!r} 在 DTS 里找不到"
                           "（灯会常亮而不闪）")

    # ⑥ truth 件
    truth = cfg.get("truth", {})
    for key in ("dtb", "dts", "sha256sums"):
        rel = truth.get(key)
        if rel and not os.path.exists(os.path.join(bdir, rel)):
            g.err(bid, f"truth.{key} 指向的文件不存在：{rel}")
        elif rel:
            g.ok()
    sums = truth.get("sha256sums")
    if sums and os.path.exists(os.path.join(bdir, sums)):
        # SHA256SUMS 的路径是相对它自己所在目录（truth/）—— 不能在板根目录里找，
        # 否则会命中 dts/ 下的**构建件**（与基线不同，hash 必然不符）。
        bad = verify_sha(os.path.join(bdir, sums))
        if bad:
            g.err(bid, f"SHA256SUMS 校验失败 {len(bad)} 个：{bad[:3]}")
        else:
            g.ok()
    elif truth.get("kind") not in (None, "none"):
        g.warn(bid, f"声明了取证基线（kind={truth.get('kind')}）但没有 SHA256SUMS")

    # ⑦ dts 存在 + 与 boot_fdt_file 对应
    files = cfg.get("dts", {}).get("files", [])
    if not files:
        g.err(bid, "dts.files 为空")
    for f in files:
        p = os.path.join(bdir, f)
        if not os.path.exists(p):
            g.err(bid, f"dts 文件不存在：{f}")
        else:
            g.ok()
    fdt = cfg["build"].get("boot_fdt_file", "") if "build" in cfg else ""
    if files and not any(os.path.splitext(os.path.basename(f))[0] in fdt for f in files):
        g.err(bid, f"dts.files 与 boot_fdt_file={fdt} 不对应")

    # ⑧ 板级判据必须在位
    # 新板只改 id、不写判据的话，DTB 快验与整机构建都会在「板级判据自测」那一步
    # 才红（甚至更晚），而契约门禁是本地/CI 里最便宜的一关 —— 早红早改。
    parity = cfg.get("gates", {}).get("parity", "")
    if not parity:
        g.err(bid, "未写板级判据（[gates].parity 为空）—— 新板必须先有 DTB 判据文档"
                   "再谈接入；脚手架：python3 tools/newboard.py")
    elif not os.path.exists(os.path.join(ROOT, parity)):
        g.err(bid, f"gates.parity 指向的判据不存在：{parity}")
    else:
        g.ok()

    # ⑨ 取证基线自证
    kind = cfg.get("truth", {}).get("kind")
    if kind in (None, "none"):
        g.warn(bid, "truth.kind 为 none：无取证基线，全树审计将跳过（[gates].audit 应为 none）")
    else:
        g.ok()


def check_clones(g, bids):
    """禁止「克隆板」：两块板的板级事实逐字相同 = 复制了目录只改了 id。

    这是本仓最容易产生的假绿：拷贝一块成熟板 → 改了 id 与文件名 → 契约门禁全绿
    （字段当然都合规，因为它们是同一块板的字段），可 model / compatible / 网口
    顺序 / dts 清单全是母板的。这类板一旦进 CI，绿的是「母板的伪影」。
    """
    seen = {}
    for bid in sorted(bids):
        p = os.path.join(BOARDS, bid, "board.toml")
        if not os.path.isfile(p):
            continue
        cfg = tomllib.load(open(p, "rb"))
        # 只认 model：它是「这台机器到底是谁」的人读标识，两块不同板不可能同名。
        # 不用网口顺序/兼容表做键 —— g68-plus 与 kickpi-k1 同为两路 GMAC 同址，
        # 顺序天然会撞，拿它判克隆会把真板误杀。
        model = str(cfg.get("board", {}).get("model", "")).strip()
        if not model:
            g.err(bid, "[board].model 为空")
        elif model in seen:
            g.err(bid, f"[board].model={model!r} 与 {seen[model]} 完全相同 —— "
                       f"疑似克隆母板只改了 id（新板请用 tools/newboard.py 后逐项填实测值）")
        else:
            seen[model] = bid
            g.ok()


def verify_sha(sums_path, base=None):
    """校验 SHA256SUMS（支持 `hash  path` 与 `hash *path`）。

    base 缺省 = SHA256SUMS 所在目录：取证目录重组（factory/ → truth/）后，
    路径仍按"相对取证件目录"解释，语义与 `cd truth && sha256sum -c` 一致。
    """
    base = base or os.path.dirname(sums_path)
    bad = []
    for line in open(sums_path, encoding="utf-8", errors="replace"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", line)
        if not m:
            continue
        want, rel = m.group(1), m.group(2).strip()
        p = os.path.join(base, rel)
        if not os.path.exists(p):
            # 取证目录做过重组（factory/ -> truth/），按 basename 兜底
            hits = glob.glob(os.path.join(base, "**", os.path.basename(rel)), recursive=True)
            p = hits[0] if hits else p
        if not os.path.exists(p):
            bad.append(f"{rel}(缺)")
            continue
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        if h != want:
            bad.append(f"{rel}(hash 不符)")
    return bad


# ── 负例自测：把每一条门禁逐条打红，证明它不是"永远绿" ──────────────────────
def selftest():
    global ROOT, BOARDS
    orig_root, orig_boards = ROOT, BOARDS
    tmp = tempfile.mkdtemp(prefix="contract-gate-")
    src = os.path.join(orig_root, "boards", "ai-733")
    dst = os.path.join(tmp, "boards", "ai-733")
    shutil.copytree(src, dst)
    os.makedirs(os.path.join(tmp, "tools"))
    for f in ("genboard.py",):
        shutil.copy2(os.path.join(orig_root, "tools", f), os.path.join(tmp, "tools", f))
    # 模板与公共层也要在，gen 才能跑
    shutil.copytree(os.path.join(orig_root, "templates"), os.path.join(tmp, "templates"))
    shutil.copytree(os.path.join(orig_root, "common"), os.path.join(tmp, "common"))

    ROOT, BOARDS = tmp, os.path.join(tmp, "boards")

    gen = os.path.join(dst, "config", "boards", "ai-733.c" + "sc")
    cases = []

    def run_case(name, mutate, expect_sub):
        bak = open(gen, encoding="utf-8").read()
        mutate()
        g = Gate()
        check_board("ai-733", g)
        # 期望的错误子串必须真的出现在红名单里 —— 这才是「门禁会红」的证据
        passed = any(expect_sub in e for e in g.errs)
        cases.append((name, "通过" if passed else
                      "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
        open(gen, "w", encoding="utf-8").write(bak)

    run_case("分区表改回 gpt", lambda: _sub(gen, 'IMAGE_PARTITION_TABLE="msdos"',
                                            'IMAGE_PARTITION_TABLE="gpt"'), "全仓必须 msdos")
    # ⑤h 负例：DTS 里删掉面板灯节点，契约仍然声明了 [leds] —— 必须红。
    # 2026-12-12 实机就是这个状态：红灯由 u-boot 点亮后没人熄，绿灯不亮。
    dts_p = os.path.join(dst, "dts", "rk3588-ai-733.dts")
    _bak = open(dts_p, encoding="utf-8").read()
    open(dts_p, "w", encoding="utf-8").write(_bak.split("/ {")[0])
    g = Gate()
    check_board("ai-733", g)
    cases.append(("DTS 删掉 gpio-leds（开机红灯不灭 / 绿灯不亮）",
                  "通过" if any("没有 gpio-leds" in e for e in g.errs) else
                  "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    # 绿灯不闪的负例：把 heartbeat 换成 default-on（= 真值树里 fnOS 的写法）。
    # 常亮看不出一块卡死的板子，本仓口径是必须闪。
    open(dts_p, "w", encoding="utf-8", newline=chr(10)).write(
        _bak.replace('"heartbeat"', '"default-on"'))
    g = Gate()
    check_board("ai-733", g)
    cases.append(("绿灯 trigger 写成 default-on（灯不闪）",
                  "通过" if any("green_trigger" in e for e in g.errs) else
                  "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    open(dts_p, "w", encoding="utf-8", newline=chr(10)).write(_bak)

    # ⑧ 每板工作流双向清单：孤儿工作流 / 有板没工作流，两个方向都要响
    wfdir = os.path.join(tmp, ".github", "workflows")
    os.makedirs(wfdir, exist_ok=True)
    ghost = os.path.join(wfdir, "board-ghost.yml")
    open(ghost, "w", encoding="utf-8").write("name: ghost\n")
    g = Gate()
    check_workflow_inventory(g, tmp)
    cases.append(("孤儿工作流 board-ghost.yml（boards/ghost/ 不存在）",
                  "通过" if any("孤儿" in e for e in g.errs) else
                  "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    os.remove(ghost)
    g = Gate()
    check_workflow_inventory(g, tmp)
    cases.append(("有板却没有对应工作流（侧栏点不到）",
                  "通过" if any("侧栏点不到" in e for e in g.errs) else
                  "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))

    run_case("NETWORKING_STACK 改成 network-manager",
             lambda: _sub(gen, 'NETWORKING_STACK="none"', 'NETWORKING_STACK="network-manager"'),
             "全仓统一值")
    # ④a 负例：非桥板把 watchdog 手滑开成 yes —— 对齐官方口径要求默认关，必须红。
    run_case("非桥板开 watchdog（双 IP / 违背官方口径）",
             lambda: _sub(gen, 'BOARD_ADMIN_WATCHDOG="no"', 'BOARD_ADMIN_WATCHDOG="yes"'),
             "BOARD_ADMIN_WATCHDOG 与 board.toml 不一致")
    run_case("口序写成非法值", lambda: _sub(gen, 'BOARD_ETH_ORDER=("0003:31:00.0" "0002:21:00.0")',
                                             'BOARD_ETH_ORDER=("eth1" "eth2")'), "口序元素非法")
    run_case("手改生成物（csc 与 toml 不一致）",
             lambda: _sub(gen, 'BOARD_ADMIN_IP="192.168.100.1"', 'BOARD_ADMIN_IP="192.168.1.1"'),
             "不一致")

    # ── roceos 薄壳：回潮（板级又写一份装机实现）必须报红 ──
    ext = os.path.join(dst, "extensions", "ai733-roceos.sh")
    if os.path.exists(ext):
        bak = open(ext, encoding="utf-8").read()

        def backslide():
            with open(ext, "a", encoding="utf-8") as f:
                f.write('\ntar xzf "$payload" -C "$stage"\n')

        backslide()
        g = Gate()
        check_board("ai-733", g)
        hit = any("又写了一份装机实现" in e for e in g.errs)
        cases.append(("roceos 扩展里再写一份装机实现",
                      "通过" if hit else "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
        open(ext, "w", encoding="utf-8").write(bak)

        # ── pin 漂移：扩展里的 sha 与 official-roceos.txt 不同值必须报红 ──
        with open(os.path.join(tmp, "official-roceos.txt"), "w", encoding="utf-8") as f:
            f.write("version: 0.0.0\npayload_sha256: " + "0" * 64 + "\n")
        g = Gate()
        check_board("ai-733", g)
        hit = any("official-roceos.txt 不同值" in e for e in g.errs)
        cases.append(("扩展 pin 与 official-roceos.txt 不一致",
                      "通过" if hit else "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
        os.remove(os.path.join(tmp, "official-roceos.txt"))

    # ── 半成品板目录：boards/ 下有目录却没 board.toml 必须报红 ──
    os.makedirs(os.path.join(tmp, "boards", "half-added"), exist_ok=True)
    g = Gate()
    check_inventory(g)
    hit = any("没有 board.toml" in e for e in g.errs)
    cases.append(("boards/ 下有目录缺 board.toml（加了板但 CI 永远不跑它）",
                  "通过" if hit else "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    shutil.rmtree(os.path.join(tmp, "boards", "half-added"))
    g = Gate()
    check_inventory(g)
    cases.append(("boards/ 全是完整板时不误报",
                  "通过" if not g.errs else "误报：" + "; ".join(g.errs)[:120]))

    # ── 克隆板：复制一块板只改 id，model 与母板逐字相同必须报红 ──
    clone = os.path.join(tmp, "boards", "ai-733-clone")
    shutil.copytree(dst, clone)
    os.remove(os.path.join(clone, "config", "boards", "ai-733.c" + "sc"))
    g = Gate()
    check_clones(g, ["ai-733", "ai-733-clone"])
    hit = any("疑似克隆" in e for e in g.errs)
    cases.append(("克隆母板只改 id（model 逐字相同）",
                  "通过" if hit else "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    shutil.rmtree(clone)
    g = Gate()
    check_clones(g, ["ai-733"])
    cases.append(("单块板不会被误判克隆",
                  "通过" if not g.errs else "误报：" + "; ".join(g.errs)[:120]))

    # ── 新板没写判据：[gates].parity 为空必须报红 ──
    tpath = os.path.join(dst, "board.toml")
    _sub(tpath, 'parity = "tools/boards/ai-733-parity-check.py"', 'parity = ""')
    g = Gate()
    check_board("ai-733", g)
    hit = any("未写板级判据" in e for e in g.errs)
    cases.append(("[gates].parity 为空（新板没写判据）",
                  "通过" if hit else "未按预期报红（实际红：" + ("; ".join(g.errs)[:120] or "无") + "）"))
    _sub(tpath, 'parity = ""', 'parity = "tools/boards/ai-733-parity-check.py"')

    ROOT, BOARDS = orig_root, orig_boards
    ok = all(v == "通过" for _, v in cases)
    for n, v in cases:
        print(f"  {'✓' if v == '通过' else '✗'} {n}: {v}")
    print(GRN + f"selftest 全过（{len(cases)}/{len(cases)}）" + RST if ok
          else RED + "selftest 有遗漏" + RST)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


def _sub(path, old, new):
    t = open(path, encoding="utf-8").read()
    if old not in t:
        raise SystemExit(f"selftest 夹具失效：找不到 {old!r}")
    open(path, "w", encoding="utf-8").write(t.replace(old, new, 1))


def check_workflow_inventory(g, root=None):
    """每板工作流的双向清单：板 ⟷ .github/workflows/board-<id>.yml。

    单板工作流是**生成物**（board.toml → board-<id>.yml），所以"缺"这一侧本该由
    genboard.py --check 抓；这里再判一遍是为了给一句人话的错误 —— 侧栏里点不到
    这块板，第一反应应该是"我是不是忘了跑生成器"，而不是去翻 YAML。

    反向更要判：`board-x.yml` 留着、`boards/x/` 删了，那个工作流一点就会在
    checkout 之后炸（boards/x/board.toml 不存在），而且它还会一直挂在侧栏里误导人。
    """
    root = root or ROOT
    wfdir = os.path.join(root, ".github", "workflows")
    bdir = os.path.join(root, "boards")
    if not os.path.isdir(wfdir):
        return                      # 夹具仓（contract-gate / newboard 自测）没有这一层
    have = set()
    for f in sorted(os.listdir(wfdir)):
        if not (f.startswith("board-") and f.endswith(".yml")):
            continue
        bid = f[len("board-"):-len(".yml")]
        have.add(bid)
        if not os.path.isfile(os.path.join(bdir, bid, "board.toml")):
            g.err(bid, f".github/workflows/{f} 是孤儿 —— 没有 boards/{bid}/board.toml，"
                      f"点它会立刻失败（删掉它，或把板目录补回来）")
    for d in sorted(os.listdir(bdir)):
        if not os.path.isfile(os.path.join(bdir, d, "board.toml")):
            continue
        if d not in have:
            g.err(d, f"缺 .github/workflows/board-{d}.yml —— Actions 侧栏点不到这块板"
                     f"（跑 python3 tools/genboard.py 生成）")


def check_inventory(g):
    """boards/ 下每个目录都必须是「可构建的板」。

    半成品目录（新建了 boards/foo/ 却没写 board.toml）是最坏的形态：策划器按
    board.toml 发现板，于是这块板**永远不会进 CI matrix**，本地也验不到 ——
    "我加了板，CI 怎么没跑它"就是这么来的。这里直接判红，让它变成一句话就能懂的错。
    """
    for d in sorted(os.listdir(BOARDS)):
        p = os.path.join(BOARDS, d)
        if not os.path.isdir(p):
            continue
        if os.path.isfile(os.path.join(p, "board.toml")):
            g.ok()
        else:
            g.err(d, f"boards/{d}/ 没有 board.toml —— 策划器会静默漏掉这块板，CI 永远不跑它")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    ids = [a for a in sys.argv[1:] if not a.startswith("-")]
    g = Gate()
    if ids:
        for bid in ids:
            check_board(bid, g)
    else:
        ids = sorted(d for d in os.listdir(BOARDS) if os.path.isdir(os.path.join(BOARDS, d)))
        check_inventory(g)
        check_workflow_inventory(g)
        check_clones(g, ids)
        for bid in ids:
            check_board(bid, g)
    return g.report()


if __name__ == "__main__":
    sys.exit(main())
