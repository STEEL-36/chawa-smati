#!/usr/bin/env python3
"""Generate default Chawa Smati logo PNG for assets/."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "chawa_smati_logo.png"

BLUE = (44, 62, 154, 255)   # #2C3E9A
ORANGE = (241, 110, 34, 255)  # #F16E22


def main() -> int:
    if OUT.is_file() and os.getenv("FORCE_LOGO_REGEN", "").lower() not in ("1", "true", "yes"):
        print(f"Logo already exists at {OUT} — skipping (set FORCE_LOGO_REGEN=1 to overwrite).")
        return 0

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow required: pip install Pillow")
        return 1

    w, h = 512, 512
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 80, 300, 340), fill=BLUE)
    draw.ellipse((180, 120, 460, 400), fill=ORANGE)
    try:
        font = ImageFont.truetype("arial.ttf", 72)
    except OSError:
        font = ImageFont.load_default()
    draw.text((155, 200), "CS", fill=(255, 255, 255, 255), font=font)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
