#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hooks-sim.py —— 不构建、不刷机，直接把公共层钩子跑在假 SDCARD 上验产物。

为什么要有这个：
  "构建期断言"只有在真构建时才执行；而真构建一次几十分钟。历史上最容易出事的
  恰恰是钩子本身写错（heredoc 变量被吃掉、symlink 建在 vfat 上、grep 断言写反），
  这类错完全可以在几秒钟内用假根目录复现 —— 不需要实机、不需要整机镜像。

做法：
  1) 读 boards/<id>/board.toml，按生成器的同一套规则造出 BOARD_* 变量；
  2) source common/board-standard.inc（只定义函数，不执行任何东西）；
  3) 依次调用 std_* 钩子，SDCARD 指向临时目录；
  4) 逐条断言产物：文件在位、内容真的接了变量、systemd 链接真的建了、shell 语法过。

用法：
  python3 tools/hooks-sim.py                 # 全部板
  python3 tools/hooks-sim.py ai-733          # 单板
  python3 tools/hooks-sim.py --keep          # 保留临时目录（排查用）
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARDS = os.path.join(ROOT, "boards")
INC = os.path.join(ROOT, "common", "board-standard.inc")

OK, BAD = "✓", "✗"


def bash_arr(items):
    return " ".join('"%s"' % x for x in items)


