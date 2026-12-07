#!/usr/bin/env python3
"""Copy posts from the Substack into static pages under /blog.

Usage (from the repo root):  python3 scripts/import_substack.py

Reads https://mromaniuk.substack.com/feed, strips Substack's widgets
(subscribe/share buttons, image toolbars), downloads every image into
assets/blog/<slug>/ and writes:
  blog/index.html          list of posts
  blog/<slug>/index.html   one page per post
Re-running it refreshes everything, so it can be used to sync new posts.
"""
import email.utils
import hashlib
import html
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

try:  # needs Pillow + numpy; without them diagrams keep their white background
    from diagrams import make_transparent
except ImportError:
    make_transparent = None
    print("note: pip install pillow numpy to give diagrams a transparent background")

FEED = "https://mromaniuk.substack.com/feed"
SUBSTACK = "https://mromaniuk.substack.com"
TAGLINE = ("I'm a software engineer with a <span class='nowrap'>multi-disciplinary</span> background across "
           "engineering, design, and&nbsp;product")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (static-site importer)"}

# Substack slugs that don't match the post title get a nicer local URL
SLUG_OVERRIDES = {"coming-soon": "attention-is-all-you-need", "your-agent-read-tomorrows-news": "how-to-make-your-agent-time-travel"}
# titles that differ on the website from the ones on Substack (keyed by local slug)
TITLE_OVERRIDES = {
    "how-to-make-your-agent-time-travel": "How to make your agent time travel",
    "math-is-creative": "Math is creative",
    "the-future-is-hybrid": "The future is hybrid",
    "system-design-chat-application": "System design: chat application",
    "attention-is-all-you-need": "Attention is all you need",
}

KEEP = {"p", "h2", "h3", "h4", "em", "strong", "a", "ul", "ol", "li",
        "blockquote", "pre", "code", "hr", "figure", "figcaption", "img",
        "br", "sup", "sub", "table", "thead", "tbody", "tr", "th", "td"}
VOID = {"img", "hr", "br", "input", "source"}
# whole subtree is dropped when an element has one of these classes / tags
SKIP_CLASSES = {"image-link-expand", "subscription-widget-wrap-editor",
                "captioned-button-wrap", "button-wrapper"}
