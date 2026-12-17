#!/usr/bin/env python3
"""Put a press photo replaced in Gigvert on the press kit (EN/NL/IT), in the photos ZIP and (through the PDF run) in the PDFs.

Evert approved this on 17 Dec 2026: on the Mac he picks a new photo for one of the press kit tiles in Gigvert and types
the photographer and a description. The IM Groot Admin sheet's script has Claude write the description in Dutch and
Italian, then commits two files to main:

    assets/press-kit/incoming/photo-N.jpg    the photo as Evert picked it (JPEG)
    assets/press-kit/incoming/photo-N.json   {"slot": N, "photographer": ..., "alt": {"en", "nl", "it"}, "name": ...}

That commit starts press-kit-pdf.yml, which runs this script before the zip sizes and the PDFs. For each photo here:

- The full-size JPEG is saved as assets/press-kit/photos/dj-absoluut-<description>-<photographer>.jpg, with
  320, 640 and 1600 px versions as JPEG and WebP (like the photos already there).
- Tile N (data-i = N - 1) on the three press kit pages gets the new files, alt text, photographer and size. Nothing
  else on the pages changes.
- The old photo's files are removed when no other tile uses them, and dj-absoluut-press-photos.zip is rebuilt from
  the tiles in their order.
- The incoming files are removed. A photo that is too small or unreadable is removed with a warning and changes
  nothing (the site promises "High-resolution JPGs, at least 2700 px wide").

Run it from the repo root. It needs Pillow.
"""
import html
import json
import pathlib
import re
import shutil
import sys
import unicodedata
import zipfile

from PIL import Image, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
INCOMING = ROOT / "assets/press-kit/incoming"
PHOTOS = ROOT / "assets/press-kit/photos"
ZIP = ROOT / "assets/press-kit/dj-absoluut-press-photos.zip"
WEB = "/assets/press-kit/photos/"
PAGES = {
    "en": ROOT / "absoluut/press-kit/index.html",
    "nl": ROOT / "nl/absoluut/press-kit/index.html",
    "it": ROOT / "it/absoluut/press-kit/index.html",
}
SIZES = (320, 640, 1600)
MIN_WIDTH = 2700
ITEM = re.compile(r'<li class="pk-item">\s*<button type="button" class="pk-thumb" data-i="(\d+)".*?</li>', re.S)


def warn(msg):
    print(f"::warning::{msg}")


def slug(text, words=6):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    parts = [p for p in re.split(r"[^a-z0-9]+", text) if p and p not in {"absoluut", "dj", "a", "an", "the", "of", "with", "his", "in", "on", "at", "and"}]
    return "-".join(parts[:words])


def attr(tag, name):
    m = re.search(name + r'="([^"]*)"', tag)
    return html.unescape(m.group(1)) if m else ""


def tiles(page):
    """{index: the tile's <li> html} on a page."""
    return {int(m.group(1)): m.group(0) for m in ITEM.finditer(page)}


def base_of(item):
    """The tile's file name without .jpg, from data-full."""
    full = attr(item, "data-full")
    return full[len(WEB):-4] if full.startswith(WEB) and full.endswith(".jpg") else None


def save_sizes(image, base):
    w, h = image.size
    for size in SIZES:
        scale = size / max(w, h)
        small = image.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS) if scale < 1 else image
        small.save(PHOTOS / f"{base}-{size}.jpg", "JPEG", quality=85, optimize=True, progressive=True)
        small.save(PHOTOS / f"{base}-{size}.webp", "WEBP", quality=80, method=6)


