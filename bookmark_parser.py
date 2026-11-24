#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bookmark_parser.py
==================
Parses the browser bookmark exports saved in the Bk/ folder and regenerates
everything this site needs:

  1. data/<source>.json       -> parsed bookmark tree (structure preserved as-is,
                                 folders are NEVER merged by name)
  2. data/pages.json          -> manifest of every generated page
  3. data/home-icons.json     -> local favicon paths for the links in script.js
  4. fav/icons/<hash>.png     -> favicon files (extracted from the export's
                                 ICON= attribute, or downloaded as fallback)
  5. <source>.html            -> ready-to-use glass/M3 page shell for each export
     (runtime search + scroll-to-results lives in app.js, shared by all pages)

Usage:
    python bookmark_parser.py                 # full update
    python bookmark_parser.py --skip-download # parse only, no icon downloads

Zero third-party dependencies (standard library only).
"""

import argparse
import base64
import json
import re
import struct
import sys
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from hashlib import md5
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
VERSION = "1.1.0"
ROOT = Path(__file__).resolve().parent
BK_DIR = ROOT / "Bk"
DATA_DIR = ROOT / "data"
FAV_DIR = ROOT / "fav"
ICON_DIR = FAV_DIR / "icons"

# Pretty title for each Bk source (by file stem).
PAGE_TITLES = {
    "bookmarks": "Brave Bookmarks",
    "favorites": "Edge Favorites",
    "ungoogled": "Ungoogled Bookmarks",
    "duckduckgo": "DuckDuckGo Favorites",
}

# favicon services, tried in order. Several independent providers are used so
# a blocked/flaky one (google, DDG, …) doesn't leave domains icon-less.
ICON_PROVIDERS = [
    "https://www.google.com/s2/favicons?sz=64&domain={d}",      # google s2 64px
    "https://www.google.com/s2/favicons?sz=128&domain={d}",     # google s2 128px
    "https://icons.duckduckgo.com/ip3/{d}.ico",                 # duckduckgo
    "https://icon.horse/icon/{d}",                              # icon.horse
    "https://favicon.im/{d}?larger=true",                       # favicon.im
    "https://favicon.yandex.net/favicon/{d}",                   # yandex
    "https://{d}/favicon.ico",                                  # the site itself
]


def smart_decode(path):
    """Browsers write UTF-8 *almost* always; fall back to cp1252 if not."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")
ICON_THREAD_WORKERS = 16
ICON_TIMEOUT = 12

# --------------------------------------------------------------------------
# Netscape bookmark parser
# --------------------------------------------------------------------------
class Folder:
    __slots__ = ("name", "path", "links", "children")

    def __init__(self, name, path):
        self.name = name
        self.path = path  # list -> breadcrumb trail (never used to merge)
        self.links = []
        self.children = []


