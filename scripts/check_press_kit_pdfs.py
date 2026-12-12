#!/usr/bin/env python3
"""Check the freshly printed press kit PDFs and keep the old ones when nothing really changed.

Run from the repo root after printing (see .github/workflows/press-kit-pdf.yml).
- Each PDF must be exactly one page; if not, the script fails so a broken PDF never goes live.
- Chrome writes the print time into every PDF, so a new print never equals the old file byte for byte.
  The script compares the PDFs with those dates left out. When only the dates differ, it puts the
  saved PDF back, so the site history doesn't get another ~8 MB copy of the same files.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIR = ROOT / "assets" / "press-kit"
DATES = re.compile(rb"/(CreationDate|ModDate) \(D:[^)]*\)")


def pages(data):
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


def saved(path):
    rel = path.relative_to(ROOT).as_posix()
    out = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True)
    return out.stdout if out.returncode == 0 else None


def main():
    failed = False
    for lang in ("en", "nl", "it"):
        new_path = DIR / f"Absoluut-Press-Kit-{lang.upper()}.pdf"
        copy_path = DIR / f"dj-absoluut-press-kit-{lang}.pdf"
        new = new_path.read_bytes()
        n = pages(new)
        if n != 1:
            print(f"::error::{new_path.name} has {n} pages instead of 1.")
            failed = True
            continue
        old = saved(new_path)
        if old is not None and DATES.sub(b"", old) == DATES.sub(b"", new):
            print(f"{new_path.name}: no change apart from the print date, keeping the saved PDF.")
            subprocess.run(["git", "checkout", "--", str(new_path), str(copy_path)], cwd=ROOT, check=True)
        else:
            print(f"{new_path.name}: changed (1 page).")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
