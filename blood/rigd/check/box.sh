#!/bin/bash
# Runs a command where a rigd finds an empty home, no network, no devices and no server but the one it starts: box.sh SCRATCH
# COMMAND... SCRATCH holds blood (rigd), guitar (guitar.c, built) and t/, which is /t inside, with home/ and
# what host/plugin/golden/tone3000/rig.py made (commit 137b513 has it). As that box.sh, and with the ALSA sequencer, which the whole machine shares:
# a config here needs a `seq_client` of its own, never `rigd`. RIGD_FX_LIB and RIGD_DSP_LIB may be in SCRATCH/libs.
set -eu
"$(dirname "$0")/../../quiet-check" "The live rigd check"
s=$(cd "$1" && pwd); shift
repo=$(cd "$(dirname "$0")/../../.." && pwd)
for d in ${RO-}; do set -- --ro-bind "$d" "$d" "$@"; done
exec nice -n 19 bwrap --ro-bind /usr /usr --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --proc /proc --dev /dev --ro-bind-try /sys/devices/cpu_atom /sys/devices/cpu_atom --dev-bind /dev/snd/seq /dev/snd/seq --dev-bind-try /dev/cpu_dma_latency /dev/cpu_dma_latency --ro-bind-try /sys/devices/cpu_core /sys/devices/cpu_core --ro-bind-try /sys/devices/system/cpu /sys/devices/system/cpu --tmpfs /tmp \
    --bind "$s/t" /t --ro-bind "$(readlink -f "$HOME/.clap/TONE3000.clap")" /t/T.clap \
    $(for f in "$s"/*; do [ -f "$f" ] && [ -x "$f" ] && echo "--ro-bind $f /${f##*/}"; done) --ro-bind "$repo" /repo \
    --ro-bind "$HOME/.cache/tone3000-rig" /cache --ro-bind "$HOME/.lv2/mod-spliceshifter.lv2" /lv2/mod-spliceshifter.lv2 \
    --unshare-all --die-with-parent --clearenv --setenv HOME /t/home --setenv PATH /usr/bin --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv IN_BOX 1 --setenv LV2_PATH /lv2:/usr/lib/lv2 "$@"
