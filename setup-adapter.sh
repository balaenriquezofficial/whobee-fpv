#!/bin/bash
# One-time setup so Whobee FPV can use an RTL8812BU adapter (TP-Link Archer T4U v3, T3U, T3U Plus, Comfast):
#  1. keep SteamOS's own Wi-Fi driver (rtw88_8822bu) off it, so the adapter is free for the video receiver
#  2. let your user open it without sudo
# Run with: sudo ./setup-adapter.sh      Undo with: sudo ./setup-adapter.sh --undo
set -e
if [ "$(id -u)" != 0 ]; then echo "Run it with sudo:  sudo $0"; exit 1; fi
RULES=/etc/udev/rules.d/70-whobee-fpv.rules
BLACK=/etc/modprobe.d/whobee-fpv.conf
if [ "$1" = "--undo" ]; then
  rm -f "$RULES" "$BLACK"; udevadm control --reload-rules; udevadm trigger
  echo "Removed. Unplug and replug the adapter (it works as a normal Wi-Fi card again)."; exit 0
fi
cat > "$RULES" <<'R'
# Whobee FPV: RTL8812BU adapters, usable by the logged-in user
SUBSYSTEM=="usb", ATTR{idVendor}=="2357", ATTR{idProduct}=="0115", MODE="0660", TAG+="uaccess"
SUBSYSTEM=="usb", ATTR{idVendor}=="2357", ATTR{idProduct}=="012d", MODE="0660", TAG+="uaccess"
SUBSYSTEM=="usb", ATTR{idVendor}=="2357", ATTR{idProduct}=="0138", MODE="0660", TAG+="uaccess"
SUBSYSTEM=="usb", ATTR{idVendor}=="0bda", ATTR{idProduct}=="b812", MODE="0660", TAG+="uaccess"
R
echo "blacklist rtw88_8822bu" > "$BLACK"
modprobe -r rtw88_8822bu 2>/dev/null || true
udevadm control --reload-rules
udevadm trigger --subsystem-match=usb
echo "Done. Unplug the adapter and plug it back in (a USB 3 port), then open Whobee FPV."
