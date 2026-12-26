"""Run by metronome.sh: the Rust metronome into the bus's left side, the Blood one into its right, and both in one take."""
import struct, subprocess, sys, time

import numpy as np

rust, blood, d = sys.argv[1:]
rng = np.random.default_rng(5)


def wav(path, x, rate=48000):
    b = x.astype("<f4").tobytes()
    open(path, "wb").write(b"RIFF" + struct.pack("<I4s4sIHHIIHH4sI", 36 + len(b), b"WAVE", b"fmt ", 16, 3, 1, rate, 4 * rate, 4, 32, b"data", len(b)) + b)


for name, n in (("a", 3000), ("b", 900), ("c", 20000), ("e", 5)):
    wav(f"{d}/{name}.wav", rng.uniform(-0.3, 0.3, n))
wav(f"{d}/slow.wav", np.zeros(9), 44100)
mmc = lambda c: subprocess.run(["aseqsend", "-p", "rigd-click-test:FCB", f"F0 7F 7F 06 {c:02X} F7"], check=True)  # noqa: E731
ports = {rust: ("in_l", "print_l"), blood: ("in_r", "print_r")}
err = {r: open(f"{d}/err{i}", "w+") for i, r in enumerate(ports)}
both = [subprocess.Popen([r, "metronome", *(f"rigd-bus:{p}" for p in to)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err[r], text=True) for r, to in ports.items()]
assert [p.stdout.readline() for p in both] == ["ready\n"] * 2


def say(*lines):
    for p in both:
        p.stdin.write("".join(f"{q}\n" for q in lines))
        p.stdin.flush()


mmc(6), mmc(2)
time.sleep(0.4)
now = time.monotonic
hit = lambda s, kind=0, gain=0.7: f"hit\t{now() + s!r}\t{kind}\t{gain!r}"  # noqa: E731
say(hit(0.05))  # no sound yet: kept, and too late once there is one
time.sleep(0.2)
say(f"sound\t{d}/a.wav\t{d}/b.wav")
time.sleep(0.2)
say(*(hit(0.1 + 0.037 * k, int(k % 4 == 0), 0.2 + 0.05 * k) for k in range(30)))  # they overlap
time.sleep(1.5)
say(*(hit(0.2, k % 3, 9.0 - k) for k in range(90)))  # more than there is room for, at once, some too loud, one kind unknown
time.sleep(0.5)
say(hit(0.3), "clear", hit(0.4), "clear me", "hit\tsoon\t0\t1", "hit\t1.0\t300\t1", f"sound\t{d}/slow.wav\t{d}/b.wav", "")
time.sleep(0.6)
say(f"sound\t{d}/c.wav\t{d}/e.wav", hit(0.1), hit(0.12, 1), hit(-0.02, 1))
time.sleep(0.2)
say(f"sound\t{d}/b.wav\t{d}/a.wav", hit(0.1), hit(-0.2, 1))  # while the long one rings
time.sleep(0.5)
say("quit")
codes = [p.wait(5) for p in both]
time.sleep(0.2)
mmc(1)
time.sleep(0.5)
said = []
for f in err.values():
    f.seek(0)
    said.append(f.read())
off = strikes = 0
for part in ("Rig_Print", "Record_Print"):
    b = open(f"{d}/rig-{part}-1.wav", "rb").read()
    x = np.frombuffer(b[68:], "<u4").reshape(-1, 2)
    off += int((x[:, 0] != x[:, 1]).sum())
    strikes += int((x[:, 0] != 0).sum())
    print(f"{part}: {len(x)} frames, {int((x[:, 0] != x[:, 1]).sum())} differ, {int((x[:, 0] != 0).sum())} with sound")
print(f"exit codes {codes}")
same = said[0] == said[1]
print(f"error lines: {said[0].count(chr(10))} and {said[1].count(chr(10))}, {'the same' if same else 'DIFFERENT'}")
for a, b in zip(*(q.splitlines() for q in said)):
    if a != b:
        print("  ", repr((a, b)).replace(d, "DIR"))
print("PASS" if not off and strikes and codes == [0, 0] and same else "FAIL")
sys.exit(bool(off or not strikes or codes != [0, 0] or not same))
