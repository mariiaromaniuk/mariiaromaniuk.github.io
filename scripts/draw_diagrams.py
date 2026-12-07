#!/usr/bin/env python3
"""Draw the blog's diagrams as SVG, all in one style.

Usage (from the repo root):  python3 scripts/draw_diagrams.py

Each diagram is written next to the picture it replaces, with the same
name and an .svg extension (assets/blog/<slug>/<name>.svg). The importer
(import_substack.py) puts that SVG straight into the page instead of the
picture, and this script does the same for the pages already there.

The SVGs carry no colors or fonts of their own: they use classes styled in
styles.css (.dg ...), so they follow the site's fonts and light/dark theme.
Style rules for all diagrams:
  - 720 units wide: one unit is one pixel when the post column is full width
  - thin rounded outlines, labels in Inter, titles in Inter Tight
  - one accent color (the site pink) for the thing to look at
"""
import glob
import html
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = 720
LINE = 1.3   # line height, in font sizes


def esc(s):
    return html.escape(s, quote=True)


class Diagram:
    def __init__(self, height, label, size=12):
        self.h = height
        self.label = label   # what a screen reader says
        self.size = size     # font size of plain labels
        self.parts = []

    # ---------- text ----------
    def text(self, x, y, s, cls="", anchor="start", size=None, rotate=None):
        """One or more lines (split on \\n); y is the first line's baseline."""
        size = size or self.size
        lines = s.split("\n")
        attrs = ' class="%s"' % cls if cls else ""
        if anchor != "start":
            attrs += ' text-anchor="%s"' % anchor
        if size != 12:
            attrs += ' font-size="%g"' % size
        if rotate is not None:
            attrs += ' transform="rotate(%g %g %g)"' % (rotate, x, y)
        if len(lines) == 1:
            self.parts.append('<text x="%g" y="%g"%s>%s</text>' % (x, y, attrs, esc(s)))
            return
        spans = "".join('<tspan x="%g" dy="%g">%s</tspan>' % (x, 0 if i == 0 else size * LINE, esc(t))
                        for i, t in enumerate(lines))
        self.parts.append('<text x="%g" y="%g"%s>%s</text>' % (x, y, attrs, spans))

    def centered(self, cx, cy, s, cls="", size=None):
        """Lines centered on (cx, cy)."""
        size = size or self.size
        n = s.count("\n") + 1
        first = cy - (n - 1) * size * LINE / 2 + size * 0.35
        self.text(cx, first, s, cls, "middle", size)

    def title(self, s, sub=None):
        self.text(0, 18, s, "t-title")
        if sub:
            self.text(0, 40, s=sub, cls="t-muted")

    # ---------- shapes ----------
    def box(self, x, y, w, h, label=None, cls="", rx=8, size=None):
        self.parts.append('<rect class="box %s" x="%g" y="%g" width="%g" height="%g" rx="%g"/>'
                          % (cls, x, y, w, h, rx))
        if label:
            self.centered(x + w / 2, y + h / 2, label, "t-accent" if "accent" in cls else "", size)

    def card(self, x, y, w, h, head, body, cls="", rx=8):
        """A box with a bold heading and muted text, left aligned."""
        self.box(x, y, w, h, cls=cls, rx=rx)
        self.text(x + 16, y + 26, head, "t-strong" + (" t-accent" if "accent" in cls else ""), size=13)
        self.text(x + 16, y + 46, body, "t-muted")

    def area(self, d, cls=""):
        self.parts.append('<path class="area %s" d="%s"/>' % (cls, d))

    def cylinder(self, x, y, w, h, label, cls="", size=None):
        rx, ry = w / 2, 6
        body = ("M%g,%g v%g a%g,%g 0 0 0 %g,0 v%g a%g,%g 0 0 0 %g,0 z"
                % (x, y + ry, h - 2 * ry, rx, ry, w, -(h - 2 * ry), rx, ry, -w))
        self.parts.append('<path class="box %s" d="%s"/>' % (cls, body))
        self.parts.append('<path class="ln-edge %s" d="M%g,%g a%g,%g 0 0 0 %g,0"/>'
                          % (cls, x, y + ry, rx, ry, w))
        self.centered(x + w / 2, y + h / 2 + ry / 2, label, "t-accent" if "accent" in cls else "", size)

    def cloud(self, cx, cy, label, cls="", size=None):
        d = ("M%g,%g h46 a12,12 0 0 0 1,-24 a16,16 0 0 0 -29,-9 a14,14 0 0 0 -24,9 a12,12 0 0 0 6,24 z"
             % (cx - 23, cy + 16))
        self.parts.append('<path class="box %s" d="%s"/>' % (cls, d))
        self.centered(cx, cy + 4, label, "t-accent" if "accent" in cls else "", size)

    def dot(self, x, y, r=5, cls=""):
        self.parts.append('<circle class="dot %s" cx="%g" cy="%g" r="%g"/>' % (cls, x, y, r))

    # ---------- lines ----------
    def line(self, pts, cls="", end=True, start=False, radius=6):
        """A line through pts with rounded corners and arrowheads."""
        pts = [list(p) for p in pts]
        head = 7
        if end:
            pts[-1] = _towards(pts[-1], pts[-2], head - 1)
        if start:
            pts[0] = _towards(pts[0], pts[1], head - 1)
        d = "M%g,%g" % tuple(pts[0])
        for i in range(1, len(pts) - 1):
            r = min(radius, _dist(pts[i - 1], pts[i]) / 2, _dist(pts[i], pts[i + 1]) / 2)
            a = _towards(pts[i], pts[i - 1], r)
            b = _towards(pts[i], pts[i + 1], r)
            d += " L%g,%g Q%g,%g %g,%g" % (a[0], a[1], pts[i][0], pts[i][1], b[0], b[1])
        d += " L%g,%g" % tuple(pts[-1])
        self.parts.append('<path class="ln %s" d="%s"/>' % (cls, d))
        if end:
            self._head(pts[-2], pts[-1], head, cls)
        if start:
            self._head(pts[1], pts[0], head, cls)

    def _head(self, frm, to, size, cls):
        ang = math.atan2(to[1] - frm[1], to[0] - frm[0])
        tip = (to[0] + math.cos(ang) * (size - 1), to[1] + math.sin(ang) * (size - 1))
        l = (tip[0] - size * math.cos(ang) + size * 0.45 * math.sin(ang),
             tip[1] - size * math.sin(ang) - size * 0.45 * math.cos(ang))
        r = (tip[0] - size * math.cos(ang) - size * 0.45 * math.sin(ang),
             tip[1] - size * math.sin(ang) + size * 0.45 * math.cos(ang))
        self.parts.append('<path class="head %s" d="M%.1f,%.1f L%.1f,%.1f L%.1f,%.1f z"/>'
                          % (cls, tip[0], tip[1], l[0], l[1], r[0], r[1]))

    def rule(self, x1, y1, x2, y2, cls=""):
        self.parts.append('<path class="ln %s" d="M%g,%g L%g,%g"/>' % (cls, x1, y1, x2, y2))

    def svg(self, name):
        """name (the file's name without .svg) lets a re-run find it in a page."""
        return ('<svg class="dg" data-name="%s" viewBox="0 0 %d %d" role="img" aria-label="%s" '
                'xmlns="http://www.w3.org/2000/svg">\n%s\n</svg>\n'
                % (esc(name), W, self.h, esc(self.label), "\n".join(self.parts)))


