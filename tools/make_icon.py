"""Creates k7.ico for the EXE (purple rounded square with K7)."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from PySide6.QtWidgets import QApplication  # noqa: E402
from PIL import Image  # noqa: E402

app = QApplication([])
from k7.ui import make_icon  # noqa: E402

png = os.path.join(os.path.dirname(__file__), "..", "k7.png")
make_icon(256).pixmap(256, 256).save(png, "PNG")
Image.open(png).save(os.path.join(os.path.dirname(__file__), "..", "k7.ico"),
                     sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon ok")
