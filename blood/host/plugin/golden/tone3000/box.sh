#!/bin/sh
# Runs a command where TONE3000 finds an empty home, no network and no display, so nothing of the owner's is in reach but
# the cached captures, read only: box.sh SCRATCH COMMAND... SCRATCH holds blood (host.plugin.main, built), rust (golden/gen's
# rigd, built) and t/, which is /t inside, with its home/. In it, by turns:
#   /blood save /t/T.clap /t/state
#   PYTHON /t/rig.py                              the rig's config from that state and the repo's builders, in /t/rig
#   /rust render /t/rig/config.json heavy /t/di.wav /t/x-heavy.wav [MIDI...]        (and clean, harmony)
#   /blood section /t/rig/config.json /t/di.wav /t/x [MIDI...]
# then compare.py SCRATCH/t x x. PYTHON needs numpy and alsa-midi; name its folders in RO ("DIR DIR").
set -eu
s=$(cd "$1" && pwd); shift
repo=$(cd "$(dirname "$0")/../../../../.." && pwd)
for d in ${RO-}; do set -- --ro-bind "$d" "$d" "$@"; done
exec nice -n 19 bwrap --ro-bind /usr /usr --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --proc /proc --dev /dev --tmpfs /tmp \
    --bind "$s/t" /t --ro-bind "$(readlink -f "$HOME/.clap/TONE3000.clap")" /t/T.clap --ro-bind "$s/rust" /rust --ro-bind "$s/blood" /blood \
    --ro-bind "$repo" /repo --ro-bind "$HOME/.cache/tone3000-rig" /cache --ro-bind "$HOME/.lv2/mod-spliceshifter.lv2" /lv2/mod-spliceshifter.lv2 \
    --unshare-all --die-with-parent --clearenv --setenv HOME /t/home --setenv PATH /usr/bin --setenv PYTHONDONTWRITEBYTECODE 1 \
    ${GOLDEN_LIVE:+--setenv GOLDEN_LIVE 1} ${GOLDEN_SETTLE:+--setenv GOLDEN_SETTLE 1} --setenv LV2_PATH /lv2:/usr/lib/lv2 --setenv PYTHONPATH "${PYTHONPATH-}" "$@"
