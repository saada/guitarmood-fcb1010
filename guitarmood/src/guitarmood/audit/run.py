"""The layout audit (D93): render the board and every panel offscreen at a matrix of window sizes, lint the
live item tree at each (audit/lint.py), and write findings, scores and a contact sheet per panel.

  uv run --project guitarmood guitarmood/tools/layout_audit.py                  every panel, every size
  uv run --project guitarmood guitarmood/tools/layout_audit.py history board    those panels
  ... --sizes 640x400,1920x540 --no-hidpi --out /tmp/audit --jobs 2

Out (default /tmp/guitarmood-audit): findings.csv (one row per finding), summary.csv (per panel x size:
hard, soft, info, score), scores.csv (per panel), contact/<panel>.png (every size on one sheet, hard
findings boxed red, soft orange), renders/<panel>@<W>x<H>.png/.json (the raw probe output).

One GuitarMood process per panel walks every size (resizing its window), plus one at QT_SCALE_FACTOR=2
for the HiDPI size, all display only (GUITARMOOD_NO_RIG=1) on audit/fixtures.py's data, at idle priority.
"""

import argparse
import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import lint

GM = Path(__file__).resolve().parents[3]  # the guitarmood project (pyproject.toml)
# The matrix: tiny tile, small laptop tile, half of 1080p side by side, 16:10 tile, laptop, half of 1080p
# stacked, 1440x900, full 1080p, 1440p; then 1080p logical on a 4K screen at scale 2 (HIDPI).
SIZES = [(640, 400), (800, 500), (960, 1080), (1024, 640), (1280, 800), (1920, 540), (1440, 900), (1920, 1080),
         (2560, 1440)]
HIDPI = [(1920, 1080)]
QUICK = [(640, 400), (960, 1080), (1920, 540), (1440, 900)]  # the pytest subset: small, tall, short-wide, mid
# The panels on the responsive primitives (qml/README-UI.md). tests/test_layout_audit.py renders each at
# QUICK and fails on any hard finding. The value lists components (as in a finding's `within`) inside the
# panel that aren't migrated yet, whose findings don't count until their owner moves them over.
# Migrating a panel: move it onto the primitives, add it here, run the test.
MIGRATED = {
    "board": [],  # the Pedalboard's internals too, since D96
    "history": [],
    "setlist": [],
    "notes": [],  # D96
    "notes-auto": [],  # D107: notes shows the real tab, this one the AUTO guess
    "vibe": [],
    "search": [],
    "search-query": [],
    "search-song": [],  # D100: a song hit with its tip
    "tuner": [],
    "fcb": [],
    "guitars": [],
    "phone": [],  # the phone card (RemoteCard.qml), over SHORTS
    # studio-section (D100): editing a saved Section, for its SOUND row. Its CUE and FIRST NOTE grips (2 s apart)
    # overlap on the whole-song waveform at 640x400: D95's Marker, found by this fixture and left to its owner
    "studio-section": ["Marker"],
    "studio": [], "pipeline": [], "progress": [], "getstarted": [], "drops": [], "cameras": [],  # D95
    # D94: practice and filming
    "shorts": [],
    "plan": [],
    "takes": [],
    "short": [],
    "short-confirm": [],
    "film": [],
    # D99: the board with the pedal in bank 9 (LEARN's practice stage and the foot strip), the PITCH SHIFT sheet
    "learn": [],
    "film-bank": [],  # D100: the pedal in bank 8 FILM, the foot strip's FILM jobs
    "pitch": [],
    "highway": [], "highway-results": [],  # D106: LEARN's note highway and its results card
    "doctor": [],  # DOCTOR (audit #11): one cause, one fix, the chain, what was checked
    "doctor-stop": [],  # the board under the doctor's stage banner
    "tone": [], "tone-page": [],  # D102: TONE words, as a sheet and as the TONE mode's page
    "done-finishing": [], "done-recap": [],  # D104: DONE FOR TODAY's queue and the session recap (SessionRecap.qml)
    # D105: the mode bar's pages (the panels above are pages of their modes now, or sheets over them)
    "learn-home": [],
    "setup": [],
    "board-chips": [],  # every health part warning: the bar, the light and the banner still fit
    # D111: the mini-games' page: the picker, each game's start card, a round and its end card
    "games": [], "games-card-hunt": [], "games-card-pocket": [], "games-card-shapes": [], "games-hunt": [], "games-pocket": [],
    "games-shapes": [], "games-end-hunt": [], "games-end-pocket": [], "games-end-shapes": [],
    "gig": [], "gig-run": [], "gig-end": [],  # D110: GIG's songs, a run, the end screen
}


