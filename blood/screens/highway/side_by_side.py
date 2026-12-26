"""python side_by_side.py TODAY.png BLOOD.png OUT.png: both pictures over each other, and how much of them differs."""
import sys

from PySide6.QtGui import QImage, QPainter

a, b = (QImage(p).convertToFormat(QImage.Format.Format_RGB32) for p in sys.argv[1:3])
assert a.size() == b.size()
off = [max(abs(x - y) for x, y in zip(bytes(a.constScanLine(r)[4 * c:4 * c + 3]), bytes(b.constScanLine(r)[4 * c:4 * c + 3])))
       for r in range(0, a.height(), 2) for c in range(0, a.width(), 2)]
print(f"{100 * sum(d > 32 for d in off) / len(off):.1f} % of the pixels differ by more than 32 of 255, {100 * sum(d > 8 for d in off) / len(off):.1f} % by more than 8")
out = QImage(a.width(), 2 * a.height() + 8, QImage.Format.Format_RGB32)
out.fill(0xFFFFFF)
p = QPainter(out)
p.drawImage(0, 0, a)
p.drawImage(0, a.height() + 8, b)
p.end()
out.save(sys.argv[3])