def _dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _towards(p, q, d):
    """The point d along the way from p to q."""
    n = _dist(p, q) or 1
    return [p[0] + (q[0] - p[0]) * d / n, p[1] + (q[1] - p[1]) * d / n]


# =====================================================================
# Attention is all you need
# =====================================================================

def flow_channel():
    g = Diagram(430, "Flow model: challenge against skills. High challenge with low skill is anxiety, "
                     "low challenge with high skill is boredom, both low is apathy, and the band "
                     "where they match is flow.")
    x0, x1, y0, y1 = 110, 640, 20, 370          # plot area, y0 is the top

    def p(u, v):
        return x0 + u * (x1 - x0), y1 - v * (y1 - y0)

    band = [(0, 0), (0.4, 0), (1, 0.63), (1, 1), (0.6, 1), (0, 0.37)]
    g.area("M" + " L".join("%g,%g" % p(*q) for q in band) + " z", "accent")
    g.rule(*p(0.29, 0), *p(0.29, 1), "dash faint")
    g.rule(*p(0, 0.26), *p(1, 0.26), "dash faint")
    g.line([p(0, 0.37), p(0.6, 1)])
    g.line([p(0.4, 0), p(1, 0.63)])
    g.line([p(0, 0), p(0, 1.04)])
    g.line([p(0, 0), p(1.04, 0)])
    g.centered(*p(0.15, 0.92), "Anxiety", size=14)
    g.centered(*p(0.86, 0.12), "Boredom", size=14)
    g.centered(*p(0.145, 0.12), "Apathy", size=14)
    g.centered(*p(0.52, 0.56), "Flow", "t-strong t-accent", size=18)
    g.text(x0 - 12, y0 + 6, "High", "t-muted", "end")
    g.text(x0 - 12, y1, "Low", "t-muted", "end")
    g.text(x0, y1 + 24, "Low", "t-muted")
    g.text(x1, y1 + 24, "High", "t-muted", "end")
    g.text((x0 + x1) / 2, y1 + 44, "Skills", "t-strong", "middle", 13)
    g.text(x0 - 34, (y0 + y1) / 2, "Challenge", "t-strong", "middle", 13, rotate=-90)
    return g


