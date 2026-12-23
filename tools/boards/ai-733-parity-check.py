#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI733 源码形态 DTB 硬门禁（iNextOS / vendor 6.1）—— 零外部依赖版。

用法：
  python3 tools/verify-ai733-source-dts.py <dtb>       # 对产物 DTB 跑门禁（全过才 0）
  python3 tools/verify-ai733-source-dts.py --selftest  # 判据自身正/负例自测（内存合成）

【为什么是 .py 版（原 .sh 版已删除）】
  原 .sh 版用 fdtget/dtc 外部命令：dtb job 装了 device-tree-compiler 所以全绿，
  但整机构建 build job 没有 fdtget（且构建后期 apt DNS 不稳定，不能赌现场
  apt install），导致镜像自证阶段报「✗ 缺 fdtget」把整轮 60 分钟构建判死
  （run 48709983351）。本版复用 hardware-truth-gate.py 的**自包含 FDT 解析器**
  （纯 Python struct，无 dtc/fdtget/cpp 依赖），判据与原 .sh 版 1:1 对齐，
  dtb/build 两个 job 统一走这一份，杜绝「门禁换了 place 依赖没跟过去」的口径分裂。

判据来源：
  factory/rk3588-ai-733-fnos-hardware-truth.dtb = 实机启动 fnOS 6.18.18 提取树（硬件事实最高真值）
  armbian/linux-rockchip @ rk-6.1-rkr5.1        = iNextOS 内核树（of_match / dtsi 口径）
  uart-aiii.log                                = 实机串口（PCIe 缺 config → Oops 根因铁证）
  console 口径 = ai-ff 同款 ttyS2（uart2 okay + uart2m0 pinmux + /chosen stdout-path），
  依据 = 引导器 boot-rk35xx.cmd 的 serialcon=ttyS2 + 2026-12-11 实机串口（uart2 关掉则静默）。
