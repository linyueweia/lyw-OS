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
        "bridge": n.get("bridge_name", "-"),
        "bridge_ports": n.get("bridge_ports", []),
        "power": w.get("power", {}),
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
    if c["bridge"] != "-":
        # DSA 桥板（g68-plus）：官方 init-network 抹桥，构建期必须给桥+地址
        ports = " ".join(c["bridge_ports"])
        open(os.path.join(M2, "etc/network/interfaces"), "w").write(
            "auto lo\niface lo inet loopback\n"
            f"auto {c['bridge']}\niface {c['bridge']} inet static\n"
            f"    address {c['ip']}\n    netmask {c['mask']}\n"
            f"    bridge-ports {ports}\n    bridge-stp off\n    bridge-fd 0\n")
    else:
        # 非桥板：对齐官方 —— 构建期只留 lo，static 100.1 由官方脚本首启写
        open(os.path.join(M2, "etc/network/interfaces"), "w").write(
            "auto lo\niface lo inet loopback\n")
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
    # ── ⑫ 关机路径所需件（只有契约 [power] 声明了的板才造）──
    # 内容必须与真钩子同构：shebang 指向镜像内解释器、帧字节一致、显式排除 reboot。
    pw = c["power"]
    if pw.get("shutdown_hook"):
        os.makedirs(os.path.join(M2, "usr/lib/systemd/system-shutdown"), exist_ok=True)
        os.makedirs(os.path.join(M2, "usr/bin"), exist_ok=True)
        open(os.path.join(M2, "usr/bin/python3"), "w").write("x")
        os.chmod(os.path.join(M2, "usr/bin/python3"), 0o755)
        # 假解释器路径必须在镜像里"可执行"，所以 shebang 用 /usr/bin/python3
        hook = os.path.join(M2, "usr/lib/systemd/system-shutdown",
                            pw["shutdown_hook"])
        toks = re.split(r"[,\s]+", pw.get("shutdown_frame", "").strip())
        frame = ", ".join("0x" + t.upper() for t in toks)
        with open(hook, "w") as f:
            f.write("#!/usr/bin/python3\n")
            f.write("FRAME = bytes([%s])\n" % frame)
            f.write('if sys.argv[1] not in ("poweroff", "halt"):\n    return 0\n')
            # reboot/kexec 绝不发帧（真钩子同款注释，判据按关键字找它）
            f.write('# reboot 时不发帧\n')
        os.chmod(hook, 0o755)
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


