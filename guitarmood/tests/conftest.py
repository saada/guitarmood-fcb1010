"""Every test runs against its own empty saved-guitars, covers and YouTube sign-in folders: never the owner's
~/.config/guitarmood (a test that reads the active guitar must not depend on, or migrate, theirs). Songs,
Sections, the pass log and Takes are tmp too: never ~/Projects/shorts/records or ~/Music/fcb-rig/shorts."""

import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

# The rig's host is the owner's choice (~/Music/fcb-rig/host): tests run against the default, rigd,
# whatever is chosen on this machine. rig_host reads it once, at import, so before any test imports it.
os.environ["RIG_HOST"] = "rigd"
os.environ["FCB_ROUTER"] = "python"  # never the owner's own choice: a test sets its own
os.environ["RIG_DOWNSHIFT"] = "tone3000"  # never the owner's own choice (D122): a test sets its own


TESTS = Path(__file__).resolve().parent


def _quiet():
    import sys
    if (root := str(TESTS.parents[1])) not in sys.path:
        sys.path.append(root)
    import quiet
    return quiet


def pytest_sessionstart(session):
    """More than one file of tests never starts while the rig runs (quiet.py, D116)."""
    many = any(not Path(a.split("::")[0]).is_file() for a in session.config.args)
    if many and not hasattr(session.config, "workerinput") and _quiet().live():
        pytest.exit(_quiet().why("The test suite"), returncode=3)


def pytest_runtest_setup(item):
    if hasattr(item.config, "workerinput"):  # a parallel run: each worker waits while the rig is up
        _quiet().hold("Tests")


def pytest_xdist_auto_num_workers(config):
    """pyproject's `-n auto` (D98): the whole suite on half the cores (at most 8; the rig and other
    work keep the rest). A file or a test named on the command line runs in-process, where starting
    workers would cost more than it saves. PYTEST_WORKERS=N sets it; `-n N` on the command line wins."""
    if n := os.environ.get("PYTEST_WORKERS"):
        return int(n)
    if any(Path(a.split("::")[0]).resolve() != TESTS for a in config.args):
        return 0
    return max(2, min(8, (os.cpu_count() or 2) // 2))


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("guitarmood-config")
    monkeypatch.setenv("GUITARMOOD_GUITARS", str(base / "guitars"))
    monkeypatch.setenv("GUITARMOOD_COVERS", str(base / "covers"))
    monkeypatch.setenv("TONE3000_AUTH", str(base / "tone3000.json"))
    monkeypatch.setenv("GUITARMOOD_YOUTUBE", str(base / "youtube"))
    monkeypatch.setenv("GUITARMOOD_FCB_SETUP", str(base / "fcb-setup.json"))
    monkeypatch.setenv("GUITARMOOD_DROPS", str(base / "drops.jsonl"))  # never the owner's drop log
    monkeypatch.setenv("GUITARMOOD_TRASH", str(base / "data"))  # never the owner's trash (D140)
    monkeypatch.setenv("GUITARMOOD_SILENCE", "0")  # never a real pw-record tap on the rig
    monkeypatch.setenv("RIG_EARS", "0")  # never the running rigd's ears (D112): a test passes its own
    monkeypatch.setenv("GUITARMOOD_REMOTE_HOST", "127.0.0.1")  # the phone remote never listens on the LAN in a test
    monkeypatch.setenv("GUITARMOOD_REMOTE_PORT", "0")
    monkeypatch.setenv("GUITARMOOD_REMOTE_CACHE", str(base / "remote"))
    monkeypatch.delenv("GUITARMOOD_REMOTE_TOKEN", raising=False)  # always a random one
    monkeypatch.setenv("GUITARMOOD_HISTORY", str(base / "history"))  # never the owner's undo history
    monkeypatch.setenv("GUITARMOOD_ONBOARDING", str(base / "onboarding.json"))  # GET STARTED's chip flag
    monkeypatch.setenv("GUITARMOOD_MINIGAMES", str(base / "minigames.json"))  # the mini-games' bests (D111)
    monkeypatch.setenv("GUITARMOOD_RESCORE", "0")  # PROGRESS never starts coach.py on its own (D72)
    monkeypatch.setenv("SHORTS_NO_WORKER", "1")  # a queued render (FILM IT keeps a Take, D76) never starts a worker
    monkeypatch.setenv("GUITARMOOD_FILM_THUMBS", str(base / "film-thumbs"))  # FILM IT's snapshots (D76)
    monkeypatch.delenv("GUITARMOOD_FILM_SHOTS", raising=False)
    # the songs, Sections, pass log and Takes GET STARTED reads (and any subprocess a test starts)
    monkeypatch.setenv("SHORTS_SECTION", str(base / "shorts" / "section.json"))
    monkeypatch.setenv("SHORTS_RECORDS", str(base / "records"))
    from guitarmood.board import qr  # noqa: F401 - the rig repo on sys.path
    import practice
    import studio
    monkeypatch.setattr(practice, "SECTION", base / "shorts" / "section.json")
    monkeypatch.setattr(studio, "RECORDS", base / "records")


@pytest.fixture
def udp_port():
    """A free UDP port on localhost (SRT runs on UDP): tests in parallel, or another checkout's run,
    never share one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


RIGD = TESTS.parents[1] / "rig-host/target/release/rigd"


class RigdEars:
    """rigd's ears (D112) with the guitar from stdin (`rigd ears stdin SOCKET`): the real Rust detector,
    tuner and socket, no audio server. tap(at, x, end) is a capture listener: each block one cycle."""

    def __init__(self, path):
        self.path = str(path)
        self.proc = subprocess.Popen([str(RIGD), "ears", "stdin", self.path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.proc.stdout.readline()  # "ears on ...": listening
        self.lock = threading.Lock()

    def tap(self, at, x, end):
        import live_judge as lj
        with self.lock:
            try:
                self.proc.stdin.write(lj.frame_audio(end - len(x), x))
            except (OSError, ValueError):
                pass

    def play(self, x, block=512, speed=4.0):
        """x into the ears at `speed` x real time, block by block."""
        for s in range(0, len(x), block):
            self.tap(time.monotonic(), x[s:s + block], s + block)
            time.sleep(block / 48000 / speed)

    def close(self):
        with self.lock:
            try:
                self.proc.stdin.write(b"Q")
                self.proc.stdin.close()
            except (OSError, ValueError):
                pass
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(5)


@pytest.fixture(params=["capture", "rigd"])
def hearing(request):
    """A bridge test on both paths (D112): the capture and worker (None), and rigd's ears (a RigdEars: the real
    Rust detector)."""
    return request.getfixturevalue("rigd_ears") if request.param == "rigd" else None


@pytest.fixture
def rigd_ears(tmp_path):
    """A RigdEars on a socket of the test's own; skipped without a built rigd."""
    if not RIGD.exists():
        pytest.skip("rigd isn't built (cd rig-host && cargo build --release)")
    ears = RigdEars(tmp_path / "ears.sock")
    yield ears
    ears.close()
