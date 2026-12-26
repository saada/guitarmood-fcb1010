"""Writes golden/app/qr.txt: made-up addresses of every size up to version 6, and segno's code of each.

    python golden/app/qr.py
"""
from pathlib import Path

import segno

out = []
for n in (1, 14, 15, 26, 27, 42, 43, 62, 63, 84, 85, 106):
    for k in range(3):
        text = (f"http://127.0.0.1:{40000 + 7 * n + k}/?c=" + "0f1e2d3c4b5a69788796a5b4c3d2e1f0" * 3)[: n] if k else ("aZ9/?=" * 20)[k:n]
        code = segno.make(text.encode(), mode="byte", error="m", micro=False, boost_error=False)
        if len(text) < 1:
            continue
        out.append(text + " " + "".join("".join("1" if x else "0" for x in row) for row in code.matrix))
Path(__file__).with_name("qr.txt").write_text("\n".join(dict.fromkeys(out)) + "\n")
