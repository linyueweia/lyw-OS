#!/bin/sh
# AIoT-3588IED: GMAC1 (eth0) and YT6801 PCIe NIC (eth1) have no mainline-readable
# factory MAC (vendor reads it from the SMDT MCU; mainline gives a random MAC each
# boot -> fnOS sees a new NIC identity every boot / DHCP IP drifts).
# Derive a stable locally-administered MAC (02:) from SoC serial-number + device path.
# Path-based: stable even if eth0/eth1 enumerate in a different order.
IP_BIN=/usr/sbin/ip
SHA_BIN=/usr/bin/sha256sum
TR_BIN=/usr/bin/tr
CUT_BIN=/usr/bin/cut
CAT_BIN=/bin/cat
LS_BIN=/bin/ls
TYPE_BIN=/bin/cat

fix_one() {
    if_="$1"
    [ -n "$if_" ] || return 0
    dev="$(${LS_BIN} -l /sys/class/net/$if_/device 2>/dev/null | sed 's#.*/##')"
    [ -n "$dev" ] || return 0
    ser="$(${TR_BIN} -d '\0' < /proc/device-tree/serial-number 2>/dev/null)"
    [ -n "$ser" ] || ser="aiot-3588ied"
    h="$(printf '%s|%s' "$ser" "$dev" | ${SHA_BIN} | ${CUT_BIN} -c1-12)"
    mac="02:$(echo "$h" | ${CUT_BIN} -c1-2):$(echo "$h" | ${CUT_BIN} -c3-4):$(echo "$h" | ${CUT_BIN} -c5-6):$(echo "$h" | ${CUT_BIN} -c7-8):$(echo "$h" | ${CUT_BIN} -c9-10)"
    cur="$(${CAT_BIN} /sys/class/net/$if_/address 2>/dev/null)"
    [ "$cur" = "$mac" ] && return 0
    was_up=0
    ${IP_BIN} link show "$if_" 2>/dev/null | head -1 | grep -q "UP" && was_up=1
    ${IP_BIN} link set dev "$if_" down 2>/dev/null || true
    ${IP_BIN} link set dev "$if_" address "$mac" 2>/dev/null || true
    [ "$was_up" = "1" ] && ${IP_BIN} link set dev "$if_" up 2>/dev/null || true
    return 0
}

if [ -n "$1" ]; then
    fix_one "$1"
else
    for n in /sys/class/net/*; do
        if_="$(basename "$n")"
        [ "$if_" = "lo" ] && continue
        [ -e "/sys/class/net/$if_/device" ] || continue
        # ARPHRD_ETHER = 1: only wired NICs; leave WiFi (wlan0) to its own MAC
        [ "$(${TYPE_BIN} "/sys/class/net/$if_/type" 2>/dev/null)" = "1" ] || continue
        fix_one "$if_"
    done
fi
exit 0