def run_one(bid, keep=False):
    cfg = tomllib.load(open(os.path.join(BOARDS, bid, "board.toml"), "rb"))
    net, build = cfg["network"], cfg["build"]
    admin_ip = net["admin_ip"]
    admin_iface = net["admin_interface"]
    # 对齐官方：默认关 watchdog；仅声明 bridge_name 的 DSA 桥板显式开。
    watchdog = "yes" if net.get("admin_ip_watchdog", False) else "no"

    sdcard = tempfile.mkdtemp(prefix="sim-%s-" % bid)
    os.makedirs(os.path.join(sdcard, "var/lib/dpkg"), exist_ok=True)
    # std_disable_smartmontools 会查 dpkg status；造一个最小可用的
    open(os.path.join(sdcard, "var/lib/dpkg/status"), "w").write(
        "Package: smartmontools\nStatus: install ok installed\n")

    script = """set -e
SDCARD=%r
BOARD=%r
EXTENSION="sim"
BOARD_ETH_ORDER=(%s)
BOARD_ETH_ROLES=(%s)
BOARD_ADMIN_IP=%r
BOARD_ADMIN_NETMASK=%r
BOARD_ADMIN_IFACE=%r
BOARD_DEFAULT_IFACE=%r
BOARD_BRIDGE_NAME=%r
BOARD_BRIDGE_PORTS=(%s)
BOARD_BLACKLIST_MODULES=(%s)
BOARD_DTB_PKG=%r
BOARD_ADMIN_WATCHDOG=%r
IMAGE_PARTITION_TABLE=%r
BOOTFS_TYPE=%r
display_alert() { :; }
exit_with_error() { echo "EXIT_WITH_ERROR: $*" >&2; exit 9; }
chroot_sdcard() { return 0; }
# Windows 上普通用户建不了真 symlink（ln 报 Operation not permitted）。
# 这里把 ln 覆盖成「复制一份 + 记账」：钩子里的 -e 断言照常通过，
# 仿真侧再按 .sim-links 清单确认「确实要求建这个链接、且源对得上」。
SIM_LINKS="$SDCARD/.sim-links"
ln() {
	local a="$1" b="$2" src dst
	if [ "$a" = "-sf" ] || [ "$a" = "-s" ]; then src="$b"; dst="$3"; else src="$a"; dst="$b"; fi
	printf '%%s\\t%%s\\n' "$src" "$dst" >> "$SIM_LINKS"
	[ -e "$dst" ] || cp -f "$SDCARD/etc/systemd/system/$(basename "$src")" "$dst" 2>/dev/null || : > "$dst"
}
source %r
post_family_tweaks__std_partition_guard
post_family_tweaks__std_network
post_family_tweaks__std_admin_ip_watchdog
post_family_tweaks__std_nic_driver
post_family_tweaks__std_hold_dtb
post_family_tweaks__std_disable_smartmontools
""" % (sdcard, bid,
       bash_arr(net["order"]),
       bash_arr(net.get("roles") or ["auto"] * len(net["order"])),
       admin_ip, net.get("admin_netmask", "255.255.255.0"),
       admin_iface, net["default_interface"],
       net.get("bridge_name", ""), bash_arr(net.get("bridge_ports", [])),
       bash_arr(net.get("blacklist_modules", [])),
       build.get("dtb_pkg", "linux-dtb-rk35xx"),
       watchdog, build["partition_table"], build["bootfs_type"], INC)

    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    fails = []
    if r.returncode != 0:
        fails.append("钩子执行失败(rc=%d): %s" % (r.returncode, (r.stderr or "").strip()[-300:]))

    def chk(cond, msg):
        if not cond:
            fails.append(msg)

    if r.returncode == 0:
        # ① 网口四文件
        order_csv = ",".join(net["order"])
        p = os.path.join(sdcard, "etc/eth_order")
        chk(os.path.exists(p) and open(p).read().strip() == order_csv,
            "eth_order 内容不对（应为 %s）" % order_csv)
        rules = os.path.join(sdcard, "etc/udev/rules.d/70-persistent-net.rules")
        body = open(rules).read() if os.path.exists(rules) else ""
        chk('KERNELS=="%s", NAME:="eth0"' % net["order"][0] in body,
            "udev 规则缺 eth0 → 口序第一口")
        iface = open(os.path.join(sdcard, "etc/network/interfaces")).read() \
            if os.path.exists(os.path.join(sdcard, "etc/network/interfaces")) else ""
        bridge_name = net.get("bridge_name", "")
        if bridge_name:
            # DSA 桥板（全仓唯一例外 g68-plus）：构建期保留桥定义 + 管理地址，
            # 因为官方 init-network 首启会抹桥；配套 watchdog 自愈。
            chk("address %s" % admin_ip in iface,
                "桥板 interfaces 里没有管理地址（官方脚本会抹桥，必须构建期给）")
            chk("iface %s inet static" % bridge_name in iface,
                "DSA 桥板 interfaces 缺 iface %s inet static" % bridge_name)
            chk("bridge-ports %s" % " ".join(net.get("bridge_ports", [])) in iface,
                "DSA 桥板 interfaces 缺 bridge-ports 声明")
        else:
            # 非桥板：完全对齐官方 —— 构建期只留 lo，static 100.1 由官方
            # istorenext-init-network 首启读 .default-network 写入。不得写死管理地址。
            chk("iface lo inet loopback" in iface,
                "非桥板 interfaces 缺 lo 骨架（ifupdown 需要合法输入）")
            chk("address %s" % admin_ip not in iface,
                "非桥板 interfaces 写死了管理地址（违背官方：应由 init-network 首启写）")
        dn = os.path.join(sdcard, "root/.default-network")
        chk(os.path.exists(dn) and net["default_interface"] in open(dn).read(),
            ".default-network 没写默认口")

        # ② 管理地址守护
        s = os.path.join(sdcard, "usr/local/sbin/board-admin-ip.sh")
        want_link = os.path.join(
            sdcard, "etc/systemd/system/multi-user.target.wants/board-admin-ip.service")
        if watchdog == "yes":
            chk(os.path.exists(s) and os.access(s, os.X_OK), "守护脚本不存在/不可执行")
            if os.path.exists(s):
                txt = open(s).read()
                chk("while :" in txt, "守护脚本不是常驻循环")
                if bridge_name:
                    # DSA 桥板：首启保地址 + 后台接管后撤桥（单一循环，无阶段分裂）
                    chk(admin_ip in txt, "桥板守护脚本没接管理地址")
                    chk(admin_iface in txt, "桥板守护脚本没接 BOARD_BRIDGE_NAME")
                    chk("owned()" in txt, "桥板守护脚本缺后台接管判据 owned()")
                    chk("ip link delete" in txt, "桥板守护脚本缺撤桥逻辑（否则双 IP）")
                    chk("nomaster" in txt, "桥板守护脚本撤桥前未解绑 slave（带成员的桥删不掉）")
                    chk("BRIDGE_PORTS=\"%s\"" % " ".join(net.get("bridge_ports", [])) in txt,
                        "桥板守护脚本 BRIDGE_PORTS 与 board.toml 不一致")
                else:
                    # 非桥板：原脚本逐字节不变，断言也保持原样
                    chk(admin_ip in txt, "守护脚本没接 BOARD_ADMIN_IP")
                    chk(admin_iface in txt, "守护脚本没接 BOARD_ADMIN_IFACE")
                    chk("class/net/$1/master" in txt, "pick_iface 未先判 master 是否存在")
                syn = subprocess.run(["sh", "-n", s], capture_output=True, text=True)
                chk(syn.returncode == 0, "守护脚本 sh -n 报错：%s" % syn.stderr.strip()[:200])
            chk(os.path.exists(want_link), "守护服务未启用（wants 链接缺失）")
            links = open(os.path.join(sdcard, ".sim-links")).read() \
                if os.path.exists(os.path.join(sdcard, ".sim-links")) else ""
            chk("board-admin-ip.service" in links and "../board-admin-ip.service" in links,
                "没有要求建 ../board-admin-ip.service 的 wants 链接")
        else:
            chk(not os.path.exists(s), "本板声明关闭守护，但脚本仍被安装")

        # ③ 驱动口径 / hold / smartmontools
        for m in net.get("blacklist_modules", []):
            conf = os.path.join(sdcard, "etc/modprobe.d/board-nic.conf")
            chk(os.path.exists(conf) and "install %s /bin/false" % m in open(conf).read(),
                "黑名单模块 %s 没写进 modprobe.d" % m)
        chk(not os.path.exists(os.path.join(
            sdcard, "etc/systemd/system/multi-user.target.wants/smartmontools.service")),
            "smartmontools 仍处于启用状态")

    if keep:
        print("    (保留假根目录: %s)" % sdcard)
    else:
        shutil.rmtree(sdcard, ignore_errors=True)

    for i, f in enumerate(fails):
        print("  %s %s" % (BAD, f))
    return fails


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keep = "--keep" in sys.argv
    ids = args or sorted(d for d in os.listdir(BOARDS)
                         if os.path.isfile(os.path.join(BOARDS, d, "board.toml")))
    bad = 0
    for bid in ids:
        fails = run_one(bid, keep)
        if fails:
            bad += 1
            print("%s %s（%d 项失败）" % (BAD, bid, len(fails)))
        else:
            print("%s %s 钩子产物 %d 项全绿" % (OK, bid, 8))
    print("\n%s %d/%d 板" % (OK if not bad else BAD, len(ids) - bad, len(ids)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
