"""Match results with three-dart averages from Wikipedia event brackets.

Wikipedia's PDC event pages draw their brackets with `{{#invoke:bracket|...}}`
and write each player as `{{#invoke:DartsRankings|PDCFlag|Name|avg=101.54}}`.
Every round label carries the format ("best of 5 sets") and the dates. That
gives a consistent, openly licensed record of every televised PDC match:
players, seeds, score in sets or legs, and both averages.

Usage (GitHub Actions):
    python scrapers/wikipedia.py            # search, fetch, parse -> data/raw
    python scrapers/wikipedia.py --parse-only path/to/page.json
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from darts.http import BOT_UA, Http  # noqa: E402

API = "https://en.wikipedia.org/w/api.php"
RAW = pathlib.Path("data/raw/wikipedia")
OUT = pathlib.Path("data/raw/wikipedia_matches.csv")

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}

TEAM_LINE_RE = re.compile(r"\|\s*RD(\d+)-team(\d+)\s*=\s*([^\n]*)")
NAME_RES = [re.compile(r"PDCFlag\|(?:[A-Z]{3}\|)?([^|}]+)"),
            re.compile(r"\[\[(?:[^\]|]*\|)?([^\]|]+)\]\]")]
AVG_RE = re.compile(r"avg\s*=\s*([\d.]+)")
BLOCK_START_RE = re.compile(r"\{\{(?:#invoke:bracket\||\d+TeamBracket|[A-Za-z0-9]*Bracket)")
SCORE_RE = re.compile(r"\|\s*RD(\d+)-score(\d+)\s*=\s*([^\n|]*)")
SEED_RE = re.compile(r"\|\s*RD(\d+)-seed(\d+)\s*=\s*([^\n|]*)")
LABEL_RE = re.compile(r"\|\s*RD(\d+)\s*=\s*(.+)")
BESTOF_RE = re.compile(r"best of\s+(\d+)\s+(sets|legs)", re.I)
FIRSTTO_RE = re.compile(r"first to\s+(\d+)\s+(sets|legs)", re.I)
DATE_RE = re.compile(r"(\d{1,2})(?:\s*[–-]\s*(\d{1,2}))?\s+([A-Z][a-z]+)")


def clean_int(s: str):
    s = re.sub(r"<[^>]+>|'''|''|&nbsp;", "", s or "").strip()
    m = re.match(r"^(\d+)", s)
    return int(m.group(1)) if m else None


def page_year(title: str) -> int | None:
    m = re.match(r"^(\d{4})", title)
    return int(m.group(1)) if m else None


def round_meta(label: str, title: str):
    label_txt = re.sub(r"<[^>]+>|'''|''|\{\{nowrap\|1=|\}\}", " ", label)
    bo = BESTOF_RE.search(label_txt)
    ft = FIRSTTO_RE.search(label_txt)
    if bo:
        best_of, unit = int(bo.group(1)), bo.group(2).lower()
        first_to = best_of // 2 + 1
    elif ft:
        first_to, unit = int(ft.group(1)), ft.group(2).lower()
        best_of = 2 * first_to - 1
    else:
        best_of = first_to = unit = None
    # last date mentioned in the label, e.g. "11–19 December" -> 19 December
    date = None
    ds = DATE_RE.findall(label_txt)
    yr = page_year(title)
    if ds and yr:
        d1, d2, mon = ds[-1]
        mon_i = MONTHS.get(mon.lower())
        if mon_i:
            day = int(d2 or d1)
            # World Championship pages are named for the year of the final
            y = yr - 1 if ("World Darts Championship" in title and mon_i >= 11) else yr
            date = f"{y:04d}-{mon_i:02d}-{day:02d}"
    name = re.sub(r"\(.*?\)|best of.*|first to.*", "", label_txt, flags=re.I)
    name = DATE_RE.sub("", name)
    name = re.sub(r"\s+", " ", re.sub(r"[–\-]\s*$", "", name.strip())).strip(" ,–-")
    return {"round_name": name[:60], "best_of": best_of, "first_to": first_to,
            "unit": unit, "date": date}


def parse_wikitext(title: str, text: str) -> list[dict]:
    rows = []
    blocks = BLOCK_START_RE.split(text)[1:]
    for b_idx, block in enumerate(blocks):
        # a bracket ends at the first line that is just "}}"
        end = re.search(r"\n\}\}\s*\n", block)
        block = block[: end.start()] if end else block[:200000]
        labels = {int(k): v for k, v in LABEL_RE.findall(block)}
        teams, scores, seeds = {}, {}, {}
        for rd, n, line in TEAM_LINE_RE.findall(block):
            name = None
            for rx in NAME_RES:
                m = rx.search(line)
                if m:
                    name = m.group(1).strip()
                    break
            if not name:
                continue
            am = AVG_RE.search(line)
            teams[(int(rd), int(n))] = (name, float(am.group(1)) if am else None)
        for rd, n, sc in SCORE_RE.findall(block):
            scores[(int(rd), int(n))] = clean_int(sc)
        for rd, n, sd in SEED_RE.findall(block):
            seeds[(int(rd), int(n))] = re.sub(r"&nbsp;|\s", "", sd)
        for (rd, n), (name, avg) in sorted(teams.items()):
            if n % 2 == 0:
                continue
            opp = teams.get((rd, n + 1))
            if not opp:
                continue
            meta = round_meta(labels.get(rd, ""), title)
            rows.append({
                "page": title, "bracket": b_idx, "round": rd, **meta,
                "p1": name, "p1_avg": avg, "p1_score": scores.get((rd, n)),
                "p1_seed": seeds.get((rd, n), ""),
                "p2": opp[0], "p2_avg": opp[1], "p2_score": scores.get((rd, n + 1)),
                "p2_seed": seeds.get((rd, n + 1), ""),
            })
    return rows


EVENT_TITLE = re.compile(r"^(20(1[6-9]|2\d)) ")
SKIP_TITLE = re.compile(r"WDF|BDO|Women|Youth|Senior|Lakeside|World Cup of Darts|Development Tour|"
                        r"Challenge Tour|ranking|Order of Merit|season|list of|statistics", re.I)


def search_titles(http: Http) -> list[str]:
    """Articles that use the PDC flag template or the DartsRankings module."""
    titles = set()
    for src in ("Template:PDCFlag", "Module:DartsRankings"):
        cont = {}
        while True:
            r = http.get(API, params={
                "action": "query", "list": "embeddedin", "eititle": src, "einamespace": 0,
                "eilimit": 500, "format": "json", **cont}).json()
            titles |= {x["title"] for x in r.get("query", {}).get("embeddedin", [])}
            if "continue" not in r:
                break
            cont = {"eicontinue": r["continue"]["eicontinue"]}
    return sorted(t for t in titles if EVENT_TITLE.match(t) and not SKIP_TITLE.search(t))


def fetch_pages(http: Http, titles: list[str]) -> dict[str, str]:
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        r = http.get(API, params={
            "action": "query", "prop": "revisions", "rvprop": "content|timestamp",
            "rvslots": "main", "format": "json", "formatversion": 2,
            "titles": "|".join(batch)}).json()
        for p in r["query"]["pages"]:
            if "revisions" in p:
                out[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]
    return out


def write_rows(rows: list[dict]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cols = ["page", "bracket", "round", "round_name", "date", "best_of", "first_to", "unit",
            "p1", "p1_seed", "p1_avg", "p1_score", "p2", "p2_seed", "p2_avg", "p2_score"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c) for c in cols})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parse-only", nargs="*")
    a = ap.parse_args()
    if a.parse_only is not None:
        rows = []
        for p in a.parse_only:
            j = json.load(open(p))
            if "parse" in j:
                rows += parse_wikitext(j["parse"]["title"], j["parse"]["wikitext"]["*"])
        write_rows(rows)
        print(len(rows), "matches")
        return
    http = Http(delay=1.0, ua=BOT_UA)
    titles = search_titles(http)
    print(len(titles), "event pages use the PDC flag template")
    pages = fetch_pages(http, titles)
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "titles.json").write_text(json.dumps(titles, indent=0))
    rows = []
    for t, txt in pages.items():
        rows += parse_wikitext(t, txt)
    write_rows(rows)
    print(len(rows), "matches written to", OUT)


if __name__ == "__main__":
    main()