def swap_tile(item, old_base, new_base, old_alt, new_alt, credit, width, height):
    out = item.replace(WEB + old_base + "-", WEB + new_base + "-").replace(WEB + old_base + ".jpg", WEB + new_base + ".jpg")
    old_esc, new_esc = html.escape(old_alt, quote=True), html.escape(new_alt, quote=True)
    out = out.replace(f'data-alt="{old_esc}"', f'data-alt="{new_esc}"')
    out = out.replace(f': {old_esc}"', f': {new_esc}"')  # aria-label="View larger: ..."
    out = out.replace(f"<span class=\"sr-only\">, {old_esc}</span>", f"<span class=\"sr-only\">, {new_esc}</span>")
    out = re.sub(r'data-credit="[^"]*"', f'data-credit="{html.escape(credit, quote=True)}"', out)
    out = re.sub(r'data-size="[^"]*"', f'data-size="JPG · {width} × {height} px"', out)
    thumb_h = 640 if height >= width else round(640 * height / width)
    thumb_w = round(thumb_h * width / height)
    out = re.sub(r'(<img src="[^"]*" srcset="[^"]*" sizes="[^"]*") width="\d+" height="\d+"', rf'\1 width="{thumb_w}" height="{thumb_h}"', out)
    return out


def replace(meta_file, pages):
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    jpg = meta_file.with_suffix(".jpg")
    slot = int(meta.get("slot", 0))
    credit = str(meta.get("photographer", "")).strip()
    alt = {k: str(v).strip() for k, v in (meta.get("alt") or {}).items()}
    index = slot - 1
    items = {lang: tiles(text) for lang, text in pages.items()}
    if not jpg.exists() or not credit or not all(alt.get(l) for l in PAGES) or any(index not in t for t in items.values()):
        warn(f"{meta_file.name}: photo, photographer, description or tile {slot} missing; nothing changed.")
        return False
    try:
        image = ImageOps.exif_transpose(Image.open(jpg))
        image.load()
        image = image.convert("RGB")
    except Exception as err:  # noqa: BLE001
        warn(f"{jpg.name} can't be read ({err}); nothing changed.")
        return False
    width, height = image.size
    if width < MIN_WIDTH:
        warn(f"{jpg.name} is {width} px wide, under {MIN_WIDTH}; nothing changed.")
        return False

    old_base = base_of(items["en"][index])
    if not old_base:
        warn(f"Tile {slot} has no photo file on the English page; nothing changed.")
        return False
    new_base = "dj-absoluut-" + "-".join(p for p in (slug(alt["en"]), slug(credit, 4)) if p)
    n = 2
    while (PHOTOS / f"{new_base}.jpg").exists() and new_base != old_base:
        new_base = re.sub(r"-v\d+$", "", new_base) + f"-v{n}"
        n += 1
    if new_base == old_base:
        new_base += "-new"

    PHOTOS.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(jpg, PHOTOS / f"{new_base}.jpg")  # the full-size download stays the photographer's file
    save_sizes(image, new_base)

    for lang in PAGES:
        item = items[lang][index]
        new_item = swap_tile(item, old_base, new_base, attr(item, "data-alt"), alt[lang], credit, width, height)
        pages[lang] = pages[lang].replace(item, new_item)

    still_used = {base_of(i) for i in tiles(pages["en"]).values()}
    if old_base not in still_used:
        for f in PHOTOS.glob(old_base + "*"):
            if f.stem == old_base or re.fullmatch(re.escape(old_base) + r"-\d+", f.stem):
                f.unlink()
    print(f"Tile {slot}: {old_base} -> {new_base} ({width} × {height} px, {credit})")
    return True


def rebuild_zip(page):
    names = [base_of(i) + ".jpg" for _, i in sorted(tiles(page).items()) if base_of(i)]
    tmp = ZIP.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            z.writestr(info, (PHOTOS / name).read_bytes())
    tmp.replace(ZIP)
    print(f"Rebuilt {ZIP.name}: {', '.join(names)}")


def main():
    metas = sorted(INCOMING.glob("photo-*.json")) if INCOMING.exists() else []
    if not metas:
        print("No replaced photos waiting.")
        return
    pages = {lang: path.read_text(encoding="utf-8") for lang, path in PAGES.items()}
    changed = False
    for meta in metas:
        try:
            changed = replace(meta, pages) or changed
        except Exception as err:  # noqa: BLE001
            warn(f"{meta.name}: {err}; nothing changed for this photo.")
    if changed:
        for lang, path in PAGES.items():
            path.write_text(pages[lang], encoding="utf-8")
        rebuild_zip(pages["en"])
    shutil.rmtree(INCOMING)
    print("Emptied incoming/.")
    if not changed:
        sys.exit(0)


if __name__ == "__main__":
    main()