# =====================================================================
# System design: chat application
# One layout for all five steps; each step adds parts, drawn in accent.
# =====================================================================

COL = dict(user=(0, 52), lb1=(76, 52), sd=(152, 64), ws=(238, 70), lb2=(328, 52),
           svc=(404, 76), grp=(500, 60), store=(584, 64), kafka=(672, 48))
SERVICES = {"wsm": (40, "WebSocket\nmanager"), "msg": (112, "Message\nservice"),
            "gmh": (184, "Group\nmessage\nhandler"), "usr": (256, "User\nservice"),
            "asset": (328, "Asset\nservice")}
STORES = {"redis": (40, 48, "Database\n(Redis)"), "data": (112, 48, "Data\nstore"),
          "ugdb": (176, 52, "User group\nDB (SQL)"), "cache": (240, 56, "Redis\ncache\nserver"),
          "udb": (304, 48, "User DB\n(SQL)"), "blob": (368, 48, "Blob\nstorage")}
STAGES = [
    {"wsm", "redis"},
    {"msg", "data", "kafka"},
    {"gmh", "grp", "ugdb", "cache"},
    {"usr", "udb"},
    {"asset", "blob", "cdn"},
]


def chat_stage(n, label):
    have = set().union(*STAGES[:n])
    new = STAGES[n - 1]
    bottom = {1: 64, 2: 136, 3: 268, 4: 328, 5: 428}[n]
    g = Diagram(max(bottom, 322) + 8, label, size=11)

    def c(name):
        return "accent" if name in new else ""

    def col(name):
        return COL[name]

    # left half: the same in every step
    ux, uw = col("user")
    for i, (cy, who) in enumerate([(100, "User A"), (260, "User B")]):
        g.box(ux, cy - 24, uw, 48, who)
        g.line([(ux + uw, cy), (col("lb1")[0], cy)])
        g.line([(col("lb1")[0] + col("lb1")[1], cy), (col("sd")[0], cy)])
        g.line([(col("sd")[0] + col("sd")[1], cy), (col("ws")[0], cy)])
        g.line([(col("ws")[0] + col("ws")[1], cy), (col("lb2")[0], cy)])
        wx, ww = col("ws")
        g.box(wx, cy - 24, ww, 48, "WebSocket\nserver %d" % (i + 1))
        g.box(wx + 6, cy + 32, ww - 12, 28, "Cache", rx=14)
    g.box(*col("lb1")[:1], 60, col("lb1")[1], 240, "Load\nbalancer")
    g.box(*col("sd")[:1], 60, col("sd")[1], 240, "Service\ndiscovery\n(Zookeeper)")
    g.box(*col("lb2")[:1], 60, col("lb2")[1], 240, "Load\nbalancer")

    # bus from the second load balancer to every service
    sx, sw = col("svc")
    ys = [SERVICES[s][0] for s in SERVICES if s in have]
    bus = sx - 12
    g.line([(col("lb2")[0] + col("lb2")[1], 180), (bus, 180)], end=False)
    g.rule(bus, min(ys + [180]), bus, max(ys + [180]))
    for s, (cy, name) in SERVICES.items():
        if s in have:
            g.line([(bus, cy), (sx, cy)], c(s))
            g.box(sx, cy - 26, sw, 52, name, c(s))

    gx, gw = col("grp")
    tx, tw = col("store")
    for s, (cy, h, name) in STORES.items():
        if s in have:
            g.cylinder(tx, cy - h / 2, tw, h, name, c(s))
    if "kafka" in have:
        kx, kw = col("kafka")
        g.box(kx, 14, kw, 270, "Kafka\nqueue", c("kafka"))

    right = sx + sw
    if "wsm" in have:
        g.line([(right, 40), (tx, 40)], c("redis"))
    if "msg" in have:
        g.line([(right, 100), (right + 12, 100), (right + 12, 76), (col("kafka")[0], 76)], c("kafka"))
        g.line([(right, 118), (tx, 118)], c("data"))
    if "gmh" in have:
        g.line([(right, 172), (right + 10, 172), (right + 10, 143), (col("kafka")[0], 143)], c("gmh"))
        g.line([(right, 196), (gx, 196)], c("grp"))
        g.box(gx, 184, gw, 48, "Group\nservice", c("grp"))
        g.line([(gx + gw, 200), (gx + gw + 12, 200), (gx + gw + 12, 180), (tx, 180)], c("ugdb"))
        g.line([(gx + gw, 220), (gx + gw + 12, 220), (gx + gw + 12, 236), (tx, 236)], c("cache"))
    if "usr" in have:
        g.line([(right, 250), (tx, 250)], c("usr"))
        g.line([(right, 266), (right + 56, 266), (right + 56, 304), (tx, 304)], c("udb"))
    if "asset" in have:
        g.line([(right, 340), (right + 68, 340), (right + 68, 368), (tx, 368)], c("blob"))
        g.line([(sx + sw / 2, 354), (sx + sw / 2, 388)], c("cdn"))
        g.cloud(sx + sw / 2, 404, "CDN", c("cdn"))
    return g


