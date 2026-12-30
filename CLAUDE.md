# imgroot.nl: how this repository works

The personal website of Evert Groot (content strategist, creator, DJ as Absoluut, co-founder of BOPS). Static HTML/CSS in English, Dutch and Italian, hosted on GitHub Pages at imgroot.nl. Read the copy skills (listed under Site facts) for audience, positioning and tone before changing copy or layout.

## Talking to Evert

Evert is not technical. Explain changes in plain English, without git jargon ("I've set up a proposal" instead of "I opened a PR").

## Workflow: branch, review, then live

1. Pull `main` first. A GitHub Action commits to `main` every day (see Automation), so a local copy is often behind.
2. Make the change on a new branch. **Never push to `main`.**
3. Push the branch and open a pull request with `gh`. The "Check the site" check (`site-checks.yml`, `scripts/check_site.py`) must be green before asking for "merge". Run `python3 scripts/check_site.py` locally first.
4. Before asking for approval, list every change as before / after: visible copy, page titles, meta and og descriptions, sitemap, structured data, workflows. A summary like "titles shortened" is not enough. Use a table (page | now | after) for repeated changes.
5. Evert approves with "merge". Then run `gh pr merge N --merge`.
6. If no Pages build starts for the merge commit within about 30 seconds, trigger one: `gh api -X POST repos/evertgroot/absoluut/pages/builds`. Merges sometimes don't start a build.
7. Check the live page with `curl` afterwards.

## Rules for every change

- **No framework and no build step.** This is a hard constraint. Shared behavior lives in `assets/site.js`, styles in `assets/css/`, fonts are self-hosted in `assets/fonts/`.
- **All three languages together.** English is at the root, Dutch under `/nl/`, Italian under `/it/`. A copy change in one language gets the matching change in the other two in the same PR, or a question to Evert. Rename a thing everywhere it appears: cards, case H1s, page titles, "Next case" links. Search all three languages for the old text before opening the PR.
- **US English** for the English pages: American spelling, Title Case for titles, buttons and labels.
- **Press kit PDF.** Any change to the press kit (`absoluut/press-kit/` and its `nl/` and `it/` versions), or a site-wide change that shows up in it (act name, URLs, titles, contact lines), needs the PDF checked. Print-only blocks (such as `pdf-name`, `pk-pdf-zip`, `pk-pdf-vid`, `pk-pdf-src`, `pk-pdf-rider-q`) are separate from the screen copy. Before merging, check the print preview of EN, NL and IT in Chrome (`assets/css/press-kit.css` print styles) and make sure each is still one page. Don't commit PDFs in the PR: after the merge `press-kit-pdf.yml` prints them, fails if a PDF is not one page, and only saves PDFs whose content changed (a reprint with only a new print date is thrown away).
- **Old paths stay.** The DJ page is `/absoluut/`. `/dj/` and `/djabsoluut/` (and the older `dj.html`) are redirect stubs: keep them.
- **Cache-busting.** CSS and JS are loaded with `?v=<first 8 characters of the file's md5>`. After changing a CSS or JS file, update that hash in every HTML file that loads it.
- **Gigs from Bizvert.** New gigs are entered once in Bizvert's Boekingen (IM Groot Admin sheet). Bookings marked "Op website" are copied by `update-bizvert-gigs.yml` (`scripts/update_bizvert_gigs.py`, feed URL in the repository secret `BIZVERT_GIGS_URL`) into `assets/bizvert-gigs.json`, upcoming gigs only (from yesterday on). It is scheduled every 15 minutes, but GitHub delays and skips scheduled runs, so in practice it runs a few times a day. To publish a gig right away, run the workflow by hand (Actions, "Update gigs from Bizvert", Run workflow), or send a `bizvert-gigs` repository_dispatch event. Don't edit that file by hand. The DJ page merges it with `assets/gigs.json`: a Bizvert gig on the same date with the same name replaces the hand entry but keeps its logo and note. Logos come from `assets/gig-logos.json` by organiser, then event name, so a new logo is one line there plus the image. If the feed fails, the last good copy and gigs.json keep showing.
- **Hand-made gigs** are in `assets/gigs.json` (fields `date`, `event`, `venue`, `city`, optional `url`, `show`, `logo`, `note`, `organizer`, `private` = `wedding` or `event`). Use it for drafts that aren't in Bizvert yet, and for extras on a Bizvert gig (logo, note, organizer link). Drafts go in hidden (`show: false`) until Evert says otherwise; a matching Bizvert gig shows anyway. The file holds upcoming gigs only: past gigs were removed on 11 Dec 2026 and live in Gigvert. Gig logos: trim empty space, make them white (site logos are CSS masks), save under `assets/img/`. On Evert's Mac the source files are in `~/Documents/Claude/* evert folder - logos for gigs/`.

## Site facts

