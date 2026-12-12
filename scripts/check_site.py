#!/usr/bin/env python3
"""Check the site for the mistakes that are easy to miss by hand. Runs on every pull request
(.github/workflows/site-checks.yml); run it from the repo root to check locally: python3 scripts/check_site.py

- Cache-busting: every ?v= on site.js and the CSS files matches the first 8 characters of the file's md5.
- Each page has a self-referencing canonical and hreflang for en, nl, it and x-default, pointing at pages that exist.
- Page titles under 60 characters, meta descriptions at most 160.
- Every page is in sitemap.xml, and every sitemap URL has a page.
- Every English page has a Dutch (/nl/) and Italian (/it/) version.
- The JSON data files can be read.
Redirect stubs (/dj/, /djabsoluut/, dj.html) and the 404 page are skipped where a rule doesn't apply to them.
"""
import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST = "https://imgroot.nl/"
errors = []


def err(msg):
    errors.append(msg)


def url_of(path):
    rel = path.relative_to(ROOT).as_posix()
    return HOST + re.sub(r"(^|/)index\.html$", r"\1", rel)


def file_of(url):
    rel = url[len(HOST):]
    return ROOT / (rel + "index.html" if rel == "" or rel.endswith("/") else rel)


pages = sorted(p for p in ROOT.rglob("*.html") if ".git" not in p.parts)
text = {p: p.read_text(encoding="utf-8") for p in pages}
is_redirect = {p: 'http-equiv="refresh"' in t for p, t in text.items()}

# 1. Cache-busting
for asset in [ROOT / "assets/site.js", *sorted((ROOT / "assets/css").glob("*.css"))]:
    want = hashlib.md5(asset.read_bytes()).hexdigest()[:8]
    for p, t in text.items():
        for v in re.findall(re.escape(asset.name) + r"\?v=([^\"'&]+)", t):
            if v != want:
                err(f"{p.relative_to(ROOT)}: {asset.name}?v={v} should be ?v={want}")

# 2-4. Pages
sitemap = re.findall(r"<loc>([^<]+)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
for u in sitemap:
    if not file_of(u).exists():
        err(f"sitemap.xml: {u} has no page")

for p, t in text.items():
    rel = p.relative_to(ROOT).as_posix()
    if is_redirect[p] or rel == "404.html":
        continue
    url = url_of(p)
    canon = re.findall(r'<link rel="canonical" href="([^"]+)"', t)
    if canon != [url]:
        err(f"{rel}: canonical is {canon or 'missing'}, should be {url}")
    langs = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', t))
    for lang in ("en", "nl", "it", "x-default"):
        if lang not in langs:
            err(f"{rel}: hreflang {lang} is missing")
        elif not file_of(langs[lang]).exists():
            err(f"{rel}: hreflang {lang} points to {langs[lang]}, which has no page")
    m = re.search(r"<title>(.*?)</title>", t, re.S)
    title = html.unescape(m.group(1).strip()) if m else ""
    if not title:
        err(f"{rel}: no title")
    elif len(title) >= 60:
        err(f"{rel}: title is {len(title)} characters, keep it under 60: {title}")
    m = re.search(r'<meta name="description" content="([^"]*)"', t)
    if not m:
        err(f"{rel}: no meta description")
    elif len(html.unescape(m.group(1))) > 160:
        err(f"{rel}: meta description is {len(html.unescape(m.group(1)))} characters, keep it at most 160")
    if url not in sitemap:
        err(f"{rel}: not in sitemap.xml")
    if not rel.startswith(("nl/", "it/")):
        for lang in ("nl", "it"):
            if not (ROOT / lang / rel).exists():
                err(f"{rel}: no {lang.upper()} version at {lang}/{rel}")

# 5. Data files
for name in ("gigs.json", "bizvert-gigs.json", "gig-logos.json", "bops-event.json"):
    try:
        json.loads((ROOT / "assets" / name).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        err(f"assets/{name} can't be read: {e}")

if errors:
    for e in errors:
        print(f"::error::{e}")
    print(f"{len(errors)} problem(s) found.")
    sys.exit(1)
print(f"All checks passed ({len(pages)} HTML files).")