CHAT_LABELS = [
    "Users A and B connect through a load balancer and service discovery (Zookeeper) to WebSocket "
    "servers with caches, then a second load balancer to a WebSocket manager backed by Redis.",
    "Adds a message service that writes to a data store and a Kafka message queue.",
    "Adds a group message handler and a group service, with a user group database and a Redis cache.",
    "Adds a user service with a user database, also using the Redis cache.",
    "Final design: adds an asset service that stores media in blob storage and serves it through a CDN.",
]


# =====================================================================
# The future is hybrid
# =====================================================================

def design_engineering():
    g = Diagram(270, "Before: a small design team next to a large engineering team. After: design "
                     "and engineering overlap, and the overlap is design engineering.")
    g.box(10, 111, 72, 48, "Design")
    g.line([(82, 135), (126, 135)], start=True)
    g.box(126, 25, 220, 220, "Engineering", rx=28)
    g.line([(372, 135), (420, 135)], "strong")
    r = 24
    dx, dy, s = 440, 90, 170       # design square
    ex, ey = 530, 10               # engineering square
    g.box(dx, dy, s, s, rx=r)
    g.box(ex, ey, s, s, rx=r)
    # the overlap: the right part of design inside engineering
    ox1, oy1, ox2, oy2 = ex, dy, dx + s, ey + s
    g.area("M%g,%g H%g Q%g,%g %g,%g V%g H%g Q%g,%g %g,%g z" % (
        ox1, oy1, ox2 - r, ox2, oy1, ox2, oy1 + r, oy2, ox1 + r, ox1, oy2, ox1, oy2 - r), "accent")
    g.centered(ex + s - 50, ey + 36, "Engineering")
    g.centered(dx + 44, dy + s - 28, "Design")
    g.centered((ox1 + ox2) / 2, (oy1 + oy2) / 2, "Design\nengineering", "t-accent t-strong")
    return g


