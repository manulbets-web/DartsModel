"""Grade logged picks (logs/picks.csv) and write reports/paper_trading.md.

For each fixture with ungraded picks that started at least 3 hours ago:
  * /v4/settlements (1 quota request): how OddsPapi settled every outcome
    (WIN, LOSE, PUSH, HALFWIN, HALFLOSS, CANCELLED; UNDECIDED waits for a later run)
  * /v4/historical-odds (free, 5 s apart): each book's last pre-start price, so a
    pick gets its closing-line value and its EV at the no-vig closing price

Fixtures with `log`-tier picks are graded first. `watch`-tier fixtures are graded
only while more than --reserve requests of the month's quota remain.

    python scripts/grade_picks.py                 # grade, then write the report
    python scripts/grade_picks.py --report-only
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scrapers.oddspapi import Api, account_summary, reduce_history  # noqa: E402

LOG = ROOT / "logs" / "picks.csv"
REPORT = ROOT / "reports" / "paper_trading.md"
MARKETS = ROOT / "data" / "raw" / "oddspapi" / "markets_darts.json"
PNL = {"WIN": lambda p: p - 1, "LOSE": lambda p: -1.0, "HALFWIN": lambda p: (p - 1) / 2,
       "HALFLOSS": lambda p: -0.5, "PUSH": lambda p: 0.0, "CANCELLED": lambda p: 0.0}


def partner_map(path: pathlib.Path = MARKETS) -> dict[int, int]:
    """Other side of each two-way market's outcome."""
    out = {}
    for m in json.load(open(path)):
        o = [x["outcomeId"] for x in m["outcomes"]]
        if len(o) == 2:
            out[o[0]], out[o[1]] = o[1], o[0]
    return out


def parse_settlements(s: dict) -> dict[int, str]:
    res = {}
    for md in (s.get("markets") or {}).values():
        for oid, od in (md.get("outcomes") or {}).items():
            pl = (od.get("players") or {}).get("0") or {}
            if pl.get("result"):
                res[int(oid)] = pl["result"]
    return res


def grade_rows(rows: pd.DataFrame, results: dict[int, str], closes: dict[tuple[str, int], float],
               partner: dict[int, int], when: str) -> pd.DataFrame:
    """Fill result, pnl and closing-line columns for the picks of one fixture."""
    rows = rows.copy()
    for i, r in rows.iterrows():
        oid = int(r.outcomeId)
        res = results.get(oid)
        if res is None or res not in PNL:
            continue
        price = float(r.price)
        close = closes.get((r.book, oid))
        other = closes.get((r.book, partner.get(oid, -1)))
        rows.at[i, "result"] = res
        rows.at[i, "pnl"] = round(PNL[res](price), 4)
        rows.at[i, "graded_at"] = when
        if close:
            rows.at[i, "close_price"] = close
            rows.at[i, "clv"] = round(price / close - 1, 4)
            if other:
                fair = (1 / close) / (1 / close + 1 / other)
                rows.at[i, "close_fair_p"] = round(fair, 4)
                rows.at[i, "ev_close"] = round(fair * price - 1, 4)
    return rows


def grade(api: Api, picks: pd.DataFrame, max_settle: int, reserve: int, grace_h: float) -> pd.DataFrame:
    now = pd.Timestamp.now(tz="UTC")
    start = pd.to_datetime(picks.start, utc=True)
    todo = picks[picks.graded_at.isna() & (start < now - pd.Timedelta(hours=grace_h))]
    if not len(todo):
        print("nothing to grade"); return picks
    acc = account_summary(api)
    left = int(acc.get("request_limit") or 0) - int(acc.get("request_count") or 0)
    order = (todo.assign(has_log=todo.tier.eq("log"), s=pd.to_datetime(todo.start, utc=True))
             .groupby("fixtureId").agg(has_log=("has_log", "max"), s=("s", "min"))
             .sort_values(["has_log", "s"], ascending=[False, True]))
    partner = partner_map()
    when = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    used = 0
    for fid, o in order.iterrows():
        if used >= max_settle:
            print("settlement cap reached"); break
        if not o.has_log and left - used <= reserve:
            print(f"quota reserve: {left - used} left, watch-tier picks wait"); break
        try:
            results = parse_settlements(api.get("/settlements", fixtureId=fid))
        except RuntimeError as e:
            print("settlements error:", str(e)[:200])
            if "quota" in str(e):
                break
            continue
        used += 1
        rows = picks[picks.fixtureId == fid]
        if not any(results.get(int(x)) in PNL for x in rows.outcomeId):
            print(fid, "not settled yet"); continue
        closes = {}
        try:
            books = ",".join(sorted(rows.book.unique()))
            h = api.get("/historical-odds", cooldown=5.5, fixtureId=fid, bookmakers=books)
            cutoff = (pd.Timestamp(rows.start.iloc[0]) - pd.Timedelta(minutes=2)).isoformat()
            closes = {(x["book"], int(x["outcomeId"])): float(x["close_price"])
                      for x in reduce_history(h, cutoff)}
        except RuntimeError as e:
            print("history error:", str(e)[:200])
        picks.loc[rows.index] = grade_rows(rows, results, closes, partner, when)
        print(fid, "graded", len(rows), "picks")
    print(used, "settlement requests used;", left - used, "left this month")
    return picks


