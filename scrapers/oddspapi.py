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
BOOKS = "pinnacle,bet365,fanduel"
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
    acc = a.get("/account")
    keep = {k: v for k, v in acc.items() if not re.search(r"key|token|email|secret", k, re.I)}
    return keep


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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "fixtures", "history"])
    a = ap.parse_args()
    api = Api()
    if a.cmd == "probe":
        probe(api)


if __name__ == "__main__":
    main()