def tools_timeline():
    rows = [(1980, "HyperCard", "Adobe PageMaker"), (1990, "NeXT IB", "QuarkXPress"),
            (2000, "Flash", "Photoshop"), (2010, "jQuery", "Sketch"), (2020, "React", "Figma")]
    g = Diagram(430, "Engineering and design tools moving closer over time: HyperCard and PageMaker "
                     "in 1980, NeXT IB and QuarkXPress in 1990, Flash and Photoshop "
                     "in 2000, jQuery and Sketch in 2010, React and Figma in 2020, and by 2023 one "
                     "set of tools: Next.js, Bubble, Retool, Figma Dev and others.")
    cx, pw, ph = W / 2, 140, 32
    g.box(cx - 150, 28, 300, ph, "Next.js, Bubble, Retool, Figma Dev, etc.", "accent", rx=16)
    g.text(cx, 80, "2023", "t-strong t-accent", "middle", 13)
    for k, (year, eng, des) in enumerate(reversed(rows)):     # 2020 at the top
        y = 112 + 58 * k
        d = 56 + 38 * k
        g.box(cx - d - pw, y, pw, ph, eng, rx=16)
        g.box(cx + d, y, pw, ph, des, rx=16)
        g.line([(cx - d, y + ph / 2), (cx - 26, y + ph / 2)], "dash faint", end=False)
        g.line([(cx + 26, y + ph / 2), (cx + d, y + ph / 2)], "dash faint", end=False)
        g.text(cx, y + ph / 2 + 4.5, str(year), "t-strong", "middle", 13)
    last = 56 + 38 * (len(rows) - 1) + pw / 2
    g.text(cx - last, 420, "Engineering tools", "t-muted", "middle")
    g.text(cx + last, 420, "Design tools", "t-muted", "middle")
    return g


# =====================================================================
# How to make your agent time travel
# =====================================================================

def payroll_timeline():
    g = Diagram(300, "Timeline: the live run on October 31 gave no an 8% chance. The November 6 "
                     "data release reported October payrolls up 165,000. A replay with the same "
                     "cutoff saw that report through search results and gave no a 94% chance.")
    g.title("The replay saw a report published six days after its cutoff")
    ay = 176
    g.line([(0, ay), (712, ay)])
    g.text(712, ay + 22, "time", "t-muted", "end")
    g.card(20, 64, 210, 60, "Live run, Oct 31", "Gives “no” an 8% chance")
    g.rule(125, 124, 125, ay)
    g.dot(125, ay, 5, "strong")
    g.text(125, ay + 24, "Cutoff", "t-strong", "middle", 13)
    g.card(270, 220, 220, 60, "Nov 6 data release", "October payrolls +165,000")
    g.rule(380, ay, 380, 220)
    g.dot(380, ay, 4.5)
    g.card(490, 64, 210, 60, "Replay, same cutoff", "Gives “no” a 94% chance")
    g.rule(560, 124, 560, ay)
    g.dot(560, ay, 4.5)
    g.line([(490, 250), (650, 250), (650, 124)], "accent dash")
    g.text(638, 222, "leaks in through\nsearch results", "t-accent", "end")
    return g


