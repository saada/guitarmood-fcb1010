"""D67: serve the phone page as it looks with the rig live, for screenshots: the made-up Shorts
folder (fixture.py, through remote_bench's FilesBridge) and a stand-in router whose Practice is
looping. Nothing plays. Runs until SECONDS pass.

  uv run --project guitarmood python experiments/d67/live_page.py PORT TOKEN [SECONDS] [TAKE_STATE]
"""

import os
import shutil
import sys

PORT, TOKEN = int(sys.argv[1]), sys.argv[2]
SECONDS = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
TAKE = sys.argv[4] if len(sys.argv) > 4 else ""
os.environ["GUITARMOOD_REMOTE_TOKEN"] = TOKEN

import remote_bench as rb  # noqa: E402 - builds the fixture and points SHORTS_SECTION at it first
from PySide6.QtCore import QCoreApplication, QObject, QTimer  # noqa: E402

from guitarmood import remote  # noqa: E402


class Practice:
    on = True
    take = {"n": 4, "state": TAKE, "section": {"name": "As I Am · solo"}} if TAKE else None


class Router:
    practice = Practice()


class Takes(QObject):
    state = {"confirm": ""}


def main():
    app = QCoreApplication([])
    bridge = rb.FilesBridge()
    bridge.refresh("Pass · 87.5 · clean · 2/3 at 65 %")
    rm = remote.Remote(bridge, Takes(), router=lambda: Router())
    rm.start(host="127.0.0.1", port=PORT)
    QTimer.singleShot(int(SECONDS * 1000), lambda: app.exit(0))
    app.exec()
    rm.shutdown()
    shutil.rmtree(rb.TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
