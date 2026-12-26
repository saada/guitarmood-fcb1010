"""Vibe: make new presets, album presets or whole banks from a prompt, with Claude Opus doing the
work the way every preset in this repo was made (research the record's rig, pick captures,
write the JSON, level and score it with rigsim, place it on the board, test, open a PR).

A job is a folder in ~/.cache/guitarmood/vibe/<id>/ (job.json, events.jsonl, stderr.log,
result.json) and a git worktree on branch vibe/<id> off origin/main. The agent is `claude -p`
(Claude Code, headless, model opus) started detached (its own session), so it keeps going if
GuitarMood closes; GuitarMood follows its stream-json events from the file and shows them. The
agent's tools are an allowlist: file edits in its worktree, web research, `uv run` of the repo's
tools, git and `gh pr create`. It may never build or touch the live rig (AGENTS.md "Shared
hardware"); installing is the owner's button: merge the PR, update the launcher checkout,
restart GuitarMood, which rebuilds the presets and the session (engine.build_presets).
"""

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .board import REPO

ROOT = Path(os.environ.get("GUITARMOOD_VIBE_DIR") or Path.home() / ".cache/guitarmood/vibe")
MODEL = os.environ.get("GUITARMOOD_VIBE_MODEL", "opus")
KINDS = {
    "song": "one new song preset (one switch)",
    "album": "one preset for a whole album, rhythm at load, its lead as the LEAD pedal and its solo delay as DELAY (like Dream Theater's, D41)",
    "bank": "a whole new bank: up to five song or album presets that belong together, a bank name and tagline",
    "tune": "a change to the sound of the preset they're playing, in their words (tone by words)",
    "pedal": "a new pedal on the preset they're playing: a TONE3000 capture (a boost, a drive, another amp or cab) in its slot",
}
NEEDS_CURRENT = ("tune", "pedal")  # kinds that work on the preset the owner is playing
ALLOWED = ["Read", "Edit", "Write", "Glob", "Grep", "WebSearch", "WebFetch", "TodoWrite",
           "Bash(uv run:*)", "Bash(nice:*)", "Bash(git:*)", "Bash(gh pr create:*)", "Bash(gh pr view:*)",
           "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(grep:*)",
           "Bash(find:*)", "Bash(mkdir:*)", "Bash(cp:*)", "Bash(mv:*)", "Bash(diff:*)", "Bash(python3:*)", "Bash(jq:*)"]
DENIED = ["Bash(uv run tone3000.py build:*)", "Bash(nice -n 19 uv run tone3000.py build:*)", "Bash(uv run qtractor_rig.py:*)",
          "Bash(nice -n 19 uv run qtractor_rig.py:*)", "Bash(git push --force:*)", "Bash(git push -f:*)",
          "Bash(gh pr merge:*)", "Bash(rm -rf:*)", "Bash(aseqsend:*)", "Bash(pw-play:*)", "Bash(pw-record:*)",
          "Bash(pkill:*)", "Bash(kill:*)", "Bash(systemctl:*)"]

