"""Every preset's Tone faders, words and knobs in Blood (`guitarmood tone`) beside today's Python, over the presets in rigs/ as they are.

    uv run --project ../guitarmood python golden/app/tone_values.py APP SCRATCH CACHE     (from blood/; under a minute)

It works in a copy of the repo with a home of its own (tone.py's), and turns nothing. CACHE is only read, through links.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

TOP = Path(__file__).resolve().parents[3]


def python_side():
    repo = Path(os.environ["RIG_REPO"])
    sys.path[:0] = [str(repo), str(repo / "guitarmood/src")]
    import knobs
    import tone3000 as t
    from guitarmood import tone_bridge
    core = tone_bridge.ToneCore()
    moves = {w: m for w, m, _ in tone_bridge.vocab()}
    out = {}
    for r in t.load_rigs():
        stem = t.rig_stem(r)
        if stem:
            words = core.words(stem)
            for w in words:
                w["to"] = {c: x for c, x in w["to"].items()}
            out[stem] = {"name": r["name"], "shape": core.shape(stem), "words": words, "rig": json.loads(json.dumps(r)),
                         "defaults": {k: d for k, d in knobs.defaults(stem).items()}, "eq": t.tone_settings(r)["eq_100"]}
    print(json.dumps({"presets": out, "moves": moves}))


def main():
    app, scratch, cache = (Path(p).resolve() for p in sys.argv[1:4])
    repo, home = scratch / "repo", scratch / "home"
    repo.mkdir(parents=True)
    for f in TOP.glob("*.py"):
        shutil.copy(f, repo)
    for d in ("lib", "rigs", "guitarmood/src", "rig-host/src/fx"):
        shutil.copytree(TOP / d, repo / d, ignore=shutil.ignore_patterns("__pycache__", ".tune-history"))
    (home / ".cache/tone3000-rig").mkdir(parents=True)
    for f in cache.iterdir():
        if not f.name.startswith("builds"):
            (home / ".cache/tone3000-rig" / f.name).symlink_to(f)
    for a in (["init", "-q"], ["add", "rigs"], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    env = {"PATH": "/usr/bin", "HOME": str(home), "RIG_REPO": str(repo), "GUITARMOOD_HISTORY": str(scratch / "history"), "T3K_BUILD_CACHE": "0", "RIG_HOST": "rigd", "QT_QPA_PLATFORM": "offscreen", "LANG": "C.UTF-8"}
    old = json.loads(subprocess.run([sys.executable, __file__, "--python"], env=env, check=True, stdout=subprocess.PIPE, text=True).stdout.strip().splitlines()[-1])
    p = subprocess.Popen([app, "tone", "serve", repo, "0", "rigd", scratch / "history"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def ask(what, stem, last):
        p.stdin.write(json.dumps({"what": what, "stem": stem}) + "\n")
        p.stdin.flush()
        got = {}
        while last not in got:
            r = json.loads(p.stdout.readline())
            got[r["said"]] = r
        return got
    checks, wrong, blocked = 0, [], []

    def same(what, a, b):
        nonlocal checks
        checks += 1
        if a != b:
            wrong.append(f"{what}\n  Python {json.dumps(a, ensure_ascii=False)[:400]}\n  Blood  {json.dumps(b, ensure_ascii=False)[:400]}")
    for stem, x in old["presets"].items():
        got = ask("words", stem, "words")["words"]
        for a, b in zip(x["shape"], got["shape"], strict=True):
            same(f"{stem} {a['col']}", a, b)
        for a, b in zip(x["words"], got["words"], strict=True):
            same(f"{stem} {a['word']}", a, b | {"to": {g["col"]: g["at"] for g in b["to"]}})
            first = old["moves"][a["word"]][0][0]
            if a["ok"] and first not in a["to"]:
                blocked.append(f"{stem} {a['word']}: {first} doesn't move, {a['diff']}")
        gear = ask("gear", stem, "gear")
        same(f"{stem} as it plays", x["rig"], gear["rig"]["rig"])
        same(f"{stem} its knobs as shipped", x["defaults"], {k["knob"]: k["v"] for k in gear["gear"]["shipped"]} if gear["gear"]["shipped"] else {})
    p.stdin.close()
    p.wait(5)
    print("\n".join(wrong[:12]))
    print("\n".join(blocked))
    eq = {s: x["eq"] for s, x in old["presets"].items() if max(x["eq"] if isinstance(x["eq"], list) else [x["eq"]]) > 12}
    print("100 Hz over a fader's 12 dB:", eq)
    print(f"{len(old['presets'])} presets, {checks} checks, {len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(python_side() if "--python" in sys.argv else main())