class _NetscapeParser(HTMLParser):
    """Tolerant parser for Netscape-Bookmark-file-1 exports (Chrome, Edge,
    Firefox, DuckDuckGo style)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Folder("", [])
        self.stack = [self.root]  # current folder chain

    # -- helpers -----------------------------------------------------------
    def _current(self):
        return self.stack[-1]

    # -- html.parser callbacks --------------------------------------------
    def handle_starttag(self, tag, attrs, self_closing=False):
        tag = tag.lower()
        if tag == "dt":
            return
        if tag == "dl":
            return  # children belong to whichever folder is on the stack
        if tag == "h3":
            self._h3_name = []
            self._in_h3 = True
        elif tag == "a":
            pure = {k.lower(): (v or "") for k, v in attrs}
            href = pure.get("href", "")
            self._a_href = href.replace("\n", "").strip()
            self._a_icon = pure.get("icon", "")
            self._a_text = []
            self._in_a = True

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        if tag == "a":
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)
        else:
            self.handle_starttag(tag, attrs, self_closing=True)

    def handle_data(self, data):
        if self._in_h3 if hasattr(self, "_in_h3") else False:
            self._h3_name.append(data)
        elif getattr(self, "_in_a", False):
            self._a_text.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "h3" and getattr(self, "_in_h3", False):
            name = unescape("".join(self._h3_name)).strip()
            self._in_h3 = False
            if not name:
                name = "Untitled"
            parent = self._current()
            folder = Folder(name, parent.path + [name])
            parent.children.append(folder)
            self.stack.append(folder)
        elif tag == "a" and getattr(self, "_in_a", False):
            text = unescape("".join(self._a_text)).strip()
            href = getattr(self, "_a_href", "")
            icon = getattr(self, "_a_icon", "")
            self._in_a = False
            if href:
                # skip <A> with empty text (still kept, named after domain)
                link = {"t": text, "h": href, "i": ""}
                if icon.startswith("data:"):
                    link["icon_data"] = icon
                else:
                    link["icon_data"] = ""
                self._current().links.append(link)
        elif tag == "dl":
            if len(self.stack) > 1:
                self.stack.pop()

    # attribute used by handle_starttag path
    def _t(self, text):
        return text


def parse_bookmarks(text):
    if "\x00" in text[:64]:
        text = text.replace("\x00", "")

    p = _NetscapeParser()
    # ensure handle_data branch works even for files whose first tag is <A>
    p._in_h3 = False
    p._in_a = False
    try:
        p.feed(text)
        p.close()
    except Exception as exc:  # keep going, return what we managed to get
        print(f"  ! parser warning: {exc}", file=sys.stderr)

    root = p.root
    # Promote the lone toolbar wrapper ("Bookmarks bar"/"Favorites bar")
    if len(root.children) == 1 and not root.links:
        only = root.children[0]
        if only.name.lower() in ("bookmarks bar", "favorites bar", "bookmarks"):
            root.children = only.children

    return root


def folder_to_dict(folder):
    depth = len(folder.path)
    return folder.name, depth


def tree_to_dict(folder):
    return {
        "name": folder.name,
        "path": list(folder.path),
        "links": [],          # filled below by save pass
        "children": [tree_to_dict(c) for c in folder.children],
    }


def walk_folders(folder):
    for child in folder.children:
        yield child
        yield from walk_folders(child)


# --------------------------------------------------------------------------
# Favicon handling
# --------------------------------------------------------------------------
_DATA_URI_RE = re.compile(r"^data:image/(\w+);base64,(.*)$", re.S)


def icon_filename(url, icon_data):
    """Return fav-relative icon path for a link, saving embedded data if new."""
    href = url
    try:
        from urllib.parse import urlparse
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https"):
            return ""
        host = (parsed.hostname or "").lower()
        if not host:
            return ""
    except Exception:
        return ""

    key = md5(host.encode()).hexdigest()[:12]
    target = icon_dir_key(key, icon_data)
    return target


_ICON_FILES = {}


def icon_dir_key(key, icon_data):
    """
    Ensure fav/icons/<key>.<ext> exists for this site hash.
    Returns path relative to fav/, or "" if nothing is available.
    """
    ext = ".png"
    if icon_data:
        m = _DATA_URI_RE.match(icon_data)
        if m:
            kind = m.group(1).lower()
            ext = {"png": ".png", "jpg": ".jpg", "jpeg": ".jpg",
                   "gif": ".gif", "webp": ".webp", "svg": ".svg"}.get(kind, ".png")
            try:
                payload = base64.b64decode(m.group(2), validate=False)
            except Exception:
                payload = b""
            # exports sometimes embed icons that are invisible on a light UI
            # (e.g. GitHub's white logo) — skip those and let the downloader
            # fetch a visible one from the providers instead
            if payload and ext == ".png" and png_invisible(payload):
                payload = b""
            if payload:
                path = ICON_DIR / (key + ext)
                if not _ICON_FILES.get(key) or payload:
                    _ICON_FILES[key] = path
                    if not path.exists():
                        path.write_bytes(payload)
                return "icons/" + path.name
    # no embedded data: reader may have downloaded it before
    for cand in (".png", ".jpg", ".webp", ".gif", ".svg"):
        path = ICON_DIR / (key + cand)
        if path.exists():
            _ICON_FILES[key] = path
            return "icons/" + path.name
    _ICON_FILES[key] = None
    return ""


def domain_of(url):
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return ""
        return (parsed.hostname or "").lower()
    except Exception:
        return ""


def download_missing_icons(pending_domains):
    """Download favicons for domains that had no embedded icon.
    Tries several independent icon services in order so fewer sites stay
    icon-less — if one service is blocked or flaky (e.g. google in some
    regions), the others still deliver."""
    # domains that can never resolve on the public internet (localhost,
    # private/intranet names, bare IP addresses) — skip the network for them
    from urllib.parse import urlparse
    import ipaddress

    def public(domain):
        if not domain:
            return False
        if domain in ("localhost", "localhost.localdomain"):
            return False
        if domain.endswith(".local") or domain.endswith(".lan") \
                or domain.endswith(".internal") or domain.endswith(".home") \
                or domain.endswith(".invalid"):
            return False
        try:
            ipaddress.ip_address(domain)
            return False        # bare IP — no favicon service covers IPs
        except ValueError:
            return True

    todo = [d for d in pending_domains if public(d)]
    skipped = len(pending_domains) - len(todo)
    if not todo:
        if skipped:
            print(f"  skipped {skipped} local/intranet domain(s) — no public icon")
        return 0
    print(f"  downloading {len(todo)} missing favicons ...")

    def fetch(domain):
        key = md5(domain.encode()).hexdigest()[:12]
        for tmpl in ICON_PROVIDERS:
            url = tmpl.format(d=domain)
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                with urllib.request.urlopen(req, timeout=ICON_TIMEOUT) as resp:
                    payload = resp.read()
                if not payload or not looks_like_image(payload):
                    continue
                if png_invisible(payload):
                    continue        # white/transparent garbage — try next provider
                ext = image_ext(payload)
                path = ICON_DIR / (key + ext)
                # remove stale files from a previous attempt (they'd win the
                # lookup otherwise and stay broken forever)
                for cand in (".png", ".jpg", ".webp", ".gif", ".svg"):
                    if cand != ext:
                        stale = ICON_DIR / (key + cand)
                        if stale.exists():
                            stale.unlink()
                path.write_bytes(payload)
                return domain, True
            except Exception:
                continue
        return domain, False

    done = failed = 0
    with ThreadPoolExecutor(max_workers=ICON_THREAD_WORKERS) as pool:
        futures = {pool.submit(fetch, d): d for d in todo}
        for f in as_completed(futures):
            _, ok = f.result()
            if ok:
                done += 1
            else:
                failed += 1
    msg = f"  downloaded {done}, unavailable {failed}"
    if skipped:
        msg += f", skipped {skipped} local/intranet"
    print(msg)
    return done


def looks_like_image(payload):
    """Reject error pages / empty bodies — only accept real image bytes."""
    if not payload or len(payload) < 50:
        return False
    b = payload[:16]
    if b[:8] == b"\x89PNG\r\n\x1a\n":                      return True   # png
    if b[:2] == b"\xff\xd8":                                return True   # jpeg
    if b[:3] == b"GIF":                                     return True   # gif
    if b[:4] == b"RIFF" and payload[8:12] == b"WEBP":       return True   # webp
    if b[:4] == b"\x00\x00\x01\x00":                        return True   # ico
    if b[:4] == b"\x00\x00\x02\x00":                        return True   # cur
    head = payload[:256].lstrip().lower()
    if head.startswith(b"<svg") or head.startswith(b"<?xml"): return True # svg
    return False


def image_ext(payload):
    """Extension matching the payload's REAL image format. ICO bytes keep a
    .png name — browsers sniff the content for <img>, and the icon lookup
    candidate list is png/jpg/webp/gif/svg."""
    b = payload[:16]
    if b[:2] == b"\xff\xd8":                                  return ".jpg"
    if b[:3] == b"GIF":                                       return ".gif"
    if b[:4] == b"RIFF" and payload[8:12] == b"WEBP":         return ".webp"
    head = payload[:256].lstrip().lower()
    if head.startswith(b"<svg") or head.startswith(b"<?xml"): return ".svg"
    return ".png"   # png, ico, cur — all render via sniffing


def png_invisible(payload):
    """True when a PNG would be invisible on the site's light background:
    fully transparent, or near-white-dominant (>95% of visible pixels are
    ~white — e.g. GitHub's white logo variant some services serve).
    Pure-stdlib PNG decode (zlib + unfilter), palette/JPEG etc. → False."""
    try:
        if payload[:8] != b"\x89PNG\r\n\x1a\n":
            return False
        pos = 8
        width = height = bitdepth = colortype = None
        idat = b""
        while pos + 8 <= len(payload):
            ln, typ = struct.unpack(">I4s", payload[pos:pos+8])
            pos += 8
            chunk = payload[pos:pos+ln]
            pos += ln + 4
            if typ == b"IHDR":
                width, height, bitdepth, colortype = struct.unpack(">IIBB", chunk[:10])
            elif typ == b"IDAT":
                idat += chunk
            elif typ == b"IEND":
                break
        if not width or bitdepth != 8 or colortype not in (6, 2):
            return False
        raw = zlib.decompress(idat)
        bpp = 4 if colortype == 6 else 3
        stride = width * bpp
        out = bytearray()
        prev = bytearray(stride)
        i = 0
        for _ in range(height):
            f = raw[i]; i += 1
            line = bytearray(raw[i:i+stride]); i += stride
            if f == 1:
                for x in range(bpp, stride):
                    line[x] = (line[x] + line[x-bpp]) & 255
            elif f == 2:
                for x in range(stride):
                    line[x] = (line[x] + prev[x]) & 255
            elif f == 3:
                for x in range(stride):
                    a = line[x-bpp] if x >= bpp else 0
                    line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
            elif f == 4:
                for x in range(stride):
                    a = line[x-bpp] if x >= bpp else 0
                    c = prev[x-bpp] if x >= bpp else 0
                    p = a + prev[x] - c
                    pa, pb, pc = abs(p-a), abs(p-prev[x]), abs(p-c)
                    pr = a if (pa <= pb and pa <= pc) else (prev[x] if pb <= pc else c)
                    line[x] = (line[x] + pr) & 255
            out += line
            prev = line
        if colortype == 6:
            alpha = out[3::4]
            total = width * height
            vis = [k for k, a in enumerate(alpha) if a > 8]
            if len(vis) < total * 0.02:
                return True    # fully transparent
            near_white = sum(1 for k in vis
                             if out[4*k] >= 240 and out[4*k+1] >= 240 and out[4*k+2] >= 240)
            return near_white / len(vis) > 0.95
        return False
    except Exception:
        return False


def purge_invisible_icons():
    """Delete stored icons that would render invisible on the light UI (the
    earlier provider order saved some of those, e.g. GitHub's white mark).
    The next pass re-downloads them from a better provider."""
    if not ICON_DIR.exists():
        return 0
    removed = 0
    for p in sorted(ICON_DIR.glob("*.png")):
        try:
            if png_invisible(p.read_bytes()):
                p.unlink()
                removed += 1
        except Exception:
            pass
    return removed


# --------------------------------------------------------------------------
# Home links (script.js)
# --------------------------------------------------------------------------
_HOME_ROW_RE = re.compile(r'{\s*href:\s*"([^"]*)"\s*,\s*text:\s*"([^"]*)"\s*}')


def read_home_links():
    script = ROOT / "script.js"
    if not script.exists():
        return []
    text = script.read_text(encoding="utf-8", errors="replace")
    # only parse the actual data list, not the header comment examples
    marker = text.find("window.HOME_LINKS")
    if marker != -1:
        text = text[marker:]
    text = "\n".join(line for line in text.splitlines()
                     if not line.strip().startswith("//"))
    rows = _HOME_ROW_RE.findall(text)
    return [{"h": href, "t": unescape(name).strip()} for href, name in rows]


# --------------------------------------------------------------------------
# Page shell template
# --------------------------------------------------------------------------
PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'self' file:; script-src 'self' file:; style-src 'self' file: 'unsafe-inline'; img-src * data: blob:; connect-src 'self' file:; font-src 'self' file: data:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" />
  <meta name="referrer" content="no-referrer" />
  <meta name="description" content="Personal homepage: cross-page bookmark search, folder threads and local favicons." />
  <title>{title} - HomePage</title>
  <meta name="theme-color" content="#f7f3fa" />
  <link rel="icon" type="image/png" sizes="512x512" href="fav/favicon.png" />
  <link rel="icon" type="image/png" sizes="32x32" href="fav/favicon-32.png" />
  <link rel="icon" type="image/png" sizes="16x16" href="fav/favicon-16.png" />
  <link rel="shortcut icon" href="fav/favicon.ico" />
  <link rel="apple-touch-icon" href="fav/apple-touch-icon.png" />
  <link rel="stylesheet" href="styles.css" />
</head>
<body data-page="{page_id}">
  <header class="topbar glass">
    <!-- two page icons on the left of the search bar -->
    {left_icons}
    <div class="search-bar glass">
      <svg class="search-ico" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19zm-6 0A4.5 4.5 0 1 1 14 9.5 4.5 4.5 0 0 1 9.5 14z"/>
      </svg>
      <input id="search-input" type="search" placeholder="Search links, folders, domains..."
             autocomplete="off" spellcheck="false" />
    </div>
    <!-- two page icons on the right of the search bar -->
    {right_icons}
    <div class="theme-toggle">
      <label class="switch" title="Toggle light / dark">
        <input type="checkbox" id="theme-toggle" aria-label="Toggle theme" />
        <span class="slider round"></span>
      </label>
    </div>
  </header>

  <main class="page-wrap">
    <section id="search-results" class="glass card results hidden" aria-live="polite"></section>
    <section id="content" class="folder-grid"></section>
  </main>

  <script src="script.js"></script>
  <script src="app.js"></script>
</body>
</html>
"""


# pages reachable from the icon buttons flanking the search bar
PAGE_ICONS = [
    # (stem, label, left-or-right group, SVG)
    ("bookmarks", "Brave Bookmarks", "left",
     '<path fill="#fb542b" d="M12 2l7 3v6c0 4.4-2.9 7.6-7 9-4.1-1.4-7-4.6-7-9V5z"/>'),
    ("favorites", "Edge Favorites", "left",
     '<path fill="#0078d4" d="M12 3a9 9 0 1 0 0 18c2.3 0 4.4-.9 6-2.3l-1.5-1.6A7 7 0 1 1 18.5 11H10v3h9.5A9 9 0 0 0 12 3z"/>'),
    ("ungoogled", "Ungoogled Bookmarks", "right",
     '<circle cx="12" cy="12" r="8.6" fill="none" stroke="#3477f1" stroke-width="1.8"/><circle cx="12" cy="12" r="3.1" fill="#3477f1"/>'),
    ("index", "Home", "right",
     '<path fill="currentColor" d="M10 20v-6h4v6h5v-8h3L12 3 2 12h3v8z"/>'),
]

NAV_ICONS = []  # (unused placeholder removed — icons defined in PAGE_ICONS)


def icon_button(stem, label, active):
    tag = "span" if active else "a"
    cls = "icon-btn active" if active else "icon-btn"
    attrs = f' class="{cls}"'
    if not active:
        attrs += f' href="{stem}.html"'
    for s, lab, _side, svg in PAGE_ICONS:
        if s == stem:
            icon = svg
            label = lab
            break
    attrs += f' aria-label="{label}" title="{label}" tabindex="0"'
    return f'<{tag}{attrs}>' \
           f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true">{icon}</svg></{tag}>'


def page_icon_groups(page_id):
    """Return (left_html, right_html): two icon buttons flanking the search bar.
    The current page stays highlighted but is not a link."""
    items = [(icon_button(pid, lab, pid == page_id), side == "left")
             for pid, lab, side, _ in PAGE_ICONS]
    left = "\n    ".join(h for h, is_left in items if is_left)
    right = "\n    ".join(h for h, is_left in items if not is_left)
    return left, right


def write_page_shell(stem, title, data_json_str=None):
    """Write a page shell. When data_json_str is given, the bookmark tree is
    embedded inside the page so it also renders when opened directly
    (file://) without a local web server."""
    left_icons, right_icons = page_icon_groups(stem)
    html = PAGE_TEMPLATE.format(title=title, page_id=stem,
                                left_icons=left_icons, right_icons=right_icons)
    if data_json_str:
        # neutralise </script> and <!-- inside the embedded JSON
        safe = data_json_str.replace("</", "<\\/").replace("<!--", "<\\!")
        tag = f'\n  <script id="page-data" type="application/json">{safe}</script>'
        html = html.replace('  <script src="script.js">', tag + '\n  <script src="script.js">')
    (ROOT / f"{stem}.html").write_text(html, encoding="utf-8")


def collect_icon_paths(obj, into):
    """Collect every 'icons/…' path referenced inside a packed tree."""
    for link in obj.get("links", []):
        i = link.get("i")
        if i:
            into.add("icons/" + i.split("/", 1)[-1])
    for child in obj.get("children", []):
        collect_icon_paths(child, into)


def cleanup(root_ids, used_icons, old_ids):
    """Remove stale data json, stale generated pages and unused favicon files
    left behind by previous runs / removed bookmark exports."""
    removed = {"data": 0, "pages": 0, "icons": 0}

    for f in DATA_DIR.glob("*.json"):
        if f.name in ("pages.json", "home.json"):
            continue
        if f.stem not in root_ids:
            f.unlink()
            removed["data"] += 1

    # stale generated page shells: any file whose body carries the parser's
    # data-page fingerprint and is no longer a Bk source
    for f in ROOT.glob("*.html"):
        if f.name == "index.html":
            continue
        try:
            head = f.read_text(encoding="utf-8", errors="ignore")[:4000]
        except Exception:
            continue
        if '<body data-page="' in head and f.stem not in root_ids:
            f.unlink()
            removed["pages"] += 1

    for f in sorted(ICON_DIR.iterdir()):
        if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
            if "icons/" + f.name not in used_icons:
                f.unlink()
                removed["icons"] += 1

    if any(removed.values()):
        print(f"* cleaned: {removed['data']} stale data file(s), "
              f"{removed['pages']} stale page(s), {removed['icons']} unused icon file(s)")


# --------------------------------------------------------------------------
# Main pipeline
# --------------------------------------------------------------------------
def iter_all_links(tree):
    yield from tree.links
    for f in walk_folders(tree):
        yield from f.links


def count_links(tree):
    return sum(len(f.links) for f in walk_folders(tree)) + len(tree.links)


def collect_root_exports():
    """Move browser bookmark exports the user pasted into the project root
    into Bk/. Only real Netscape bookmark exports are collected — generated
    page shells (data-page fingerprint) and index.html are left alone."""
    if not BK_DIR.exists():
        BK_DIR.mkdir()
    moved = 0
    for f in sorted(ROOT.glob("*.html")):
        if f.name.lower() == "index.html":
            continue
        try:
            head = f.read_text(encoding="utf-8", errors="ignore")[:4000]
        except Exception:
            continue
        if '<body data-page="' in head:          # our generated page shells
            continue
        marker = head.lower()
        if "netscape-bookmark-file" not in marker and "<dl" not in marker:
            continue                              # not a bookmark export
        dest = BK_DIR / f.name
        if dest.exists():
            dest.unlink()                        # re-export of a known source
        f.replace(dest)
        moved += 1
        print(f"* collected export: {f.name} -> Bk/")
    return moved


def main():
    ap = argparse.ArgumentParser(description="Regenerate site data from Bk/ exports")
    ap.add_argument("--skip-download", action="store_true",
                    help="do not download missing favicons")
    ap.add_argument("--skip-clean", action="store_true",
                    help="keep stale data/pages/icons from previous runs")
    args = ap.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    BK_DIR.mkdir(exist_ok=True)

    # remember what a previous run produced so it can be cleaned up
    old_ids = set()
    old_manifest = DATA_DIR / "pages.json"
    if old_manifest.exists():
        try:
            old_ids = {p["id"] for p in json.loads(old_manifest.read_text(encoding="utf-8")).get("pages", [])}
        except Exception:
            pass

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"bookmark_parser v{VERSION} -> {stamp}")

    pages = []
    trees = {}
    downloaded_total = 0

    # sweep any bookmark export the user pasted into the project root into Bk/
    collect_root_exports()

    # drop stored icons that would render invisible on the light UI (they get
    # re-downloaded below from a better provider)
    purged = purge_invisible_icons()
    if purged:
        print(f"* purged {purged} invisible icon file(s) — re-downloading")

    sources = sorted(p for p in BK_DIR.glob("*.html"))
    if not sources:
        if old_ids:
            # never destroy existing pages/index just because no export is present
            print("! no bookmark exports found in Bk/ — keeping the existing "
                  "pages and search index untouched.")
            print("! paste your new bookmark export into this folder (or into "
                  "Bk/) and run the update again.")
            return 0
        print("! no bookmark exports found — paste one into this folder and run again.")
        return 1
    for src in sources:
        stem = src.stem
        title = PAGE_TITLES.get(stem, PAGE_TITLES.get(stem.lower()))
        if title is None:
            title = stem.title() if stem.lower() != "duckduckgo" else "DuckDuckGo Favorites"

        print(f"* {src.name} ({src.stat().st_size / 1e6:.1f} MB)")
        text = smart_decode(src)
        tree = parse_bookmarks(text)

        # pass 1: resolve icons, remember domains that lack one
        pending = set()
        all_links = list(iter_all_links(tree))

        for link in all_links:
            icon_data = link.pop("icon_data", "")
            link["i"] = ""
            domain = domain_of(link["h"])
            if not domain:
                # non-web links (chrome://, edge://, javascript:, ...) still show
                link["i"] = ""
                continue
            path = icon_filename(link["h"], icon_data)
            if not path:
                pending.add(domain)
            link["i"] = path

        if pending and not args.skip_download:
            n = download_missing_icons(sorted(pending))
            downloaded_total += n
            # second pass: fill freshly downloaded icons
            for link in all_links:
                if link["i"]:
                    continue
                path = icon_filename(link["h"], "")
                link["i"] = path

        # build dict tree with link paths
        def pack(folder):
            return {
                "name": folder.name,
                "path": list(folder.path),
                "links": [{"t": l["t"], "h": l["h"], "i": l["i"]} for l in folder.links],
                "children": [pack(c) for c in folder.children],
            }

        packed = pack(tree)
        n_links = count_links(tree)
        page_obj = {
            "id": stem,
            "title": title,
            "updated": stamp,
            "source": src.name,
            "links": n_links,
            "tree": packed,
        }
        data_json_str = json.dumps(page_obj, ensure_ascii=False, separators=(",", ":"))
        (DATA_DIR / f"{stem}.json").write_text(
            json.dumps(page_obj, ensure_ascii=False, indent=1), encoding="utf-8")

        # embed the parsed page inside the shell so browsers can render it
        # even without a web server (file://)
        write_page_shell(stem, title, data_json_str)
        trees[stem] = packed
        pages.append({"id": stem, "title": title, "file": f"{stem}.html",
                      "links": n_links, "updated": stamp,
                      "source": src.name})
        print(f"  -> data/{stem}.json  ({n_links} links)")

    # combined trees as a <script>-loadable file: the global search on
    # index.html also works when opened by double-click (file://), where
    # fetch() is blocked by the browser.
    safe_trees = json.dumps(trees, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!")
    (DATA_DIR / "trees.js").write_text(
        f"window.PAGE_TREES = {safe_trees};\n", encoding="utf-8")
    print(f"* data/trees.js ({len(trees)} page trees)")

    # also embed the trees directly inside index.html so the global search
    # needs no extra request at all (works on file://, http and GitHub Pages)
    index_file = ROOT / "index.html"
    if index_file.exists():
        try:
            html = index_file.read_text(encoding="utf-8")
            block = f'<script id="page-trees" type="application/json">{safe_trees}</script>'
            if '<script id="page-trees"' in html:
                html = re.sub(r'<script id="page-trees"[^>]*>.*?</script>',
                              lambda m: block, html, count=1, flags=re.S)
            else:
                html = html.replace('<script src="script.js">',
                                    block + '\n  <script src="script.js">', 1)
            index_file.write_text(html, encoding="utf-8")
            print(f"* index.html: page trees embedded "
                  f"({len(safe_trees) / 1e6:.1f} MB)")
        except Exception as e:
            print(f"! could not embed trees in index.html: {e}")

    (DATA_DIR / "pages.json").write_text(
        json.dumps({"updated": stamp, "pages": pages}, indent=1),
        encoding="utf-8")
    print(f"* data/pages.json ({len(pages)} pages)")

    # ---- home links from script.js ---------------------------------------
    home = read_home_links()
    if home:
        pending = set()
        for link in home:
            link["i"] = ""
            domain = domain_of(link["h"])
            if domain:
                link["i"] = icon_filename(link["h"], "")
                if not link["i"]:
                    pending.add(domain)
        if pending and not args.skip_download:
            n = download_missing_icons(sorted(pending))
            downloaded_total += n
            for link in home:
                if not link["i"]:
                    link["i"] = icon_filename(link["h"], "")
        (DATA_DIR / "home.json").write_text(
            json.dumps({"updated": stamp, "links": home}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"* data/home.json ({len(home)} links)")

    if downloaded_total:
        print(f"* favicons stored in fav/icons/ (new: {downloaded_total})")

    # ---- cleanup: drop stale data pages/icons from earlier runs -----------
    used_icons = set()
    for src in sources:
        pj = DATA_DIR / f"{src.stem}.json"
        try:
            collect_icon_paths(json.loads(pj.read_text(encoding="utf-8")).get("tree", {}), used_icons)
        except Exception:
            pass
    home_file = DATA_DIR / "home.json"
    if home_file.exists():
        try:
            for l in json.loads(home_file.read_text(encoding="utf-8")).get("links", []):
                if l.get("i"):
                    used_icons.add("icons/" + l["i"].split("/", 1)[-1])
        except Exception:
            pass
    root_ids = {src.stem for src in sources}
    if not args.skip_clean:
        cleanup(root_ids, used_icons, old_ids)

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