def leak_bars():
    g = Diagram(220, "Of 196 replays using Google search with the before: date filter, 129 (66%) "
                     "saw post-cutoff information and 47 (24%) got a better forecast from the leak.")
    g.title("Two in three replays saw the future, and one in four got a boost from it",
            "Google search with the before: date filter, 196 historical reruns")
    x0, full = 228, 400
    for i, (name, n, cls) in enumerate([("Replays run", 196, ""), ("Saw post-cutoff information", 129, ""),
                                        ("Leak improved the forecast", 47, "accent")]):
        y = 80 + 44 * i
        g.text(x0 - 14, y + 18, name, "t-strong t-accent" if cls else "", "end", 13)
        w = full * n / 196
        g.parts.append('<rect class="bar %s" x="%g" y="%g" width="%g" height="28" rx="4"/>'
                       % (cls, x0, y, w))
        value = "%d" % n if n == 196 else "%d (%d%%)" % (n, round(100 * n / 196))
        g.text(x0 + w + 10, y + 18, value, "t-accent" if cls else "t-muted", size=13)
    return g


def sealed_harness():
    g = Diagram(400, "A sealed sandbox pinned to the cutoff 2026-10-31T11:13Z holds the agent and its "
                     "tools, a pinned clock and a sealed network. The agent sends queries to "
                     "time-gated search and URLs to point-in-time fetch; the live web is blocked.")
    g.title("The agent sees only what existed at the cutoff instant")
    g.area("M12,52 h380 a12,12 0 0 1 12,12 v316 a12,12 0 0 1 -12,12 h-380 a12,12 0 0 1 -12,-12 "
           "v-316 a12,12 0 0 1 12,-12 z")
    g.text(20, 80, "Sealed sandbox · cutoff 2026-10-31T11:13Z", "t-strong", size=13)
    g.card(20, 96, 364, 76, "Agent and its tools", "Search, fetch, shell, code execution")
    g.card(20, 188, 364, 76, "1. Pinned clock", "Every process reads the cutoff as “now”")
    g.card(20, 280, 364, 76, "2. Network sealed", "Only the two time-gated services are reachable")
    g.card(476, 96, 244, 76, "3a. Time-gated search", "Index, titles and snippets\nas they stood at the cutoff")
    g.card(476, 188, 244, 76, "3b. Point-in-time fetch", "Page captures from the cutoff\nor earlier, else a clean miss")
    g.card(476, 280, 244, 76, "Live web", "Never reached during the eval", "accent dash")
    g.line([(384, 122), (476, 122)])
    g.text(430, 114, "queries", "t-muted", "middle")
    g.line([(384, 148), (424, 148), (424, 222), (476, 222)])
    g.text(450, 214, "URLs", "t-muted", "middle")
    g.line([(384, 318), (476, 318)], "accent dash", end=False)
    g.text(430, 306, "blocked", "t-accent", "middle")
    g.parts.append('<path class="ln accent thick" d="M422,310 l16,16 M438,310 l-16,16"/>')
    return g


