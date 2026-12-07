#!/usr/bin/env python3
"""Export the blog's diagrams as PNGs with a transparent background.

Usage (from the repo root):  python3 scripts/export_diagrams.py
Needs Google Chrome (it renders the diagrams with the site's fonts).

Writes exports/diagrams/<post>/<n>.png, numbered in the order the diagrams
appear in the post, in the light theme colors at 2x resolution (1504 px wide).
Good for uploading to Substack. The exports folder is not part of the site.
"""
import glob
import os
import re
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "exports", "diagrams")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SCALE = 2     # pixels per unit: 720-unit diagrams become 1440 px plus margins
PAD = 16      # margin so arrowheads and labels at the edges aren't cut off

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@300..400&display=swap">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@500&display=swap">
<style>
:root {{ --text: #222; --muted: #6b6b6b; --accent: #ff0054; --display-font: 'Inter Tight', sans-serif; }}
html, body {{ margin: 0; background: transparent; }}
body {{ padding: {pad}px; width: 720px; }}
{css}
</style></head><body><div class="post-body">{svg}</div></body></html>"""


def diagram_css():
    css = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
    return re.search(r"/\* -+ Diagrams drawn.*?(?=\n\s*/\* diagrams have a transparent)", css, re.S).group(0)


def main():
    if not os.path.exists(CHROME):
        raise SystemExit("Google Chrome not found at " + CHROME)
    css = diagram_css()
    tmp = tempfile.mkdtemp()
    count = 0
    try:
        for page in sorted(glob.glob(os.path.join(ROOT, "blog", "*", "index.html"))):
            post = os.path.basename(os.path.dirname(page))
            svgs = re.findall(r'<svg class="dg".*?</svg>', open(page, encoding="utf-8").read(), re.S)
            if not svgs:
                continue
            folder = os.path.join(OUT, post)
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)
            for n, svg in enumerate(svgs, 1):
                height = float(re.search(r'viewBox="0 0 \d+ ([\d.]+)"', svg).group(1))
                html_path = os.path.join(tmp, "diagram.html")
                with open(html_path, "w", encoding="utf-8") as f:
                    f.write(PAGE.format(pad=PAD, css=css, svg=svg))
                png = os.path.join(folder, "%d.png" % n)
                subprocess.run([
                    CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--user-data-dir=" + os.path.join(tmp, "profile"),
                    "--default-background-color=00000000",
                    "--force-device-scale-factor=%d" % SCALE,
                    "--window-size=%d,%d" % (720 + 2 * PAD, round(height) + 2 * PAD),
                    "--virtual-time-budget=5000",     # let the web fonts load first
                    "--screenshot=" + png, "file://" + html_path,
                ], check=True, capture_output=True)
                count += 1
                print(os.path.relpath(png, ROOT))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("exported %d diagrams" % count)


if __name__ == "__main__":
    main()