def hard_findings(findings, panel):
    """The hard findings that fail a migrated panel (its not-yet-migrated components left out)."""
    skip = MIGRATED.get(panel, [])
    return [f for f in findings if f["panel"] == panel and f["severity"] == lint.HARD
            and not any(s in f.get("within", "").split("<") for s in skip)]
DEFAULT_OUT = Path("/tmp/guitarmood-audit")
DEFAULT_ROOT = Path("/tmp/guitarmood-audit-fixture")


def _env(base, extra):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GUITARMOOD_", "SHORTS_", "QT_", "TONE3000_"))}
    env.update(base)
    env.update(extra)
    env.update({"QT_QPA_PLATFORM": "offscreen", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                "NUMBA_NUM_THREADS": "1", "GUITARMOOD_NO_RIG": "1"})
    return env


def render(panel, env_extra, sizes, renders, base, scale=1, timeout_per=6.0, src=None):
    """One GuitarMood process: open `panel`, walk `sizes`, dump each into renders/. Returns the JSON paths.
    src: another checkout's guitarmood/src (a baseline: its QML and app, this audit's probe copied in)."""
    env = _env(base, env_extra)
    if src:
        env["PYTHONPATH"] = str(src)
    env.update({"GUITARMOOD_AUDIT": str(renders), "GUITARMOOD_AUDIT_TAG": panel,
                "GUITARMOOD_AUDIT_SIZES": ",".join(f"{w}x{h}" for w, h in sizes)})
    env.setdefault("GUITARMOOD_SNAPSHOT_MS", "2500")
    if scale != 1:
        env["QT_SCALE_FACTOR"] = str(scale)
    cmd = [sys.executable, "-m", "guitarmood.app"]
    if os.path.exists("/usr/bin/chrt"):
        cmd = ["chrt", "-i", "0", "nice", "-n", "19", *cmd]  # the owner may be playing (D66)
    try:
        said = subprocess.run(cmd, cwd=GM, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False,
                              timeout=40 + timeout_per * len(sizes)).stderr
    except subprocess.TimeoutExpired as e:
        said = e.stderr  # subprocess.run kills it; what was dumped stays
    broken = qml_errors((said or b"").decode(errors="replace"))
    if broken:
        (renders / f"{panel}.qmlerr").write_text("\n".join(broken))
    suffix = "" if scale == 1 else f"@{scale:g}x"
    return [renders / f"{panel}@{w}x{h}{suffix}.json" for w, h in sizes]


def qml_errors(said):
    """The lines of a run's stderr that mean a screen didn't load: it then draws nothing, and nothing has no
    layout faults (TONE scored 100 that way, D119)."""
    return [x for x in dict.fromkeys(said.splitlines())
            if ".qml:" in x and any(w in x for w in ("is not a type", "unavailable", "Cannot assign", "Syntax error", "Expected token",
                                                      "is not installed", "Duplicate", "non-existent property"))]


def lint_file(path):
    """(findings, render record) for one dump; a missing dump is one hard 'no-render' finding."""
    stem = path.stem
    panel, _, size = stem.partition("@")
    if not path.exists():
        err = path.with_suffix(".error")
        f = {"panel": panel, "size": size, "rule": "no-render", "severity": lint.HARD, "label": "", "type": "",
             "name": "", "x": 0, "y": 0, "w": 0, "h": 0, "within": "",
             "detail": err.read_text()[:200] if err.exists() else "the process didn't dump this size"}
        return [f], {"panel": panel, "size": size, "png": None, "window": None}
    dump = json.loads(path.read_text())
    found = lint.check(dump, panel, size)
    broken = path.parent / f"{panel}.qmlerr"
    if broken.exists():
        found.append({"panel": panel, "size": size, "rule": "qml-error", "severity": lint.HARD, "label": "", "type": "",
                      "name": "", "x": 0, "y": 0, "w": 0, "h": 0, "within": "", "detail": broken.read_text()[:300]})
    return found, {"panel": panel, "size": size, "png": path.with_suffix(".png"), "window": dump["window"]}


