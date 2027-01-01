#!/bin/bash
# What an Arch Linux container needs to start the AppImage on a pretend display: things any desktop has already.
set -euo pipefail
pacman -Syu --noconfirm --needed \
  xorg-server-xvfb xorg-xauth mesa libglvnd fontconfig freetype2 ttf-dejavu \
  nss libxkbcommon libxkbcommon-x11 xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms \
  xcb-util-renderutil libxcomposite libxdamage libxrandr libxtst libxkbfile alsa-lib dbus \
  wayland libdrm which
