#!/bin/bash
# The live side in Blood on an audio server of its own: no devices, no other program's ports, and a socket in a scratch
# folder, so the desktop's server and the rig never see it. bash blood/audio/check.sh AUDIO SCRATCH
set -eu
audio=$(realpath "$1") dir=$(mktemp -d "$2/audio.XXXXXX")
if pgrep -ax 'rigd|qtractor' | grep -q ' run \|qtractor'; then echo "the rig is live"; exit 1; fi
export PIPEWIRE_RUNTIME_DIR=$dir XDG_RUNTIME_DIR=$dir PIPEWIRE_CONFIG_DIR=$dir HOME=$dir
unset PIPEWIRE_REMOTE PIPEWIRE_CORE DBUS_SESSION_BUS_ADDRESS PULSE_SERVER
touch "$dir/private-to-this-test"
cat >"$dir/private.conf" <<'CONF'
context.properties = { core.daemon = true core.name = pipewire-0 support.dbus = false
  default.clock.rate = 48000 default.clock.quantum = 512 default.clock.min-quantum = 64 default.clock.max-quantum = 8192 }
context.spa-libs = { support.* = support/libspa-support }
context.modules = [
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-metadata }
  { name = libpipewire-module-spa-node-factory }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-access }
  { name = libpipewire-module-link-factory }
]
context.objects = [
  { factory = metadata args = { metadata.name = default } }
  { factory = spa-node-factory args = { factory.name = support.node.driver node.name = Clock node.group = pipewire.dummy priority.driver = 20000 } }
]
CONF
cat >"$dir/jack.conf" <<'CONF'
context.properties = { support.dbus = false }
context.spa-libs = { support.* = support/libspa-support }
context.modules = [
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-metadata }
]
CONF
pipewire -c private.conf 2>"$dir/server.log" & server=$!
trap 'kill $server 2>/dev/null || true' EXIT
for _ in $(seq 50); do [ -S "$dir/pipewire-0" ] && break; sleep 0.1; done
[ -S "$dir/pipewire-0" ] || { cat "$dir/server.log"; exit 1; }
timeout 30 "$audio" live "$dir" >"$dir/out" 2>&1 & client=$!
for _ in $(seq 200); do grep -q '^waiting\|^audio:' "$dir/out" && break; sleep 0.1; done
kill $server
code=0; wait $client || code=$?
cat "$dir/out"
exit $code
