#!/usr/bin/env python3
"""Shrink README screenshots in docs/images to keep the repository light.

Usage: python3 tools/shrink_images.py [png ...]   (default: docs/images/*.png)

Each image is resized so it is at most MAX_WIDTH pixels wide (Lanczos, the
1600 px test screenshots become 1000 px), then quantised to a palette with
pngquant (quality 65 to 90, falls back to Pillow's quantiser when pngquant is
not installed). Already small images are left as they are. Run it after
copying fresh screenshots from tests/out/ into docs/images/.
"""
import glob
import os
import shutil
import subprocess
import sys

from PIL import Image

MAX_WIDTH = 1000
MAX_WIDTH_WIDE = 1500  # side by side panels such as knut_profiles.png


def shrink(path):
    before = os.path.getsize(path)
    im = Image.open(path)
    if im.mode == "P":
        return before, before  # already quantised by an earlier run
    im = im.convert("RGB")
    limit = MAX_WIDTH_WIDE if im.width > 2 * im.height else MAX_WIDTH
    if im.width > limit:
        h = round(im.height * limit / im.width)
        im = im.resize((limit, h), Image.LANCZOS)
    im.save(path, optimize=True)
    if shutil.which("pngquant"):
        subprocess.run(["pngquant", "--force", "--skip-if-larger",
                        "--quality", "65-90", "--speed", "1",
                        "--ext", ".png", path], check=False)
    else:
        im.quantize(colors=128, method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)
    return before, os.path.getsize(path)


def main(argv):
    paths = argv or sorted(glob.glob(os.path.join(
        os.path.dirname(__file__), "..", "docs", "images", "*.png")))
    tb = ta = 0
    for p in paths:
        b, a = shrink(p)
        tb += b
        ta += a
        print(f"{os.path.basename(p)}: {b // 1024} KiB -> {a // 1024} KiB")
    print(f"total: {tb // 1024} KiB -> {ta // 1024} KiB")


if __name__ == "__main__":
    main(sys.argv[1:])