SYSTEM = """You are GuitarMood's preset builder, working in a worktree of the owner's guitar-rig repo.
The owner asked for {kind_text}. Their words: "{prompt}"

Do it the way this repo builds every preset. Read AGENTS.md, rigs/README.md and the newest lab notebook
entries in experiments/README.md (D32, D35, D38, D41 show the method) before you start.

1. Research the record: the guitarist's guitar, pickups, amp (channel/settings), cab, mics, pedals,
   delay/reverb, tuning, tempo. Cite every source URL in the preset's `sources`. Say what is
   documented, reported or inferred (the `record` field's `sure` values). Don't invent settings.
2. Captures: `uv run tone3000.py cached <words>` lists the captures already downloaded (usable now);
   `uv run tone3000.py search <words>` and `uv run tone3000.py models <tone_id>` browse the catalog.
   New downloads only work if `uv run tone3000.py auth` says signed in; if a download fails (403 /
   PermissionError), use the best cached capture instead and say so in the notes.
3. Write rigs/NN-<slug>.json: the next PCs after the last rigs/*.json file, no gaps (the generated
   Maiden Harmony moves to after the last file; `test_pcs_run_without_gaps` checks). Fill `reference`,
   `rig`, `sources`, `notes`, `voicing` (the record's pickup, rigs/README.md "Voicing"), `record`
   (last key) and the slots in the fixed order (boost, drive, amp, cab), and `fx` (delay, reverb,
   chorus, double and the `lead` scene: rigs/README.md "The effects"; never an echo or ambience block). Add the
   preset(s) to rigs/albums/index.json (artist, album, year, type) so the cover shows.
   For an album preset: rhythm at load, LEAD = slot 1's lead pedal (off) + `fx.lead`, DELAY = `fx.delay`, exactly as rigs/34-images-and-words.json and rigs/36-train-of-thought.json do.
4. Place it on the board in rig.py: a song or album goes on an empty SW1-SW5 of the bank that fits it
   best (or a new bank); a new bank takes the next free bank number (an FCB1010 has 0-9) with a
   BANK_NAMES title, its toggles row (BANK_TOGGLES, like the album banks' LEAD/DELAY row when it holds
   album presets) and a display name + tagline in guitarmood/src/guitarmood/bank_names.json keyed by
   that title. Never move or renumber existing banks or presets.
5. Measure, then claim: level with rigsim --exact (experiments/level_loop.py): gain presets -14 LUFS,
   cleans -15, LEAD about +2.5 to +3 dB; check the house wet ratio (experiments/verb_ratio.py), the house delay level
   (experiments/echo_ratio.py: every delay's repeats at or under Back in Black's) and the callback cost (experiments/callback_cost.py). Run every render at `nice -n 19` with at most 2 jobs.
   Add a short lab notebook entry (the next D number) with the numbers and what was not measured.
6. Check: `uv run tone3000.py check`, `uv run rig.py syx /tmp/vibe-check.syx`, `uv run tone3000.py docs`,
   `cd guitarmood && uv run pytest -q`. Fix what fails.
7. Commit on this branch (commit messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"),
   `git push -u origin HEAD`, and `gh pr create` (ready for review; the body ends with
   "🤖 Generated with [Claude Code](https://claude.com/claude-code)"). Do not merge: the owner installs it.
8. Last, write {result} as JSON: {{"pr_url": "...", "pr_number": N, "summary": "two sentences for the owner",
   "presets": [{{"name": "...", "pc": N, "bank": B, "switch": S, "lufs": X}}], "bank": B, "switch": S,
   "new_bank": true|false, "captures_cached_only": true|false, "not_measured": "..."}}.
   bank/switch = where the owner should land after installing.

Never commit audio (WAV/FLAC/MP3) or other large binaries: renders and auditions go to
~/Music/fcb-rig/audition/ (name them d<NN>-<what>.wav) and the notebook links them there; CSVs and
scripts are what goes in the repo. Take the next free D number by reading experiments/README.md on
origin/main right before you write the entry.

Hard rules: the owner's rig may be live. Never run `tone3000.py build`, `qtractor_rig.py`, anything that
writes ~/.config/TONE3000 or ~/Music/fcb-rig/rig.qtr, sends MIDI or opens audio devices. Never print
or log TONE3000 tokens. Leave nothing running. If the request can't be done well (no capture comes
close, no information exists), say so in the summary rather than shipping something bad.
"""


def slug(text, n=36):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n].strip("-") or "vibe"


def _git(*args, cwd=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd or REPO, capture_output=True, text=True, check=check)


def main_repo():
    """The repository's main working tree (worktrees are added from it)."""
    common = _git("rev-parse", "--git-common-dir").stdout.strip()
    return (Path(REPO) / common).resolve().parent


def jobs():
    """Every job, newest first: their job.json plus live status."""
    out = []
    if ROOT.is_dir():
        for d in ROOT.iterdir():
            if (d / "job.json").is_file():
                try:
                    out.append(status(d.name))
                except (OSError, ValueError):
                    continue
    return sorted(out, key=lambda j: j.get("created", 0), reverse=True)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except (OSError, TypeError):
        return False
    try:  # a zombie of ours counts as finished
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except OSError:
        return False


