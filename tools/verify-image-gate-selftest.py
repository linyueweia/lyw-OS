#!/usr/bin/env python3
"""tools/verify-image-gate.sh 的自测：造假 M1/M2（不挂真镜像），
验证「契约驱动的三组判据」真的会红：④ 契约 dtb / ⑨ 网口身份 / ⑩ roceos 收尾。

为什么需要：2026-12-12 那次 90 分钟构建里，镜像内容是对的，判据却写死了另一块板
（p1 dtb 路径写死 rk3588-dc-a588.dtb、网口断言写死 fe1b0000.ethernet）。
判据跑不起来、或跑起来判错，比没判据更贵。

为什么用 Python 而不是 bash：bash 版一号坑 `local bid="$1" M1="$T/$bid/m1"`
（同一条 local 里 $bid 取外层值）让三例静默打在另一块板的树上，自测自己绿了。
造树这种事不该再用字符串拼接。

假树故意不造：可执行位、符号链接、真固件、真 dtb ——
所以正例只断言上述三组判据全绿，不断言整脚本 rc=0。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "tools", "verify-image-gate.sh")

PASS = FAIL = 0
OUT = ""


def ck(desc, cond, why=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  \033[32m✓\033[0m {desc}")
    else:
        FAIL += 1
        print(f"  \033[31m✗\033[0m {desc}")
        if why:
            for line in why.strip().splitlines()[:6]:
                print(f"       | {line}")


def contract(bid):
    w = tomllib.load(open(os.path.join(ROOT, "boards", bid, "board.toml"), "rb"))
    b, n, r = w.get("build", {}), w.get("network", {}), w.get("roceos", {})
    return {
        "fdt": b.get("boot_fdt_file", "-"),
        "order": n.get("order", []),
        "ip": n.get("admin_ip", "-"),
        "iface": n.get("admin_interface", "-"),
        "mask": n.get("admin_netmask", "-"),
        "default": n.get("default_interface", "-"),
        "black": n.get("blacklist_modules", []),
        "roceos": bool(r.get("extension")),
    }


def build(tmp, bid):
    """按契约造一棵「内容正确的」假镜像树，返回 (M1, M2)。"""
    c = contract(bid)
    M1 = os.path.join(tmp, bid, "m1")
    M2 = os.path.join(tmp, bid, "m2")
    shutil.rmtree(os.path.join(tmp, bid), ignore_errors=True)
    for d in ("dtb/rockchip",):
        os.makedirs(os.path.join(M1, d), exist_ok=True)
    for d in ("etc/udev/rules.d", "etc/network", "root", "etc/systemd/system",
              "opt/roceos", "etc/nginx/sites-available", "etc/modprobe.d",
              "lib/modules/6.1/kernel", "lib/firmware", "sbin"):
        os.makedirs(os.path.join(M2, d), exist_ok=True)

    open(os.path.join(M1, "boot.scr"), "w").write("armbianEnv.txt")
    for f in ("Image", "uInitrd"):
        open(os.path.join(M1, f), "w").write("x")
    open(os.path.join(M1, "armbianEnv.txt"), "w").write(
        f"fdtfile={c['fdt']}\nrootdev=UUID=FAKE\n")
    open(os.path.join(M1, "dtb", c["fdt"]), "w").write("x")
    open(os.path.join(M2, "sbin/init"), "w").write("x")
    open(os.path.join(M2, "lib/firmware/fw.bin"), "w").write("x")

    open(os.path.join(M2, "etc/eth_order"), "w").write(",".join(c["order"]) + "\n")
    rule = os.path.join(M2, "etc/udev/rules.d/70-persistent-net.rules")
    with open(rule, "w") as f:
        for i, dev in enumerate(c["order"]):
            f.write(f'SUBSYSTEM=="net", ACTION=="add", KERNELS=="{dev}", NAME:="eth{i}"\n')
    open(os.path.join(M2, "root/.default-network"), "w").write(
        f"DEFAULT_INTERFACE={c['default']}\n")
    open(os.path.join(M2, "etc/network/interfaces"), "w").write(
        "auto lo\niface lo inet loopback\n"
        f"auto {c['iface']}\niface {c['iface']} inet static\n"
        f"    address {c['ip']}\n    netmask {c['mask']}\n")
    for m in c["black"]:
        open(os.path.join(M2, "etc/modprobe.d", m + ".conf"), "w").write(
            f"install {m} /bin/false\n")

    open(os.path.join(M2, "opt/roceos/roceos"), "w").write("x")
    for f in ("etc/systemd/system/roceos.service", "etc/nginx/sites-available/roceos.conf"):
        open(os.path.join(M2, f), "w").write("x")

    # ── ⑪ 发行件口径所需件（六板契约一致：minimal / netstack=none / 含 istorenext）──
    os.makedirs(os.path.join(M2, "var/lib/dpkg"), exist_ok=True)
    with open(os.path.join(M2, "var/lib/dpkg/status"), "w") as f:
        f.write("Package: smartmontools\nStatus: install ok installed\n\n"
                "Package: firmware-atheros\nVersion: 1.0+inextos1\n\n"
                "Package: firmware-iwlwifi\nVersion: 1.0+inextos1\n")
    os.makedirs(os.path.join(M2, "usr/sbin"), exist_ok=True)
    open(os.path.join(M2, "usr/sbin/ethtool"), "w").write("x")

    wants = os.path.join(M2, "etc/systemd/system/multi-user.target.wants")
    os.makedirs(wants, exist_ok=True)
    for s in ("roceos", "roceos-ai", "roceos-vision"):
        open(os.path.join(wants, s + ".service"), "w").write("x")

    nw = os.path.join(M2, "etc/systemd/system/networking.service.wants")
    os.makedirs(nw, exist_ok=True)
    open(os.path.join(nw, "istorenext-init-network.service"), "w").write("x")

    apt = os.path.join(M2, "etc/apt/preferences.d")
    os.makedirs(apt, exist_ok=True)
    open(os.path.join(apt, "10-inextos-firmware-conflict"), "w").write(
        "Package: linux-firmware\nPin: version *\nPin-Priority: -1\n")

    # ttyFIQ0 mask 必须是「链接 → /dev/null」。Windows 非特权进程建不了符号链接，
    # 建不出来就算了 —— 正例只挑 ⑩ 里不依赖链接的项断言，不整体要求 rc=0。
    try:
        os.symlink("/dev/null",
                   os.path.join(M2, "etc/systemd/system/serial-getty@ttyFIQ0.service"))
    except OSError:
        pass
    return M1, M2


def run(bid, M1, M2, img=None, min_mib=None, extra=None):
    global OUT
    env = dict(os.environ, BOARD_ID=bid, P2SRC="FAKE", ROOT_UUID="FAKE")
    if not bid:
        env["BOARD_ID"] = ""
    if img:
        env["IMG"] = img
    # 假树是空壳、假镜像只有 8MiB，体积阈值必须能覆盖，否则 ⑪a 永远红 ——
    # 那种「红到没人看」的判据等于不存在。真 CI 不传这个变量，走默认 1000。
    env["GATE_MIN_ROOTFS_MIB"] = "0" if min_mib is None else str(min_mib)
    if extra:
        env.update(extra)
    p = subprocess.run(["bash", GATE, "--mounts", M1, M2], capture_output=True,
                       text=True, env=env)
    OUT = (p.stdout or "") + (p.stderr or "")
    return p.returncode


def fake_img(tmp, name="fake_minimal.img", magic=b"\xd0\x0d\xfe\xed", ddr=None):
    """造一个稀疏假镜像：8MiB 处放（或不放）FIT 魔数，0x8000 处可放 DDR blob。

    稀疏写：Python 的 seek 只占文件逻辑大小，不给磁盘压力。
    """
    p = os.path.join(tmp, name)
    with open(p, "wb") as f:
        if ddr:
            f.seek(0x8000)
            f.write(ddr)
        f.seek(8 * 1024 * 1024)
        f.write(magic)
        f.write(b"\0" * 64)
    return p


def reds(prefix):
    return len(re.findall(r"❌ " + re.escape(prefix), OUT))


def main():
    tmp = tempfile.mkdtemp(prefix="vig-")
    try:
        print("==== ④ 契约 dtb：每块板都用自己的 boot_fdt_file（旧版写死 dc-a588）====")
        for bid in ("ai-733", "dc-a588", "kickpi-k1"):
            c = contract(bid)
            M1, M2 = build(tmp, bid)
            run(bid, M1, M2)
            ck(f"{bid}：fdtfile 按契约（{c['fdt']}）",
               f"fdtfile = {c['fdt']}（与契约同值）" in OUT, OUT)
            ck(f"{bid}：dtb 路径按契约", reds("p1 缺 dtb/") == 0 and f"dtb 在位（{c['fdt']}" in OUT, OUT)

        print("\n==== ⑨ 网口身份：eth_order / udev / interfaces / 默认口 / 黑名单 ====")
        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2)
        ck("eth_order 与契约同值",
           "eth_order = 0003:31:00.0,0002:21:00.0" in OUT and reds("eth_order") == 0, OUT)
        ck("udev 逐口对齐",
           "udev: 0003:31:00.0 → eth0" in OUT and "udev: 0002:21:00.0 → eth1" in OUT, OUT)
        ck("interfaces 地址落在 eth0", "interfaces: eth0 static 192.168.100.1" in OUT, OUT)
        ck(".default-network = eth0", ".default-network = DEFAULT_INTERFACE=eth0" in OUT, OUT)
        ck("r8168 已被拦（契约黑名单）", "驱动黑名单：r8168 已被 install /bin/false 拦住" in OUT, OUT)

        print("\n==== ⑩ roceos 收尾：载荷 / service / nginx 站点 ====")
        ck("roceos 载荷就位", "roceos 载荷已就位" in OUT, OUT)
        ck("roceos.service 在位", "roceos.service 在位" in OUT, OUT)
        ck("nginx 站点在位", "nginx 站点 roceos.conf 在位" in OUT, OUT)

        print("\n==== ⑪ 发行件口径：镜像名 / 体积 / 引导魔数 / DDR / 网络栈 / istorenext / 基线包 ====")
        M1, M2 = build(tmp, "ai-733")
        ddr = b"RK3588DDRBLOB" * 8
        rkdir = os.path.join(tmp, "rkbin")
        os.makedirs(rkdir, exist_ok=True)
        open(os.path.join(rkdir, "rk3588_ddr_lp4_2112MHz_lp5_2400MHz_v1.18.bin"),
             "wb").write(ddr)
        run("ai-733", M1, M2, img=fake_img(tmp, ddr=ddr), extra={"GATE_RKBIN_DIR": rkdir})
        ck("镜像名含 _minimal（BUILD_MINIMAL 真生效）", "镜像名含 _minimal" in OUT, OUT)
        ck("8MiB = FIT 魔数（引导器就位）", "8MiB 处 = FIT/FDT 魔数" in OUT, OUT)
        ck("引导区 DDR 固件与框架 rkbin 同源", "引导区 DDR 固件：" in OUT, OUT)
        ck("rootfs 体积下限（阈值可由 GATE_MIN_ROOTFS_MIB 覆盖）",
           "rootfs 实际占用" in OUT and "MiB ≥" in OUT, OUT)
        ck("无 NetworkManager 二进制", "无 NetworkManager 二进制" in OUT, OUT)
        ck("NetworkManager 未启用", "NetworkManager 未启用" in OUT, OUT)
        ck("无 NM/netplan 配置残留", "无 NM/netplan 配置残留" in OUT, OUT)
        ck("ethtool 在位（官方基线）", "ethtool 在位" in OUT, OUT)
        ck("istorenext-init-network 挂接 networking.service",
           "istorenext-init-network 挂接 networking.service" in OUT, OUT)
        ck("smartmontools 包在", "smartmontools 包在" in OUT, OUT)
        ck("smartmontools 未启用", "smartmontools 未启用" in OUT, OUT)
        ck("roceos 三个服务 wants 链接齐全",
           "roceos.service 已启用" in OUT and "roceos-ai.service 已启用" in OUT
           and "roceos-vision.service 已启用" in OUT, OUT)
        ck("nginx default 站点已移除", "nginx default 站点已移除" in OUT, OUT)
        ck("apt 禁止清单在位", "apt 禁止清单在位" in OUT, OUT)
        ck("空壳固件包在位", "空壳固件包 firmware-atheros 已装" in OUT, OUT)

        print("\n==== 负例：判据必须真的红 ====")
        M1, M2 = build(tmp, "ai-733")
        open(os.path.join(M2, "etc/eth_order"), "w").write("0002:21:00.0,0003:31:00.0\n")
        run("ai-733", M1, M2)
        ck("eth_order 顺序被换 ⇒ 红", reds("eth_order") == 1, OUT)

        M1, M2 = build(tmp, "ai-733")
        os.remove(os.path.join(M2, "etc/udev/rules.d/70-persistent-net.rules"))
        run("ai-733", M1, M2)
        ck("缺 udev 规则 ⇒ 红（改名不生效且不报错）",
           "❌ 缺 /etc/udev/rules.d/70-persistent-net.rules" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        with open(os.path.join(M2, "etc/udev/rules.d/70-persistent-net.rules"), "a") as f:
            f.write('SUBSYSTEM=="net", KERNELS=="fe1b0000.ethernet", NAME:="eth0"\n')
        run("ai-733", M1, M2)
        ck("udev 引用契约未声明的口 ⇒ 红（死规则）",
           "❌ udev 规则引用了契约未声明的口" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        for f in os.listdir(os.path.join(M2, "etc/modprobe.d")):
            os.remove(os.path.join(M2, "etc/modprobe.d", f))
        run("ai-733", M1, M2)
        ck("r8168 未被 install /bin/false 拦住 ⇒ 红", "❌ r8168 未被拦" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        for f in os.listdir(os.path.join(M1, "dtb/rockchip")):
            os.remove(os.path.join(M1, "dtb/rockchip", f))
        run("ai-733", M1, M2)
        ck("契约声明的 dtb 不在镜像 ⇒ 红",
           "❌ p1 缺 dtb/rockchip/rk3588-ai-733.dtb" in OUT, OUT)

        # ── ⑪ 的负例：每一条都要能红，否则这段判据只是装饰 ──────────────
        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2, img=fake_img(tmp, "noSuffix.img"))
        ck("⑪ 镜像名不含 _minimal ⇒ 红（BUILD_MINIMAL 没传 yes）",
           "❌ 镜像名不含 _minimal" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2, img=fake_img(tmp, magic=b"\x00\x00\x00\x00"))
        ck("⑪ 8MiB 处非 FIT 魔数 ⇒ 红（引导器未就位）",
           "❌ 8MiB 处不是 FIT 魔数" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2, img=fake_img(tmp), extra={"GATE_RKBIN_DIR": rkdir})
        ck("⑪ 引导区没有 DDR blob ⇒ 红（刷机后串口全黑）",
           "❌ 引导区未找到任何 rk3588_ddr_" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2, img=fake_img(tmp), min_mib=1000)
        ck("⑪ rootfs 体积低于下限 ⇒ 红（装不全，禁止发布）",
           "❌ rootfs 仅" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        os.makedirs(os.path.join(M2, "usr/bin"), exist_ok=True)
        open(os.path.join(M2, "usr/bin/nmcli"), "w").write("x")
        run("ai-733", M1, M2, img=fake_img(tmp))
        ck("⑪ 有 NetworkManager 二进制 ⇒ 红（契约 netstack=none）",
           "❌ NetworkManager 二进制仍在" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        open(os.path.join(M2, "etc/systemd/system/multi-user.target.wants/"
                               "smartmontools.service"), "w").write("x")
        run("ai-733", M1, M2, img=fake_img(tmp))
        ck("⑪ smartmontools 被启用 ⇒ 红（systemctl --failed 会长期挂红）",
           "❌ smartmontools.service 被启用" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        os.remove(os.path.join(M2, "etc/systemd/system/networking.service.wants/"
                                    "istorenext-init-network.service"))
        run("ai-733", M1, M2, img=fake_img(tmp))
        ck("⑪ istorenext-init-network 未挂 networking.service ⇒ 红",
           "❌ istorenext-init-network 未挂" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        open(os.path.join(M2, "var/lib/dpkg/status"), "w").write(
            "Package: firmware-atheros\nVersion: 1.0+inextos1\n")
        run("ai-733", M1, M2, img=fake_img(tmp))
        ck("⑪ smartmontools 包缺失 ⇒ 红（官方发行该包，只许 disable）",
           "❌ smartmontools 包缺失" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        os.remove(os.path.join(M2, "etc/systemd/system/multi-user.target.wants/"
                                    "roceos.service"))
        run("ai-733", M1, M2, img=fake_img(tmp))
        ck("⑩ roceos 服务缺 wants 链接 ⇒ 红（开机不启动）",
           "❌ roceos.service 未启用" in OUT, OUT)

        rc = run("", tmp, tmp)
        ck("无 BOARD_ID ⇒ rc=2 拒跑（不许静默跳过）",
           rc == 2 and "必须指定 BOARD_ID" in OUT, OUT)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if FAIL == 0:
        print(f"✓ 镜像门禁自测全过：{PASS} 项")
        return 0
    print(f"✗ {FAIL} 项失败 / {PASS} 项通过")
    return 1


if __name__ == "__main__":
    sys.exit(main())
