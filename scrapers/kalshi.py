"""Public Kalshi market data for darts: markets, every trade, and order books.

Kalshi's market-data endpoints need no login. History comes from trades
(every fill with price, size and time); Kalshi does not publish past order
books, so `--orderbooks` takes a snapshot of each open market's book, and a
scheduled run builds that history going forward.

Series: KXDARTSMATCH (match winner), KXPDCDARTS (World Championship winner),
KXPREMDARTS (Premier League winner).

Usage (GitHub Actions):
    python scrapers/kalshi.py                 # markets + trades
    python scrapers/kalshi.py --orderbooks    # also snapshot open order books
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from darts.http import Http  # noqa: E402

API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = ["KXDARTSMATCH", "KXPDCDARTS", "KXPREMDARTS"]
RAW = pathlib.Path("data/raw/kalshi")


def paged(http: Http, path: str, key: str, params: dict) -> list[dict]:
    out, cursor = [], None
    while True:
        p = dict(params, limit=params.get("limit", 1000))
        if cursor:
            p["cursor"] = cursor
        j = http.get(f"{API}{path}", params=p).json()
        out += j.get(key, [])
        cursor = j.get("cursor")
        if not cursor:
            return out


def write_csv(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = sorted({k for r in rows for k in r if not isinstance(r.get(k), (dict, list))})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orderbooks", action="store_true")
    ap.add_argument("--no-trades", action="store_true")
    a = ap.parse_args()
    http = Http(delay=0.25)
    markets = []
    for s in SERIES:
        ms = paged(http, "/markets", "markets", {"series_ticker": s})
        for m in ms:
            m["series_ticker"] = s
        markets += ms
        print(s, len(ms), "markets")
    write_csv(RAW / "markets.csv", markets)

    if not a.no_trades:
        trades_path = RAW / "trades.csv"
        old = {}
        if trades_path.exists():
            for r in csv.DictReader(open(trades_path)):
                old[r["trade_id"]] = r
        for m in markets:
            if float(m.get("volume") or m.get("volume_fp") or 0) <= 0:
                continue
            for t in paged(http, "/markets/trades", "trades", {"ticker": m["ticker"]}):
                old[t["trade_id"]] = t
        write_csv(trades_path, list(old.values()))
        print(len(old), "trades")

    if a.orderbooks:
        now = dt.datetime.now(dt.timezone.utc)
        snap = []
        for m in markets:
            if m.get("status") not in ("active", "open"):
                continue
            ob = http.get(f"{API}/markets/{m['ticker']}/orderbook", params={"depth": 10}).json()
            snap.append({"ts": now.isoformat(), "ticker": m["ticker"],
                         "orderbook": json.dumps(ob.get("orderbook") or ob)})
        path = RAW / "orderbooks" / f"{now:%Y-%m-%d}.csv"
        new = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["ts", "ticker", "orderbook"])
            if new:
                w.writeheader()
            w.writerows(snap)
        print(len(snap), "order books snapshotted")


if __name__ == "__main__":
    main()
