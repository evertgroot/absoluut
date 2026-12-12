"""Copy the public gig list from Bizvert (the IM Groot Admin sheet) into assets/bizvert-gigs.json.

The sheet's script serves the bookings Evert marked "Op website", with public fields only. This copy keeps the
site static and fast: the DJ page reads the file, never the sheet. If the feed can't be read or looks wrong,
the file stays as it was, so the site keeps showing the last good list (and gigs.json underneath it).
Only these fields are kept: date, event, venue, city, organizer, url, private. Fees or contacts never get in,
even if the feed would send them. Only upcoming gigs are kept (from yesterday on, so a night that runs past
midnight still shows): the DJ page lists upcoming gigs only, and past gigs live in Gigvert.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "bizvert-gigs.json")
URL = os.environ.get("BIZVERT_GIGS_URL", "").strip()
TEXT = ("event", "venue", "city", "organizer", "url")


def warn(msg):
    print(f"::warning::{msg}")
    sys.exit(0)


def clean(g):
    if not isinstance(g, dict):
        return None
    date = str(g.get("date", "")).strip()[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return None
    out = {"date": date}
    for k in TEXT:
        v = g.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()
    if "url" in out and not out["url"].startswith("https://"):
        del out["url"]
    priv = g.get("private")
    if priv:
        out["private"] = priv if priv in ("wedding", "event") else "event"
        for k in ("event", "venue", "organizer", "url"):
            out.pop(k, None)  # a private booking shows only "Wedding" / "Private Event" and the city
    elif "event" not in out:
        return None
    return out


def main():
    if not URL:
        warn("No BIZVERT_GIGS_URL yet; nothing to update.")
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "imgroot.nl gig list"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except Exception as e:  # noqa: BLE001
        warn(f"Could not read the Bizvert feed: {e}")
    raw = data.get("gigs") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        warn("The Bizvert feed has no gig list; keeping the last copy.")
    gigs = sorted(filter(None, map(clean, raw)), key=lambda g: (g["date"], g.get("event", "")))
    if raw and not gigs:
        warn("None of the feed's gigs could be read; keeping the last copy.")
    since = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    gigs = [g for g in gigs if g["date"] >= since]
    with open(OUT, "w", encoding="utf-8") as f:
        rows = ",\n".join("  " + json.dumps(g, ensure_ascii=False) for g in gigs)
        f.write("[\n" + (rows + "\n" if rows else "") + "]\n")
    print(f"{len(gigs)} upcoming gigs from Bizvert.")


if __name__ == "__main__":
    main()
