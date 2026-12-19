"""Sportradar Darts v2 (trial key): per-match statistics, and later dart-by-dart timelines.

The trial allows 1,000 requests per rolling 30 days at one a second, so every request is logged in
data/raw/sportradar/requests.json and the script refuses to pass TOTAL_CAP in any 30 days or --max in one run.
The key is read from SPORTRADAR_API_KEY and never printed or written.  Trial data is for internal evaluation:
it stays in this private repo and is not republished.

    python scrapers/sportradar.py discover              # competitions, World Championship seasons, one page of summaries
    python scrapers/sportradar.py summaries --max 60    # season summaries (100 matches a request) in priority order
    python scrapers/sportradar.py timelines --max 150   # dart-by-dart for matches listed in jobs/sportradar_timelines.txt

Raw JSON is kept under data/raw/sportradar/; `flatten` (run at the end of each command) writes matches.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "raw" / "sportradar"
BASE = "https://api.sportradar.com/darts/trial/v2/en"
LEDGER = OUT / "requests.json"
TOTAL_CAP = 950
# competitions wanted, most useful first (matched against the competition name, case-insensitive)
WANT = [r"world (darts )?championship", r"world matchplay", r"world grand prix", r"grand slam", r"premier league",
        r"uk open", r"european championship", r"players championship finals", r"masters", r"world series.*finals",
        r"world cup", r"european tour|euro tour", r"players championship"]
SKIP = re.compile(r"youth|junior|women|wdf|bdo|lakeside|senior|qualif|modus|cdc|challenge|development|asian|nordic|super series", re.I)


class Budget(RuntimeError):
    pass


class Api:
    def __init__(self, run_max: int):
        self.key = os.environ.get("SPORTRADAR_API_KEY", "").strip()
        if not self.key:
            sys.exit("SPORTRADAR_API_KEY is not set")
        OUT.mkdir(parents=True, exist_ok=True)
        self.log = json.load(open(LEDGER)) if LEDGER.exists() else []
        self.run_max, self.used, self.last = run_max, 0, 0.0
        self.auth, self.switched = "header", False
        k = self.key
        # shape of the key only, to tell a bad paste from a key that lacks the darts trial; the key itself is never shown
        print(f"key check: {len(k)} characters, letters and digits only: {k.isalnum()}, quotes or spaces inside: {any(c in k for c in ' \t\n\'\"')}")

    def recent(self) -> int:
        cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).isoformat()
        return sum(1 for r in self.log if r["ts"] > cut)

    def get(self, path: str, **params):
        if self.used >= self.run_max:
            raise Budget(f"run cap of {self.run_max} reached")
        if self.recent() >= TOTAL_CAP:
            raise Budget(f"{TOTAL_CAP} requests used in the last 30 days")
        wait = 1.3 - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        if self.auth == "header":
            r = requests.get(f"{BASE}/{path}", params=params, headers={"x-api-key": self.key, "accept": "application/json"}, timeout=40)
        else:
            r = requests.get(f"{BASE}/{path}", params={**params, "api_key": self.key}, headers={"accept": "application/json"}, timeout=40)
        self.last = time.time()
        self.used += 1
        if r.status_code == 403 and self.auth == "header" and not self.switched:
            # the key may only be accepted as a query parameter: try that way once, then keep whichever works
            self.switched, self.auth = True, "query"
            self.log.append({"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "path": path, "params": params, "status": 403})
            return self.get(path, **params)
        self.log.append({"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "path": path, "params": params, "status": r.status_code})
        json.dump(self.log, open(LEDGER, "w"), indent=0)
        if r.status_code != 200:
            msg = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:300]
            raise Budget(f"{path}: HTTP {r.status_code} ({self.auth} auth) {msg!r}")
        return r.json()


def save(name: str, obj) -> None:
    p = OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    json.dump(obj, open(p, "w"))


def slug(sid: str) -> str:
    return sid.replace(":", "_")


def competitions(api: Api) -> list[dict]:
    f = OUT / "competitions.json"
    if not f.exists():
        save("competitions.json", api.get("competitions.json"))
    return json.load(open(f)).get("competitions", [])


def wanted(comps: list[dict]) -> list[dict]:
    out = []
    for rank, rx in enumerate(WANT):
        for c in comps:
            name = c.get("name", "")
            if re.search(rx, name, re.I) and not SKIP.search(name) and c["id"] not in {x["id"] for x in out}:
                if rank > 5 and re.search(r"players championship finals", name, re.I) and "finals" not in rx:
                    continue
                out.append({**c, "rank": rank})
    return out


def seasons(api: Api, comp: dict) -> list[dict]:
    f = OUT / "seasons" / f"{slug(comp['id'])}.json"
    if not f.exists():
        save(f"seasons/{slug(comp['id'])}.json", api.get(f"competitions/{comp['id']}/seasons.json"))
    today = dt.date.today().isoformat()
    ss = [x for x in json.load(open(f)).get("seasons", []) if x.get("start_date", "") <= today]     # not seasons still to come
    return sorted(ss, key=lambda x: x.get("start_date", ""), reverse=True)


def season_pages(api: Api, season: dict, refresh: bool = False) -> int:
    """All summary pages of a season; a finished season already on disk is not asked for again."""
    done = OUT / "summaries" / f"{slug(season['id'])}.done"
    if done.exists() and not refresh:
        return 0
    n, start = 0, 0
    while True:
        j = api.get(f"seasons/{season['id']}/summaries.json", start=start, limit=100)
        save(f"summaries/{slug(season['id'])}_{start:04d}.json", j)
        got = len(j.get("summaries", []))
        n += got
        if got < 100:
            break
        start += 100
    if season.get("end_date", "9999") < dt.date.today().isoformat():
        done.write_text(str(n))
    return n


def flatten() -> None:
    import pandas as pd
    rows = []
    for f in sorted((OUT / "summaries").glob("*.json")):
        for s in json.load(open(f)).get("summaries", []):
            ev, st = s.get("sport_event", {}), s.get("sport_event_status", {})
            ctx = ev.get("sport_event_context", {})
            comp = {c.get("qualifier"): c for c in ev.get("competitors", [])}
            stats = {c.get("qualifier"): c.get("statistics", {}) for c in s.get("statistics", {}).get("totals", {}).get("competitors", [])}
            r = {"id": ev.get("id"), "start": ev.get("start_time"), "competition": ctx.get("competition", {}).get("name"),
                 "season": ctx.get("season", {}).get("name"), "season_id": ctx.get("season", {}).get("id"),
                 "round": ctx.get("round", {}).get("name"), "best_of_sets": ctx.get("mode", {}).get("best_of_sets") or st.get("best_of_sets"),
                 "best_of_legs": ctx.get("mode", {}).get("best_of_legs") or st.get("best_of_legs"),
                 "status": st.get("status"), "match_status": st.get("match_status"), "winner_id": st.get("winner_id"),
                 "home_score": st.get("home_score"), "away_score": st.get("away_score"),
                 "periods": ";".join(f"{p.get('home_score')}-{p.get('away_score')}" for p in st.get("period_scores", []))}
            for q in ("home", "away"):
                r[f"{q}_id"], r[f"{q}_name"] = comp.get(q, {}).get("id"), comp.get(q, {}).get("name")
                for k, v in stats.get(q, {}).items():
                    r[f"{q}_{k}"] = v
            rows.append(r)
    if rows:
        d = pd.DataFrame(rows).drop_duplicates("id", keep="last").sort_values("start")
        d.to_csv(OUT / "matches.csv", index=False)
        have = d.filter(like="scores_180s").notna().all(axis=1).sum()
        print(f"matches.csv: {len(d)} matches, {have} with 180s for both players, {d.season.nunique()} seasons")


def describe(obj, depth=0, limit=3) -> None:
    """Shape of a response: keys and types only, never values that could be sensitive."""
    if isinstance(obj, dict):
        for k, v in list(obj.items())[:40]:
            t = type(v).__name__ + (f"[{len(v)}]" if isinstance(v, (list, dict)) else "")
            print("  " * depth + f"{k}: {t}" + (f" = {v!r}"[:70] if not isinstance(v, (list, dict)) else ""))
            if depth < limit and isinstance(v, (dict, list)):
                describe(v, depth + 1, limit)
    elif isinstance(obj, list) and obj:
        describe(obj[0], depth, limit)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["discover", "summaries", "timelines", "flatten"])
    ap.add_argument("--max", type=int, default=40)
    ap.add_argument("--seasons-per-competition", type=int, default=3)
    ap.add_argument("--ranks", type=int, default=99, help="only the first N kinds of competition in WANT")
    a = ap.parse_args()
    if a.cmd == "flatten":
        flatten(); return
    api = Api(a.max)
    try:
        comps = competitions(api)
        want = wanted(comps)
        print(f"{len(comps)} competitions; wanted: " + "; ".join(f"{c['name']} [{c.get('category', {}).get('name', '')}] {c['id']}" for c in want[:40]))
        if a.cmd == "discover":
            wc = [c for c in want if c["rank"] == 0][:3]
            for c in wc:
                ss = seasons(api, c)
                print(c["name"], "seasons:", [(s.get("name"), s["id"], s.get("start_date"), s.get("end_date")) for s in ss])
            ss = seasons(api, wc[0]) if wc else []
            if ss:
                j = api.get(f"seasons/{ss[0]['id']}/summaries.json", start=0, limit=100)
                save(f"summaries/{slug(ss[0]['id'])}_0000.json", j)
                print("summaries page:", len(j.get("summaries", [])), "matches; shape of one:")
                describe((j.get("summaries") or [{}])[-1], limit=5)
        elif a.cmd == "summaries":
            shown = False
            for c in [c for c in want if c["rank"] < a.ranks]:
                for s in seasons(api, c)[:a.seasons_per_competition]:
                    cur = s.get("end_date", "9999") >= dt.date.today().isoformat()
                    n = season_pages(api, s, refresh=cur)
                    if n:
                        print(f"{c['name']} / {s.get('name')}: {n} matches")
                    if n and not shown:
                        shown = True
                        f = sorted((OUT / "summaries").glob(f"{slug(s['id'])}_*.json"))[0]
                        done = [x for x in json.load(open(f)).get("summaries", []) if x.get("sport_event_status", {}).get("status") == "closed"]
                        print("shape of one finished match:"); describe((done or [{}])[-1], limit=6)
        elif a.cmd == "timelines":
            from darts.timeline import parse
            (OUT / "darts").mkdir(exist_ok=True)
            ids = [x.strip() for x in open(ROOT / "jobs" / "sportradar_timelines.txt") if x.strip() and not x.startswith("#")]
            for i in ids:
                f = OUT / "darts" / f"{slug(i)}.csv.gz"
                if not f.exists():                       # the raw JSON (100 KB a match) is not kept, only one row per dart
                    parse(api.get(f"sport_events/{i}/timeline.json")).to_csv(f, index=False)
            print(len(list((OUT / "darts").glob("*.csv.gz"))), "matches with dart-by-dart rows on disk")
            probe = ROOT / "jobs" / "sportradar_probe.txt"
            if probe.exists():                           # a few raw timelines kept whole, to look at their structure
                for i in [x.strip() for x in open(probe) if x.strip() and not x.startswith("#")]:
                    f = OUT / "probe" / f"{slug(i)}.json"
                    if not f.exists():
                        save(f"probe/{slug(i)}.json", api.get(f"sport_events/{i}/timeline.json"))
    except Budget as e:
        print("stopped:", e)
    finally:
        print(f"requests this run: {api.used}; last 30 days: {api.recent()} of {TOTAL_CAP}")
        flatten()


if __name__ == "__main__":
    main()
