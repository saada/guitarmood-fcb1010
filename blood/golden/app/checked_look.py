"""A checked tab in the real window at the size of the owner's screen (2376x1296 at 1.6), a picture of each page: Notes (nothing picked, the
mended note picked), Learn and Gig. On window.py's private display, with a made-up song.

    python golden/app/checked_look.py APP GUARD SCRATCH      (as window.py; under a minute)
"""

import json
import subprocess
import sys
import time

import window
from window import SCRATCH, Desk, Mood, ok
import gig_world
import learn
import life  # window.py found it


def main():
    sys.argv[1:] = [str(window.APP), str(SCRATCH / "unused")]  # as checked.py reads them
    import checked
    with Desk() as desk:
        desk.tell("output", "HEADLESS-1", "resolution", "3802x2074", "scale", "1.6")
        c = life.Case("checked")
        window.plug(c)
        try:
            learn.world(c.dir)
            uv = c.dir / "bin/uv"  # else the app fetches the song tools into this empty home
            uv.write_text("#!/bin/sh\nexit 1\n")
            uv.chmod(0o755)
            stems = c.dir / "Projects/shorts/records/stems/made-alpha"
            r = subprocess.run([str(window.APP), "songs", "one", str(learn.REPO), json.dumps({"do": "notes", "song": "made-alpha"})], env=c.env, capture_output=True, text=True, check=True)
            checked.check_file(stems, json.loads(r.stdout)["notes"]["notes"])
            m = Mood(desk, "checked", "look=forge", "made-up=0", "open=notes", case=c)
            ok("Notes opens", m.until("/notes |", 15), m.at())
            time.sleep(2.5)
            desk.picture("notes")
            desk.click(752 * 1200 / 2376, 485 * 700 / 1296)  # the mended note: hands.py counts on a 1200x700 display
            time.sleep(0.8)
            desk.picture("notes-picked")
            m.p.terminate()
            ok("it ends", m.ends(12) == 0)
            for page in ("learn-stage", "gig"):
                m = Mood(desk, page, "look=forge", "made-up=0", f"open={page}", case=c)
                ok(f"{page} opens", m.until("rig live", 15), m.at())
                time.sleep(3.0)
                desk.picture(page)
                if page == "gig":
                    desk.key("Return")  # the song itself: its first bars
                    time.sleep(1.2)
                    desk.picture("gig-song")
                m.p.terminate()
                ok(f"{page} ends", m.ends(12) == 0)
            time.sleep(0.5)
            ok("nothing is left", not window.left(c), window.left(c))
        finally:
            c.close()
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
