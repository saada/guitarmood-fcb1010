#!/bin/bash
# `host blood`'s rule with the two real programs: bash fallback.sh SCRATCH (as box.sh wants it, plus t/di.f32). The
# starts of one config folder, one after another, through rig-host/blood-host.sh: asked to stop -> Blood again; a cycle that
# never ends -> its watchdog ends it, and the Rust rigd plays the next one; a config it can't use -> the same.
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd) bad=0
cat >"$s/t/start" <<'SH'
#!/bin/sh
[ ! -f /t/kept ] || cp /t/kept "$(dirname "$2")/blood-rigd-in-use"
[ -z "${BROKEN-}" ] || echo '{' >"$2"
exec /repo/rig-host/blood-host.sh /blood /rust "$2"
SH
chmod +x "$s/t/start"
clang -O2 -shared -fPIC -o "$s/t/stall.so" "$here/stall.c" -ldl
go() { # WHAT WANTED(blood|rust) KEPT(yes|no) ENV...
    local what=$1 want=$2 kept=$3 out="$s/t/fall" who=blood note=no; shift 3
    timeout 60 bash "$here/box.sh" "$s" env FREEWHEEL=2 PACE=2 FRAMES=1024 RIGD_MAX_FRAMES=1024 SETTLE=3 "$@" \
        bash /repo/blood/rigd/check/live.sh /t/start /t/rig/clean.json /t/di.f32 /t/fall 60 >/dev/null 2>&1 || true
    ! grep -q 'the Rust rigd plays' "$out/err" || who=rust
    rm -f "$s/t/kept"
    if [ -f "$out/rigd/blood-rigd-in-use" ]; then note=yes; cp "$out/rigd/blood-rigd-in-use" "$s/t/kept"; fi
    local ok=ok; [ "$who $note" = "$want $kept" ] || { ok=WRONG; bad=1; }
    echo "$ok: $what: $who played (exit $(cat "$out/code" 2>/dev/null || echo '-')), note left: $note"
}
rm -f "$s/t/kept"
go "first start" blood no
go "after a clean stop" blood no
go "a cycle that never ends" blood yes PRELOAD=/t/stall.so STALL=spin STALL_FROM=300
go "the start after it" rust yes
rm -f "$s/t/kept" # what \`host blood\` does
go "chosen again" blood no
go "a config it can't read" blood yes BROKEN=1
go "the start after that" rust yes
exit $bad