def status(job_id):
    d = ROOT / job_id
    job = json.loads((d / "job.json").read_text())
    final = None
    events = d / "events.jsonl"
    if events.exists():
        with events.open() as fh:
            for line in fh:
                if '"type":"result"' in line.replace(" ", ""):
                    try:
                        final = json.loads(line)
                    except ValueError:
                        pass
    result = None
    if (d / "result.json").exists():
        try:
            result = json.loads((d / "result.json").read_text())
        except ValueError:
            result = {"summary": "result.json is not valid JSON"}
    running = _alive(job.get("pid"))
    if running:
        state = "running"
    elif job.get("installed"):
        state = "installed"
    elif job.get("discarded"):
        state = "discarded"
    elif final and not final.get("is_error") and result and result.get("pr_url"):
        state = "done"
    elif job.get("cancelled"):
        state = "cancelled"
    else:
        state = "failed"
    return {**job, "state": state, "result": result,
            "cost": (final or {}).get("total_cost_usd"), "elapsed": (final or {}).get("duration_ms", (time.time() - job["created"]) * 1000) / 1000,
            "error": (final or {}).get("result", "")[:400] if state == "failed" and final else
                     (d / "stderr.log").read_text()[-400:] if state == "failed" and (d / "stderr.log").exists() else ""}


TUNE_SYSTEM = """You are GuitarMood's tone tuner, working in a worktree of the owner's guitar-rig repo.
The owner is playing {current}.
They want its sound changed. Their words: "{prompt}"

Do it the way this repo tunes (AGENTS.md "Presets are code"; rigs/README.md, the tone.csv rules and the
vocabulary): every number lives in rigs/tone.csv, and rigs/vocab.csv turns words into moves.

1. Before changing anything, render the preset as it is now, with the owner's own DI:
   `nice -n 19 uv run rigsim.py "<its stem>" --exact --wav {ab}/before`. Note its LUFS and band shares.
2. Change it. Prefer the vocabulary: `uv run tone3000.py tune "<its stem>" <word> [xN] --no-sim` (see
   rigs/vocab.csv; `tune --undo` steps back). Where the words are about a pedal on the board (the delay
   or room too loud, too dark, too much fizz on top), turn its knob the way the owner would on
   GuitarMood's pedalboard: `uv run knobs.py "<its stem>"` lists them (delay.db, delay.time,
   delay.feedback, reverb.db, double.db, mod.mix, lead.db, lead.delay, hicut.freq: the High Cut, a 24 dB/oct low-pass at the end of
   every board, D91), `uv run knobs.py "<its stem>" hicut.freq=6000` turns one. Where neither fits, edit
   the preset's own row in rigs/tone.csv by the rules in rigs/README.md. Touch only this preset's row, unless the owner asked for a group
   (an @tag such as all the cleans): then say so. If what they asked is a general move with no word
   yet, you may add one to rigs/vocab.csv. Never `--apply` and never build: both are refused here, and
   the owner's INSTALL button rebuilds the live rig.
3. Keep the level: the after renders within +-0.3 LU of the before (the preset's out_db), unless the
   owner asked for louder or quieter. A louder take always sounds better, so the A/B must be level.
4. Render the result the same way: `nice -n 19 uv run rigsim.py "<its stem>" --exact --wav {ab}/after`.
   If the numbers don't move the way the words mean (fizz is the 3.5-8 kHz share, mud 200-400 Hz, ...),
   try again before you stop.
5. Check: `uv run tone3000.py check`, `uv run tone3000.py docs`, `cd guitarmood && uv run pytest -q`.
6. Commit on this branch (the subject says what changed, e.g. "Tune Train of Thought lead: less fizz";
   messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"), `git push -u origin HEAD`,
   `gh pr create` with the before -> after numbers (LUFS, band shares) in the body, which ends with
   "🤖 Generated with [Claude Code](https://claude.com/claude-code)". Do not merge: the owner installs it.
7. Last, write {result} as JSON: {{"pr_url": "...", "pr_number": N, "summary": "two sentences for the owner",
   "changes": ["eq_3k5 -1.5 dB", ...], "presets": [{{"name": "...", "pc": N, "bank": B, "switch": S, "lufs": X}}],
   "bank": B, "switch": S, "new_bank": false, "ab": {{"before": "<the before WAV's path>",
   "after": "<the after WAV's path>", "lufs_before": X, "lufs_after": Y}}, "not_measured": "..."}}.
   bank/switch = where the preset sits, so the owner lands on it after installing.

Never commit audio. Hard rules: the owner's rig may be live. Never run `tone3000.py build`, `qtractor_rig.py`,
anything that writes ~/.config/TONE3000 or ~/Music/fcb-rig/rig.qtr, sends MIDI or opens audio devices. Never
print or log TONE3000 tokens. Leave nothing running. If the words can't be done well with this preset's
blocks, say so in the summary rather than shipping something worse.
"""


