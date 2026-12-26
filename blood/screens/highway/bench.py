"""python bench.py HIGHWAY DEMO.json FRAMES FROM STYLE: three timed runs, with their CPU time and memory. Refuses beside a live rig."""
import glob
import os
import re
import subprocess
import sys
import time

live = [x for x in subprocess.run(["pgrep", "-ax", "rigd|qtractor"], capture_output=True, text=True).stdout.splitlines() if " run " in x or "qtractor" in x]
if live:
    sys.exit("the rig is live: " + live[0])
exe, demo, frames, start, style = sys.argv[1:6]
for _ in range(3):
    load = os.getloadavg()[0]
    p = subprocess.Popen([exe, demo, "time", frames, start, style], stdout=subprocess.PIPE, text=True)
    gpu = {}
    while p.poll() is None:
        for f in glob.glob(f"/proc/{p.pid}/fdinfo/*"):
            try:
                text = open(f).read()
            except OSError:
                continue
            client = re.search(r"drm-client-id:\s*(\d+)", text)
            if client:
                kb = sum(int(n) * {"KiB": 1, "MiB": 1024}.get(u, 1 / 1024) for n, u in re.findall(r"drm-total-\w+:\s*(\d+) ?(\w*)", text))
                gpu[client[1]] = max(gpu.get(client[1], 0), kb)
        try:
            rss = max(locals().get("rss", 0), int(re.search(r"VmHWM:\s*(\d+)", open(f"/proc/{p.pid}/status").read())[1]))
            cpu = sum(map(int, open(f"/proc/{p.pid}/stat").read().rsplit(")", 1)[1].split()[11:13])) / os.sysconf("SC_CLK_TCK")
        except (OSError, TypeError):
            pass
        time.sleep(0.02)
    print(f"{p.stdout.read().strip()}; CPU {cpu:.2f} s in all, {rss // 1024} MB of memory, GPU {max(gpu.values(), default=0) / 1024:.0f} MB; load {load:.0f}")
