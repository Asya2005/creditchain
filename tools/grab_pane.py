"""Знімок області вбудованого браузера Claude (Etherscan тощо): python tools/grab_pane.py ім'я_файлу
Використовується лише для публічних сторінок; область підібрано під поточний розклад вікна."""
import os, sys
from PIL import ImageGrab
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screens")
im = ImageGrab.grab(all_screens=True)
box = (3442, 75, 4472, 1290)
im.crop(box).save(os.path.join(OUT, sys.argv[1] + ".png"))
print("збережено", sys.argv[1])
