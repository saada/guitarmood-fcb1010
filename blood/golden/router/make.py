"""Write the router's golden data (FORMAT.md) from fcb_router.py.

  python blood/golden/router/make.py                       layouts, funcs, trace and answers, here
  python blood/golden/router/make.py replay TRACE OUT      answers for another trace (experiments/lang_bench/data/router.trace)
"""

import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
import fcb_router as fr  # noqa: E402

GAMES = {1: "game-one", 3: "game-three"}


def make_layouts():
    out = subprocess.run([sys.executable, str(REPO / "rig.py"), "layout"], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    data["exp_a"] = "wah"  # whichever guitar is active here
    (HERE / "layout.json").write_text(json.dumps(data) + "\n")
    data["exp_a"] = "whammy"
    data["whammy"] = {pc: [-24.0, -12.0, -7.5][int(pc) % 3] for pc in data["whammy"] if int(pc) % 7}
    data["layout"] = [e for i, e in enumerate(data["layout"]) if i % 9 != 4]
    (HERE / "alt.json").write_text(json.dumps(data) + "\n")


def load(name):
    d = json.loads((HERE / f"{name}.json").read_text())
    table = fr.Table({(b, s): [tuple(e) for e in ev] for b, s, ev in d["layout"]},
                     {(pc, s): [tuple(e) for e in ev] for pc, s, ev in d.get("song_toggles", [])}, d.get("fx"))
    return table, {int(k): v for k, v in d["whammy"].items()}, d["exp_a"]


def word(x):
    return "-" if x is None else str(int(x)) if isinstance(x, bool) else str(x)


def funcs():
    rows = []
    for raw in range(128):
        rows += [("volume_cc", raw, fr.volume_cc(raw)), ("volume_db", raw, fr.volume_db(raw)), ("volume_travel", raw, fr.volume_travel(raw)),
                 ("taper_db", raw, fr.volume_taper_db(raw / 127))]
    for v in range(0, 16384, 41):
        rows.append(("volume14_db", v, fr.volume14_db(v)))
    for k in range(0, 1200):
        rows.append(("volume14_for_db", -k / 10, fr.volume14_for_db(-k / 10)))
    msgs = [("pc", 15, v) for v in range(128)] + [("cc", 15, c, v) for c in range(98, 110) for v in range(0, 14)] + [("pc", 0, 3), ("cc", 14, 102, 1)]
    for m in msgs:
        a = fr.decode(m)
        rows.append(("decode", " ".join(map(str, m)), "-" if a is None else "%d,%d" % a))
    for b in range(10):
        for s in range(1, 11):
            rows.append(("address", f"{b},{s}", " ".join(map(str, fr.address(b, s)))))
    for line in ["", " 20:0   Program change         15, program 42", " 20:0   Control change          0, controller 7, value 99",
                 " 20:0   Note on                 0, note 60, velocity 90", "Program change", "Control change 1, 2", "Control change 1, 2, 3,",
                 " 24:0   Program change          0, program 5 extra", "Port subscribed 20:0 -> 128:0", "Program change 3"]:
        e = fr.parse_aseqdump(line)
        rows.append(("aseqdump", line, "-" if e is None else " ".join(map(str, e))))
    (HERE / "funcs.txt").write_text("".join(f"{n}\t{a}\t{word(r)}\n" for n, a, r in rows))


def make_trace(seed=129):
    rnd = random.Random(seed)
    t, lines = 1.0, []

    def add(op, *args):
        lines.append(" ".join([op, repr(t), *map(str, args)]))

    def press(bank, sw):
        add("E", *fr.address(bank, sw))

    def ticks(n, dt=0.004):
        nonlocal t
        for _ in range(n):
            t += dt
            add("T")

    def stir(n):
        """Everything mixed, at every pace."""
        nonlocal t
        bank = 0
        for _ in range(n):
            t += rnd.choice([0.0, 0.001, 0.004, 0.03, 0.3])
            r = rnd.random()
            if r < 0.12:
                bank = rnd.randrange(10)
            if r < 0.5:
                press(bank, rnd.randrange(1, 11))
            elif r < 0.6:
                press(bank, rnd.choice([6, 7, 8, 9, 10]))
                press(bank, rnd.choice([7, 7, 8]))  # at once
            elif r < 0.68:
                add("E", "cc", 0, 7, rnd.randrange(128))
            elif r < 0.74:
                add("E", "cc", 0, 27, rnd.randrange(128))
            elif r < 0.78:
                add("E", "cc", 15, rnd.randrange(128), rnd.randrange(128))
            elif r < 0.81:
                add("E", "pc", rnd.randrange(3), rnd.randrange(60))
            elif r < 0.85:
                add("E", "cc", rnd.choice([0, 1, 11]), rnd.choice([20, 22, 24, 26, 31, 40, 81, 110, 20]), rnd.choice([0, 63, 64, 127]))
            elif r < 0.87:
                add("G", rnd.randrange(2))
            elif r < 0.89:
                add("B", rnd.randrange(8))
            elif r < 0.91:
                add("P", f"pc:0:{rnd.randrange(40)},cc:0:81:{rnd.choice([0, 127])}")
            elif r < 0.95:
                pc = rnd.choice(["-", rnd.randrange(45)])
                add("S", pc, *rnd.choice([("-", "-"), (rnd.randrange(10), rnd.randrange(1, 11))]))
            elif r < 0.96:
                add("A")
            elif r < 0.965:
                add("R")
            else:
                ticks(rnd.randrange(1, 6))

    def sweep(cc, n, dt):
        """A pedal rocked, with ticks between its values."""
        nonlocal t
        raw = rnd.randrange(128)
        step = rnd.choice([-9, -4, -1, 1, 3, 8])
        for _ in range(n):
            raw += step
            if not 0 <= raw <= 127:
                raw, step = max(0, min(127, raw)), -step
            t += dt
            add("E", "cc", 0, cc, raw)
            ticks(rnd.randrange(0, 4))
        ticks(30)

    press(9, 1), press(9, 7), press(8, 8)  # before any preset
    for bank in range(10):  # every address, in order
        for sw in range(1, 11):
            t += 0.2
            press(bank, sw)
    stir(700)
    for k in range(4):
        sweep(7, 60, [0.004, 0.01, 0.05, 0.2][k])
    add("M", "whammy")
    for k in range(5):
        sweep(27, 60, [0.004, 0.01, 0.03, 0.1, 0.011][k])
        stir(120)
    add("L", "alt")
    add("M", "whammy")
    for k in range(4):
        sweep(27, 40, 0.01)
        press(rnd.randrange(8), rnd.randrange(1, 6))
        press(0, 6)
        ticks(20)
        sweep(7, 20, 0.01)
        stir(250)
    add("M", "wah")
    add("L", "layout")
    stir(900)
    (HERE / "trace.txt").write_text("\n".join(lines) + "\n")


def num(x):
    return None if x == "-" else int(x)


def replay(trace, out):
    layouts = {n: load(n) for n in ("layout", "alt")}
    tr = fr.Translator(*layouts["layout"])
    lines = []
    for line in Path(trace).read_text().splitlines():
        op, t, *a = line.split()
        t, addr, evs = float(t), None, []
        if op == "E":
            addr, evs = tr.translate((a[0], *map(int, a[1:])), t)
        elif op == "T":
            evs = tr.tick(t)
        elif op == "M":
            evs = tr.set_exp_a(a[0], t)
        elif op == "A" and tr.whammy.mode:
            evs = tr.whammy.toggle_arm(t) + [tr.whammy.status()]
        elif op == "R":
            evs = tr.whammy.rest() + [tr.whammy.status()]
        elif op == "G":
            tr.games = GAMES if a[0] == "1" else None
        elif op == "B":
            tr.preset_bank = int(a[0])
        elif op == "P":  # Router._housekeeping's "played"
            msgs = [(p.split(":")[0], *map(int, p.split(":")[1:])) for p in a[0].split(",")]
            tr.fx.follow(msgs)
            evs = tr._status_if(tr._follow(msgs, t))
        elif op == "S":  # Router._sound
            at = tr.sound_address({"pc": num(a[0]), "bank": num(a[1]), "switch": num(a[2])})
            if at is None or tr.plays(at):
                lines.append("none" if at is None else "playing")
                continue
            addr, evs = tr.translate(fr.address(*at), t)
        elif op == "L":
            tr.table, tr.ranges, _ = layouts[a[0]]
        lines.append(("-" if addr is None else "%d,%d" % addr) + "|" + ";".join(" ".join(map(word, e)) for e in evs))
    Path(out).write_text("\n".join(lines) + "\n")
    print(f"{len(lines)} actions -> {out}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["replay"]:
        replay(sys.argv[2], sys.argv[3])
    else:
        make_layouts(), funcs(), make_trace(), replay(HERE / "trace.txt", HERE / "want.txt")
