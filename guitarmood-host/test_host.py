"""The host against the made-up bridge: slots, signals, state, timers, jobs, and leaving while a job still pushes.

    python3 guitarmood-host/test_host.py HOST LIB.so
"""
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
host, lib = sys.argv[1:3]
QML = HERE.parent / "guitarmood/src/guitarmood/qml"
bad = 0


def run(what, *more, most, says="", warns=()):
    global bad
    t = time.monotonic()
    r = subprocess.run([host, lib, str(QML), (HERE / "HostTest.qml").as_uri() if "--eval" not in more else "UiText.qml",
                        "--only", "fake", "--test", "--with", f"other={HERE / 'OtherTest.qml'}", *more],
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_FORCE_STDERR_LOGGING": "1", "QT_LOGGING_RULES": "qml.debug=true"}, capture_output=True, text=True, timeout=20)
    took, said = time.monotonic() - t, r.stdout + r.stderr
    extra = [x for x in r.stderr.splitlines() if x and not x.startswith("qml: ") and not any(w in x for w in warns)]
    ok = r.returncode == 0 and took < most and says in said and not extra
    bad += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {what}: exit {r.returncode}, {took:.2f} s" + ("" if ok else "\n" + said[-1500:]))


run("the promises", most=6, says=" checks, 0 wrong", warns=("fake.trapHere: the library trapped", "blood", "trap"))
for k in range(20):
    run(f"leaving under two floods and a slow job, {k + 1}", "--eval", "fake.flood(); fake.flood(); fake.count(1000, 500); Qt.callLater(Qt.exit, 0)", most=1.9)
run("leaving after 0.4 s of a flood", "--eval", "fake.count(100000, 1); fake.timed(1); fake.flood(); 0", "--with", f"bye={HERE / 'ByeTest.qml'}", most=2.4)
run("leaving a job that won't listen", "--eval", "fake.deaf(30); Qt.callLater(Qt.exit, 0)", most=3.5, says="a job didn't stop", warns=("a job didn't stop",))
sys.exit(1 if bad else 0)