def audit(panels=None, sizes=SIZES, hidpi=HIDPI, out=DEFAULT_OUT, root=DEFAULT_ROOT, jobs=2, sheets=True, log=print,
          src=None):
    """Render and lint; returns (findings, renders). `panels`: names from fixtures.panels(), None = all."""
    from . import fixtures
    from ..board import qr  # noqa: F401 - the rig repo on sys.path
    import quiet
    quiet.refuse("Layout audit")
    out, root = Path(out), Path(root)
    renders = out / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    base = fixtures.build(root)
    table = fixtures.panels(root)
    names = list(table) if not panels else panels
    unknown = [n for n in names if n not in table]
    if unknown:
        raise SystemExit(f"unknown panel(s): {', '.join(unknown)} (known: {', '.join(table)})")
    work = [(n, 1, list(sizes)) for n in names if sizes] + [(n, 2, list(hidpi)) for n in names if hidpi]

    def one(job):
        name, scale, sz = job
        quiet.hold("Layout audit")  # the rig came up meanwhile: the owner may be playing (D116)
        fixtures.build(root)  # resets the drops log: each render adds the machine's live dropouts to it
        paths = render(name, table[name], sz, renders, base, scale, src=src)
        log(f"  {name}{'' if scale == 1 else ' @2x'}: {sum(p.exists() for p in paths)}/{len(paths)} sizes")
        return paths

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        paths = [p for ps in pool.map(one, work) for p in ps]
    findings, recs = [], []
    for p in paths:
        f, r = lint_file(p)
        findings += f
        r["findings"] = f
        recs.append(r)
    write_reports(findings, recs, out)
    if sheets:
        for name in names:
            contact_sheet(name, [r for r in recs if r["panel"] == name], out / "contact" / f"{name}.png")
    return findings, recs


FIELDS = ["panel", "size", "rule", "severity", "label", "type", "name", "x", "y", "w", "h", "within", "detail"]


def summary_rows(recs):
    rows = []
    for r in recs:
        f = r["findings"]
        rows.append({"panel": r["panel"], "size": r["size"],
                     "hard": sum(x["severity"] == lint.HARD for x in f), "soft": sum(x["severity"] == lint.SOFT for x in f),
                     "info": sum(x["severity"] == lint.INFO for x in f), "score": lint.score(f)})
    return rows


