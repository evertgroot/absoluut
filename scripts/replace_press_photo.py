#!/usr/bin/env python3
"""Put press photos changed in Gigvert on the press kit (EN/NL/IT), in the photos ZIP and (through the PDF run) in the PDFs.

Evert approved this on 17 Dec 2026, and the bio photo, Edit Details and Use Previous Photo on 29 Dec 2026. The IM Groot
Admin sheet's script commits what he did in Gigvert to main:

    assets/press-kit/incoming/photo-N.json     {"slot": N, "action": ..., "photographer": ..., "alt": {"en", "nl", "it"}, "at": ...}
    assets/press-kit/incoming/photo-N.jpg      the new photo, already cropped (only for "replace")
    assets/press-kit/incoming/photo-bio.jpg    the bio photo as the site shows it, and
    assets/press-kit/incoming/photo-bio-pdf.jpg   as the PDF shows it (3:2)

N is a tile (1 to 4) or "bio", the photo beside the biography and in the PDFs. The action is "replace" (left out means
this), "details" (only the photographer and descriptions) or "previous" (swap back to the photo it had before).

That commit starts press-kit-pdf.yml, which runs this script before the zip sizes and the PDFs. For each photo here:

- The full-size JPEG is saved as assets/press-kit/photos/dj-absoluut-<description>-<photographer>.jpg, with 320, 640
  and 1600 px versions as JPEG and WebP. The place it was taken (GPS) and every other hidden detail is taken out.
- Tile N (data-i = N - 1) on the three pages gets the new files, alt text, photographer and size. The bio photo's files
  go in assets/press-kit/bio/ and into #bio-photo and .pdf-photo. Nothing else on the pages changes.
- The old photo's files are removed when no other tile uses them, and dj-absoluut-press-photos.zip is rebuilt from
  the tiles in their order. assets/press-kit/previous.json remembers in which commit the old files are.
- The incoming files are removed. A photo that can't be used (too small, unreadable) changes nothing and stays in
  incoming/: Gigvert then says "The Site Didn't Update", and a new photo for the same place replaces it.

Run it from the repo root, in a git checkout. It needs Pillow.
"""
import html
import io
import json
import pathlib
import re
import subprocess
import unicodedata
import zipfile

