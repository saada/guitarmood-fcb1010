#!/bin/bash
# D98: a private headless Wayland compositor (sway, no outputs on screen, no input devices) for a "real
# window" run of GuitarMood: the wayland QPA, GPU rendering, frame callbacks at the headless output's 60 Hz.
# Nothing appears on the owner's desktop. Prints WAYLAND_DISPLAY; kill the printed pid when done.
#   eval $(./sway-headless.sh)   ->   SWAY_PID=... WAYLAND_DISPLAY=...
cfg=$(mktemp /tmp/d98-sway-XXXX.conf)
printf 'output HEADLESS-1 resolution 1920x1080@60Hz\ndefault_border none\n' > "$cfg"
before=$(ls "$XDG_RUNTIME_DIR" | grep -E '^wayland-[0-9]+$' | sort)
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=${WLR_RENDERER:-gles2} WAYLAND_DISPLAY= DISPLAY= \
  sway -c "$cfg" >/tmp/d98-sway.log 2>&1 &
pid=$!
for _ in $(seq 50); do
  sock=$(comm -13 <(echo "$before") <(ls "$XDG_RUNTIME_DIR" | grep -E '^wayland-[0-9]+$' | sort) | head -1)
  [ -n "$sock" ] && break
  sleep 0.1
done
echo "SWAY_PID=$pid WAYLAND_DISPLAY=$sock"
