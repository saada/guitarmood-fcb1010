"""The made-up folder SETUP reads, for make_onboarding.py and replay_onboarding.py: where it is and how its files are put there."""
import os
import shutil
from pathlib import Path

ROOT = Path("/tmp/gm-window-setup")
REPO = Path(__file__).resolve().parents[3]
ENV = {"GUITARMOOD_FCB_SETUP": f"{ROOT}/fcb.json", "GUITARMOOD_GUITARS": f"{ROOT}/guitars", "SHORTS_RECORDS": f"{ROOT}/records",
       "SHORTS_SECTION": f"{ROOT}/shorts/section.json", "GUITARMOOD_REMOTE_CACHE": f"{ROOT}/cache", "GUITARMOOD_YOUTUBE": f"{ROOT}/youtube",
       "TONE3000_AUTH": f"{ROOT}/t3k.json", "GUITARMOOD_ONBOARDING": f"{ROOT}/onboarding.json", "GUITARMOOD_SYSFS": f"{ROOT}/sys",
       "GUITARMOOD_REPO": str(REPO), "HOME": f"{ROOT}/home"}


def put(files):
    """{path: text, None (gone), "->to" (a link), "locked" (a folder nobody may read), [product, class] (a USB sound card)}."""
    for name, what in files.items():
        p = ROOT / name
        if isinstance(what, list):
            port = p.name
            dev, card = ROOT / "sys/devices" / port, ROOT / "sys/class/sound" / f"card{len(port)}"
            if card.exists():
                continue
            (dev / f"{port}:1.0").mkdir(parents=True, exist_ok=True)
            (dev / f"{port}:1.0/bInterfaceClass").write_text(what[1] + "\n")
            (dev / "product").write_text(what[0])
            card.mkdir(parents=True)
            (card / "device").symlink_to(dev / f"{port}:1.0")
        elif what == "locked":
            if p.is_dir():
                p.chmod(0)
        elif what is None:
            if p.is_symlink() or p.is_file():
                p.unlink()
        elif what.startswith("->"):
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.is_symlink():
                p.symlink_to(what[2:])
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(what)


def unlock():
    p = ROOT / "shorts/takes/s1"
    if p.is_dir():
        os.chmod(p, 0o755)


def fresh():
    shutil.rmtree(ROOT, ignore_errors=True)
    ROOT.mkdir(parents=True)
