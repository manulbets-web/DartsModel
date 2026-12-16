"""Average closing odds and results from OddsPortal's server-rendered pages.

Each tournament-season results page (for example
/darts/world/pdc-world-championship-2024-2025/results/) is rendered on the
server with its most recent page of matches: date, players, final score and
the average closing odds across bookmakers. Further pages load through a
protected script call, which this scraper does not touch, so every season is
covered from its latest rounds backwards (around 50 matches).

Usage (GitHub Actions):
    python scrapers/oddsportal.py                     # discover + scrape
    python scrapers/oddsportal.py --parse-only page.html
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import pathlib
import re
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from darts.http import Blocked, Http  # noqa: E402

BASE = "https://www.oddsportal.com"
OUT = pathlib.Path("data/raw/oddsportal_matches.csv")
COLS = ["tournament", "season", "date", "status", "p1", "p2", "p1_slug", "p2_slug",
        "s1", "s2", "o1", "o2", "match_id", "url"]

DATE_HDR = re.compile(r"^(?:(Today|Yesterday|Tomorrow), )?(\d{1,2}) ([A-Z][a-z]{2})(?: (\d{4}))?")
MON = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
ODDS_RE = re.compile(r"^\d+\.\d{2}$")


def parse_date(txt: str, today: dt.date) -> str | None:
    m = DATE_HDR.match(txt.strip())
    if not m:
        return None
    rel, d, mon, yr = m.groups()
    year = int(yr) if yr else today.year
    try:
        return dt.date(year, MON[mon], int(d)).isoformat()
    except (KeyError, ValueError):
        return None


def _slug_pair(href: str):
    m = re.match(r"^/darts/h2h/([a-z0-9-]+)-[A-Za-z0-9]{8}/([a-z0-9-]+)-[A-Za-z0-9]{8}/#(\w+)", href or "")
    return (m.group(1), m.group(2), m.group(3)) if m else (None, None, None)


def _surname_of(display: str) -> str:
    return re.sub(r"\s+[A-Z]\.?$", "", display).strip().lower()


def assign_slugs(p1: str, p2: str, a: str, b: str):
    """h2h links list players alphabetically; map each slug to its display name."""
    if a is None:
        return None, None
    s1 = _surname_of(p1).replace(" ", "-")
    if a.startswith(s1 + "-") or a == s1:
        return a, b
    return b, a


def parse_page(html: str, tournament: str, season: str, url: str,
               today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    soup = BeautifulSoup(html, "lxml")
    rows, cur_date = [], None
    for el in soup.find_all(["div"]):
        cls = el.get("class") or []
        txt = el.get_text(" ", strip=True)
        # date headers are short divs whose own text starts with a date
        if len(txt) < 40 and DATE_HDR.match(txt) and not el.find("a"):
            d = parse_date(txt, today)
            if d:
                cur_date = d
            continue
        if not ("items-stretch" in cls and "border-b" in cls):
            continue
        a = el.find("a", href=re.compile(r"^/darts/h2h/"))
        if not a:
            continue
        parts = list(el.stripped_strings)
        if "-" not in parts:
            continue
        i = parts.index("-")
        odds = [p for p in parts[i + 1:] if ODDS_RE.match(p)]
        left, right = parts[:i], parts[i + 1:]
        status = "finished" if ("FIN" in left or "Finished" in left) else (
            "retired" if any(x in left for x in ("ret.", "Ret.", "w.o.", "canc.", "postp.")) else "scheduled")
        nums_left = [p for p in left if re.fullmatch(r"\d{1,2}", p)]
        p1 = left[-1]
        right_names = [p for p in right if not ODDS_RE.match(p) and not re.fullmatch(r"\d{1,2}", p)]
        p2 = right_names[0] if right_names else None
        nums_right = [p for p in right if re.fullmatch(r"\d{1,2}", p)]
        sa, sb, mid = _slug_pair(a.get("href"))
        p1_slug, p2_slug = assign_slugs(p1, p2 or "", sa, sb)
        rows.append({
            "tournament": tournament, "season": season, "date": cur_date, "status": status,
            "p1": p1, "p2": p2, "p1_slug": p1_slug, "p2_slug": p2_slug,
            "s1": nums_left[-1] if nums_left else None,
            "s2": nums_right[0] if nums_right else None,
            "o1": odds[0] if len(odds) >= 2 else None, "o2": odds[1] if len(odds) >= 2 else None,
            "match_id": mid, "url": url})
    return rows


SKIP = re.compile(r"modus|home-tour|exhibition|remote|senior|women|wdf|bdo|night-at|"
                  r"challenge|development|youth|junior|legends|nordic-darts|super-series|"
                  r"winmau|lakeside|world-cup-of-darts|league-of-legends")
MIN_SEASON = 2021


def _season_ok(season_slug: str) -> bool:
    yrs = [int(y) for y in re.findall(r"(\d{4})", season_slug)]
    return not yrs or max(yrs) >= MIN_SEASON


SEED_SLUGS = (
    ["pdc-world-championship", "premier-league", "world-matchplay", "world-grand-prix",
     "grand-slam", "grand-slam-of-darts", "players-championship-finals", "uk-open",
     "european-championship", "masters", "the-masters", "world-masters",
     "world-series-of-darts-finals", "world-series-finals",
     "bahrain-darts-masters", "saudi-arabia-darts-masters", "dutch-darts-masters",
     "nordic-darts-masters", "us-darts-masters", "poland-darts-masters",
     "australian-darts-masters", "new-zealand-darts-masters", "belgian-darts-open",
     "european-darts-open", "german-darts-grand-prix", "german-darts-open",
     "international-darts-open", "austrian-darts-open", "czech-darts-open",
     "dutch-darts-championship", "european-darts-grand-prix", "european-darts-trophy",
     "european-darts-matchplay", "hungarian-darts-trophy", "flanders-darts-trophy",
     "baltic-sea-darts-open", "slovak-darts-open", "poland-darts-open", "swiss-darts-trophy"]
    + [f"players-championship-{i}" for i in range(1, 35)]
    + [f"european-tour-{i}" for i in range(1, 16)])


def discover(http: Http) -> list[tuple[str, str]]:
    """(tournament_slug, season_results_url) for every PDC tournament-season.

    OddsPortal has no plain-HTML tournament index, so we start from a list of
    PDC event slugs (a slug that does not exist simply returns 404) and read
    each event's season archive links from its results page.
    """
    slugs = [s for s in SEED_SLUGS if not SKIP.search(s)]
    out = []
    for slug in slugs:
        try:
            resp = http.get(f"{BASE}/darts/world/{slug}/results/")
        except Blocked as e:
            print("blocked:", e)
            return out
        if resp.status_code != 200:
            continue
        page = resp.text
        out.append((slug, f"{BASE}/darts/world/{slug}/results/"))
        seasons = sorted(set(re.findall(
            rf'href="/darts/world/({re.escape(slug)}-\d{{4}}(?:-\d{{4}})?)/results/"', page)))
        out += [(slug, f"{BASE}/darts/world/{s}/results/") for s in seasons if _season_ok(s)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parse-only", nargs="*")
    ap.add_argument("--max-pages", type=int, default=2000)
    ap.add_argument("--max-minutes", type=float, default=45.0)
    a = ap.parse_args()
    rows: list[dict] = []
    if a.parse_only is not None:
        for p in a.parse_only:
            rows += parse_page(open(p, encoding="utf-8").read(), "local", "local", p)
    else:
        import time
        t0 = time.time()
        http = Http(delay=4.0, max_429=1)
        targets = discover(http)
        print(len(targets), "tournament-season pages", flush=True)
        for i, (slug, url) in enumerate(targets[: a.max_pages]):
            if (time.time() - t0) / 60 > a.max_minutes:
                print("time budget reached after", i, "pages", flush=True)
                break
            season = url.rstrip("/").split("/")[-2]
            try:
                rows += parse_page(http.get(url).text, slug, season, url)
            except Blocked as e:
                print("blocked, stopping:", e, flush=True)
                break
            if i % 25 == 0:
                _write(rows)
                print(i, "pages,", len(rows), "rows", flush=True)
    n = _write(rows)
    print(n, "matches ->", OUT)


def _write(rows: list[dict]) -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    seen, uniq = set(), []
    for r in rows:
        k = (r["match_id"], r["season"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(uniq)
    return len(uniq)


if __name__ == "__main__":
    main()