- Two identities on one site: **Evert Groot** (homepage, near-black with turquoise `#7bd6e0`) and **Absoluut** (DJ page and press kit, aubergine with red `#c8193a` and pink `#ff9fb2`).
- Fonts: Baloo Bhai 2 (headings) and Manrope (body), self-hosted. Forms go through Web3Forms. Analytics: GoatCounter, no cookies.
- `78635e156c1fe36844998bc803d08a77.txt` is the IndexNow key. It is meant to be public.
- Positioning, tone of voice and copy rules for the homepage and cases: the Claude skills evert-groot-voice and evert-writing-style. DJ page, press kit, facts and bios: absoluut-brand-site and absoluut-voice. The two Content Handbook artifacts were retired in November 2026 and are archives only.

## Copy rules

- English: American spelling, Title Case for titles, buttons and labels. Dutch: "dj" in lowercase, "DJ" at the start of a sentence, "DJ Absoluut" as the act name. Italian: "DJ".
- No claims without a number. Leave it out rather than keep it vague.
- Specific titles, no empty words like "Impactful" or "& More". No em dashes, no buzzwords.
- Headings match in meaning across all three languages. When Evert picks a heading in one language, the others follow it.
- Homepage: strategist first. Title and meta description say "Content Strategist & DJ".
- On mobile, never leave one word alone on the last line of a heading: keep the last two words together with `&nbsp;`.
- No promises about reply time in form texts.
- Reviews on the DJ page are quotes: never edit them.
- Kaspersky and Ferry van der Nat may appear under brand events. Past gigs are no longer listed on the site (they live in Gigvert); the DJ page shows upcoming gigs only.

## SEO rules

- Page titles under 60 characters. Case pages don't end in " | Evert Groot".
- Meta descriptions under 155 to 160 characters.
- Every page has a self-referencing canonical and hreflang for NL, EN, IT and x-default.
- Search Console is in the Google account evert@imgroot.nl (domain property `imgroot.nl`), not the BOPS account.

## Automation (GitHub Actions)

- **Next BOPS night on the homepage** comes from Gigvert (Evert, 20 Dec 2026), not from The Other Side's agenda: `assets/site.js` takes the first upcoming gig in `assets/bizvert-gigs.json` whose name starts with "BOPS" (so it must be marked "Op website" in Gigvert, and it then also shows in the DJ page's gig list). No BOPS gig, or the file can't be read: the card says "New date coming soon" and keeps the link to the BOPS website.
- `update-bizvert-gigs.yml`: copies upcoming Bizvert gigs into `assets/bizvert-gigs.json` (see Gigs from Bizvert).
- `press-kit-pdf.yml`: after a press kit change is merged, updates the zip sizes, prints the PDFs, checks each is one page (`scripts/check_press_kit_pdfs.py`), commits only the PDFs that changed and requests a Pages build. Gigvert's Publish starts it with a `press-kit` repository_dispatch: it first copies the bios from the sheet (`scripts/update_press_kit_bio.py`, feed URL in the repository secret `PRESS_KIT_FEED_URL`), refusing an empty or much shorter bio, and commits pages and PDFs together.
- **Press photos are changed from Gigvert** (iPhone and Mac; Evert approved it on 17 Dec 2026, the bio photo, Edit Details and Use Previous Photo on 29 Dec 2026): the sheet's script commits the change to `assets/press-kit/incoming/`, which starts `press-kit-pdf.yml`; `scripts/replace_press_photo.py` makes the sizes, takes out hidden details like the location, swaps that photo on the three pages (files, alt text, photographer, size), removes the old files, rebuilds `dj-absoluut-press-photos.zip` and empties `incoming/`. The bio photo (`#bio-photo` and `.pdf-photo`) lives in `assets/press-kit/bio/` once it's changed; its photographer is only in `data-credit`, not shown. `assets/press-kit/previous.json` says which commit holds the photo before. A photo that can't be used stays in `incoming/` and Gigvert says the site didn't update. Don't put files in `incoming/` by hand.
- `scripts/build_press_kit.sh` is what `press-kit-pdf.yml` runs. It resets to the newest `main` and pushes: never run it in a working copy.
- **Press kit bios live in Gigvert** (IM Groot Admin sheet, Press Kit tab) since Evert approved it on 16 Dec 2026. Don't edit `#bio-text` or `#bio-short-text` by hand: the next Publish from Gigvert overwrites them. Change the bio in Gigvert, or in the sheet's tab.
- `sitemap-lastmod.yml` and `indexnow.yml`: keep `sitemap.xml` dates current and notify search engines.
- `site-checks.yml`: runs `scripts/check_site.py` on every pull request (cache-busting hashes, canonical and hreflang, title and description lengths, sitemap, EN/NL/IT versions, one H1 and at least 100 words of text in the raw HTML without JavaScript, JSON files).

## Checking a change (Mac session)

- Show every visible change in the browser pane preview before asking for "merge". The preview server can't read `~/Downloads`, so copy the repo (without `.git`) to the session scratchpad and serve it on `127.0.0.1:8750`.
- Also check it in Safari: the iOS Simulator for mobile, and Mac Safari through `safaridriver` for hover and click. Some bugs show up only in Safari, like a focused `<main>` jumping to the top, or radios that ignore their height without `appearance: none`.
- Put temporary debug scripts in the scratchpad copy only, never in the repo.

The older copy in `~/Downloads/imgroot-website` is outdated. Don't work there.
