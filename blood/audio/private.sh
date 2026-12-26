# Sourced with `dir`, a new empty folder: starts an audio server of its own there, process id in `server`. No devices and no
# other program's ports, and its socket is in `dir`, so the desktop's server and the rig never see it. The caller stops it.
# (With FREEWHEEL set there's a second one, for clients in the group pipewire.freewheel: it waits for them however long they take.)
# (With REALTIME set, its thread and its clients' play at the rig's own priority: only on a quiet machine, with no rig up.)
# Its clock is an output that plays to nowhere: like a sound card it waits for its players, so a late one is an xrun (late.c).
[ -n "${IN_BOX-}" ] || "$(dirname "${BASH_SOURCE[0]}")/../quiet-check" "The audio check" || exit 1 # a box asks before it closes
export PIPEWIRE_RUNTIME_DIR=$dir XDG_RUNTIME_DIR=$dir PIPEWIRE_CONFIG_DIR=$dir HOME=$dir
unset PIPEWIRE_REMOTE PIPEWIRE_CORE DBUS_SESSION_BUS_ADDRESS PULSE_SERVER
clang -O2 -shared -fPIC -Wall -I/usr/include/spa-0.2 -o "$dir/libspa-late.so" "$(dirname "${BASH_SOURCE[0]}")/late.c"
touch "$dir/private-to-this-test"
rt="${REALTIME:+{ name = libpipewire-module-rt args = { nice.level = 0 rt.prio = 83 rtportal.enabled = false rtkit.enabled = false \} flags = [ ifexists ] \}}"
cat >"$dir/private.conf" <<CONF
context.properties = { core.daemon = true core.name = pipewire-0 support.dbus = false
  default.clock.rate = 48000 default.clock.quantum = 512 default.clock.min-quantum = 64 default.clock.max-quantum = 8192 }
context.spa-libs = { late.* = libspa-late support.* = support/libspa-support audio.convert.* = audioconvert/libspa-audioconvert audio.adapt = audioconvert/libspa-audioconvert }
context.modules = [
  $rt
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-metadata }
  { name = libpipewire-module-adapter }
  { name = libpipewire-module-spa-node-factory }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-access }
  { name = libpipewire-module-link-factory }
  { name = libpipewire-module-profiler }
]
context.objects = [
  { factory = metadata args = { metadata.name = default } }
  { factory = adapter args = { factory.name = late.sink node.name = Nowhere media.class = Audio/Sink node.group = pipewire.dummy
      audio.position = [ FL FR ] audio.rate = 48000 priority.driver = 20000 adapter.auto-port-config = { mode = dsp monitor = false position = preserve } } }
  ${FREEWHEEL:+{ factory = spa-node-factory args = { factory.name = support.node.driver node.name = Freewheel node.group = pipewire.freewheel node.freewheel = true freewheel.wait = ${FREEWHEEL} priority.driver = 30000 \} \}}
]
CONF
cat >"$dir/client.conf" <<CONF
context.properties = { support.dbus = false }
context.spa-libs = { support.* = support/libspa-support }
context.modules = [
  $rt
  { name = libpipewire-module-protocol-native }
  { name = libpipewire-module-client-node }
  { name = libpipewire-module-metadata }
  { name = libpipewire-module-profiler }
]
CONF
cp "$dir/client.conf" "$dir/jack.conf"
# pw-record and pw-play are streams, which convert: the players that use jack.conf don't have this
sed -i 's|^context.spa-libs = {|& audio.convert.* = audioconvert/libspa-audioconvert audio.adapt = audioconvert/libspa-audioconvert|; s|^context.modules = \[|&\n  { name = libpipewire-module-adapter }|' "$dir/client.conf"
echo 'stream.properties = { adapter.auto-port-config = { mode = dsp monitor = false position = preserve } }' >>"$dir/client.conf" # a session manager's work, and there's none
SPA_PLUGIN_DIR=/usr/lib/spa-0.2:$dir pipewire -c private.conf 2>"$dir/server.log" & server=$!
for _ in $(seq 50); do [ -S "$dir/pipewire-0" ] && break; sleep 0.1; done
[ -S "$dir/pipewire-0" ] || { cat "$dir/server.log"; exit 1; }
