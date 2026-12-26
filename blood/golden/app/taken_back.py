"""Taking an installed tone back, beside today's Python (`vibe.revert_install`): real git on a made-up repo with a local bare origin, and
a stand-in for gh that merges there. Nothing reaches GitHub.

    python blood/golden/app/taken_back.py APP SCRATCH     APP: the built `guitarmood`; SCRATCH: an empty folder
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

REPO = Path(__file__).resolve().parents[3]
APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
checks = wrong = 0
# `pr merge` puts the branch on the origin's main, as a squash of its one commit would
GH = """#!/bin/sh
{ printf 'gh'; printf ' [%s]' "$@"; echo; } >>"$HOME/said"
[ -e "$HOME/no-$2" ] && { echo "made-up: $2 refused" >&2; exit 1; }
case "$2" in
  create) echo "Creating it"; echo "https://example.com/made/up/pull/9";;
  merge) git push -q origin HEAD:main && git push -q origin --delete "$(git branch --show-current)";;
  view) git --git-dir="$HOME/origin.git" rev-parse main;;
esac
"""


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[:1500], flush=True)


def world(home, case):
    """An origin with an install on main (one line of a sheet, and a preset), and a checkout of it. -> the environment"""
    (home / "bin").mkdir(parents=True)
    (home / "tmp").mkdir()
    (home / "bin/gh").write_text(GH)
    (home / "bin/gh").chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{home}/bin:/usr/bin", "LANG": "C.UTF-8", "TMPDIR": f"{home}/tmp", "GUITARMOOD_HISTORY": f"{home}/history", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
           "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "Made Up"), ("EMAIL", "made@example.com"), ("DATE", "2026-01-02T03:04:05Z"))}}

    def git(*a, cwd=home / "checkout"):
        return subprocess.run(["git", *a], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "--bare", "-b", "main", str(home / "origin.git"), cwd=home)
    git("clone", "-q", str(home / "origin.git"), str(home / "checkout"), cwd=home)
    at = home / "checkout"

    def commit(words, **files):
        for name, text in files.items():
            (at / f"{name}.txt").write_text(text)
        git("add", "-A")
        git("commit", "-q", "-m", words)
        return git("rev-parse", "HEAD")
    git("checkout", "-q", "-b", "main")
    commit("The rig", sheet="a 1\nb 2\nc 3\n")
    sha = commit("A made-up tone (#7)", sheet="a 1\nb 20\nc 3\n", preset="made up\n")
    commit("Later", sheet="a 1\nb 21\nc 3\n") if case == "a later change" else commit("Later", other="x\n")
    git("push", "-q", "origin", "main")
    e = home / "history/20260102-030405-000000000-abcd"
    e.mkdir(parents=True)
    m = {"id": e.name, "t": 1767323045.0, "kind": "tone", "title": "Installed: a made-up “glassy” tone", "files": [], "pr": 7, "sha": sha, "job": "vibe-1"}
    if case == "already undone":
        m["undone_by"] = "x"
    if case == "not an install":
        m = {**m, "kind": "knob"}
    (e / "meta.json").write_text(json.dumps(m, indent=1) + "\n")
    if case == "no network":
        shutil.move(home / "origin.git", home / "gone.git")
    for x in ("create", "merge"):
        if case == f"gh refuses to {x}":
            (home / f"no-{x}").write_text("")
    if case == "started from a worktree":
        git("worktree", "add", "-q", "-b", "mine", str(home / "mine"))
        at = home / "mine"
    return env, at, e.name


def after(home):
    """All that's left: main, every branch, the worktrees, what gh was told, the history and the temporary folder."""
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=home / "checkout").stdout
    bare = next(home.glob("*.git"))
    same = lambda s: re.sub(r"undo/([0-9a-f]{8})-\d+", r"undo/\1-T", re.sub(r"\b[0-9a-f]{40}\b", lambda m: names.setdefault(m[0], f"commit {len(names)}"), s.replace(str(home), "~")))
    names = {}
    entries = [json.loads(f.read_text()) for f in sorted(home.glob("history/2*/meta.json"))]
    ids = {e["id"]: f"entry {i}" for i, e in enumerate(entries)}
    entries = [{k: ids.get(v, v) if isinstance(v, str) else v for k, v in e.items() if k != "t"} for e in entries]
    log = subprocess.run(["git", f"--git-dir={bare}", "log", "--format=%B|%T", "main"], capture_output=True, text=True).stdout
    return same(json.dumps({"main": log, "origin's branches": subprocess.run(["git", f"--git-dir={bare}", "branch"], capture_output=True, text=True).stdout, "branches": git("branch", "--list"),
                            "worktrees": len(git("worktree", "list").splitlines()), "status": git("status", "--short"), "said": (home / "said").read_text() if (home / "said").exists() else "", "history": entries}, indent=1, ensure_ascii=False))


CASES = {"an install": "", "started from a worktree": "", "a later change": "a later change touched the same lines: undo that one first (", "already undone": "already undone", "not an install": "not an install",
         "no network": "*", "gh refuses to create": "gh pr create: made-up: create refused", "gh refuses to merge": "gh pr merge: made-up: merge refused"}
for case, says in CASES.items():
    said, left = {}, {}
    for side in ("python", "blood"):
        home = SCRATCH / f"{side}-{case.replace(' ', '-')}"
        env, at, entry = world(home, case)
        if side == "python":
            code = f"""import sys; sys.path[:0] = [{str(REPO)!r}, {str(REPO / 'guitarmood/src')!r}]
from pathlib import Path
from guitarmood import vibe
vibe.REPO = Path({str(at)!r})
try:
    vibe.revert_install({entry!r}); print("")
except Exception as e: print(e)"""
            r = subprocess.run([sys.executable, "-c", code], env=env, cwd=at, capture_output=True, text=True)
            said[side] = r.stdout.strip() + r.stderr
        else:
            r = subprocess.run([APP, "vibe", "revert", entry, str(at)], env=env, cwd=home, capture_output=True, text=True)
            said[side] = json.loads(r.stdout)["error"] if r.returncode == 0 else r.stderr
            ok(f"{case}: no folder is left", not list((home / "tmp").iterdir()), list((home / "tmp").iterdir()))
        left[side] = after(home)
    good = said["python"] != "" and said["blood"].startswith("git fetch: ") if says == "*" else says in said["blood"] and (says != "" or said["blood"] == "") and said["python"].split("(")[0] == said["blood"].split("(")[0]
    ok(f"{case}: it says the same", good, said)
    ok(f"{case}: it leaves the same", left["python"] == left["blood"], left["python"] + "\n" + left["blood"])
    if says == "":
        ok(f"{case}: the tone is gone and the later change stays", (SCRATCH / f"blood-{case.replace(' ', '-')}/said").read_text().count("[merge]") == 1 and "Revert" in left["blood"] and "undone_by" in left["blood"], left["blood"])
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
