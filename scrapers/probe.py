"""Fetch a list of candidate URLs once and record what comes back.

Used to find out which darts data and odds sources a GitHub Actions runner
can reach without tripping bot protection. One polite request per URL; a
Cloudflare challenge or 403 is recorded and the source is dropped, never
worked around.
"""
import csv
import hashlib
import pathlib
import sys
import time

import requests

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 DartsModel-research")
OUT = pathlib.Path("data/probe")


def slug(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:10]


def main(url_file: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    urls = [u.strip() for u in pathlib.Path(url_file).read_text().splitlines()
            if u.strip() and not u.startswith("#")]
    rows = []
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
    for url in urls:
        try:
            r = s.get(url, timeout=30)
            body = r.text
            cf = ("cf-chl" in body) or ("Just a moment" in body[:3000])
            ext = "json" if "json" in r.headers.get("content-type", "") else "html"
            fn = f"{slug(url)}.{ext}"
            (OUT / fn).write_text(body[:3_000_000], encoding="utf-8")
            rows.append([url, r.status_code, len(body), cf,
                         r.headers.get("content-type", ""), fn])
        except Exception as e:  # noqa: BLE001 - record and continue
            rows.append([url, "ERR", 0, "", repr(e)[:200], ""])
        time.sleep(2)
    with open(OUT / "status.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["url", "status", "bytes", "cf_challenge", "content_type", "file"])
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "jobs/probe_urls.txt")
