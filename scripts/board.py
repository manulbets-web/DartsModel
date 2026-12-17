"""Live board: today's book lines vs the pinned model, for upcoming matches.

Runs on GitHub Actions (OddsPapi is reachable there). One quota request per
bookmaker (`/v4/odds-by-tournaments`), so three books twice a day fits the
free plan's 250 requests a month.

For every upcoming fixture of the tournament:
  * players' ratings from all Wikipedia matches to date (event offset applied)
  * format from --format or the World Championship round calendar
  * parent: median de-vigged moneyline across books, blended 80/20 with model
  * every handicap / total line each book quotes is priced off the pinned
    distribution; set-unit and leg-unit lines in sets matches are told apart
    (leg-unit lines in sets matches are priced but have no backtest yet)
  * most 180s priced with the prior 180 rate (flagged: not calibrated)

    python scripts/board.py --tournament 616 --event wc
      -> reports/board/board_<UTC timestamp>.csv and board_latest.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts.leg_model import LegParams  # noqa: E402
from darts.markets import fit_to_market, oneeighties  # noqa: E402
from darts.markov import Format  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import devig_power, inv_logit, logit  # noqa: E402
from darts.ratings import RatingParams, Ratings, win_prob  # noqa: E402
from scrapers.oddspapi import DARTS, Api  # noqa: E402

REP = ROOT / "reports" / "board"
BOOKS = ["bet365", "fanduel", "draftkings"]
MARKET_WEIGHT = 0.8
# 2026/27 World Championship rounds by date (best of N sets)
WC_ROUNDS = [("2026-12-19", 5), ("2026-12-23", 5), ("2026-12-29", 7), ("2026-12-30", 7),
             ("2027-01-01", 9), ("2027-01-02", 11), ("2027-01-03", 13)]


def wc_format(start: pd.Timestamp) -> Format:
    d = start.tz_convert("Europe/London").date().isoformat()
    for last_day, bo in WC_ROUNDS:
        if d <= last_day:
            return Format.best_of(bo, "sets", final_set_two_clear=True)
    return Format.best_of(13, "sets", final_set_two_clear=True)


def load_model():
    s = json.load(open(ROOT / "reports" / "backtest_summary.json"))
    leg = LegParams(**s["leg_params"])
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    offsets = s["info"].get("event_offsets", {})
    w = D.load_wikipedia().dropna(subset=["p1_avg", "p2_avg"])
    R = Ratings(rp)
    for r in w.itertuples():
        o = offsets.get(r.event, 0.0)
        R.add(r.id1, r.date, r.p1_avg - o)
        R.add(r.id2, r.date, r.p2_avg - o)
    return leg, rp, offsets, R


def collect(api: Api, tournament: int) -> pd.DataFrame:
    """Prices for upcoming fixtures, with names from /fixtures (the odds feed has ids only)."""
    names = {f["fixtureId"]: f for f in api.get("/fixtures", tournamentId=tournament)}
    rows = []
    for bk in BOOKS:
        data = api.get("/odds-by-tournaments", tournamentIds=tournament, bookmaker=bk)
        for f in data:
            fx = names.get(f["fixtureId"], {})
            if fx.get("statusId", f.get("statusId")) not in (0, None):
                continue
            bo = (f.get("bookmakerOdds") or {}).get(bk) or {}
            for mid, md in (bo.get("markets") or {}).items():
                for oid, od in (md.get("outcomes") or {}).items():
                    for pid, pl in (od.get("players") or {}).items():
                        if not pl.get("active", True) or not pl.get("price"):
                            continue
                        rows.append({"fixtureId": f["fixtureId"],
                                     "start": fx.get("startTime") or f.get("startTime"),
                                     "p1": fx.get("participant1Name"), "p2": fx.get("participant2Name"),
                                     "book": bk, "marketId": int(mid), "outcomeId": int(oid),
                                     "price": float(pl["price"])})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tournament", type=int, default=616)
    ap.add_argument("--event", default="wc")
    ap.add_argument("--format", nargs=2, metavar=("BEST_OF", "UNIT"))
    a = ap.parse_args()
    REP.mkdir(parents=True, exist_ok=True)
    api = Api()
    raw = collect(api, a.tournament)
    if not len(raw):
        print("no upcoming fixtures with odds"); return
    raw.to_csv(REP / "raw_latest.csv", index=False)
    print(len(raw), "prices;", raw.fixtureId.nunique(), "fixtures;", raw.book.value_counts().to_dict())
    mk = json.load(open(D.RAW / "oddspapi" / "markets_darts.json"))
    meta = {o["outcomeId"]: (m["marketId"], m["marketType"], float(m["handicap"]), i)
            for m in mk for i, o in enumerate(m["outcomes"])}
    raw["marketType"] = raw.outcomeId.map(lambda o: meta.get(o, (0, "", 0, 0))[1])
    raw["line"] = raw.outcomeId.map(lambda o: meta.get(o, (0, "", 0, 0))[2])
    raw["side_idx"] = raw.outcomeId.map(lambda o: meta.get(o, (0, "", 0, 0))[3])
    leg, rp, offsets, R = load_model()
    today = np.datetime64(dt.date.today())
    off = offsets.get(a.event, 0.0)
    out = []
    for fid, g in raw.groupby("fixtureId"):
        p1, p2, start = g.p1.iloc[0], g.p2.iloc[0], pd.Timestamp(g.start.iloc[0])
        fmt = (Format.best_of(int(a.format[0]), a.format[1]) if a.format else wc_format(start))
        mu1, n1 = R.rating(full_key(p1), today)
        mu2, n2 = R.rating(full_key(p2), today)
        if n1 < 1 or n2 < 1:
            print(f"skip {p1} v {p2}: no rating ({n1:.1f}, {n2:.1f})")
            continue
        mu1 += off; mu2 += off
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (n1 + n2) + rp.n0))
        p_mod = win_prob(mu1, mu2, sd, sd, fmt, leg)
        ml = g[g.marketId == 191].pivot_table(index="book", columns="side_idx", values="price")
        if ml.shape[1] < 2:
            print(f"skip {p1} v {p2}: no two-way moneyline ({ml.shape})")
            continue
        p_mkt = float(np.median([devig_power(x, y)[0] for x, y in zip(ml[0], ml[1])]))
        p_pin = float(inv_logit(MARKET_WEIGHT * logit(p_mkt) + (1 - MARKET_WEIGHT) * logit(p_mod)))
        _, dist = fit_to_market(p_pin, mu1, mu2, sd, fmt, leg)
        o180 = oneeighties(dist["legs"], mu1, mu2, leg)
        out.append({"fixtureId": fid, "start": start, "p1": p1, "p2": p2, "book": "model",
                    "market": "moneyline", "line": 0, "side": p1, "price": None,
                    "fair_p": p_pin, "model_only_p": p_mod, "market_p": p_mkt})
        for r in g[g.marketType.isin(["spreads", "totals"])].itertuples():
            unit = fmt.unit
            if fmt.unit == "sets":
                lim = fmt.first_to if r.marketType == "spreads" else 2 * fmt.first_to - 1
                same = g[(g.book == r.book) & (g.marketType == r.marketType)].line.abs().max()
                unit = "legs" if same > lim else "sets"
            sc = dist["score"] if unit == fmt.unit else dist["legs"]
            if r.marketType == "spreads":
                h = r.line if r.side_idx == 0 else -r.line
                sgn = 1 if r.side_idx == 0 else -1
                pw = sum(p for (x, y), p in sc.items() if sgn * (x - y) + h > 0)
                pp = sum(p for (x, y), p in sc.items() if sgn * (x - y) + h == 0)
                side = f"{p1 if r.side_idx == 0 else p2} {h:+g} {unit}"
            else:
                over = r.side_idx == 0
                pw = sum(p for (x, y), p in sc.items() if ((x + y) > r.line) == over and (x + y) != r.line)
                pp = sum(p for (x, y), p in sc.items() if (x + y) == r.line)
                side = f"{'over' if over else 'under'} {r.line:g} {unit}"
            pl = max(1 - pw - pp, 0)
            out.append({"fixtureId": fid, "start": start, "p1": p1, "p2": p2, "book": r.book,
                        "market": r.marketType, "line": r.line, "side": side, "price": r.price,
                        "fair_p": pw / (pw + pl) if pw + pl else np.nan,
                        "ev": pw * (r.price - 1) - pl, "unit": unit,
                        # recommended only where the backtest shows the pinned model beating
                        # the books' closing prices: legs-format matches (handicaps, totals)
                        "backtested": (unit == fmt.unit) and fmt.unit == "legs"})
        for r in g[g.marketId == 193].itertuples():
            q = [o180["most_a"], o180["most_tie"], o180["most_b"]][r.side_idx]
            out.append({"fixtureId": fid, "start": start, "p1": p1, "p2": p2, "book": r.book,
                        "market": "most_180s", "line": 0, "side": ["p1", "tie", "p2"][r.side_idx],
                        "price": r.price, "fair_p": q, "ev": q * r.price - 1, "unit": "",
                        "backtested": False})
    b = pd.DataFrame(out)
    if not len(b):
        print("nothing priced"); return
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%MZ")
    b.to_csv(REP / f"board_{ts}.csv", index=False)
    top = b[(b.book != "model") & (b.ev > 0.03) & b.backtested.fillna(False).astype(bool)]
    top = top.sort_values("ev", ascending=False)
    watch = b[(b.book != "model") & (b.ev > 0.03) & ~b.backtested.fillna(False).astype(bool)
              & (b.market != "most_180s")].sort_values("ev", ascending=False).head(15)
    cols = ["start", "p1", "p2", "book", "side", "price", "fair_p", "ev"]
    lines = [f"# Board {ts} (tournament {a.tournament})\n",
             f"{b.fixtureId.nunique()} upcoming matches; {len(b[b.book != 'model'])} book prices.\n",
             "## Recommended: legs-format handicaps and totals with model EV above 3%\n",
             "(the line types where the market-pinned model beat the books' closing prices in "
             "the 2026 backtest)\n",
             top[cols].to_markdown(index=False) if len(top) else "_none_",
             "\n## Watch only: sets-format lines (model was less accurate than bet365 here)\n",
             watch[cols].to_markdown(index=False) if len(watch) else "_none_"]
    (REP / "board_latest.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
