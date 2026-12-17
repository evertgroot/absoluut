"""Copy the press kit bios from Gigvert (the IM Groot Admin sheet's Press Kit tab) into the three press kit pages.

Evert edits the English bio in Gigvert, Claude writes the Dutch and Italian, he checks them and presses Publish.
The sheet's script then starts press-kit-pdf.yml with a "press-kit" repository_dispatch, and this script runs
before the PDFs are printed. The site stays static: visitors read the pages, never the sheet.

Safety (Evert, 16-12-2026):
- Only the text of #bio-text and #bio-short-text changes; nothing else on the page.
- The text is HTML-escaped, so a stray "<" or "&" can't break the page.
- A bio that is empty, or less than half as long as the one on the page now, is refused: then nothing changes and
  the run fails, so the site keeps the last good bio and PDF.
- The feed's address is the repository secret PRESS_KIT_FEED_URL, not in the code.
"""
import html
import json
import os
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = {
    "en": ROOT / "absoluut" / "press-kit" / "index.html",
    "nl": ROOT / "nl" / "absoluut" / "press-kit" / "index.html",
    "it": ROOT / "it" / "absoluut" / "press-kit" / "index.html",
}
URL = os.environ.get("PRESS_KIT_FEED_URL", "").strip()
MIN_SHARE = 0.5

BIO = re.compile(r'(<div class="p-bio-div-3" id="bio-text">)(.*?)(</div>)', re.S)
SHORT = re.compile(r'(<div class="p-bio-short-div" id="bio-short-text">)(.*?)(</div>)', re.S)
TAGS = re.compile(r"<[^>]+>")


def fail(msg):
    print(f"::error::{msg}")
    sys.exit(1)


def text_of(fragment):
    return html.unescape(TAGS.sub(" ", fragment)).strip()


def main():
    if not URL:
        fail("PRESS_KIT_FEED_URL is not set; nothing changed.")
    try:
        with urllib.request.urlopen(URL, timeout=60) as res:
            feed = json.load(res)
    except Exception as err:  # noqa: BLE001
        fail(f"Couldn't read the press kit feed ({type(err).__name__}); nothing changed.")
    langs = feed.get("languages") if isinstance(feed, dict) else None
    if not isinstance(langs, dict):
        fail("The feed has no languages; nothing changed.")

    new_pages = {}
    for lang, path in PAGES.items():
        entry = langs.get(lang) or {}
        paragraphs = [p.strip() for p in entry.get("biography") or [] if isinstance(p, str) and p.strip()]
        short = entry.get("shortBio") if isinstance(entry.get("shortBio"), str) else ""
        short = short.strip()
        if not paragraphs or not short:
            fail(f"The {lang} bio is empty; nothing changed.")
        page = path.read_text(encoding="utf-8")
        bio_now, short_now = BIO.search(page), SHORT.search(page)
        if not bio_now or not short_now:
            fail(f"Couldn't find the bio on the {lang} page; nothing changed.")
        if len(" ".join(paragraphs)) < len(text_of(bio_now.group(2))) * MIN_SHARE:
            fail(f"The new {lang} bio is much shorter than the one on the site; nothing changed.")
        if len(short) < len(text_of(short_now.group(2))) * MIN_SHARE:
            fail(f"The new {lang} short bio is much shorter than the one on the site; nothing changed.")
        bio_html = "".join(f'<p class="p-bio-text-p">{html.escape(p, quote=False)}</p>' for p in paragraphs)
        short_html = f'<p class="p-bio-short-text-p">{html.escape(short, quote=False)}</p>'
        page = BIO.sub(lambda m: m.group(1) + bio_html + m.group(3), page, count=1)
        page = SHORT.sub(lambda m: m.group(1) + short_html + m.group(3), page, count=1)
        new_pages[path] = page

    # Only write once all three are good, so the languages never get out of step.
    for path, page in new_pages.items():
        path.write_text(page, encoding="utf-8")
    print("Press kit bios copied from Gigvert.")


if __name__ == "__main__":
    main()
