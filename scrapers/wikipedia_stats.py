"""Per-player statistics tables from Wikipedia's darts event pages (180s, checkouts).

Many event pages carry a table of each player's tournament totals: legs won and lost,
180s, 140+, 100+ scores, highest checkout, average, checkout success. Nothing on the
open web gives per-match 180s or checkouts without a licence, so these tournament
totals are what the 180 rate and checkout models are fitted to.

For every page in data/raw/wikipedia/titles.json (plus any page a search for
"World Matchplay", "Grand Slam of Darts", "World Grand Prix" ... finds), keeps each
wikitable whose header mentions 180s or a checkout, as raw wikitext:
  data/raw/wikipedia_stats/tables.jsonl   one line per table: {title, index, text}
Parsing is done offline by scripts/fit_props.py.

    python scrapers/wikipedia_stats.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts.http import BOT_UA, Http  # noqa: E402
from scrapers.wikipedia import API, fetch_pages  # noqa: E402

OUT = ROOT / "data" / "raw" / "wikipedia_stats"
EXTRA = ["World Matchplay", "World Grand Prix (darts)", "Grand Slam of Darts", "European Championship (darts)",
         "Players Championship Finals", "Premier League Darts", "UK Open", "Masters (darts)", "World Series of Darts Finals",
         "PDC World Darts Championship", "World Cup of Darts", "Champions League of Darts"]
KEY = re.compile(r"180s?\b|[Cc]heckout|[Hh]igh(est)? finish")


def more_titles(http: Http) -> list[str]:
    out = []
    for q in EXTRA:
        for year in range(2008, 2028):
            out.append(f"{year} {q}")
    return out


def tables(text: str) -> list[str]:
    out, depth, start = [], 0, None
    for m in re.finditer(r"\{\||\|\}", text):
        if m.group() == "{|":
            if depth == 0:
                start = m.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                out.append(text[start:m.end()])
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    http = Http(delay=1.0, ua=BOT_UA)
    titles = json.load(open(ROOT / "data" / "raw" / "wikipedia" / "titles.json"))
    titles = sorted(set(titles) | set(more_titles(http)))
    pages = fetch_pages(http, titles)
    n = 0
    with open(OUT / "tables.jsonl", "w") as f:
        for title, text in sorted(pages.items()):
            for i, t in enumerate(tables(text or "")):
                head = t[:1500]
                if KEY.search(head) and len(t) < 200_000:
                    f.write(json.dumps({"title": title, "index": i, "text": t}) + "\n")
                    n += 1
    print(f"{len(pages)} pages fetched of {len(titles)} asked; {n} tables kept")


if __name__ == "__main__":
    main()
