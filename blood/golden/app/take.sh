#!/bin/bash
# A Take's sound recorded by Practice's Python and by `guitarmood take`, side by side on made-up audio, and everything that can go wrong with
# one: take.sh SCRATCH GUITARMOOD RIGD [lost|late|taps CONFIG_FOLDER]. SCRATCH is a new folder; GUITARMOOD has its -film beside it (blood/build-app).
# It all runs in a box without network, devices, the owner's home or their sound server: PipeWire is one of its own (audio/private.sh) and rigd's
# client on the ALSA sequencer has a name of its own. `late` counts the cycles that come late with three amps at 512, with and without a Take,
# and `taps` with the doctor's two taps on the sound, and with those and a Take;
# CONFIG_FOLDER is what host/plugin/golden/tone3000/rig.py made.
set -eu
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd)
"$here/../../quiet-check" "Recording made-up Takes"
s=$(realpath -m "$1") app=$(realpath "$2") rigd=$(realpath "$3") what=${4:-files}
mkdir "$s"; mkdir "$s/t" "$s/bin"; cp "$app" "$s/bin/guitarmood"; cp "$app-film" "$s/bin/guitarmood-film"; cp "$rigd" "$s/bin/rigd"
clang -O2 -o "$s/bin/guitar" "$repo/blood/rigd/check/guitar.c" -ljack -lasound -lpthread
more=()
lib=$(ldd "$app" | sed -n "s/.*libwgpu_native.so => \([^ ]*\) .*/\1/p") # the window's, which a program loads whatever it does
[ -z "$lib" ] || more=(--ro-bind "$(dirname "$lib")" "$(dirname "$lib")")
if [ "$what" = late ] || [ "$what" = taps ]; then
    read -r load _ </proc/loadavg
    [ "${load%.*}" -lt 3 ] || { echo "refused: the load is $load, not under 3"; exit 2; }
    more+=(--ro-bind "$(realpath "$5")" /t/rig --ro-bind "$(readlink -f "$HOME/.clap/TONE3000.clap")" /t/T.clap --ro-bind "$HOME/.cache/tone3000-rig" /cache
        --ro-bind "$HOME/.lv2/mod-spliceshifter.lv2" /lv2/mod-spliceshifter.lv2 --setenv LV2_PATH /lv2:/usr/lib/lv2 --setenv REALTIME 1 --ro-bind-try /sys/devices/cpu_atom /sys/devices/cpu_atom)
fi
exec timeout "${LIMIT:-400}" nice -n 19 bwrap --ro-bind /usr /usr --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --proc /proc --dev /dev --dev-bind /dev/snd/seq /dev/snd/seq --tmpfs /tmp \
    --bind "$s/t" /t --ro-bind "$s/bin" /t/bin --size 2700000000 --tmpfs /t/home --ro-bind "$repo" /repo \
    --unshare-all --die-with-parent --clearenv --setenv HOME /t/home --setenv PATH /usr/bin --setenv PYTHONDONTWRITEBYTECODE 1 --setenv IN_BOX 1 "${more[@]}" \
    bash -c 'dir=$(mktemp -d /tmp/take.XXXXXX); . /repo/blood/audio/private.sh; export HOME=/t/home PIPEWIRE_QUANTUM=512/48000 PIPEWIRE_LATENCY=512/48000; exec python3 /repo/blood/golden/app/take.py '"$what"
