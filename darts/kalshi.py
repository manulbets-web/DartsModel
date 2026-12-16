"""Turn Kalshi KXDARTSMATCH markets and trades into one row per match.

Each match is an event with two YES contracts (one per player). The event
ticker carries the scheduled session start in US Eastern time, e.g.
KXDARTSMATCH-26DEC200740... = 20 Dec 2026 07:40 ET. (`occurrence_datetime` is
the expected settlement time, about 3 hours later, so it cannot be used as a
start.) Trades before the session start are pre-match for certain; a match
later in the session keeps trading pre-match after that, which we leave out
to stay safe.

  open_p   first pre-match trade price on player A (after the first $20 traded)
  close_p  VWAP of player A's price from 2 hours to 10 minutes before the start
           (last pre-match trade if nothing traded in that window)
  suspect  |close_p - open_p| > 0.30, which here nearly always means in-play
           trades slipped in; excluded from close-based tests
  pre_vol  contracts traded before the start (both sides of the event)

Prices on player B's contract are converted to A's side (1 - p).
"""
from __future__ import annotations

import re

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .data import RAW
from .names import full_key


MON = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def ticker_start(event_ticker: str):
    m = re.match(r"KXDARTSMATCH-(\d{2})([A-Z]{3})(\d{2})(\d{2})(\d{2})", event_ticker)
    if not m:
        return pd.NaT
    yy, mon, dd, hh, mi = m.groups()
    ts = pd.Timestamp(2000 + int(yy), MON[mon], int(dd), int(hh), int(mi),
                      tz=ZoneInfo("America/New_York"))
    return ts.tz_convert("UTC")


def load_matches(min_pre_contracts: float = 50.0) -> pd.DataFrame:
    m = pd.read_csv(RAW / "kalshi" / "markets.csv", low_memory=False)
    m = m[m.series_ticker == "KXDARTSMATCH"].copy()
    t = pd.read_csv(RAW / "kalshi" / "trades.csv", low_memory=False)
    t["ts"] = pd.to_datetime(t.created_time, utc=True, format="ISO8601")
    t["p"] = pd.to_numeric(t.yes_price_dollars, errors="coerce")
    t["n"] = pd.to_numeric(t.count_fp, errors="coerce").fillna(0)
    m["start"] = m.event_ticker.map(ticker_start)
    rows = []
    for ev, g in m.groupby("event_ticker"):
        if len(g) != 2:
            continue
        title = g.title.iloc[0]
        mt = re.search(r"the (.+?) vs (.+?) darts match", title)
        if not mt:
            continue
        a_name, b_name = mt.group(1).strip(), mt.group(2).strip()
        ga = g[g.yes_sub_title.str.strip() == a_name]
        gb = g[g.yes_sub_title.str.strip() == b_name]
        if len(ga) != 1 or len(gb) != 1:
            continue
        ta, tb = ga.ticker.iloc[0], gb.ticker.iloc[0]
        start = g.start.iloc[0]
        tr = t[t.ticker.isin([ta, tb])].copy()
        tr["pa"] = np.where(tr.ticker == ta, tr.p, 1 - tr.p)
        pre = tr[tr.ts < start].sort_values("ts")
        res_a = ga.result.iloc[0]
        y = 1 if res_a == "yes" else (0 if res_a == "no" else np.nan)
        rec = {"event_ticker": ev, "p1": a_name, "p2": b_name, "id1": full_key(a_name),
               "id2": full_key(b_name), "start": start, "y": y,
               "pre_vol": float(pre.n.sum()), "n_pre_trades": len(pre),
               "total_vol": float(tr.n.sum())}
        if len(pre):
            cum = (pre.p.clip(0.01, 0.99) * pre.n).cumsum()
            after = pre[cum >= 20]
            rec["open_p"] = float(after.pa.iloc[0] if len(after) else pre.pa.iloc[0])
            rec["open_ts"] = (after.ts.iloc[0] if len(after) else pre.ts.iloc[0])
            win = pre[(pre.ts >= start - pd.Timedelta(hours=2)) &
                      (pre.ts <= start - pd.Timedelta(minutes=10))]
            if len(win) and win.n.sum() > 0:
                rec["close_p"] = float((win.pa * win.n).sum() / win.n.sum())
            else:
                rec["close_p"] = float(pre.pa.iloc[-1])
        rows.append(rec)
    k = pd.DataFrame(rows)
    k["liquid"] = k.pre_vol >= min_pre_contracts
    # a 30-point move between first trade and close, almost always towards the
    # result, means some "pre-match" trades were really in play (session
    # started early or schedule slipped): keep them out of close-based tests
    k["suspect"] = (k.close_p - k.open_p).abs() > 0.30
    return k


def join_to_wikipedia(w: pd.DataFrame, k: pd.DataFrame, max_days: int = 10) -> pd.DataFrame:
    """Attach Kalshi open/close to Wikipedia matches (oriented to w's p1)."""
    k = k.dropna(subset=["close_p"])
    idx: dict = {}
    for r in k.itertuples():
        idx.setdefault(frozenset((r.id1, r.id2)), []).append(r)
    out = []
    for r in w.itertuples():
        best, bd = None, None
        for c in idx.get(frozenset((r.id1, r.id2)), []):
            dd = abs((c.start.tz_localize(None).normalize() - r.date).days)
            if dd <= max_days and (bd is None or dd < bd):
                best, bd = c, dd
        if best is None:
            out.append((np.nan, np.nan, np.nan, np.nan, np.nan))
            continue
        flip = best.id1 != r.id1
        op = (1 - best.open_p) if flip else best.open_p
        cp = (1 - best.close_p) if flip else best.close_p
        out.append((op, cp, best.pre_vol, bd, float(best.suspect)))
    w = w.copy()
    w[["k_open", "k_close", "k_pre_vol", "k_date_gap", "k_suspect"]] = pd.DataFrame(out, index=w.index)
    return w