def write_reports(findings, recs, out):
    with open(out / "findings.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for f in findings:
            w.writerow({k: (round(f[k], 1) if isinstance(f[k], float) else f[k]) for k in FIELDS})
    rows = summary_rows(sorted(recs, key=lambda r: (r["panel"], size_order(r))))
    with open(out / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["panel", "size", "hard", "soft", "info", "score"])
        w.writeheader()
        w.writerows(rows)
    panels = {}
    for r in rows:
        panels.setdefault(r["panel"], []).append(r)
    with open(out / "scores.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["panel", "score", "hard", "soft", "sizes", "worst_size", "top_rules"])
        for p, rs in panels.items():
            fs = [f for f in findings if f["panel"] == p and f["severity"] != lint.INFO]
            rules = {}
            for f in fs:
                rules[f["rule"]] = rules.get(f["rule"], 0) + 1
            worst = max(rs, key=lambda r: (r["hard"], r["soft"]))
            w.writerow([p, round(sum(r["score"] for r in rs) / len(rs), 1), sum(r["hard"] for r in rs),
                        sum(r["soft"] for r in rs), len(rs), worst["size"],
                        " ".join(f"{k}:{v}" for k, v in sorted(rules.items(), key=lambda kv: -kv[1]))])


def contact_sheet(panel, recs, path, cell=520, cols=4):
    """Every size of one panel on one PNG, each labelled with its size and counts, hard findings boxed red,
    soft orange. Needs a QGuiApplication (made here, offscreen, if there is none)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen

    if QGuiApplication.instance() is None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"  # set, not a default: the owner's shell exports wayland
        contact_sheet._app = QGuiApplication([])
    path.parent.mkdir(parents=True, exist_ok=True)
    cells = []
    for r in sorted(recs, key=size_order):
        img = QImage(str(r["png"])) if r["png"] and Path(r["png"]).exists() else QImage()
        img.setDevicePixelRatio(1)  # a HiDPI grab: draw its pixels, scaled like the rest
        cells.append((r, img))
    head = 34
    thumbs = []
    for r, img in cells:
        if img.isNull() or not r["window"]:
            thumbs.append((r, None, cell, int(cell * 0.6)))
            continue
        lw, lh = r["window"]
        s = min(cell / lw, (cell * 1.15) / lh)
        thumbs.append((r, img.scaled(int(lw * s), int(lh * s), Qt.KeepAspectRatio, Qt.SmoothTransformation), s, lh * s))
    rows = [thumbs[i:i + cols] for i in range(0, len(thumbs), cols)]
    heights = [int(max(t[3] for t in row)) + head + 16 for row in rows]
    sheet = QImage(cols * (cell + 16) + 16, sum(heights) + 50, QImage.Format_RGB32)
    sheet.fill(QColor("#101018"))
    p = QPainter(sheet)
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont("monospace")
    f.setPixelSize(16)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#e0e0e0"))
    hard = sum(1 for r in recs for x in r["findings"] if x["severity"] == lint.HARD)
    soft = sum(1 for r in recs for x in r["findings"] if x["severity"] == lint.SOFT)
    mean = sum(lint.score(r["findings"]) for r in recs) / max(1, len(recs))
    p.drawText(16, 30, f"{panel}  ·  score {mean:.0f}  ·  {hard} hard, {soft} soft over {len(recs)} renders")
    y = 50
    f.setPixelSize(13)
    p.setFont(f)
    for row, rh in zip(rows, heights):
        x = 16
        for r, img, s, th in row:
            fs = r["findings"]
            nh = sum(1 for z in fs if z["severity"] == lint.HARD)
            ns = sum(1 for z in fs if z["severity"] == lint.SOFT)
            p.setPen(QColor("#ff6b6b") if nh else QColor("#9ece6a"))
            p.drawText(x, y + 18, f"{r['size']}   {nh} hard · {ns} soft · score {lint.score(fs)}")
            if img is None:
                p.setPen(QColor("#ff6b6b"))
                p.drawText(x, y + head + 20, "no render")
            else:
                p.drawImage(x, y + head - 8, img)
                p.setPen(QPen(QColor("#555"), 1))
                p.drawRect(QRectF(x, y + head - 8, img.width(), img.height()))
                lw, lh = r["window"]
                for z in fs:
                    if z["severity"] == lint.INFO or not lint.intersect([z["x"], z["y"], z["w"], z["h"]], [0, 0, lw, lh]):
                        continue  # info, or a finding off the window (e.g. a font in a sideways-scrolled strip)
                    p.setPen(QPen(QColor("#ff3030") if z["severity"] == lint.HARD else QColor("#ffa040"), 2))
                    p.drawRect(QRectF(x + z["x"] * s, y + head - 8 + z["y"] * s, max(3, z["w"] * s), max(3, z["h"] * s)))
            x += cell + 16
        y += rh
    p.end()
    sheet.save(str(path))
    return path


def size_order(r):
    """The matrix's order (then anything else), HiDPI after."""
    size = r["size"]
    base, _, dpr = size.partition("@")
    try:
        w, h = (int(v) for v in base.split("x"))
    except ValueError:
        return (2, 0, size)
    order = SIZES.index((w, h)) if (w, h) in SIZES else len(SIZES) + w
    return (1 if dpr else 0, order, size)


def parse_sizes(text):
    return [tuple(int(v) for v in s.lower().split("x")) for s in text.split(",") if s]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("panels", nargs="*", help="panel names (default: all; see audit/fixtures.py)")
    ap.add_argument("--sizes", type=parse_sizes, default=SIZES, help="WxH,WxH (default: the full matrix)")
    ap.add_argument("--quick", action="store_true", help="the test's 4 sizes, no HiDPI")
    ap.add_argument("--no-hidpi", action="store_true", help="skip the 1920x1080 @ scale 2 render")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="the fixture data tree (built if missing)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--relint", action="store_true", help="re-lint the renders already in --out (no rendering)")
    ap.add_argument("--src", type=Path, help="render another checkout's guitarmood/src (a baseline; copy audit/ and app.py's hook in)")
    a = ap.parse_args(argv)
    if a.relint:
        paths = sorted((a.out / "renders").glob("*.json"))
        if a.panels:
            paths = [p for p in paths if p.stem.partition("@")[0] in a.panels]
        findings, recs = [], []
        for p in paths:
            f, r = lint_file(p)
            findings += f
            r["findings"] = f
            recs.append(r)
        write_reports(findings, recs, a.out)
        for name in sorted({r["panel"] for r in recs}):
            contact_sheet(name, [r for r in recs if r["panel"] == name], a.out / "contact" / f"{name}.png")
    else:
        sizes = QUICK if a.quick else a.sizes
        hidpi = [] if (a.quick or a.no_hidpi) else HIDPI
        print(f"layout audit: {len(a.panels) or 'all'} panel(s) x {len(sizes) + len(hidpi)} sizes -> {a.out}")
        findings, recs = audit(a.panels or None, sizes, hidpi, a.out, a.root, a.jobs, src=a.src)
    print((a.out / "scores.csv").read_text())
    print(f"findings: {a.out / 'findings.csv'}  contact sheets: {a.out / 'contact'}")


if __name__ == "__main__":
    main()
