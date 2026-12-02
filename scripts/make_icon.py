"""Generate assets/chronoglass.ico and PNG from the app's vector icon."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chronoglass.ui.icons import make_app_icon


def main() -> int:
    assets = ROOT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    icon = make_app_icon()
    png = assets / "chronoglass.png"
    pix = icon.pixmap(256, 256)
    if not pix.save(str(png), "PNG"):
        print("Could not save PNG", file=sys.stderr)
        return 1
    from PIL import Image

    image = Image.open(png).convert("RGBA")
    ico = assets / "chronoglass.ico"
    image.save(ico, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"png={png} {png.stat().st_size} bytes")
    print(f"ico={ico} {ico.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