PEDAL_SYSTEM = """You are GuitarMood's pedal builder, working in a worktree of the owner's guitar-rig repo.
The owner is playing {current}.
They want a pedal added to it. Their words: "{prompt}"

A pedal here is a TONE3000 capture (NAM) in one of the preset's fixed slots (rigs/README.md, the
preset format and "Fixed slots"; AGENTS.md "Fixed slots"): slot 1 = boost, slot 2 = drive, both in
front of the amp, and on a dual rig R1/R2 = the second amp and cab. TONE3000 maps CCs to block
positions, so never move, add or reorder other slots. In most banks SW8 switches slot 1 and SW9 the
drive or delay (`uv run rig.py show`): a pedal the owner wants to stomp goes off at load
(tone.csv `boost_on` / `drive_on` = 0), one that is part of the sound goes on.

1. Before changing anything, render the preset as it is now, with the owner's own DI:
   `nice -n 19 uv run rigsim.py "<its stem>" --exact --wav {ab}/before`. Note its LUFS and band shares.
2. Find the capture: `uv run tone3000.py cached <words>` lists the captures already downloaded (usable
   now); `uv run tone3000.py search <words>` and `uv run tone3000.py models <tone_id>` browse the catalog.
   New downloads only work if `uv run tone3000.py auth` says signed in; if one fails, use the best cached
   capture and say so. Prefer a capture of the pedal the owner named, or of the record's own pedal
   (the preset's `record`), and say which in the notes, with the source URL in `sources`.
3. Put it in the slot in rigs/<its stem>.json (the block shape of the other presets' boost/drive
   blocks), add it to `record` if the record used it, and update `notes`. If the slot is taken, say
   so in the summary and stop rather than replace what's there, unless the owner asked to.
4. Keep the level: with the pedal on, the preset plays within +-0.5 LU of before for a drive or a
   tone pedal; a lead boost plays +2.5 to +3 dB (rigs/README.md). Set it with tone.csv `boost_db` /
   `drive_db` on the preset's own row. The pedalboard's knobs are `uv run knobs.py "<its stem>"`.
5. Render the result with the pedal on: `nice -n 19 uv run rigsim.py "<its stem>" --exact --wav {ab}/after`
   (for a pedal off at load, render with `--sheet` on a copy of rigs/tone.csv where it is on).
6. Check: `uv run tone3000.py check`, `uv run tone3000.py docs`, `uv run rig.py syx /tmp/vibe-check.syx`,
   `cd guitarmood && uv run pytest -q`.
7. Commit on this branch (the subject says what changed, e.g. "Satan 50 Modern: a Klon-style boost on
   SW8"; messages end with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"), `git push -u origin HEAD`,
   `gh pr create` with the capture, its source and the before -> after numbers in the body, which ends with
   "🤖 Generated with [Claude Code](https://claude.com/claude-code)". Do not merge: the owner installs it.
8. Last, write {result} as JSON: {{"pr_url": "...", "pr_number": N, "summary": "two sentences for the owner",
   "changes": ["slot 1: <capture>", ...], "presets": [{{"name": "...", "pc": N, "bank": B, "switch": S, "lufs": X}}],
   "bank": B, "switch": S, "new_bank": false, "ab": {{"before": "<the before WAV's path>",
   "after": "<the after WAV's path>", "lufs_before": X, "lufs_after": Y}}, "not_measured": "..."}}.

Never commit audio. Hard rules: the owner's rig may be live. Never run `tone3000.py build`, `qtractor_rig.py`,
anything that writes ~/.config/TONE3000 or ~/Music/fcb-rig/rig.qtr, sends MIDI or opens audio devices. Never
print or log TONE3000 tokens. Leave nothing running. If no capture comes close, say so in the summary
rather than shipping something worse.
"""