def options_quadrant():
    g = Diagram(450, "Search setups placed by coverage and how leak-free they are. A fixed document "
                     "collection is clean but thin. A purpose-built point-in-time engine is clean "
                     "with full coverage, the goal. Archive-backed search is in between. "
                     "Date-filtered live search has coverage but leaks.")
    g.title("Your options for time-gated search",
            "Every setup trades leak-free results against coverage of the web as it stood at the cutoff")
    x0, x1, y0, y1 = 24, 716, 70, 380   # axis labels sit at the left edge, like the other diagrams
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    g.area("M%g,%g H%g V%g H%g z" % (xm, y0, x1, ym, xm), "accent")
    g.text(x1 - 12, y0 + 22, "Goal: block the future, keep the past", "t-accent", "end")
    g.rule(xm, y0, xm, y1, "dash faint")
    g.rule(x0, ym, x1, ym, "dash faint")
    g.line([(x0, y1), (x0, y0 - 6)])
    g.line([(x0, y1), (x1 + 2, y1)])

    def option(x, y, head, body, right=True, cls=""):
        g.dot(x, y, 7, cls or "strong")
        tx = x + 16 if right else x - 16
        a = "start" if right else "end"
        g.text(tx, y - 2, head, "t-strong" + (" t-accent" if cls else ""), a, 13)
        g.text(tx, y + 16, body, "t-muted", a)

    option(100, 116, "Fixed document collection", "Reproducible and cheap, but not the open web")
    option(680, 132, "Purpose-built point-in-time engine", "Best fidelity; costly to build or buy",
           right=False, cls="accent")
    option(408, 268, "Archive-backed search", "Better, but archive gaps and live snippets")
    option(680, 344, "Date-filtered live search", "Easy, but leaked in 66% of reruns in one test", right=False)
    g.text(x0, y1 + 20, "Thin", "t-muted")
    g.text(x1, y1 + 20, "Full", "t-muted", "end")
    g.text(xm, y1 + 20, "Coverage →", "t-strong", "middle", 13)
    g.text(x0 - 12, y0 + 6, "Clean", "t-muted", "end", rotate=-90)
    g.text(x0 - 12, y1, "Leaky", "t-muted", "start", rotate=-90)
    g.text(x0 - 12, ym, "Leak-free →", "t-strong", "middle", 13, rotate=-90)
    g.text(0, 440, "Positions are qualitative, based on the trade-offs described in this article",
           "t-muted", size=11)
    return g


def gap_to_live():
    g = Diagram(244, "Gap to live, the replay's Brier score minus the live run's. Below 0 the replay "
                     "beats live, almost always because future information leaks in. Above 0 it "
                     "does worse because the archive is too thin. 0 matches what was knowable live.")
    g.title("A replay should land on zero: below means leaks, above means thin coverage",
            "Gap to live = replay Brier score minus live Brier score (lower Brier is better)")
    g.card(0, 68, 340, 60, "Below 0: replay beats live", "Almost always future information leaking in", "accent")
    g.card(380, 68, 340, 60, "Above 0: replay does worse", "Archive too thin; the agent is starved")
    g.line([(170, 128), (170, 152)], "accent")
    g.line([(550, 128), (550, 152)])
    ly = 170
    g.line([(4, ly), (716, ly)], start=True)
    g.text(4, ly - 10, "−", "t-muted", size=16)
    g.text(716, ly - 10, "+", "t-muted", "end", 16)
    g.dot(360, ly, 7, "strong")
    g.text(360, ly + 30, "0: matches what was knowable live", "t-strong", "middle", 13)
    g.text(360, ly + 48, "The goal for a leak-free, well-covered setup", "t-muted", "middle")
    return g


def three_modes():
    g = Diagram(226, "Three ways to run each task: no search shows what the model already knows; "
                     "time-gated search is the real eval; unrestricted live search proves the task "
                     "would leak. A sound eval shows a clear gap between the last two.")
    g.title("A sound eval shows a clear gap between time-gated and live search")
    cards = [("1. No search", "Shows what the model\nalready knows from training",
              "Healthy: low score. High means\nthe questions are contaminated", ""),
             ("2. Time-gated search", "Your real eval: search and\nfetch sealed at the cutoff",
              "Healthy: close to the score\nof the original live run", "accent"),
             ("3. Unrestricted live search", "Proves the task would leak\nif left unguarded",
              "Healthy: clearly higher than\nmode 2. Equal means a leaky gate", "")]
    for i, (head, body, healthy, cls) in enumerate(cards):
        x, y, w = i * 246, 40, 228
        g.card(x, y, w, 180, head, body, cls)
        g.rule(x + 16, y + 98, x + w - 16, y + 98, "faint")
        g.text(x + 16, y + 126, healthy, "t-muted")
    return g


