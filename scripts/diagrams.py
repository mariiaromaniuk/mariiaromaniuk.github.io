#!/usr/bin/env python3
"""Give blog diagrams a transparent background instead of white.

Usage (from the repo root):  python3 scripts/diagrams.py
Needs Pillow and numpy:      pip install pillow numpy

A diagram is a PNG whose outer edge is (almost) all white. The white around
the diagram is removed, and so is the white filling its boxes. Small white
details, like white text on a colored label, stay white. Anti-aliased edges
next to the removed white become semi-transparent so lines and text don't
get a white fringe.

Running it again is safe: an image with nothing left to remove is untouched.
import_substack.py calls make_transparent() on every image it downloads and
marks the diagrams with class="diagram" (dark mode inverts their colors).
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHITE = 245         # a pixel this light in every channel counts as background
EDGE_SHARE = 0.98   # share of edge pixels that must be white for a diagram
FRINGE = 3          # px around the background that get softened edges
BIG = 2             # white areas at least 2*BIG+1 px across all ways are removed


def _edge(a):
    return np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])


def make_transparent(path):
    """Make the white background of a diagram transparent, in place.

    Returns True if the image is a diagram (made transparent now or
    earlier), False if it's a photo or illustration and was left alone.
    """
    if not path.lower().endswith(".png"):
        return False
    im = Image.open(path)
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    edge = _edge(a)
    clear = edge[:, 3] == 0              # made transparent on an earlier run
    if (clear | (edge[:, :3].min(1) >= WHITE)).mean() < EDGE_SHARE:
        return False                     # not a white-background diagram

    h, w = a.shape[:2]
    light = (a[..., :3].min(2) >= WHITE) & (a[..., 3] > 0)
    if not light.any():
        return True                      # nothing left to remove

    # the near-white area connected to the picture's edge
    open_ = light | (a[..., 3] == 0)
    mask = Image.new("L", (w + 2, h + 2), 255)   # 1px white frame to start from
    mask.paste(Image.fromarray(np.where(open_, 255, 0).astype(np.uint8)), (1, 1))
    ImageDraw.floodfill(mask, (0, 0), 128)
    outside = np.asarray(mask)[1:-1, 1:-1] == 128

    # big white areas, like the inside of boxes: shrinking the white wipes out
    # thin things (text, white lines); grow what's left back to its full shape
    light_img = Image.fromarray(light.astype(np.uint8) * 255)
    core = np.asarray(light_img.filter(ImageFilter.MinFilter(2 * BIG + 1))) > 0
    big = core
    for size in [2 * BIG + 1] + [3] * 2 * BIG:   # then fill the rounded corners
        grown = Image.fromarray(big.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(size))
        big = (np.asarray(grown) > 0) & light

    background = light & (outside | big)
    if not background.any():
        return True

    # pixels just around the background: unmix the white ("color to alpha")
    grown = Image.fromarray(background.astype(np.uint8) * 255).filter(
        ImageFilter.MaxFilter(2 * FRINGE + 1))
    fringe = (np.asarray(grown) > 0) & ~background
    rgb, alpha = a[..., :3], a[..., 3]
    cover = ((255 - rgb) / 255).max(2)            # how far from white, 0..1
    soft = np.clip(cover, 1e-3, 1)[..., None]
    unmixed = np.clip(255 - (255 - rgb) / soft, 0, 255)
    rgb[fringe] = unmixed[fringe]
    alpha[fringe] = alpha[fringe] * cover[fringe]
    alpha[background] = 0
    rgb[background] = 0

    out = np.dstack([rgb, alpha]).round().astype(np.uint8)
    Image.fromarray(out).save(path, optimize=True)
    return True


def main():
    paths = sys.argv[1:] or sorted(glob.glob(os.path.join(ROOT, "assets", "blog", "*", "*.png")))
    for path in paths:
        if make_transparent(path):
            print("diagram ", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