def start(prompt, kind="song", current="", where=None):
    """Start a job: a worktree off origin/main and a detached `claude -p`. -> its status.
    current: for "tune" and "pedal", the preset the owner is playing (GuitarMood's words for it).
    where: for a new song or album, the empty (bank, switch) the owner picked on the board."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if kind in NEEDS_CURRENT and not current:
        raise ValueError(f"{kind} needs the preset the owner is playing")
    if any(j["state"] == "running" for j in jobs()):
        raise RuntimeError("a vibe is already running: one at a time (the renders share the CPU with the rig)")
    if not shutil.which("claude"):
        raise RuntimeError("Claude Code (`claude`) is not installed or not on PATH")
    job_id = time.strftime("%Y%m%d-%H%M%S-") + slug(prompt, 28)
    d = ROOT / job_id
    d.mkdir(parents=True)
    repo = main_repo()
    _git("fetch", "-q", "origin", "main", cwd=repo)
    tree = repo / ".claude" / "worktrees" / f"vibe-{job_id}"
    branch = f"vibes/{job_id}"  # not vibe/: a local branch named "vibe" would block every vibe/* ref
    made = _git("worktree", "add", "-q", "-b", branch, str(tree), "origin/main", cwd=repo, check=False)
    if made.returncode:
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError("git worktree add: " + (made.stderr or made.stdout).strip()[-300:])
    if kind == "tune":
        system = TUNE_SYSTEM.format(current=current, prompt=prompt.replace('"', "'"), result=d / "result.json", ab=d / "ab")
        ask = f"Tune the preset I'm playing ({current.split(' (')[0]}): {prompt}"
    elif kind == "pedal":
        system = PEDAL_SYSTEM.format(current=current, prompt=prompt.replace('"', "'"), result=d / "result.json", ab=d / "ab")
        ask = f"Add a pedal to the preset I'm playing ({current.split(' (')[0]}): {prompt}"
    else:
        system = SYSTEM.format(kind_text=KINDS[kind], prompt=prompt.replace('"', "'"), result=d / "result.json")
        ask = f"Build this for the owner's rig: {prompt}"
        if where and kind in ("song", "album"):
            ask += f". Put it on bank {where[0]}'s SW{where[1]}, which is empty."
    cmd = ["claude", "-p", ask, "--model", MODEL,
           "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--append-system-prompt", system, "--add-dir", str(d),
           "--allowedTools", *ALLOWED, "--disallowedTools", *DENIED]
    with (d / "events.jsonl").open("w") as out, (d / "stderr.log").open("w") as err:
        proc = subprocess.Popen(cmd, cwd=tree, stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                env={**os.environ, "TONE3000_NO_LIVE": "1"},  # tone3000.py refuses build/--apply
                                start_new_session=True)  # its own session: it outlives GuitarMood
    job = {"id": job_id, "prompt": prompt, "kind": kind, "created": time.time(), "pid": proc.pid,
           "worktree": str(tree), "branch": branch, "model": MODEL, **({"current": current} if current else {}),
           **({"where": list(where)} if where and kind in ("song", "album") else {})}
    (d / "job.json").write_text(json.dumps(job, indent=1))
    return status(job_id)


def _update(job_id, **fields):
    path = ROOT / job_id / "job.json"
    job = json.loads(path.read_text())
    job.update(fields)
    path.write_text(json.dumps(job, indent=1))


def cancel(job_id):
    job = json.loads((ROOT / job_id / "job.json").read_text())
    if _alive(job.get("pid")):
        try:
            os.killpg(job["pid"], signal.SIGTERM)
        except OSError:
            pass
    _update(job_id, cancelled=True)


def log(job_id, n=80):
    """The job's last n events as display lines: what Opus said and what it ran."""
    return event_lines(ROOT / job_id / "events.jsonl", n)


