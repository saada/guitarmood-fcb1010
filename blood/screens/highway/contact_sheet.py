"""python contact_sheet.py HIGHWAY DEMO.json AT OUT.png: eight frames of the hit at AT seconds, cropped to the anvil, each with its time."""
import subprocess
import sys
import tempfile

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

exe, demo, at, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
app = QGuiApplication(["sheet", "-platform", "offscreen"])
W, H = 480, 610
sheet = QImage(4 * W, 2 * (H + 30), QImage.Format.Format_RGB32)
sheet.fill(QColor("#000000"))
p = QPainter(sheet)
p.setFont(QFont("JetBrainsMono Nerd Font", 13))
p.setPen(QColor("#ffffff"))
with tempfile.TemporaryDirectory(dir=sys.argv[5]) as tmp:
    for i, ms in enumerate([-400, -200, -60, 10, 50, 100, 180, 320]):
        subprocess.run([exe, demo, "shot", f"{tmp}/{i}.png", str(at + ms / 1000), "forge"], check=True, stdout=subprocess.DEVNULL)
        x, y = i % 4 * W, i // 4 * (H + 30)
        p.drawImage(x, y + 30, QImage(f"{tmp}/{i}.png"), 0, 90, W - 6, H)
        p.drawText(QRect(x + 8, y, W, 30), Qt.AlignmentFlag.AlignVCenter, f"{ms:+d} ms")
p.end()
sheet.save(out)