def _boot_roi(g: pd.DataFrame, n: int = 2000, seed: int = 7) -> tuple[float, float]:
    """90% interval for ROI, resampling fixtures (picks on one match are not independent)."""
    by = g.groupby("fixtureId").pnl.agg(["sum", "size"])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(by), size=(n, len(by)))
    roi = by["sum"].values[idx].sum(1) / by["size"].values[idx].sum(1)
    return float(np.quantile(roi, 0.05)), float(np.quantile(roi, 0.95))


def summary_row(label: str, g: pd.DataFrame) -> dict:
    d = g[g.graded_at.notna()]
    res = d.result.value_counts()
    row = {"": label, "picks": len(g), "graded": len(d), "pending": len(g) - len(d),
           "W-L-P": f"{res.get('WIN', 0) + res.get('HALFWIN', 0)}-{res.get('LOSE', 0) + res.get('HALFLOSS', 0)}-"
                    f"{res.get('PUSH', 0) + res.get('CANCELLED', 0)}",
           "profit (u)": round(d.pnl.sum(), 2) if len(d) else 0.0,
           "ROI": f"{d.pnl.mean():+.1%}" if len(d) else "",
           "ROI 90% interval": "", "avg CLV": "", "beat close": "", "EV at no-vig close": ""}
    if d.fixtureId.nunique() >= 10:
        lo, hi = _boot_roi(d)
        row["ROI 90% interval"] = f"{lo:+.0%} to {hi:+.0%}"
    c = d.dropna(subset=["close_price"])
    if len(c):
        row["avg CLV"] = f"{c.clv.mean():+.1%}"
        row["beat close"] = f"{(c.price > c.close_price).mean():.0%}"
    e = d.dropna(subset=["ev_close"])
    if len(e):
        row["EV at no-vig close"] = f"{e.ev_close.mean():+.1%}"
    return row


def report(picks: pd.DataFrame) -> str:
    now = pd.Timestamp.now(tz="America/New_York")
    lines = ["# Paper trading", "",
             f"_Updated {now:%a %d %b %Y %H:%M} ET. Generated by `scripts/grade_picks.py` from `logs/picks.csv`._", "",
             "Policy: every handicap or total with model EV above +3% when `scripts/board.py` runs, "
             "logged once at the first price seen, 1 unit flat. Tier **log** is the backtested angle "
             "(legs-format lines with a known format); tier **watch** is everything else (sets matches, "
             "rounds whose format could not be told). Results are OddsPapi's settlements; the closing price "
             "is the book's last quote before the scheduled start.", "",
             "CLV = price taken / closing price − 1. EV at no-vig close = closing probability (two-way, "
             "margin removed proportionally) × price − 1: the expected return if the close is right.", ""]
    if not len(picks):
        return "\n".join(lines + ["_No picks logged yet: run the `board` workflow during an event._", ""])
    rows = [summary_row(t, picks[picks.tier == t]) for t in ("log", "watch") if (picks.tier == t).any()]
    lines += ["## Record", "", pd.DataFrame(rows).to_markdown(index=False), ""]
    lg = picks[picks.tier == "log"]
    if len(lg):
        for col, title in (("book", "book"), ("market", "market"), ("event", "event")):
            t = [summary_row(str(k), g) for k, g in lg.groupby(col)]
            lines += [f"### Log tier by {title}", "", pd.DataFrame(t).to_markdown(index=False), ""]
    cols = ["start", "p1", "p2", "book", "side", "price", "ev", "tier"]
    pend = picks[picks.graded_at.isna()].sort_values("start")
    if len(pend):
        lines += [f"## Pending ({len(pend)})", "", pend[cols].head(30).to_markdown(index=False, floatfmt=".3f"), ""]
    done = picks[picks.graded_at.notna()].sort_values("start", ascending=False)
    if len(done):
        c2 = cols + ["close_price", "clv", "result", "pnl"]
        lines += ["## Latest graded", "", done[c2].head(30).to_markdown(index=False, floatfmt=".3f"), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--max-settle", type=int, default=40, help="settlement requests per run")
    ap.add_argument("--reserve", type=int, default=60, help="quota kept back from watch-tier grading")
    ap.add_argument("--grace-hours", type=float, default=3.0)
    a = ap.parse_args()
    picks = pd.read_csv(LOG, dtype={"pick_id": str, "fixtureId": str, "result": object, "graded_at": object}) \
        if LOG.exists() else pd.DataFrame()
    if len(picks) and not a.report_only:
        picks = grade(Api(), picks, a.max_settle, a.reserve, a.grace_hours)
        picks.to_csv(LOG, index=False)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report(picks) + "\n")
    print("report written:", REPORT.relative_to(ROOT))


if __name__ == "__main__":
    main()