from PIL import Image, ImageCms, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
INCOMING = ROOT / "assets/press-kit/incoming"
PHOTOS = ROOT / "assets/press-kit/photos"
BIO = ROOT / "assets/press-kit/bio"
PREVIOUS = ROOT / "assets/press-kit/previous.json"
ZIP = ROOT / "assets/press-kit/dj-absoluut-press-photos.zip"
WEB = "/assets/press-kit/photos/"
PAGES = {
    "en": ROOT / "absoluut/press-kit/index.html",
    "nl": ROOT / "nl/absoluut/press-kit/index.html",
    "it": ROOT / "it/absoluut/press-kit/index.html",
}
SIZES = (320, 640, 1600)
MIN_WIDTH = 2700
# The bio photo is only shown, never downloaded: its widths on the page and in the PDF.
BIO_SIZES = {"site": 1100, "pdf": 1500}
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


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def without_metadata(data):
    """The same JPEG, not recompressed, without Exif (GPS), XMP, IPTC and comments. The color profile stays."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, i = bytearray(data[:2]), 2
    while True:
        if data[i] != 0xFF:
            raise ValueError("a broken JPEG")
        marker = data[i + 1]
        if marker == 0xFF:  # a fill byte
            i += 1
            continue
        if marker == 0xDA:  # the picture itself: up to its end marker, so nothing hidden after it comes along
            end = data.rfind(b"\xff\xd9")
            return bytes(out + (data[i:end + 2] if end > i else data[i:]))
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        icc = marker == 0xE2 and data[i + 4:i + 16] == b"ICC_PROFILE\0"
        if icc or marker in (0xE0, 0xEE) or not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            out += data[i:end]
        i = end


def read_photo(path):
    """The photo upright in RGB, and its JPEG bytes without hidden details."""
    data = path.read_bytes()
    image = Image.open(io.BytesIO(data))
    image.load()
    profile = image.info.get("icc_profile")
    # Several pictures in one file (an iPhone's gain map) or a turned one: saved again, as one upright picture.
    again = image.format != "JPEG" or image.getexif().get(0x0112, 1) != 1
    image = ImageOps.exif_transpose(image).convert("RGB")
    if again:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=95, icc_profile=profile)
        data = buffer.getvalue()
    return in_srgb(image, profile), without_metadata(data)


def in_srgb(image, profile):
    """An iPhone photo's wide colors turned into the web's, or the small versions look dull."""
    if not profile:
        return image
    try:
        return ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
    except ImageCms.PyCMSError:
        return image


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


def set_words(item, alt, credit):
    """A tile with another description and photographer; the photo stays."""
    base, (w, h) = base_of(item), size_of(item)
    return swap_tile(item, base, base, attr(item, "data-alt"), alt, credit, w, h)


def size_of(item):
    return tuple(int(n) for n in re.findall(r"\d+", attr(item, "data-size"))[:2])


def load_previous():
    return json.loads(PREVIOUS.read_text(encoding="utf-8")) if PREVIOUS.exists() else {}


def replace_tile(slot, meta, jpg, pages, previous):
    index = slot - 1
    items = {lang: tiles(text) for lang, text in pages.items()}
    if any(index not in t for t in items.values()):
        raise ValueError(f"there is no tile {slot}")
    now = {"base": base_of(items["en"][index]), "credit": attr(items["en"][index], "data-credit"),
           "alt": {lang: attr(items[lang][index], "data-alt") for lang in PAGES}, "size": size_of(items["en"][index])}
    if not now["base"]:
        raise ValueError(f"tile {slot} has no photo file on the English page")
    action, alt, credit = meta["action"], meta["alt"], meta["photographer"]

    if action == "details":
        for lang in PAGES:
            pages[lang] = pages[lang].replace(items[lang][index], set_words(items[lang][index], alt[lang], credit))
        print(f"Tile {slot}: details changed ({credit})")
        return

    if action == "previous":
        old = previous.get(str(slot))
        if not old:
            raise ValueError("it has no previous photo")
        base, alt, credit, (width, height) = old["base"], old["alt"], old["credit"], old["size"]
        bring_back(old["commit"], [PHOTOS / f"{base}.jpg"] + [PHOTOS / f"{base}-{s}.{k}" for s in SIZES for k in ("jpg", "webp")])
    else:
        image, data = read_photo(jpg)
        width, height = image.size
        if width < MIN_WIDTH:
            raise ValueError(f"it is {width} px wide, under {MIN_WIDTH}")
        base = free_name(PHOTOS, alt["en"], credit)
        PHOTOS.mkdir(parents=True, exist_ok=True)
        (PHOTOS / f"{base}.jpg").write_bytes(data)
        save_sizes(image, base)

    for lang in PAGES:
        item = items[lang][index]
        pages[lang] = pages[lang].replace(item, swap_tile(item, now["base"], base, attr(item, "data-alt"), alt[lang], credit, width, height))
    previous[str(slot)] = {**now, "commit": git("rev-parse", "HEAD").decode().strip()}
    if now["base"] not in {base_of(i) for i in tiles(pages["en"]).values()}:
        for f in PHOTOS.glob(now["base"] + "*"):
            if f.stem == now["base"] or re.fullmatch(re.escape(now["base"]) + r"-\d+", f.stem):
                f.unlink()
    print(f"Tile {slot}: {now['base']} -> {base} ({width} × {height} px, {credit})")


def free_name(folder, description, credit):
    """dj-absoluut-<description>-<photographer>, with -v2 when that photo is or was there: browsers keep old files."""
    name = base = "dj-absoluut-" + "-".join(p for p in (slug(description), slug(credit, 4)) if p)
    used = git("log", "--format=", "--name-only", "HEAD", "--", str(folder)).decode()
    n = 2
    while any(f"/{base}{end}" in used or (folder / f"{base}{end}").exists() for end in (".jpg", "-site.jpg")):
        base = f"{name}-v{n}"
        n += 1
    return base


def bring_back(commit, files):
    """Files as they were in an older commit (the workflow's checkout is shallow, so that commit is fetched first)."""
    try:
        git("cat-file", "-e", commit)
    except subprocess.CalledProcessError:
        git("fetch", "-q", "--depth", "1", "origin", commit)
    for f in files:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(git("show", f"{commit}:{f.relative_to(ROOT).as_posix()}"))


BIO_IMG = re.compile(r'<img id="bio-photo"[^>]*>')
PDF_IMG = re.compile(r'<img class="pdf-only pdf-photo"[^>]*>')


def set_attr(tag, name, value):
    value = html.escape(str(value), quote=True)
    if re.search(rf' {name}="', tag):
        return re.sub(rf' {name}="[^"]*"', lambda _: f' {name}="{value}"', tag, count=1)
    return tag[:-1] + f' {name}="{value}">'


def replace_bio(meta, jpg, pages, previous):
    tags = {lang: (BIO_IMG.search(text), PDF_IMG.search(text)) for lang, text in pages.items()}
    if not all(a and b for a, b in tags.values()):
        raise ValueError("the bio photo isn't on every page")
    site, pdf = tags["en"][0].group(0), tags["en"][1].group(0)
    now = {"site": attr(site, " src"), "pdf": attr(pdf, " src"), "credit": attr(site, "data-credit"),
           "alt": {lang: attr(tags[lang][0].group(0), " alt") for lang in PAGES},
           "siteSize": [int(attr(site, " width")), int(attr(site, " height"))], "pdfSize": [int(attr(pdf, " width")), int(attr(pdf, " height"))]}
    new = {**now, "alt": meta["alt"], "credit": meta["photographer"]}

    if meta["action"] == "previous":
        new = previous.get("bio")
        if not new:
            raise ValueError("it has no previous photo")
        files = [new[k][:-5] + end for k, ends in (("site", (".webp", ".jpg", "-640.webp", "-640.jpg")), ("pdf", (".webp", ".jpg"))) for end in ends]
        bring_back(new["commit"], [ROOT / f.lstrip("/") for f in files])
    elif meta["action"] == "replace":
        pictures = {"site": read_photo(jpg)[0], "pdf": read_photo(jpg.with_name("photo-bio-pdf.jpg"))[0]}
        for kind, image in pictures.items():
            if image.width < BIO_SIZES[kind]:
                raise ValueError(f"its {kind} crop is {image.width} px wide, under {BIO_SIZES[kind]}")
        base = free_name(BIO, meta["alt"]["en"], meta["photographer"])
        BIO.mkdir(parents=True, exist_ok=True)
        for kind, image in pictures.items():
            for size in (BIO_SIZES[kind], 640) if kind == "site" else (BIO_SIZES[kind],):
                small = image.resize((size, round(image.height * size / image.width)), Image.LANCZOS)
                name = BIO / f"{base}-{kind}{'-640' if size == 640 else ''}"
                small.save(name.with_suffix(".jpg"), "JPEG", quality=85, optimize=True, progressive=True)
                small.save(name.with_suffix(".webp"), "WEBP", quality=80, method=6)
                if size != 640:
                    new[kind + "Size"] = list(small.size)
            new[kind] = "/" + (BIO / f"{base}-{kind}.webp").relative_to(ROOT).as_posix()

    for lang in PAGES:
        site, pdf = (m.group(0) for m in tags[lang])
        a = set_attr(site, "src", new["site"])
        a = set_attr(a, "srcset", f"{new['site'][:-5]}-640.webp 640w, {new['site']} {new['siteSize'][0]}w")
        a = set_attr(set_attr(a, "width", new["siteSize"][0]), "height", new["siteSize"][1])
        a = set_attr(set_attr(a, "alt", new["alt"][lang]), "data-credit", new["credit"])
        b = set_attr(set_attr(pdf, "src", new["pdf"]), "alt", new["alt"][lang])
        b = set_attr(set_attr(b, "width", new["pdfSize"][0]), "height", new["pdfSize"][1])
        pages[lang] = pages[lang].replace(site, a).replace(pdf, b)
    if meta["action"] != "details":
        previous["bio"] = {**now, "commit": git("rev-parse", "HEAD").decode().strip()}
        # The first bio photo lives in assets/img, where other pages may use it: only our own folder is tidied.
        for old in (now["site"], now["pdf"]):
            if old.startswith("/assets/press-kit/bio/") and old not in (new["site"], new["pdf"]):
                for f in BIO.glob(pathlib.Path(old).stem + "*"):
                    f.unlink()
    print(f"Bio photo: {meta['action']} ({new['credit'] or 'no photographer'})")


def change(meta_file, pages, previous):
    """One change from Gigvert on copies of the pages; raises when it can't be done."""
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    jpg = meta_file.with_suffix(".jpg")
    meta["action"] = meta.get("action") or "replace"
    if meta["action"] == "replace" and not jpg.exists():
        # The photo itself went in with an earlier run, and this file only corrects its words.
        meta["action"] = "details"
    meta["photographer"] = str(meta.get("photographer") or "").strip()
    meta["alt"] = {k: str(v).strip() for k, v in (meta.get("alt") or {}).items()}
    if meta["action"] != "previous" and not (meta["photographer"] and all(meta["alt"].get(lang) for lang in PAGES)):
        raise ValueError("the photographer or a description is missing")
    if meta.get("slot") == "bio":
        replace_bio(meta, jpg, pages, previous)
    else:
        replace_tile(int(meta.get("slot", 0)), meta, jpg, pages, previous)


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
        print("No changed photos waiting.")
        return
    pages = {lang: path.read_text(encoding="utf-8") for lang, path in PAGES.items()}
    previous = load_previous()
    changed = False
    for meta in metas:
        trial, trial_previous = dict(pages), dict(previous)
        try:
            change(meta, trial, trial_previous)
        except Exception as err:  # noqa: BLE001
            warn(f"{meta.name}: {err}; nothing changed for this photo, it waits in incoming/.")
            continue
        pages, previous, changed = trial, trial_previous, True
        for f in (meta, meta.with_suffix(".jpg"), meta.with_name(meta.stem + "-pdf.jpg")):
            f.unlink(missing_ok=True)
    if changed:
        for lang, path in PAGES.items():
            path.write_text(pages[lang], encoding="utf-8")
        PREVIOUS.write_text(json.dumps(previous, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        rebuild_zip(pages["en"])


if __name__ == "__main__":
    main()
