"""A headless Carla host for the bench: the three TONE3000 states as VST3, in one client (mode 0) or one
client per plugin (mode 1). Runs until the stop file appears."""
import base64, os, sys, time
sys.path.insert(0, "/usr/share/carla")
from carla_backend import *  # noqa

mode, out, stop = int(sys.argv[1]), sys.argv[2], sys.argv[3]
host = CarlaHostDLL("/usr/lib/carla/libcarla_standalone2.so", False)
host.set_engine_option(ENGINE_OPTION_PROCESS_MODE, mode, "")
host.set_engine_option(ENGINE_OPTION_PREFER_PLUGIN_BRIDGES, 0, "")
host.set_engine_option(ENGINE_OPTION_PATH_BINARIES, 0, "/usr/lib/carla")
host.set_engine_option(ENGINE_OPTION_PATH_RESOURCES, 0, "/usr/share/carla/resources")
if not host.engine_init("JACK", "carla-bench"):
    sys.exit("engine_init: " + host.get_last_error())
for i, scene in enumerate(("heavy", "clean", "harmony")):
    if not host.add_plugin(BINARY_NATIVE, PLUGIN_VST3, os.path.expanduser("~/.vst3/TONE3000.vst3"), f"T3K-{scene}",
                           "TONE3000", -685797068, None, 0x009):
        sys.exit(f"add_plugin {scene}: " + host.get_last_error())
    want = open(f"{out}/{scene}.chunk.b64").read()
    host.set_chunk_data(i, want)
    for _ in range(50):
        host.engine_idle(); time.sleep(0.02)
    got = base64.b64decode(host.get_chunk_data(i) or "")
    print(scene, "set", len(base64.b64decode(want)), "bytes, plugin returns", len(got), "bytes,",
          "error:", host.get_last_error() or "none", flush=True)
print("plugins:", host.get_current_plugin_count(), flush=True)
while not os.path.exists(stop):
    host.engine_idle(); time.sleep(0.05)
host.engine_close()
print("closed", flush=True)