def fake_img(tmp, name="iNextOSA_26.2.1_Ai-733_trixie_vendor_6.1.115_minimal.img",
             magic=b"\xd0\x0d\xfe\xed", ddr=None):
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
        ck("非桥板 interfaces 仅 lo（static 100.1 交官方脚本首启写）",
           "interfaces: 仅 lo 骨架" in OUT, OUT)
        ck(".default-network = eth0（官方脚本首启写 100.1 的输入）",
           ".default-network = DEFAULT_INTERFACE=eth0" in OUT, OUT)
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
        ck("固件名符合整合前标准写法（板名段 Ai-733）", "固件名符合标准写法" in OUT, OUT)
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

        # 对齐官方：非桥板若被写死 static 100.1（回到旧构建期兜底做法）必须红。
        M1, M2 = build(tmp, "ai-733")
        with open(os.path.join(M2, "etc/network/interfaces"), "a") as f:
            f.write("auto eth0\niface eth0 inet static\n    address 192.168.100.1\n")
        run("ai-733", M1, M2)
        ck("非桥板 interfaces 写死 static ⇒ 红（违背官方：应交给 init-network 首启写）",
           "❌ 非桥板 interfaces 写死了 static 地址" in OUT, OUT)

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

        # ⑪b 负例：板名段写错（Ai-733 → AI733），镜像内容无关，但用户认不出
        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2,
            img=fake_img(tmp, "iNextOSA_26.2.1_AI733_trixie_vendor_6.1.115_minimal.img"))
        ck("⑪b 固件名板名段被改 ⇒ 红（与整合前写法不一致）",
           "❌ 固件名板名段" in OUT, OUT)

        # ⑪b 负例：整体不是标准结构
        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2, img=fake_img(tmp, "fnos_Mainland-PE_arm_12_Ai-733_minimal.img"))
        ck("⑪b 固件名结构不对 ⇒ 红",
           "❌ 固件名不是标准写法" in OUT, OUT)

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

        print("\n==== ⑫ 关机路径：hook 在位 / 可执行 / 解释器在镜像内 / 帧逐字节 / 排除 reboot ====")
        M1, M2 = build(tmp, "ai-733")
        run("ai-733", M1, M2)
        ck("⑫ hook 在位且可执行", "关机 hook 在位且可执行" in OUT, OUT)
        ck("⑫ 解释器在镜像内", "关机 hook 的解释器在镜像内" in OUT, OUT)
        ck("⑫ 帧与契约一致", "关机帧与契约一致" in OUT, OUT)
        ck("⑫ 覆盖 poweroff/halt", "关机 hook 覆盖契约动作" in OUT, OUT)
        ck("⑫ 明确排除 reboot", "关机 hook 明确排除了 reboot" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        shutil.rmtree(os.path.join(M2, "usr/lib/systemd/system-shutdown"))
        run("ai-733", M1, M2)
        ck("⑫ hook 不在位 ⇒ 红（点关机变自动重启 —— 用户实测的就是这条）",
           "❌ 关机 hook 不在位" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        # Windows/NTFS 没有 POSIX 权限位：chmod 644 之后 [[ -x ]] 依旧为真，
        # 这条负例本地必然测不出来。CI 在 ext4 上照跑，这里显式跳过并说明原因 ——
        # 假装它过了比不测更糟。
        if os.name == "nt":
            print("  ⤼ ⑫ hook 不可执行 ⇒ 红：跳过（Windows 无 POSIX 权限位，CI 上照测）")
        else:
            os.chmod(os.path.join(M2, "usr/lib/systemd/system-shutdown",
                                  "ai733-mcu-poweroff"), 0o644)
            run("ai-733", M1, M2)
            ck("⑫ hook 不可执行 ⇒ 红（systemd 只跑可执行文件）",
               "❌ 关机 hook 不可执行" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        os.remove(os.path.join(M2, "usr/bin/python3"))
        run("ai-733", M1, M2)
        ck("⑫ 解释器不在镜像 ⇒ 红（shebang 指不到，关机时静默不执行）",
           "❌ 关机 hook 的 shebang 指向" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        hookp = os.path.join(M2, "usr/lib/systemd/system-shutdown", "ai733-mcu-poweroff")
        body = open(hookp).read().replace("0xFF", "0xFE")
        open(hookp, "w").write(body)
        run("ai-733", M1, M2)
        ck("⑫ 帧抄错一位 ⇒ 红（i2c 上是另一个寄存器，照样关不掉）",
           "❌ 关机帧与契约不符" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        hookp = os.path.join(M2, "usr/lib/systemd/system-shutdown", "ai733-mcu-poweroff")
        open(hookp, "w").write("#!/usr/bin/python3\nFRAME = bytes(["
                               "0x01, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00])\n"
                               "send(FRAME)\n")  # 无条件发帧：reboot 也会断电
        run("ai-733", M1, M2)
        ck("⑫ 没排除 reboot ⇒ 红（重启会变成断电）",
           "❌ 关机 hook 没有提到 reboot" in OUT, OUT)

        M1, M2 = build(tmp, "ai-733")
        hookp = os.path.join(M2, "usr/lib/systemd/system-shutdown", "ai733-mcu-poweroff")
        open(hookp, "w").write("#!/usr/bin/python3\nFRAME = bytes(["
                               "0x01, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00])\n"
                               'if a not in ("poweroff",):\n    return 0\n'
                               "# reboot\n")
        run("ai-733", M1, M2)
        ck("⑫ 只覆盖 poweroff 缺 halt ⇒ 红", "❌ 关机 hook 没有覆盖契约要求的动作" in OUT, OUT)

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