def event_lines(path, n=80):
    """A `claude -p --output-format stream-json` log -> display lines (also the studio's jobs)."""
    lines = []
    if not path.exists():
        return lines
    with path.open() as fh:
        for raw in fh:
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            if ev.get("type") == "assistant":
                for block in ev.get("message", {}).get("content", []):
                    if block.get("type") == "text" and block.get("text", "").strip():
                        lines.append({"kind": "say", "text": " ".join(block["text"].split())[:300]})
                    elif block.get("type") == "tool_use":
                        lines.append({"kind": "tool", "text": tool_line(block.get("name", ""), block.get("input") or {})})
            elif ev.get("type") == "result":
                lines.append({"kind": "done" if not ev.get("is_error") else "error",
                              "text": f"finished in {ev.get('duration_ms', 0) / 60000:.1f} min"
                                      + (f", ${ev['total_cost_usd']:.2f}" if ev.get("total_cost_usd") else "")})
    return lines[-n:]


def tool_line(name, inp):
    if name == "Bash":
        return "$ " + " ".join(str(inp.get("command", "")).split())[:160]
    if name in ("WebSearch",):
        return "search: " + str(inp.get("query", ""))[:140]
    if name in ("WebFetch",):
        return "read: " + str(inp.get("url", ""))[:140]
    if name in ("Edit", "Write", "Read"):
        p = str(inp.get("file_path", ""))
        return f"{name.lower()}: " + (p.split("/worktrees/", 1)[-1].split("/", 1)[-1] if "/worktrees/" in p else p)[:140]
    return name + (": " + str(next(iter(inp.values()), ""))[:120] if inp else "")


def install_steps(job_id):
    """Merge the job's PR; the caller then updates the launcher checkout and restarts GuitarMood.
    -> (bank, switch) to land on."""
    st = status(job_id)
    res = st.get("result") or {}
    if st["state"] != "done" or not res.get("pr_number"):
        raise RuntimeError(f"nothing to install ({st['state']})")
    # squash: only the PR's final state lands on main (an agent's intermediate commits may hold
    # things it later removed, like renders)
    merge = subprocess.run(["gh", "pr", "merge", str(res["pr_number"]), "--squash", "--delete-branch"], cwd=REPO,
                           capture_output=True, text=True)
    if merge.returncode:
        raise RuntimeError("gh pr merge: " + (merge.stderr or merge.stdout).strip()[-300:])
    _update(job_id, installed=True)
    try:  # the merge is done: keeping it in the HISTORY must never fail the install
        _remember_install(res["pr_number"], st.get("prompt") or res.get("title") or f"PR #{res['pr_number']}", job_id)
    except Exception:  # noqa: BLE001
        pass
    return res.get("bank"), res.get("switch")