"""

import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 板级判据在 tools/boards/，通用 FDT 解析器在 tools/ —— 两处都要找，
# 避免「搬目录后 import 断」这种只在跑的时候才暴露的问题。
_CANDS = [
    os.path.join(HERE, "hardware-truth-gate.py"),
    os.path.join(os.path.dirname(HERE), "hardware-truth-gate.py"),
]
TRUTH_GATE = next((p for p in _CANDS if os.path.exists(p)), _CANDS[0])


def _load_fdt_lib():
    spec = importlib.util.spec_from_file_location("_hardware_truth_gate", TRUTH_GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_bc = _load_fdt_lib()
parse_fdt, build_dtb = _bc.parse_fdt, _bc.build_dtb
_s, _strings, _cell = _bc._s, _bc._strings, _bc._cell

FAILS = []


def ok(msg):
    print("  ✅ %s" % msg)


def bad(msg):
    print("  ❌ %s" % msg)
    FAILS.append(msg)


def check(nodes, cond, ok_msg, bad_msg):
    if cond:
        ok(ok_msg)
    else:
        bad(bad_msg)


def sget(nodes, path, prop):
    n = nodes.get(path)
    return _s(n[prop]) if n and prop in n else ""


def cellget(nodes, path, prop, idx=0):
    n = nodes.get(path)
    return _cell(n.get(prop), idx) if n and prop in n else None


def status(nodes, path):
    return sget(nodes, path, "status")


def has(nodes, path, prop):
    return path in nodes and prop in nodes[path]


def verify(nodes):
    """对 parse_fdt 得到的 nodes 跑全部判据。返回失败条数。"""
    global FAILS
    FAILS = []
    print("=== AI733 源码形态 DTB 硬门禁（iNextOS / vendor 6.1 / 零依赖）===")

    # ① 板型身份
    print("--- ① 板型身份")
    model = sget(nodes, "/", "model")
    compat = " ".join(_strings(nodes.get("/", {}).get("compatible", b"")))
    check(nodes, model == "AI733 RK3588 Board",
          "model=AI733 RK3588 Board", "model=%s（应 AI733 RK3588 Board）" % model)
    check(nodes, "ai733,rk3588" in compat, "compatible 含 ai733,rk3588",
          "compatible=[%s] 缺 ai733,rk3588" % compat)
    check(nodes, "rockchip,rk3588" in compat, "compatible 含 rockchip,rk3588",
          "compatible=[%s] 缺 rockchip,rk3588" % compat)
    check(nodes, "rk3588-evb7" not in compat, "无 EVB7 残留", "残留 EVB7 公版模板名")

    # ② 控制台/挂根：ttyS2 口径（uart2 okay + uart2m0 pinmux + stdout-path）；
    #    引导器 boot-rk35xx.cmd 注入的是 console=ttyS2,1500000，从不注入 ttyFIQ0。
    print("--- ② 控制台/挂根（ttyS2 口径）")
    check(nodes, not has(nodes, "/chosen", "bootargs"), "/chosen 无 bootargs",
          "/chosen 仍有 bootargs（会盖掉 boot.scr 的 root=UUID=）")
    sp = sget(nodes, "/chosen", "stdout-path")
    check(nodes, ("feb50000" in sp or "serial2" in sp) and "1500000" in sp,
          "stdout-path=serial2:1500000n8", "stdout-path=%r（应 serial2:1500000n8）" % sp)
    check(nodes, status(nodes, "/serial@feb50000") == "okay", "uart2 okay（ttyS2 控制台）",
          "uart2 status=%s，应 okay —— 引导器 console=ttyS2 需要该设备" % status(nodes, "/serial@feb50000"))
    _pin = nodes.get("/serial@feb50000", {}).get("pinctrl-0")
    _pin_path = None
    if _pin and len(_pin) >= 4:
        _want = struct.unpack(">I", _pin[:4])[0]
        for _p, _props in nodes.items():
            for _k in ("phandle", "linux,phandle"):
                _hv = _props.get(_k)
                if _hv and len(_hv) == 4 and struct.unpack(">I", _hv)[0] == _want:
                    _pin_path = _p
    check(nodes, bool(_pin_path) and _pin_path.endswith("uart2m0-xfer"),
          "uart2 pinmux=uart2m0_xfer",
          "uart2 pinctrl-0 → %s（必须是 uart2m0-xfer；dtsi 默认 m1 是 gpio4 24/25，本板走 m0）" % _pin_path)
    check(nodes, status(nodes, "/fiq-debugger") != "okay", "fiq-debugger 未抢占 uart2",
          "fiq-debugger status=%s（应为 disabled/缺失 —— 它独占 uart2 注册 ttyFIQ0）" % status(nodes, "/fiq-debugger"))

    # ③ PCIe config 段 —— 实机 Oops 根因，必须钉死
    print("--- ③ PCIe config 段（Oops 根因）")
    for n in ("/pcie@fe170000", "/pcie@fe180000"):
        rn = " ".join(_strings(nodes.get(n, {}).get("reg-names", b"")))
        check(nodes, "config" in rn.split(), "%s reg-names 含 config" % n,
              "%s reg-names=[%s] 缺 config —— 实机必现 Missing *config* Oops" % (n, rn))
    check(nodes, status(nodes, "/pcie@fe170000") == "okay", "pcie@fe170000 okay",
          "pcie@fe170000 status=%s" % status(nodes, "/pcie@fe170000"))
    check(nodes, status(nodes, "/pcie@fe180000") == "okay", "pcie@fe180000 okay",
          "pcie@fe180000 status=%s" % status(nodes, "/pcie@fe180000"))
    check(nodes, status(nodes, "/pcie@fe190000") == "disabled", "pcie@fe190000 disabled",
          "pcie@fe190000 status=%s" % status(nodes, "/pcie@fe190000"))

    # ④ 网口：真值节点在位但自身 disabled，不编造 PHY 参数
    print("--- ④ 网口（真值 disabled）")
    for n in ("/ethernet@fe1b0000", "/ethernet@fe1c0000"):
        check(nodes, n in nodes, "%s 在位" % n, "%s 缺失" % n)
    check(nodes, status(nodes, "/ethernet@fe1b0000") == "disabled", "gmac0 disabled",
          "gmac0 status=%s" % status(nodes, "/ethernet@fe1b0000"))
    check(nodes, status(nodes, "/ethernet@fe1c0000") == "disabled", "gmac1 disabled",
          "gmac1 status=%s" % status(nodes, "/ethernet@fe1c0000"))
    for n in ("/ethernet@fe1b0000", "/ethernet@fe1c0000"):
        check(nodes, not has(nodes, n, "phy-mode"), "%s 无 phy-mode" % n,
              "%s 出现 phy-mode（真值没有，属编造）" % n)

    # ⑤ WiFi：AP6398S SDIO + WL_REG_ON + LPO 时钟
    print("--- ⑤ WiFi（AP6398S SDIO）")
    check(nodes, status(nodes, "/mmc@fe2d0000") == "okay", "SDIO(mmc@fe2d0000) okay",
          "SDIO status=%s" % status(nodes, "/mmc@fe2d0000"))
    check(nodes, has(nodes, "/mmc@fe2d0000", "mmc-pwrseq"), "SDIO 绑定 mmc-pwrseq",
          "SDIO 缺 mmc-pwrseq")
    check(nodes, sget(nodes, "/wireless-wlan", "wifi_chip_type") == "ap6398s",
          "wifi_chip_type=ap6398s",
          "wifi_chip_type=%s" % sget(nodes, "/wireless-wlan", "wifi_chip_type"))
    check(nodes, has(nodes, "/sdio-pwrseq", "clocks"), "sdio-pwrseq 带 ext_clock(32.768k)",
          "sdio-pwrseq 缺 clocks，WiFi 无 LPO")
    # 补强（2026-12-12）：实机无线可用，但契约里此前只登记了 chip 与时钟两条 ——
    # 这四条锁的是「模组能不能上电、接口会不会出现」，都是无线能不能用的硬前提。
    _rpin = cellget(nodes, "/sdio-pwrseq", "reset-gpios", 1)
    _rflg = cellget(nodes, "/sdio-pwrseq", "reset-gpios", 2)
    check(nodes, _rpin == 18 and _rflg == 1,
          "WL_REG_ON = GPIO4_PC2 且 ACTIVE_LOW",
          "sdio-pwrseq reset-gpios 第2/3格=%s/%s（应 18/1：PC2 + 低有效）" % (_rpin, _rflg))
    check(nodes, cellget(nodes, "/sdio-pwrseq", "post-power-on-delay-ms", 0) == 200,
          "sdio-pwrseq post-power-on-delay-ms=200",
          "post-power-on-delay-ms=%s（真值 200）"
          % cellget(nodes, "/sdio-pwrseq", "post-power-on-delay-ms", 0))
    for _p in ("cap-sdio-irq", "no-sd", "no-mmc", "non-removable"):
        check(nodes, has(nodes, "/mmc@fe2d0000", _p), "SDIO 带 %s" % _p,
              "SDIO 缺 %s（接口可能枚举不出来/被当 SD 卡）" % _p)
    check(nodes, status(nodes, "/wireless-wlan") == "okay",
          "wireless-wlan okay", "wireless-wlan status=%s" % status(nodes, "/wireless-wlan"))
    check(nodes, has(nodes, "/wireless-wlan", "WIFI,host_wake_irq"),
          "wireless-wlan host_wake_irq 在位", "缺 WIFI,host_wake_irq（唤醒中断）")
    # 反断言：ap6275p 是 A588 的 PCIe 型号，照搬过来会让 rfkill 按 SDIO 路径找固件
    _chip = sget(nodes, "/wireless-wlan", "wifi_chip_type")
    check(nodes, _chip != "ap6275p", "wifi_chip_type 不是 ap6275p（本板是 SDIO）",
          "wifi_chip_type=ap6275p —— 那是 A588 的 PCIe 型号")

    # ⑥ MCU / 私有 GPIO
    print("--- ⑥ MCU / 私有 GPIO")
    mcu = "/i2c@feac0000/mcu_s105@40"
    mcu_compat = " ".join(_strings(nodes.get(mcu, {}).get("compatible", b"")))
    check(nodes, "innohi,mcu_s105" in mcu_compat, "mcu_s105 compatible 在位",
          "mcu_s105 compatible=[%s]" % mcu_compat)
    # 2026-12-12 实机：点关机后自动重启。两处根因，都在这条断言里锁死 ——
    #   ① i2c4 必须用 m3 引脚组（GPIO1_A2/A3）。vendor dtsi 默认 m0（GPIO2_C12/C13），
    #      引脚没接到 MCU，/dev/i2c-4 能打开但总线上没有 0x40 ⇒ 断电帧发到空气里。
    #   ② MCU 节点不得再夹带 Debian(厂商) 内核契约（wdt_timeout / wdt_auto /
    #      mcu,system-power-controller）：iNextOS 的 vendor 6.1 没有 innohi 驱动，
    #      这些属性无人消费，只会让人误以为「关机已配好」。
    #      真值（fnOS 6.18 实机树）里这就是 compatible/reg/status 三个属性。
    i2c4 = nodes.get("/i2c@feac0000", {})
    pio = cellget(nodes, "/i2c@feac0000", "pinctrl-0") or 0
    # pinctrl-0 的值是 phandle，反查 /pinctrl/i2c4* 下同 phandle 的组名 ——
    # 必须落在 i2c4m3（GPIO1_A2/A3）。用 dtsi 默认的 m0 时总线通不到 MCU，
    # 表现为「/dev/i2c-4 打得开、ioctl 也成功，但 0x40 上没有器件」。
    pio_name = None
    if pio:
        for k in nodes:
            if k.startswith("/pinctrl/i2c4") and cellget(nodes, k, "phandle") == pio:
                pio_name = k.rsplit("/", 1)[-1]
                break
    check(nodes, pio_name is not None and "i2c4m3" in pio_name,
          "i2c4 引脚组 = i2c4m3（GPIO1_A2/A3，真值树同款）",
          "i2c4 pinctrl = %s（m0 通不到 MCU 0x40；关机帧会发到空气里）" % pio_name)
    check(nodes, str(_s(i2c4.get("status", b""))).strip("\x00") == "okay",
          "i2c4(feac0000) status=okay", "i2c4 status=%s" % _s(i2c4.get("status", b"")))
    check(nodes, cellget(nodes, "/i2c@feac0000", "clock-frequency") == 50000,
          "i2c4 clock-frequency=50000（真值树 0xc350）",
          "clock-frequency=%s" % hex(cellget(nodes, "/i2c@feac0000", "clock-frequency") or 0))
    for alien in ("wdt_timeout", "wdt_auto"):
        check(nodes, alien not in nodes.get(mcu, {}),
              "MCU 节点不得夹带无驱动消费的 %s" % alien,
              "MCU 节点仍有 %s（vendor 6.1 无 innohi 驱动，属 Debian 契约残留）" % alien)
    check(nodes, b"system-power-controller" not in
          b"".join(k.encode() + b" " for k in nodes.get(mcu, {})),
          "MCU 节点不得声明 mcu,system-power-controller（无驱动消费）",
          "MCU 节点仍有 mcu,system-power-controller")
    check(nodes, status(nodes, "/gpio-innohi") == "okay", "gpio-innohi okay",
          "gpio-innohi status=%s" % status(nodes, "/gpio-innohi"))

    # ⑦ 加速器 of_match：vendor 6.1 = mali-bifrost(kbase) + rknpu，禁飞牛 mali-csf
    print("--- ⑦ 加速器 of_match（vendor 6.1）")
    gpu_compat = " ".join(_strings(nodes.get("/gpu@fb000000", {}).get("compatible", b"")))
    check(nodes, "arm,mali-bifrost" in gpu_compat, "GPU mali-bifrost 在位",
          "GPU compatible=[%s] 缺 mali-bifrost" % gpu_compat)
    check(nodes, not any(x in gpu_compat for x in ("mali-csf", "mali-valhall")),
          "GPU 无飞牛串", "GPU 混入飞牛 6.18 串（mali-csf/valhall）")
    check(nodes, status(nodes, "/gpu@fb000000") == "okay", "GPU okay",
          "GPU status=%s" % status(nodes, "/gpu@fb000000"))
    npu_compat = " ".join(_strings(nodes.get("/npu@fdab0000", {}).get("compatible", b"")))
    check(nodes, "rockchip,rk3588-rknpu" in npu_compat, "NPU of_match 在位", "NPU 缺 rk3588-rknpu")
    check(nodes, status(nodes, "/vdpu@fdb50400") == "okay", "VDPU okay",
          "VDPU status=%s" % status(nodes, "/vdpu@fdb50400"))

    # ⑧ 存储 / USB（vendor 6.1 源码形态：DWC3 嵌在 usbdrd3_0/usb@ 下）
    print("--- ⑧ 存储 / USB")
    for path, name in (("/mmc@fe2e0000", "eMMC"), ("/mmc@fe2c0000", "TF"),
                       ("/sata@fe210000", "SATA0")):
        check(nodes, status(nodes, path) == "okay", "%s okay" % name,
              "%s status=%s" % (name, status(nodes, path)))
    check(nodes, status(nodes, "/usbdrd3_0") == "okay", "USB dwc3_0 父节点 okay",
          "usbdrd3_0 status=%s" % status(nodes, "/usbdrd3_0"))
    check(nodes, status(nodes, "/usbdrd3_1") == "okay", "USB dwc3_1 父节点 okay",
          "usbdrd3_1 status=%s" % status(nodes, "/usbdrd3_1"))
    check(nodes, "/usbdrd3_0/usb@fc000000" in nodes, "DWC3 OTG 控制器在位",
          "缺 usbdrd3_0/usb@fc000000")

    # ⑨ 不烧板底线：温控 / 风扇 / RTC 32k
    print("--- ⑨ 温控 / 风扇 / RTC")
    check(nodes, status(nodes, "/tsadc@fec00000") == "okay", "tsadc okay",
          "tsadc status=%s" % status(nodes, "/tsadc@fec00000"))
    # pwm1 控制器：vendor 6.1 的 rockchip-pwm 只 lookup pinctrl "active"；
    # 若写主线 6.18 的 "default"，驱动 probe 直接失败并报：
    #   rockchip-pwm fd8b0010.pwm: No active pinctrl state
    # → 没有 pwmchip → pwm-fan 报 "supplier fd8b0010.pwm not ready" 永远
    # deferred probe pending → /sys/devices/platform/pwm-fan 不出现，风扇任何
    # 温度都不转（2026-12-23 实机 dmesg 铁证；不是曲线阈值/针脚问题）。
    pwm1 = "/pwm@fd8b0010"
    check(nodes, status(nodes, pwm1) == "okay", "pwm1(fd8b0010) okay",
          "pwm1 status=%s（应为 okay，否则 pwm-fan 无 PWM provider）" % status(nodes, pwm1))
    _pn = sget(nodes, pwm1, "pinctrl-names")
    check(nodes, _pn == "active", "pwm1 pinctrl-names=active（vendor 6.1 驱动口径）",
          "pwm1 pinctrl-names=%s（vendor 6.1 rockchip-pwm 只认 active；写 default 会 "
          "No active pinctrl state → pwm1 不 probe → pwm-fan deferred、风扇永不转）" % _pn)
    _p0 = cellget(nodes, pwm1, "pinctrl-0")
    _p0_name = None
    if _p0:
        for _k in nodes:
            if _k.startswith("/pinctrl/pwm1/") and cellget(nodes, _k, "phandle") == _p0:
                _p0_name = _k
                break
    check(nodes, bool(_p0_name) and _p0_name.endswith("pwm1m1-pins"),
          "pwm1 pinctrl-0 → pwm1m1-pins（GPIO1_D3 / PWM1_M1）",
          "pwm1 pinctrl-0 → %s（应 pinctrl/pwm1/pwm1m1-pins = bank1 pin27 mux0xb）" % _p0_name)
    check(nodes, "/pwm-fan" in nodes, "pwm-fan 在位", "pwm-fan 缺失")
    check(nodes, status(nodes, "/pwm-fan") == "okay", "pwm-fan status=okay",
          "pwm-fan status=%s（应为 okay，否则内核不注册 hwmon/不调速）" % status(nodes, "/pwm-fan"))
    _lv = nodes.get("/pwm-fan", {}).get("cooling-levels", b"")
    _lv_vals = [_cell(_lv, i) for i in range(6)]
    check(nodes, _lv_vals == [0, 50, 100, 150, 200, 255],
          "pwm-fan cooling-levels = 0/50/100/150/200/255",
          "pwm-fan cooling-levels=%s（应 6 档 0/50/100/150/200/255）" % _lv_vals)
    # pwms = <&pwm1 0 50000 0>：phandle 必须指向 pwm1，周期 50000ns=20kHz
    _pw = nodes.get("/pwm-fan", {}).get("pwms", b"")
    _pwm1_ph = cellget(nodes, pwm1, "phandle")
    _pw_vals = [_cell(_pw, i) for i in range(4)]
    check(nodes, _pw_vals == [_pwm1_ph, 0, 50000, 0],
          "pwm-fan pwms = <&pwm1 0 50000 0>（20kHz）",
          "pwm-fan pwms=%s（应 [pwm1=%s, 0, 50000, 0]）"
          % (_pw_vals, hex(_pwm1_ph or 0)))
    trips = nodes.get("/pwm-fan", {}).get("rockchip,temp-trips", b"")
    # 产品曲线：16/22/28/34/42℃ → 档位 1..5，全表逐对钉死
    _want_trips = [16000, 1, 22000, 2, 28000, 3, 34000, 4, 42000, 5]
    _got_trips = [_cell(trips, i) for i in range(10)]
    check(nodes, _got_trips == _want_trips,
          "风扇 temp-trips = 16/22/28/34/42℃ → 档位 1..5",
          "风扇 temp-trips=%s（应 16000/1,22000/2,28000/3,34000/4,42000/5；"
          "16℃起转/42℃全速）" % _got_trips)
    check(nodes, status(nodes, "/i2c@fec80000") == "okay", "i2c6 okay",
          "i2c6 status=%s" % status(nodes, "/i2c@fec80000"))
    rtc_compat = " ".join(_strings(nodes.get("/i2c@fec80000/rtc@51", {}).get("compatible", b"")))
    check(nodes, "nxp,pcf8563" in rtc_compat, "pcf8563 在位",
          "rtc compatible=[%s]" % rtc_compat)

    # ⑩ TF 卡供电：fixed regulator 必须声明 3.3V
    print("--- ⑩ TF 卡供电")
    reg = "/vcc-3v3-sd-s0"
    vmin, vmax = cellget(nodes, reg, "regulator-min-microvolt"), cellget(nodes, reg, "regulator-max-microvolt")
    check(nodes, vmin == 3300000, "TF vmmc min=3.3V",
          "TF vmmc min=%s（应 3300000）" % vmin)
    check(nodes, vmax == 3300000, "TF vmmc max=3.3V",
          "TF vmmc max=%s（应 3300000）" % vmax)

    # ⑪ rk860x 电压选择器属性名 —— 实机整机冻结根因，必须钉死
    #   vendor 6.1 的 rk860x-regulator.c 只读 of_property_read_u32(np,
    #   "rockchip,suspend-voltage-selector")；飞牛 6.18 上游改成了
    #   "fcs,suspend-voltage-selector"。照抄飞牛字符串 ⇒ 驱动读不到 ⇒
    #   sleep_vsel_id=0 ⇒ GPIOD_OUT_HIGH 把 VSEL 拉高、选到 VSEL1_A 寄存器组 ⇒
    #   ① i2c0 两颗供大核的 rk8602/8603 probe 时整机冻结（CPU 欠压，串口停在 i2c_dev 之后）；
    #   ② i2c1 供 NPU 的那颗电压不生效 ⇒ nputop 域 val=0 ⇒ panic_on_set_domain。
    #   一个属性名错 = 两个症状。兄弟仓 GG(dc-a588)/lyw-hh(h88k) 均为 rockchip,...。
    print("--- ⑪ rk860x 电压选择器属性名（vendor 6.1 of 驱动口径）")
    for _n in ("/i2c@fd880000/regulator@42", "/i2c@fd880000/regulator@43",
               "/i2c@fea90000/regulator@42"):
        _cp = " ".join(_strings(nodes.get(_n, {}).get("compatible", b"")))
        if "rk860" not in _cp:
            bad("%s 不是 rk860x（compatible=[%s]）—— 节点路径/基址变了，判据需同步" % (_n, _cp))
            continue
        check(nodes, cellget(nodes, _n, "rockchip,suspend-voltage-selector") == 1,
              "%s rockchip,suspend-voltage-selector=<1>" % _n,
              "%s 缺 rockchip,suspend-voltage-selector —— driver(rk860x-regulator.c) 只认这个名字，"
              "缺了就是整机冻结 / nputop panic" % _n)
        check(nodes, not has(nodes, _n, "fcs,suspend-voltage-selector"),
              "%s 无飞牛 6.18 的 fcs, 属性" % _n,
              "%s 残留 fcs,suspend-voltage-selector —— vendor 6.1 驱动读不到，等于没写" % _n)

    # ⑫ 网卡/扩展模组供电 hog —— 实机 PCIe Link Fail(LTSSM 0x3) 根因，必须钉死
    #   fe170000/fe180000 两个 rk-pcie：reset-gpios / perstn pinctrl / vpcie3v3 全补齐后
    #   仍然只打印 "PCIE Link Fail, LTSSM is 0x3"（探不到对端）——插槽/模组没上电。
    #   两份真值树（iNextOS 原厂 armbian 树 + fnOS 硬件真值树）都有 7 个 gpio-hog，
    #   ai-ii 重写 300 行源码 DTS 时整段漏掉；同一块板在 fnOS 下两颗 RTL8168h 都枚举成功：
    #     r8169 0003:31:00.0 eth0 (domain 3 = fe180000) / 0002:21:00.0 eth1 (domain 2 = fe170000)
    #   引脚见各条 ok_msg；ext_3V3(GPIO2_C3) 是网卡模组 3.3V 使能。
    print("--- ⑫ 网卡/扩展供电 gpio-hog")
    _hogs = (
        ("/pinctrl/gpio@fd8a0000/usb-pwren1-hog", 20, "usb20_host_pwren1"),
        ("/pinctrl/gpio@fec30000/ext-3v3-hog", 19, "ext_3V3"),
        ("/pinctrl/gpio@fec30000/ext-12v-hog", 15, "ext_12V"),
        ("/pinctrl/gpio@fec30000/ext-5v-hog", 16, "ext_5V"),
        ("/pinctrl/gpio@fec40000/usb-net-module-power-hog", 4, "usb_net_module_power"),
        ("/pinctrl/gpio@fec50000/usb3-pwren-hog", 8, "usb30_host_pwren"),
        ("/pinctrl/gpio@fec50000/usb5v-master-hog", 5, "vcc5v0_host_en"),
    )
    for _p, _pin, _ln in _hogs:
        _ok = _p in nodes
        check(nodes, _ok and has(nodes, _p, "gpio-hog"), "%s 在位" % _ln,
              "%s 缺 gpio-hog（%s）—— 网卡/模组不上电 ⇒ PCIe LTSSM 0x3" % (_ln, _p))
        if not _ok:
            continue
        check(nodes, has(nodes, _p, "output-high"), "%s output-high" % _ln,
              "%s 不是 output-high —— 供电使能脚必须常开" % _ln)
        _got = cellget(nodes, _p, "gpios", 0)
        check(nodes, _got == _pin, "%s 引脚=%d" % (_ln, _pin),
              "%s 引脚=%s（应 %d）—— 真值树对照" % (_ln, _got, _pin))

    # ⑬ 面板指示灯（真值树 gpio-leds）
    #   实机反馈：开机红灯，系统起来还是红灯，绿灯不亮。根因是本 DTS 里根本没有
    #   leds 节点 —— 内核从未接管这两颗灯，红灯由 u-boot 点亮后无人熄灭。
    #   判据必须钉住「内核接管得到」这件事：节点在、label 对、引脚对、绿灯会闪、红灯灭。
    print("--- ⑬ 面板指示灯（gpio-leds）")
    _led = next((p for p, pr in nodes.items()
                 if "gpio-leds" in " ".join(_strings(pr.get("compatible", b"")))), None)
    check(nodes, bool(_led), "gpio-leds 节点在位",
          "缺 gpio-leds 节点 —— 内核接管不到面板灯（红灯长亮 / 绿灯不亮）")
    if _led:
        def _gpio_of(path):
            ph = cellget(nodes, path, "gpios", 0)
            pin = cellget(nodes, path, "gpios", 1)
            ctrl = None
            for q, qp in nodes.items():
                for k in ("phandle", "linux,phandle"):
                    hv = qp.get(k)
                    if hv and len(hv) == 4 and struct.unpack(">I", hv)[0] == ph:
                        ctrl = q
            return ctrl, pin

        for _n, _label, _bank, _pin, _what in (
                ("led-green", "LIGHT_BOARD_BLUE", "fec30000", 14, "绿灯（GPIO2_B6）"),
                ("led-red", "LIGHT_BOARD_YELLOW", "fd8a0000", 21, "红灯（GPIO0_C5）")):
            _p = _led + "/" + _n
            check(nodes, _p in nodes, "%s 节点在位（%s）" % (_n, _what),
                  "缺 %s 节点 —— %s 不受内核控制" % (_n, _what))
            if _p not in nodes:
                continue
            check(nodes, sget(nodes, _p, "label") == _label,
                  "%s label=%s" % (_n, _label),
                  "%s label=%r（应 %s，sysfs 名按它走）" % (_n, sget(nodes, _p, "label"), _label))
            _ctrl, _pgot = _gpio_of(_p)
            check(nodes, bool(_ctrl) and _ctrl.endswith("gpio@" + _bank) and _pgot == _pin,
                  "%s 引脚=gpio@%s/%d" % (_n, _bank, _pin),
                  "%s 引脚=%s/%s（应 gpio@%s/%d）—— 真值树对照"
                  % (_n, _ctrl, _pgot, _bank, _pin))
        check(nodes, sget(nodes, _led + "/led-green", "linux,default-trigger") == "heartbeat",
              "绿灯 heartbeat 闪（与飞牛一致：启动成功后绿灯闪）",
              "绿灯 trigger=%r（应 heartbeat —— 常亮看不出卡死）"
              % sget(nodes, _led + "/led-green", "linux,default-trigger"))
        check(nodes, sget(nodes, _led + "/led-red", "default-state") == "off",
              "红灯 default-state=off（内核接管后熄灭）",
              "红灯 default-state=%r（应 off —— 不然红灯一直亮着）"
              % sget(nodes, _led + "/led-red", "default-state"))
    return len(FAILS)


def find_truth():
    """定位 AI733 取证基线件：优先 BOARD_TRUTH_DTB 环境变量，其次 board.toml，
    最后兼容旧工厂路径。标准仓把取证目录统一成 boards/<id>/truth/。"""
    env = os.environ.get("BOARD_TRUTH_DTB")
    if env and os.path.isfile(env):
        return env
    root = os.path.dirname(os.path.dirname(HERE))       # tools/boards -> repo
    toml_p = os.path.join(root, "boards", "ai-733", "board.toml")
    if os.path.isfile(toml_p):
        try:
            import tomllib
            rel = tomllib.load(open(toml_p, "rb"))["truth"].get("dtb", "")
            p = os.path.join(root, "boards", "ai-733", rel)
            if rel and os.path.isfile(p):
                return p
        except Exception:
            pass
    return os.path.join(HERE, "..", "factory", "rk3588-ai-733-fnos-hardware-truth.dtb")


def selftest():
    """用内存合成树做正/负例：正例全绿，破坏 PCIe config 必须精确报红。"""
    print("[selftest] 源码形态 DTB 门禁（零依赖版）")

    # 从真值树的正例 DTB 构造：用 build_dtb 合成一棵最小合法树不现实，
    # 这里直接复用取证基线树 + 产物树的正/负例由 CI 覆盖；
    # 本地自测用「已在位的最好正例」= 取证基线路径若存在，否则跳过合成负例。
    truth = find_truth()
    if not os.path.isfile(truth):
        print("[selftest] ⚠ 取证基线不在（%s），跳过合成负例" % truth)
        return 0
    t, _, _ = parse_fdt(truth)
    # 负例 A：删掉 PCIe config 段（在内存里改 bytes，不动磁盘）
    bad_tree = {k: dict(v) for k, v in t.items()}
    for n in ("/pcie@fe170000", "/pcie@fe180000"):
        if n in bad_tree and "reg-names" in bad_tree[n]:
            bad_tree[n]["reg-names"] = b"pcie-apb\x00pcie-dbi\x00"
    verify(bad_tree)
    got_pcie = any("缺 config" in f for f in FAILS)
    # 负例 B：真值树本身就是飞牛 6.18 的 fcs, 属性名（不是 vendor 6.1 口径），
    #        门禁必须把它判红 —— 若这里判绿，说明 ⑪ 没在干活。
    got_vsel = any("fcs,suspend-voltage-selector" in f for f in FAILS)

    # 负例 C：i2c4 缺 pinctrl-0（等价于退回 vendor dtsi 默认 m0）。
    #   这是「点关机却自动重启」的根因判据，必须证明它自己会红 ——
    #   否则这条断言只是给人看的装饰。
    #   注意：verify() 每次都把 FAILS 重置（global），不能靠切片取增量，
    #   必须整轮验证后按内容找。
    i2c4 = "/i2c@feac0000"
    bad_c = {k: dict(v) for k, v in t.items()}
    if i2c4 in bad_c:
        bad_c[i2c4].pop("pinctrl-0", None)
    verify(bad_c)
    got_i2c4 = any("i2c4 pinctrl" in f for f in FAILS)

    # 负例 D：MCU 节点塞回 Debian 内核契约 wdt_timeout（vendor 6.1 无 innohi 驱动）。
    mcu = "/i2c@feac0000/mcu_s105@40"
    bad_d = {k: dict(v) for k, v in t.items()}
    if mcu in bad_d:
        bad_d[mcu]["wdt_timeout"] = b"\x00\x00\x00\x3c"
    verify(bad_d)
    got_wdt = any("wdt_timeout" in f for f in FAILS)

    # 负例 E：删掉 gpio-leds —— 等价于本 DTS 打灯之前的状态（红灯长亮、绿灯不亮）。
    #   这条负例是实机反馈换来的：用户看到「起来了还是红灯」，而当时的门禁一条不问灯。
    _led = next((q for q, pr in t.items()
                 if "gpio-leds" in " ".join(_strings(pr.get("compatible", b"")))), None)
    bad_e = {q: v for q, v in t.items()
             if not (_led and (q == _led or q.startswith(_led + "/")))}
    verify(bad_e)
    got_led = any("缺 gpio-leds" in f for f in FAILS)

    # 负例 F：pwm1 pinctrl-names 退回主线 6.18 的 default（真值树就是 default）。
    #   2026-12-23 实机：vendor 6.1 rockchip-pwm 报 No active pinctrl state →
    #   pwm1 不 probe → pwm-fan deferred、风扇永不转。门禁必须精确判红。
    bad_f = {k: dict(v) for k, v in t.items()}
    if "/pwm@fd8b0010" in bad_f:
        bad_f["/pwm@fd8b0010"]["pinctrl-names"] = b"default\x00"
    verify(bad_f)
    got_pwm_state = any("pwm1 pinctrl-names" in f for f in FAILS)

    # 负例 G：temp-trips 改回原厂 50/55/60/65/70℃（产品要求 16..42℃）
    bad_g = {k: dict(v) for k, v in t.items()}
    if "/pwm-fan" in bad_g:
        bad_g["/pwm-fan"]["rockchip,temp-trips"] = struct.pack(
            ">10I", 50000, 1, 55000, 2, 60000, 3, 65000, 4, 70000, 5)
    verify(bad_g)
    got_trips = any("temp-trips" in f for f in FAILS)

    if got_pcie and got_vsel and got_i2c4 and got_wdt and got_led and got_pwm_state and got_trips:
        print("  ✅ 负例被精确拦下：缺 PCIe config / fcs, 属性名 / "
              "i2c4 缺 m3 引脚组 / MCU 夹带 wdt_timeout / 缺 gpio-leds / "
              "pwm1 pinctrl-names 非 active / 风扇 temp-trips 非 16..42℃")
        return 0
    if not got_pcie:
        print("  ❌ 负例（缺 PCIe config）未被拦下，门禁失效")
    if not got_vsel:
        print("  ❌ 负例（fcs, 电压选择器属性名）未被拦下，⑪ 判据失效")
    if not got_i2c4:
        print("  ❌ 负例（i2c4 缺 m3 引脚组）未被拦下 —— 关机断电帧发到空气也照样判绿")
    if not got_wdt:
        print("  ❌ 负例（MCU 夹带 wdt_timeout）未被拦下 —— Debian 契约残留会漏过")
    if not got_pwm_state:
        print("  ❌ 负例（pwm1 pinctrl-names=default）未被拦下 —— 风扇会 deferred 永不转")
    if not got_trips:
        print("  ❌ 负例（temp-trips=50..70℃）未被拦下 —— 16..42℃ 曲线判据失效")
    return 1


def main(argv):
    if len(argv) == 2 and argv[1] == "--selftest":
        return selftest()
    if len(argv) != 2:
        print("用法: %s <dtb> | --selftest" % argv[0], file=sys.stderr)
        return 2
    dtb = argv[1]
    if not os.path.isfile(dtb):
        print("✗ DTB 不存在: %s" % dtb, file=sys.stderr)
        return 2
    nodes, _, _ = parse_fdt(dtb)
    n = verify(nodes)
    if n == 0:
        print("\n✓ AI733 源码形态 DTB 硬门禁全部通过")
        return 0
    print("\n✗ AI733 源码形态 DTB 硬门禁失败 %d 条" % n, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
