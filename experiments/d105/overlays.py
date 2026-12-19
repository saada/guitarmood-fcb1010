"""D105: how many overlays can stack, read from Main.qml's text at a git revision.

  uv run experiments/d105/overlays.py [REV ...]     (default: 4e7c883, main before D105 = b7e8f8c, the working tree) -> CSV on stdout

Counted: `property bool …Open` flags (each a panel or sheet that opens on its own, so any set of them can
be up at once), FILM IT's pre-flight (filming.state.open, its own flag in the bridge), the nested sheets
inside panels (SHORTS' PLAN and PHONE, TAKES' SHORT and its confirm), and the Escape shortcuts (one per
overlay before). After D105: the pages (win.homeOf plus the four mode roots) show one at a time, so they
count once in the stack; the sheets are the only flags left."""

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MAIN = "guitarmood/src/guitarmood/qml/Main.qml"
NESTED = 4  # before: SHORTS' PLAN and PHONE, TAKES' SHORT preview and its "upload anyway?"
# after: PLAN and PHONE are window sheets (counted as flags); the SHORT and its confirm stay nested in TAKES


def text(rev):
    if rev == "worktree":
        return (REPO / MAIN).read_text()
    return subprocess.run(["git", "show", f"{rev}:{MAIN}"], cwd=REPO, capture_output=True, text=True, check=True).stdout


def count(src):
    flags = sorted(set(re.findall(r"property bool (\w+Open)\b", src)))
    if "HelpLayer {" in src:  # D103's DOCTOR sheet: its flag is doctor.open (Python), its Esc in HelpLayer.qml
        flags.append("doctor.open")
    if "SessionRecap {" in src:  # D104's DONE FOR TODAY: its own flag is session.state.phase, its Esc in SessionRecap.qml
        flags.append("session.phase")
    esc = len(re.findall(r'sequence: "Escape"', src)) + ("HelpLayer {" in src) + ("SessionRecap {" in src)
    pages = re.search(r"homeOf: \(\{(.*?)\}\)", src, re.S)
    pages = re.findall(r"(\w+):", pages.group(1)) if pages else []
    film = 0 if pages else 1  # FILM IT over the board before; FILM's root page after
    # stack: everything that can be up at once over the board. Before: every flag + FILM IT + nested.
    # After: one page (the top of win.trail) + every sheet flag + the nested sheets in pages.
    stack = (len(flags) + film + NESTED) if not pages else (1 + len(flags) + 2)
    return {"open_flags": len(flags), "pages": len(pages) + (4 if pages else 0), "escape_shortcuts": esc,
            "max_stack": stack, "flags": " ".join(flags)}


def main():
    revs = sys.argv[1:] or ["4e7c883", "b7e8f8c", "worktree"]
    print("rev,open_flags,pages,escape_shortcuts,max_stack,flags")
    for rev in revs:
        c = count(text(rev))
        print(f'{rev},{c["open_flags"]},{c["pages"]},{c["escape_shortcuts"]},{c["max_stack"]},"{c["flags"]}"')


if __name__ == "__main__":
    main()