SKIP_TAGS = {"form", "button", "svg", "source", "script", "style"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def local_slug(slug):
    return SLUG_OVERRIDES.get(slug, slug)


class Cleaner(HTMLParser):
    """Rebuilds post HTML keeping only plain content tags."""

    def __init__(self, image_cb, link_cb):
        super().__init__(convert_charrefs=False)
        self.out = []
        self.stack = []  # (tag, kept?) for open non-void elements
        self.skip_depth = 0
        self.image_cb = image_cb
        self.link_cb = link_cb

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        void = tag in VOID
        if self.skip_depth:
            if not void:
                self.skip_depth += 1
            return
        if tag in SKIP_TAGS or classes & SKIP_CLASSES:
            if not void:
                self.skip_depth = 1
            return
        if tag not in KEEP:
            if not void:
                self.stack.append((tag, False))
            return
        if tag == "img":
            src, diagram, svg = self.image_cb(a.get("src", ""))
            if svg:   # redrawn by draw_diagrams.py: put the SVG in the page
                self.out.append(svg)
                return
            w, h = a.get("width"), a.get("height")
            alt = html.escape(a.get("alt") or "", quote=True)
            dims = ' width="%s" height="%s"' % (w, h) if w and h else ""
            cls = ' class="diagram"' if diagram else ""
            self.out.append('<img%s src="%s" alt="%s"%s loading="lazy">' % (cls, src, alt, dims))
            return
        if void:
            self.out.append("<%s>" % tag)
            return
        if tag == "a":
            href = a.get("href", "")
            # image links just open the full-size image: drop the wrapper
            if "image-link" in classes:
                self.stack.append((tag, False))
                return
            href, external = self.link_cb(href)
            extra = ' target="_blank" rel="noopener"' if external else ""
            self.out.append('<a href="%s"%s>' % (html.escape(href, quote=True), extra))
        else:
            self.out.append("<%s>" % tag)
        self.stack.append((tag, True))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.skip_depth:
            self.skip_depth -= 1
            return
        # pop to the matching tag (tolerates sloppy nesting)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for t, kept in reversed(self.stack[i:]):
                    if kept:
                        self.out.append("</%s>" % t)
                del self.stack[i:]
                return

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if not self.skip_depth:
            self.out.append(data)

    def handle_entityref(self, name):
        if not self.skip_depth:
            self.out.append("&%s;" % name)

    def handle_charref(self, name):
        if not self.skip_depth:
            self.out.append("&#%s;" % name)

    def result(self):
        s = "".join(self.out)
        s = re.sub(r"<p>\s*</p>", "", s)           # empty spacer paragraphs
        s = re.sub(r"<figure>\s*</figure>", "", s)
        return s.strip()


def original_image_url(src):
    """Substack CDN wraps the S3 original; pull a sized version from the CDN."""
    m = re.search(r"(https%3A%2F%2Fsubstack-post-media[^\s\"']+)", src)
    if not m:
        return src
    original = urllib.parse.unquote(m.group(1))
    return ("https://substackcdn.com/image/fetch/w_1456,c_limit,f_auto,"
            "q_auto:good,fl_progressive:steep/" + urllib.parse.quote(original, safe=""))


def download_image(src, slug, depth):
    url = original_image_url(src)
    m = re.search(r"substack-post-media.*?([0-9a-f-]{36}_[^/%?]+)", urllib.parse.unquote(src))
    name = m.group(1) if m else hashlib.sha1(src.encode()).hexdigest()[:16] + ".png"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    folder = os.path.join(ROOT, "assets", "blog", slug)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    svg = os.path.splitext(path)[0] + ".svg"
    if os.path.exists(svg):   # redrawn by draw_diagrams.py, no need for the picture
        with open(svg, encoding="utf-8") as f:
            return None, True, f.read().strip()
    if not os.path.exists(path):
        print("  image", name)
        data = fetch(url)
        with open(path, "wb") as f:
            f.write(data)
    # diagrams get a transparent background (dark mode inverts their colors)
    diagram = bool(make_transparent and make_transparent(path))
    return "../" * depth + "assets/blog/%s/%s" % (slug, name), diagram, None


def rewrite_link(href, known_slugs):
    m = re.match(r"https?://mromaniuk\.substack\.com/p/([\w-]+)", href)
    if m and m.group(1) in known_slugs:
        return "../%s/" % local_slug(m.group(1)), False
    external = href.startswith("http")
    return href, external


def read_minutes(body):
    words = len(re.sub(r"<[^>]+>", " ", body).split())
    return max(1, round(words / 230))


HEAD = """<!DOCTYPE html>
<html lang="en">

<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@300..400&display=swap">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@500&display=swap"
    rel="stylesheet">
  <link rel="stylesheet" href="{up}styles.css?v=52">
  <link rel="icon" type="image/png" href="{up}favicon.ico">
  <script src="{up}theme.js?v=1"></script>
  <title>{title}</title>
  <meta name="description" content="{description}">
</head>
"""

TABS = """<div class="top-bar">
        <nav class="tabs">
          <a href="{up}">Selected projects</a>
          <a href="{up}blog/" aria-current="page">Blog</a>
        </nav>
        <button class="theme-toggle" type="button" data-theme-toggle aria-label="Switch color theme">
          <svg class="icon-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/></svg>
          <svg class="icon-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>
        </button>
      </div>"""

LINKS = """<a href="https://docs.google.com/document/d/1_zx3QnOZl-Baf8ifWZXUXG7UWi8GhTb5MruibHAeIJA/edit?usp=sharing"
          target="_blank">Resume</a>
        <a href="https://www.linkedin.com/in/mariaromaniuk" target=_blank>Linkedin</a>
        <a href="https://github.com/mariiaromaniuk" target=_blank>Github</a>
        <a href="https://mromaniuk.substack.com" target="_blank">Substack</a>"""

PAGE = HEAD + """
<body class="blog-page">
  <div class="container">
    <div class="left-column">
      <h1><a class="home-link" href="{up}">Maria Romaniuk</a></h1>
      <p class="text-display">{display}</p>
      <div class="links-desktop">
        {links}
      </div>
    </div>
    <div class="right-column">
      {tabs}
{content}
    </div>
    <div class="links-mobile">
      {links}
    </div>
  </div>
  <script src="{up}background.js?v=22" defer></script>
</body>

</html>
"""


def page(up, title, description, display, content):
    return PAGE.format(up=up, title=html.escape(title), description=html.escape(description, quote=True),
                       display=display, links=LINKS.format(up=up), tabs=TABS.format(up=up),
                       content=content)


def main():
    rss = ET.fromstring(fetch(FEED))
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    items = list(rss.iter("item"))
    known = {it.findtext("link").rstrip("/").rsplit("/", 1)[-1] for it in items}
    posts = []
    for it in items:
        link = it.findtext("link")
        sub_slug = link.rstrip("/").rsplit("/", 1)[-1]
        slug = local_slug(sub_slug)
        print(slug)
        date = email.utils.parsedate_to_datetime(it.findtext("pubDate"))
        cleaner = Cleaner(lambda src, s=slug: download_image(src, s, 2),
                          lambda href: rewrite_link(href, known))
        cleaner.feed(it.find("content:encoded", ns).text or "")
        body = cleaner.result()
        # the post's first image doubles as its cover on the blog list
        first = re.search(r'<img (?:class="[^"]*" )?src="\.\./\.\./([^"]+)"', body)
        cover = "../" + first.group(1) if first else None
        posts.append(dict(cover=cover, slug=slug, title=TITLE_OVERRIDES.get(slug, it.findtext("title")), subtitle=it.findtext("description") or "",
                          date=date, link=link, body=body))

    posts.sort(key=lambda p: p["date"], reverse=True)

    for p in posts:
        date_str = p["date"].strftime("%B %-d, %Y")
        content = """      <article class="post">
        <a class="back-link" href="../">&larr; All posts</a>
        <header class="post-header">
          <h2 class="post-title">{title}</h2>
          <p class="post-subtitle">{subtitle}</p>
          <p class="post-meta">{date} &middot; {mins} min read &middot; <a href="{link}" target="_blank">Substack</a></p>
        </header>
        <div class="post-body">
{body}
        </div>
      </article>""".format(title=html.escape(p["title"]), subtitle=html.escape(p["subtitle"]),
                           date=date_str, mins=read_minutes(p["body"]), link=p["link"], body=p["body"])
        out_dir = os.path.join(ROOT, "blog", p["slug"])
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "index.html"), "w") as f:
            f.write(page("../../", "%s | Maria Romaniuk" % p["title"], p["subtitle"],
                         TAGLINE, content))

    rows = []
    for p in posts:
        rows.append("""        <a class="post-row" href="{slug}/">
          {img}<p class="post-date text-gray">{date}</p>
          <h3>{title}</h3>
          <p>{subtitle}</p>
        </a>""".format(img='<img class="post-thumb" src="%s" alt="" loading="lazy">\n          ' % p["cover"] if p["cover"] else "",
                       slug=p["slug"], date=p["date"].strftime("%b %Y"),
                       title=html.escape(p["title"]), subtitle=html.escape(p["subtitle"])))
    content = """      <div class="posts">
{rows}
      </div>""".format(rows="\n".join(rows))
    with open(os.path.join(ROOT, "blog", "index.html"), "w") as f:
        f.write(page("../", "Blog | Maria Romaniuk", "Posts by Maria Romaniuk",
                     TAGLINE, content))
    print("wrote %d posts" % len(posts))


if __name__ == "__main__":
    main()
