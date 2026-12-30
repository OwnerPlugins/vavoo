# -*- coding: utf-8 -*-
"""Draw Classic's backgrounds: skin/images*/<name>_<W>x<H>.jpg.

Every <ePixmap> of a Classic skin (skin/hd, fhd, wqhd) whose picture is
in skin/images (HD) or skin/images_new (Full HD, WQHD) is a background,
and every background choice (<name>.png there, not default*) gets a
picture of its own for each size a skin declares: opaque (flattened over
the skins' #181b2e), scaled to the width, cut to the height - Enigma2
then neither blends nor cuts nor scales it (1.98: an alpha channel and
pictures 2 px taller than the widget made the screens flicker on
OpenPLi). ui_base.apply_selected_background() puts the chosen one in.

A tool, not a test (run_tests.py does not run it); it needs Pillow:

    pip install pillow
    python3 tests/make_backgrounds.py [--force]

Only the pictures that are missing are drawn (--force: all of them).
Change a background's size in a skin, or add a choice, and run it again.
"""
from __future__ import print_function
import argparse
import glob
import os
import re
import sys

try:
    from PIL import Image
except ImportError as e:
    print("Pillow is needed: pip install pillow (%s)" % e)
    sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
SKIN = os.path.join(HERE, os.pardir, "usr", "lib", "enigma2", "python",
                    "Plugins", "Extensions", "vavoo", "skin")
FOLDERS = ("images", "images_new")
BACKGROUND = (0x18, 0x1b, 0x2e)          # the skins' backgroundColor
QUALITY = 88

PIXMAP_RE = re.compile(r'<ePixmap\b[^>]*>')
ATTR_RE = re.compile(r'\b(pixmap|size)="([^"]*)"')


def sizes_wanted():
    """{folder: set((width, height))} from every Classic skin."""
    wanted = {}
    for path in sorted(glob.glob(os.path.join(SKIN, "*", "*.xml"))):
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
        for element in PIXMAP_RE.findall(text):
            attrs = dict(ATTR_RE.findall(element))
            folder = os.path.basename(os.path.dirname(attrs.get("pixmap", "")))
            if folder not in FOLDERS:
                continue
            width, height = [int(n) for n in attrs["size"].split(",")]
            wanted.setdefault(folder, set()).add((width, height))
    return wanted


def choices(folder):
    """The background choices of a folder: <name>.png, not default*
    (ui_base's BakP)."""
    names = []
    for path in sorted(glob.glob(os.path.join(SKIN, folder, "*.png"))):
        name = os.path.basename(path)[:-4]
        if not name.startswith("default"):
            names.append(name)
    return names


def draw(source, width, height):
    """`source` opaque, `width` wide, cut (or filled) to `height`."""
    picture = Image.open(source).convert("RGBA")
    flat = Image.new("RGBA", picture.size, BACKGROUND + (255,))
    flat = Image.alpha_composite(flat, picture).convert("RGB")
    scaled_height = int(round(flat.size[1] * width / float(flat.size[0])))
    if flat.size != (width, scaled_height):
        flat = flat.resize((width, scaled_height), Image.LANCZOS)
    out = Image.new("RGB", (width, height), BACKGROUND)
    out.paste(flat.crop((0, 0, width, min(height, scaled_height))), (0, 0))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--force", action="store_true",
                        help="draw every picture again")
    args = parser.parse_args()
    drawn = kept = 0
    for folder, sizes in sorted(sizes_wanted().items()):
        for name in choices(folder):
            source = os.path.join(SKIN, folder, name + ".png")
            for width, height in sorted(sizes):
                out = os.path.join(
                    SKIN, folder, "%s_%dx%d.jpg" % (name, width, height))
                if os.path.exists(out) and not args.force:
                    kept += 1
                    continue
                draw(source, width, height).save(
                    out, "JPEG", quality=QUALITY, optimize=True)
                drawn += 1
                print("drawn %s/%s" % (folder, os.path.basename(out)))
    print("%d drawn, %d already there" % (drawn, kept))


if __name__ == "__main__":
    main()