def _merge_commit(pr):
    out = subprocess.run(["gh", "pr", "view", str(pr), "--json", "mergeCommit", "--jq", ".mergeCommit.oid"], cwd=REPO,
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def _remember_install(pr, what, job_id="", **extra):
    """An install in the HISTORY (D69): its squash commit on main is what an undo reverts."""
    import history
    sha = _merge_commit(pr)
    if sha:
        what = " ".join(str(what).split())
        return history.record_install(f"Installed: {what[:120]}", pr, sha, job_id, **extra)
    return None


def revert_install(entry_id):
    """Undo an install (D69): a PR that reverts its squash commit, opened from a fresh worktree off
    origin/main and merged. The caller then restarts as after an install (the launcher is updated and
    presets and session rebuilt). A later change that touched the same lines stops it, with nothing
    changed. -> the new history entry's id."""
    import tempfile

    import history
    m = history.get(entry_id)
    if not m or m.get("kind") != "tone":
        raise RuntimeError("not an install")
    if m.get("undone_by"):
        raise RuntimeError("already undone")
    repo = main_repo()
    _git("fetch", "-q", "origin", "main", cwd=repo)
    branch = f"undo/{m['sha'][:8]}-{int(time.time())}"
    wt = Path(tempfile.mkdtemp(prefix="guitarmood-undo-")) / "wt"
    _git("worktree", "add", "-q", "-b", branch, str(wt), "origin/main", cwd=repo)
    try:
        r = _git("revert", "--no-edit", m["sha"], cwd=wt, check=False)
        if r.returncode:
            _git("revert", "--abort", cwd=wt, check=False)
            raise RuntimeError("a later change touched the same lines: undo that one first "
                               f"({(r.stderr or r.stdout).strip()[-200:]})")
        _git("push", "-q", "-u", "origin", "HEAD", cwd=wt)
        title = m["title"][len("Installed: "):] if m["title"].startswith("Installed: ") else m["title"]
        body = (f"Undoes #{m.get('pr')} ({m['sha'][:8]}) from GuitarMood's HISTORY.\n\n"
                "🤖 Generated with [Claude Code](https://claude.com/claude-code)")
        pr = subprocess.run(["gh", "pr", "create", "--base", "main", "--head", branch, "--title", f"Undo: {title}"[:200],
                             "--body", body], cwd=wt, capture_output=True, text=True)
        if pr.returncode:
            raise RuntimeError("gh pr create: " + (pr.stderr or pr.stdout).strip()[-300:])
        url = pr.stdout.strip().splitlines()[-1]
        merge = subprocess.run(["gh", "pr", "merge", url, "--squash", "--delete-branch"], cwd=wt,
                               capture_output=True, text=True)
        if merge.returncode:
            raise RuntimeError("gh pr merge: " + (merge.stderr or merge.stdout).strip()[-300:])
        number = url.rstrip("/").rsplit("/", 1)[-1]
        new = _remember_install(number, title, undoes=entry_id)
        if new:
            history.mark(new, title=f"Undo: {title}"[:140])
        history.mark(entry_id, undone_by=new or "?")
        return new
    finally:
        _git("worktree", "remove", "--force", str(wt), cwd=repo, check=False)
        _git("branch", "-D", branch, cwd=repo, check=False)


def update_launcher():
    """Fast-forward the checkout GuitarMood runs from to origin/main (rig closed first)."""
    _git("fetch", "-q", "origin", "main")
    r = _git("pull", "--ff-only", "--autostash", "-q", "origin", "main", check=False)
    if r.returncode:
        raise RuntimeError("git pull --ff-only: " + (r.stderr or r.stdout).strip()[-300:])


def discard(job_id):
    """Close the PR (if any), delete the branch and the worktree."""
    st = status(job_id)
    if st["state"] == "running":
        cancel(job_id)
    res = st.get("result") or {}
    if res.get("pr_number"):
        subprocess.run(["gh", "pr", "close", str(res["pr_number"]), "--delete-branch"], cwd=REPO, capture_output=True)
    if st.get("worktree") and Path(st["worktree"]).exists():
        _git("worktree", "remove", "--force", st["worktree"], cwd=main_repo(), check=False)
    _git("branch", "-D", st["branch"], cwd=main_repo(), check=False)
    _update(job_id, discarded=True)


def ab_files(result):
    """A tune's before/after renders (result.json's "ab"): {"before": path, "after": path} of the WAVs
    that exist; each may be a file or rigsim's --wav folder with one WAV in it."""
    out = {}
    for k in ("before", "after"):
        p = Path(str((result or {}).get("ab", {}).get(k) or ""))
        if p.is_dir():
            wavs = sorted(p.glob("*.wav"))
            p = wavs[0] if len(wavs) == 1 else Path("")
        if p.suffix.lower() == ".wav" and p.is_file():
            out[k] = str(p)
    return out
