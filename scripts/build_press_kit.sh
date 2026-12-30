#!/usr/bin/env bash
# Builds the press kit from the newest main and pushes it (press-kit-pdf.yml): the bios from Gigvert, the photos changed
# in Gigvert, the zip sizes, the PDFs and their check, all in one commit or nothing. If main changed the press kit in the
# meantime, it starts again from there, at most four times. A failed check stops it before anything is saved.
set -euo pipefail
cd "$(dirname "$0")/.."

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
# The local site's files are read from this folder; the last commit's own files are never needed.
python3 -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &
server=$!
trap 'kill $server 2>/dev/null || true' EXIT
sleep 2

build() {
  message="Update press kit PDFs and zip sizes"
  # Every run reads the bios: GitHub keeps only one waiting run, so a photo's run can take the place of a bio's.
  # Only a run that Publish started stops when the bios can't be read.
  if python3 scripts/update_press_kit_bio.py; then
    git diff --quiet || message="Update press kit bio from Gigvert"
  elif [ "${GITHUB_EVENT_NAME:-}" = "repository_dispatch" ]; then
    return 1
  else
    echo "::warning::The bios weren't read this time; the ones on the site stay."
  fi
  if ls assets/press-kit/incoming/photo-*.json >/dev/null 2>&1; then
    python3 -c "import PIL" 2>/dev/null || pip install --quiet pillow
    python3 scripts/replace_press_photo.py
    git diff --quiet -- assets/press-kit/incoming || message="Replace press photo from Gigvert"
  fi
  python3 scripts/update_zip_sizes.py
  for lang in en nl it; do
    path="/absoluut/press-kit/"
    [ "$lang" != "en" ] && path="/$lang/absoluut/press-kit/"
    pdf="assets/press-kit/Absoluut-Press-Kit-${lang^^}.pdf"
    rm -f "$pdf"
    timeout 120 "${CHROME:-google-chrome}" --headless=new --no-sandbox --disable-gpu --no-pdf-header-footer \
      --run-all-compositor-stages-before-draw --window-size=1280,6000 --virtual-time-budget=8000 \
      --print-to-pdf="$pdf" "http://127.0.0.1:8000$path" || true
    test -s "$pdf"
    # the old file name stays as a copy, so links that were already shared keep working
    cp "$pdf" "assets/press-kit/dj-absoluut-press-kit-$lang.pdf"
  done
  # one page each; the old ones stay when nothing changed
  python3 scripts/check_press_kit_pdfs.py
}

for attempt in 1 2 3 4; do
  git fetch -q origin main
  git reset -q --hard origin/main
  git clean -fdq assets/press-kit
  # A plain call, not in an if: there bash would go on after a failed step.
  build
  git add -A assets/press-kit absoluut/press-kit nl/absoluut/press-kit it/absoluut/press-kit
  if git diff --cached --quiet; then
    echo "Nothing changed."
    exit 0
  fi
  git commit -q -m "$message"
  # Other commits (the gigs) go underneath; one that touched the press kit makes this start again.
  if git pull --rebase -q origin main && git push -q origin HEAD:main; then
    # pushes made by this workflow do not start a Pages build on their own
    gh api -X POST "repos/${GITHUB_REPOSITORY:-}/pages/builds" || true
    exit 0
  fi
  git rebase --abort 2>/dev/null || true
  echo "main changed in the meantime (attempt $attempt): starting again from the newest version."
done
echo "::error::main kept changing; nothing was saved. Run this workflow again."
exit 1