# =====================================================================

DIAGRAMS = {
    "attention-is-all-you-need/3b08971e-6ba9-4955-89e0-4f30db089e8c_2112x1112": flow_channel,
    "system-design-chat-application/3a4467cb-9d14-46e9-a223-bc3d9d4e7b36_1600x586": lambda: chat_stage(1, CHAT_LABELS[0]),
    "system-design-chat-application/61dab3e7-e0b6-4e7f-ba6f-f5b74b790c87_1600x522": lambda: chat_stage(2, CHAT_LABELS[1]),
    "system-design-chat-application/cd6d7f6e-14f8-40e3-b12a-4d4485b06943_1600x529": lambda: chat_stage(3, CHAT_LABELS[2]),
    "system-design-chat-application/4cca0c8e-8555-4b83-bd0b-50a351cb8142_1600x633": lambda: chat_stage(4, CHAT_LABELS[3]),
    "system-design-chat-application/7f5d7237-e705-41f9-971b-e41f8b5cec52_1600x797": lambda: chat_stage(5, CHAT_LABELS[4]),
    "the-future-is-hybrid/49f5f272-7672-4b98-86d0-b9484f134c74_2178x890": design_engineering,
    "the-future-is-hybrid/07763c2b-1457-4e3c-ac64-a5aa35917fe7_1456x791": tools_timeline,
    "how-to-make-your-agent-time-travel/ac59ced4-a54e-4541-aee3-b0ab3067fcb6_1344x508": payroll_timeline,
    "how-to-make-your-agent-time-travel/18d2fd62-3b6b-427d-8343-98ee104768a5_1344x472": leak_bars,
    "how-to-make-your-agent-time-travel/f313b35e-b534-4dce-a457-ddd1b7a23c20_1344x748": sealed_harness,
    "how-to-make-your-agent-time-travel/6ce80dd5-c220-466d-826b-319b74a32334_1728x960": options_quadrant,
    "how-to-make-your-agent-time-travel/cc3e0548-0459-4540-b9de-28f090e15c7c_1344x430": gap_to_live,
    "how-to-make-your-agent-time-travel/41a71070-1c73-412f-b873-ff44607440b9_1344x438": three_modes,
}


def inline_into_pages():
    """Put each diagram in the existing pages: in place of the picture it
    redraws, or of an earlier version of itself."""
    for page in glob.glob(os.path.join(ROOT, "blog", "*", "index.html")):
        s = open(page).read()

        def swap(m):
            src = m.group(1)
            svg = os.path.normpath(os.path.join(os.path.dirname(page), os.path.splitext(src)[0] + ".svg"))
            return open(svg).read().strip() if os.path.exists(svg) else m.group(0)

        def refresh(m):
            svg = os.path.join(os.path.dirname(page), "..", "..", "assets", "blog",
                               os.path.basename(os.path.dirname(page)), m.group(1) + ".svg")
            return open(svg).read().strip() if os.path.exists(svg) else m.group(0)

        new = re.sub(r'<img (?:class="[^"]*" )?src="([^"]+\.png)"[^>]*>', swap, s)
        new = re.sub(r'<svg class="dg"(?: data-name="([^"]+)")?.*?</svg>',
                     lambda m: refresh(m) if m.group(1) else m.group(0), new, flags=re.S)
        if new != s:
            open(page, "w").write(new)
            print("updated", os.path.relpath(page, ROOT))


def main():
    for name, draw in DIAGRAMS.items():
        path = os.path.join(ROOT, "assets", "blog", name + ".svg")
        with open(path, "w") as f:
            f.write(draw().svg(os.path.basename(name)))
    print("drew %d diagrams" % len(DIAGRAMS))
    inline_into_pages()


if __name__ == "__main__":
    main()
