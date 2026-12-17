"""OddsPapi v4: per-book odds timelines for darts (match winner and derivatives).

The API key comes from the environment (repo secret ODDSPAPI_API_KEY) and is
never written to disk or printed: requests are built from a params dict, and
error text is scrubbed of the key before it is logged.

Endpoints and limits (OddsPapi docs, Dec 2026)
  /v4/account          free, unmetered
  /v4/markets, /v4/tournaments, /v4/bookmakers, /v4/fixtures
                       1 request of quota each, >= 0.5 s apart
  /v4/historical-odds  free (no quota), >= 5 s apart, max 3 bookmakers,
                       free plan: finished fixtures only, data since Jan 2026

Subcommands
  probe     account + darts market catalogue + tournaments + bookmakers +
            one finished fixture's full history (saved raw, for structure)
  fixtures  list finished darts fixtures in 9-day windows -> fixtures.csv
  history   for each fixture not yet done, pull the history for BOOKS and
            reduce it to open / close / snapshot count per outcome ->
            odds_compact.csv (raw responses are not kept: they are large)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import pathlib
import re
import sys
import time

import requests

BASE = "https://api.oddspapi.io/v4"
OUT = pathlib.Path("data/raw/oddspapi")
DARTS = 19
BOOKS = "bet365,fanduel,draftkings"  # Pinnacle has no darts history; Betfair needs one outcome per call
SKIP_TOURNAMENT = re.compile(r"modus|women|youth|junior|wdf|bdo|senior|development|challenge|"
                             r"exhibition|home tour|legends|world cup of darts", re.I)


class Api:
    def __init__(self):
        self.key = os.environ.get("ODDSPAPI_API_KEY", "")
        if not self.key:
            sys.exit("ODDSPAPI_API_KEY is not set")
        self.s = requests.Session()
        self.last: dict[str, float] = {}

    def _scrub(self, text: str) -> str:
        return text.replace(self.key, "***") if self.key else text

    def get(self, path: str, cooldown: float = 0.6, **params):
        wait = cooldown - (time.time() - self.last.get(path, 0))
        if wait > 0:
            time.sleep(wait)
        for attempt in range(4):
            try:
                r = self.s.get(f"{BASE}{path}", params={**params, "apiKey": self.key}, timeout=60)
            except requests.RequestException as e:
                raise RuntimeError(self._scrub(str(e))) from None
            self.last[path] = time.time()
            if r.status_code == 429:
                try:
                    err = r.json().get("error", {})
                except ValueError:
                    err = {}
                if "LIMIT_EXCEEDED" in json.dumps(err):
                    raise RuntimeError("monthly request quota exhausted")
                time.sleep(max(float(err.get("retryMs", 5000)) / 1000, cooldown))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{path} -> {r.status_code}: {self._scrub(r.text[:300])}")
            return r.json()
        raise RuntimeError(f"{path}: still rate limited after retries")


def account_summary(a: Api) -> dict:
    """Plan and usage only (no ids, keys or contact details)."""
    acc = a.get("/account")
    sub = (acc.get("subscriptions") or [{}])[0]
    return {"plan": sub.get("plan"), "request_limit": sub.get("request_limit"),
            "request_count": sub.get("request_count"), "valid_from": sub.get("valid_from"),
            "n_bookmakers": len(sub.get("bookmakers") or {})}


def probe(a: Api) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "account.json").write_text(json.dumps(account_summary(a), indent=1))
    markets = [m for m in a.get("/markets") if m.get("sportId") == DARTS]
    (OUT / "markets_darts.json").write_text(json.dumps(markets, indent=1))
    tours = a.get("/tournaments", sportId=DARTS)
    (OUT / "tournaments_darts.json").write_text(json.dumps(tours, indent=1))
    books = a.get("/bookmakers")
    (OUT / "bookmakers.json").write_text(json.dumps(books, indent=1))
    end = dt.datetime.now(dt.timezone.utc)
    fx = a.get("/fixtures", sportId=DARTS, statusId=2,
               **{"from": (end - dt.timedelta(days=6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "to": end.strftime("%Y-%m-%dT%H:%M:%SZ")})
    (OUT / "fixtures_probe.json").write_text(json.dumps(fx, indent=1))
    wc = [f for f in fx if f.get("hasOdds") and "world" in str(f.get("tournamentName", "")).lower()]
    pick = (wc or [f for f in fx if f.get("hasOdds")])[:1]
    if pick:
        h = a.get("/historical-odds", cooldown=5.5, fixtureId=pick[0]["fixtureId"], bookmakers=BOOKS)
        (OUT / "history_probe.json").write_text(json.dumps(h))
    print("darts markets:", len(markets), "| tournaments:", len(tours), "| fixtures (6 days):", len(fx))
    print("account:", json.dumps(account_summary(a))[:400])


FIX_COLS = ["fixtureId", "tournamentId", "tournamentName", "startTime", "trueStartTime", "statusId",
            "participant1Id", "participant1Name", "participant2Id", "participant2Name", "betradarId"]


def fixtures(a: Api, start: str = "2026-01-01") -> None:
    """Every finished darts fixture since `start`, in 9-day windows (1 quota request each)."""
    path = OUT / "fixtures.csv"
    seen = {}
    if path.exists():
        for r in csv.DictReader(open(path)):
            seen[r["fixtureId"]] = r
        start = max(r["startTime"] for r in seen.values())[:10] if seen else start
    t = dt.datetime.fromisoformat(start).replace(tzinfo=dt.timezone.utc)
    end = dt.datetime.now(dt.timezone.utc)
    n_req = 0
    while t < end:
        t2 = min(t + dt.timedelta(days=9), end)
        fx = a.get("/fixtures", sportId=DARTS, statusId=2,
                   **{"from": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": t2.strftime("%Y-%m-%dT%H:%M:%SZ")})
        n_req += 1
        for f in fx:
            f["betradarId"] = (f.get("externalProviders") or {}).get("betradarId")
            seen[f["fixtureId"]] = {c: f.get(c) for c in FIX_COLS}
        t = t2
    OUT.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIX_COLS)
        w.writeheader()
        w.writerows(sorted(seen.values(), key=lambda r: r["startTime"]))
    print(len(seen), "finished fixtures;", n_req, "quota requests used")
    (OUT / "account.json").write_text(json.dumps(account_summary(a), indent=1))


PRIORITY = [r"World Championship", r"Premier League", r"World Matchplay|World Grand Prix|Grand Slam|"
            r"UK Open|European Championship|World Masters|Players Championship Finals",
            r"European Tour|Darts Open|Darts Trophy|Darts Grand Prix|Darts Championship|International",
            r"World Series|Darts Masters|Finals", r"Players Championship"]


def _priority(name: str) -> int:
    for i, rx in enumerate(PRIORITY):
        if re.search(rx, name or ""):
            return i
    return len(PRIORITY)


def reduce_history(h: dict, start_iso: str) -> list[dict]:
    """Open / close / count per (book, market, outcome) from a historical-odds payload."""
    start = dt.datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
    rows = []
    for book, bd in (h.get("bookmakers") or {}).items():
        for mid, md in (bd.get("markets") or {}).items():
            for oid, od in (md.get("outcomes") or {}).items():
                for pid, snaps in (od.get("players") or {}).items():
                    snaps = sorted((x for x in snaps if x.get("price")), key=lambda x: x["createdAt"])
                    pre = [x for x in snaps if dt.datetime.fromisoformat(
                        x["createdAt"].replace("Z", "+00:00")) < start]
                    act = [x for x in pre if x.get("active", True)]
                    if not act:
                        continue
                    op, cl = act[0], act[-1]
                    rows.append({"book": book, "marketId": mid, "outcomeId": oid, "playerId": pid,
                                 "open_price": op["price"], "open_ts": op["createdAt"],
                                 "close_price": cl["price"], "close_ts": cl["createdAt"],
                                 "close_limit": cl.get("limit"), "n_pre": len(pre)})
    return rows


ODDS_COLS = ["fixtureId", "book", "marketId", "outcomeId", "playerId", "open_price", "open_ts",
             "close_price", "close_ts", "close_limit", "n_pre"]


def history(a: Api, max_minutes: float, books: str = BOOKS, include_floor: bool = True,
            only_gradable: bool = False) -> None:
    t0 = time.time()
    fx = list(csv.DictReader(open(OUT / "fixtures.csv")))
    done_path, odds_path = OUT / "history_done.csv", OUT / "odds_compact.csv"
    done = set()
    if done_path.exists():
        done = {r["fixtureId"] for r in csv.DictReader(open(done_path))}
    todo = [f for f in fx if f["fixtureId"] not in done and not SKIP_TOURNAMENT.search(f["tournamentName"] or "")]
    if not include_floor:
        todo = [f for f in todo if _priority(f["tournamentName"]) < len(PRIORITY) - 1]
    if only_gradable:
        # Wikipedia has no dated, formatted 2026 results for these, so they cannot be scored
        todo = [f for f in todo if not re.search(r"UK Open|Premier League|World Masters",
                                                 f["tournamentName"] or "")]
    todo.sort(key=lambda f: f["startTime"], reverse=True)   # newest first
    print(len(todo), "fixtures to fetch;", len(done), "already done", flush=True)
    new_odds = not odds_path.exists()
    new_done = not done_path.exists()
    with open(odds_path, "a", newline="", encoding="utf-8") as fo, \
            open(done_path, "a", newline="", encoding="utf-8") as fd:
        wo = csv.DictWriter(fo, fieldnames=ODDS_COLS)
        wd = csv.DictWriter(fd, fieldnames=["fixtureId", "n_rows", "status"])
        if new_odds:
            wo.writeheader()
        if new_done:
            wd.writeheader()
        n = 0
        bad_param = 0
        for f in todo:
            if (time.time() - t0) / 60 > max_minutes:
                print("time budget reached", flush=True)
                break
            try:
                h = a.get("/historical-odds", cooldown=5.5, fixtureId=f["fixtureId"], bookmakers=books)
                sample = OUT / "history_sample.json"
                if not sample.exists():
                    sample.write_text(json.dumps(h)[:2_000_000])
                rows = reduce_history(h, f["trueStartTime"] or f["startTime"])
                for r in rows:
                    wo.writerow({"fixtureId": f["fixtureId"], **r})
                wd.writerow({"fixtureId": f["fixtureId"], "n_rows": len(rows), "status": "ok"})
                bad_param = 0
            except RuntimeError as e:
                msg = str(e)
                print("error:", msg[:200], flush=True)
                if "quota" in msg or "401" in msg or "403" in msg:
                    break
                if "-> 400" in msg:
                    # a bad request is our bug, not the fixture's: stop early, don't mark done
                    bad_param += 1
                    if bad_param >= 3:
                        print("stopping: repeated 400 INVALID_PARAMETER", flush=True)
                        break
                    continue
                wd.writerow({"fixtureId": f["fixtureId"], "n_rows": 0, "status": msg[:80]})
            n += 1
            if n % 50 == 0:
                fo.flush(); fd.flush()
                print(n, "fixtures fetched", flush=True)
    print(n, "fixtures fetched this run", flush=True)


def results_probe(a: Api) -> None:
    """3 quota requests: /settlements and /scores for the latest finished fixture with
    odds, and an unfiltered /fixtures window (does it return finished and upcoming?)."""
    fx = [f for f in csv.DictReader(open(OUT / "fixtures.csv"))
          if not SKIP_TOURNAMENT.search(f["tournamentName"] or "")]
    fid = fx[-1]["fixtureId"]
    out = {"fixtureId": fid}
    for path in ("/settlements", "/scores"):
        try:
            out[path] = a.get(path, fixtureId=fid)
        except RuntimeError as e:
            out[path] = {"error": str(e)[:300]}
    now = dt.datetime.now(dt.timezone.utc)
    try:
        w = a.get("/fixtures", sportId=DARTS, **{
            "from": (now - dt.timedelta(hours=14)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "to": (now + dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")})
        out["/fixtures window"] = {"n": len(w), "status": sorted({(f.get("statusId"), f.get("statusName"))
                                                                  for f in w}, key=str),
                                   "sample": w[:3]}
    except RuntimeError as e:
        out["/fixtures window"] = {"error": str(e)[:300]}
    (OUT / "results_probe.json").write_text(json.dumps(out, indent=1)[:400_000])
    (OUT / "account.json").write_text(json.dumps(account_summary(a), indent=1))
    print(json.dumps(out)[:3000])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "fixtures", "history", "results-probe"])
    ap.add_argument("--max-minutes", type=float, default=55)
    ap.add_argument("--no-floor", action="store_true")
    ap.add_argument("--only-gradable", action="store_true")
    a = ap.parse_args()
    api = Api()
    if a.cmd == "probe":
        probe(api)
    elif a.cmd == "results-probe":
        results_probe(api)
    elif a.cmd == "fixtures":
        fixtures(api)
    else:
        history(api, a.max_minutes, include_floor=not a.no_floor, only_gradable=a.only_gradable)


if __name__ == "__main__":
    main()
