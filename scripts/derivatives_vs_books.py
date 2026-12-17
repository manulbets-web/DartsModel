"""Book derivative lines (OddsPapi) vs the pinned leg model vs results.

For every OddsPapi fixture that joins a Wikipedia result (players, format,
score, pre-match ratings from reports/backtest_all_predictions.csv):

 1. Parent price: de-vigged moneyline, median across books at the close,
    blended 80/20 with the model (the weight the closing-line backtest
    supports); the model distribution is pinned to it (`fit_to_market`).
 2. Every handicap / total line each book offered (OddsPapi markets 1950-1999
    and 196-1949, in the match's own unit: legs, or sets for sets matches)
    is priced off that one distribution, pushes handled for whole lines.
 3. Scored against the real score:
      * book calibration: de-vigged book probability vs win rate, ROI at the
        book's close, by market type and side
      * model picks: bets where the model's EV at the book price is above a
        threshold, ROI at the opening and the closing price
      * line movement: does the price move towards the model between open
        and close (closing-line value of the model's picks)?

    python scripts/derivatives_vs_books.py -> reports/derivatives_vs_books.md/.csv
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts.leg_model import LegParams  # noqa: E402
from darts.markets import fit_to_market  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import devig_power, inv_logit, logit  # noqa: E402
from darts.ratings import RatingParams  # noqa: E402

REP = ROOT / "reports"
OP = D.RAW / "oddspapi"
MARKET_WEIGHT = 0.8


def load_markets() -> pd.DataFrame:
    m = pd.DataFrame(json.load(open(OP / "markets_darts.json")))
    rows = []
    for r in m.itertuples():
        for i, o in enumerate(r.outcomes):
            rows.append({"marketId": r.marketId, "marketType": r.marketType, "line": r.handicap,
                         "outcomeId": o["outcomeId"], "outcomeName": o["outcomeName"], "side_idx": i})
    return pd.DataFrame(rows)


def join_fixtures(wt: pd.DataFrame) -> pd.DataFrame:
    fx = pd.read_csv(OP / "fixtures.csv")
    fx["start"] = pd.to_datetime(fx.trueStartTime.fillna(fx.startTime), utc=True, format="ISO8601")
    fx["k1"] = fx.participant1Name.map(full_key)
    fx["k2"] = fx.participant2Name.map(full_key)
    idx: dict = {}
    for r in wt.itertuples():
        idx.setdefault(frozenset((r.id1, r.id2)), []).append(r)
    out = []
    for f in fx.itertuples():
        best, bd = None, None
        for c in idx.get(frozenset((f.k1, f.k2)), []):
            dd = abs((c.date - f.start.tz_localize(None).normalize()).days)
            if dd <= 10 and (bd is None or dd < bd):
                best, bd = c, dd
        if best is not None:
            out.append({"fixtureId": f.fixtureId, "tournament": f.tournamentName, "start": f.start,
                        "flip": best.id1 != f.k1, "widx": best.Index})
    return pd.DataFrame(out)


def two_way(df: pd.DataFrame, col: str) -> pd.Series:
    """De-vigged probability of each row's outcome within its (fixture, book, market) pair."""
    q = 1 / df[col]
    s = q.groupby([df.fixtureId, df.book, df.marketId]).transform("sum")
    n = q.groupby([df.fixtureId, df.book, df.marketId]).transform("size")
    return (q / s).where(n == 2)


def main() -> None:
    s = json.load(open(REP / "backtest_summary.json"))
    leg = LegParams(**s["leg_params"])
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    wt = pd.read_csv(REP / "backtest_all_predictions.csv", parse_dates=["date"])
    odds = pd.read_csv(OP / "odds_compact.csv")
    mk = load_markets()
    odds = odds.merge(mk, on=["marketId", "outcomeId"], how="left")
    j = join_fixtures(wt)
    odds = odds.merge(j, on="fixtureId", how="inner")
    if not len(odds):
        print("no joined fixtures yet"); return

    # ---- parent price per fixture (oriented to Wikipedia p1) ----
    ml = odds[odds.marketId == 191].copy()
    ml["p_close"] = two_way(ml, "close_price")
    ml["p_open"] = two_way(ml, "open_price")
    p1_rows = ml[ml.side_idx == 0]
    parent = p1_rows.dropna(subset=["p_close"]).groupby("fixtureId").p_close.median()
    parent_open = p1_rows.dropna(subset=["p_open"]).groupby("fixtureId").p_open.median()

    rows = []
    for fid, g in odds.groupby("fixtureId"):
        if fid not in parent.index:
            continue
        w = wt.loc[g.widx.iloc[0]]
        fmt = D.match_format(w)
        if fmt is None or pd.isna(w.get("mu1")):
            continue
        flip = bool(g.flip.iloc[0])
        p_mod = w.p_model
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (w.n1 + w.n2) + rp.n0))
        dists = {}
        for when, par in (("close", parent), ("open", parent_open)):
            if fid not in par.index:
                continue
            p_mkt = par[fid] if not flip else 1 - par[fid]          # wiki p1
            p_pin = float(inv_logit(MARKET_WEIGHT * logit(p_mkt) + (1 - MARKET_WEIGHT) * logit(p_mod)))
            dists[when] = fit_to_market(p_pin, w.mu1, w.mu2, sd, fmt, leg)[1]["score"]
        a1, a2 = int(w.p1_score), int(w.p2_score)
        der = g[g.marketType.isin(["spreads", "totals"])].copy()
        if fmt.unit == "sets":
            # OddsPapi files both set and leg lines under "Leg Handicap"/"Total Legs"
            # for sets matches (bet365: sets; FanDuel: legs). A book whose lines go
            # beyond what sets allow is quoting legs, which Wikipedia cannot grade
            # (it records set scores only), so those books' lines are dropped.
            S = fmt.first_to
            bad = set()
            for (bk, mt), gg in der.groupby(["book", "marketType"]):
                lim = S if mt == "spreads" else 2 * S - 1
                if (gg.line.abs() > lim).any():
                    bad.add((bk, mt))
            der = der[[(b, m) not in bad for b, m in zip(der.book, der.marketType)]]
        der["p_book_close"] = two_way(der, "close_price")
        der["p_book_open"] = two_way(der, "open_price")
        # Keep genuine two-way pairs only: both sides quoted and implied probabilities
        # summing to 1 plus a normal margin. This drops one-sided quotes (orientation
        # unverifiable) and pseudo-pairs such as bet365's two "win 6-0" bets filed as
        # the two sides of a -5.5 handicap (implied sum ~0.07).
        q = 1 / der.close_price
        ssum = q.groupby([der.book, der.marketId]).transform("sum")
        cnt = q.groupby([der.book, der.marketId]).transform("size")
        der = der[(cnt == 2) & (ssum > 0.98) & (ssum < 1.30)].copy()
        # the same check on the opening quotes; rows with a bad opening pair keep
        # their closing price but lose the opening one
        qo = 1 / der.open_price
        osum = qo.groupby([der.book, der.marketId]).transform("sum")
        der["open_ok"] = (osum > 0.98) & (osum < 1.30)
        for r in der.itertuples():
          line = float(r.line)
          for when in ("open", "close"):
            if when not in dists:
                continue
            sc = dists[when]
            if r.marketType == "spreads":
                # outcome '1' = OddsPapi participant1 with handicap `line`; '2' = participant2 with -line
                op_p1_side = r.side_idx == 0
                wiki_p1_side = op_p1_side != flip
                h = line if op_p1_side else -line

                def margin(a, b):
                    return (a - b) if wiki_p1_side else (b - a)
                pw = sum(p for (a, b), p in sc.items() if margin(a, b) + h > 0)
                pp = sum(p for (a, b), p in sc.items() if margin(a, b) + h == 0)
                act = margin(a1, a2) + h
                kind = "handicap_fav" if ((line < 0) == op_p1_side) else "handicap_dog"
            else:
                over = r.side_idx == 0
                pw = sum(p for (a, b), p in sc.items() if ((a + b) > line) == over and (a + b) != line)
                pp = sum(p for (a, b), p in sc.items() if (a + b) == line)
                act = ((a1 + a2) - line) * (1 if over else -1)
                kind = "total_over" if over else "total_under"
            pl = max(1 - pw - pp, 0.0)
            res = 1 if act > 0 else (0 if act == 0 else -1)
            if when == "open" and not r.open_ok:
                continue
            if True:
                o = getattr(r, f"{when}_price")
                rows.append({"fixtureId": fid, "tournament": r.tournament, "unit": fmt.unit,
                             "book": r.book, "marketType": r.marketType, "kind": kind, "line": line,
                             "when": when, "odds": o, "p_book": getattr(r, f"p_book_{when}"),
                             "p_model_win": pw, "p_model_push": pp,
                             "p_model_cond": pw / (pw + pl) if pw + pl > 0 else np.nan,
                             "ev": pw * (o - 1) - pl, "result": res,
                             "ret": (o - 1) if res == 1 else (0.0 if res == 0 else -1.0)})
    d = pd.DataFrame(rows)
    # A line whose outcome no possible score can change (e.g. FanDuel's "total
    # legs 4.0" in a first-to-6 match) is not the market it is filed under.
    n0 = len(d)
    d = d[(d.p_model_win + d.p_model_push > 1e-6) & (d.p_model_win < 1 - 1e-6)].copy()
    d = d.groupby(["fixtureId", "book", "marketType", "line", "when"]).filter(lambda g: len(g) == 2) \
        if False else d
    print(f"dropped {n0 - len(d)} rows on lines outside the possible scores")
    # main line = the line of each (fixture, book, market type) priced closest to 50/50
    cl = d[d.when == "close"].dropna(subset=["p_book"])
    cl = cl.assign(dist=(cl.p_book - 0.5).abs())
    main = cl.loc[cl.groupby(["fixtureId", "book", "marketType"]).dist.idxmin(), ["fixtureId", "book", "marketType", "line"]]
    main["is_main"] = True
    d = d.merge(main, on=["fixtureId", "book", "marketType", "line"], how="left")
    d["is_main"] = d.is_main.fillna(False).astype(bool)
    d.to_csv(REP / "derivatives_vs_books.csv", index=False)
    report(d)


def report(d: pd.DataFrame) -> None:
    out = ["# Book derivative lines vs the leg model\n"]
    c = d[d.when == "close"]
    out.append(f"Joined fixtures: {d.fixtureId.nunique()}; derivative prices (close): {len(c)} "
               f"({', '.join(f'{k}: {v}' for k, v in c.book.value_counts().items())}).\n")
    nz = c[c.result != 0].dropna(subset=["p_book"])

    def z(y, p):
        return (y - p).sum() / np.sqrt((p * (1 - p)).sum())
    cal = nz.groupby(["kind", "is_main"]).apply(lambda g: pd.Series({
        "n": len(g), "book_p": g.p_book.mean(), "model_p": g.p_model_cond.mean(),
        "win_rate": (g.result == 1).mean(), "z_book": z((g.result == 1).astype(float), g.p_book),
        "z_model": z((g.result == 1).astype(float), g.p_model_cond.clip(1e-6, 1 - 1e-6)),
        "roi_close": g.ret.mean()}), include_groups=False).round(4)
    out.append("## Calibration by side, main vs alternate lines (close, pushes excluded)\n")
    out.append(cal.to_markdown())
    bk = nz.groupby(["book", "marketType", "unit"]).apply(lambda g: pd.Series({
        "n": len(g), "book_brier": ((g.result == 1) - g.p_book).pow(2).mean(),
        "model_brier": ((g.result == 1) - g.p_model_cond).pow(2).mean(),
        "roi_close_all": g.ret.mean()}), include_groups=False).round(4)
    out.append("\n## Book vs model accuracy on the same lines\n")
    out.append(bk.to_markdown())
    picks = []
    for when in ("open", "close"):
        x = d[d.when == when]
        for thr in (0.0, 0.03, 0.06, 0.10):
            p = x[x.ev > thr]
            picks.append({"price": when, "ev_threshold": thr, "bets": len(p),
                          "fixtures": p.fixtureId.nunique(), "mean_ev": p.ev.mean(),
                          "roi": p.ret.mean(), "win_rate_ex_push": (p[p.result != 0].result == 1).mean()})
    out.append("\n## Model picks (one row per book line and side with EV above the threshold)\n")
    out.append(pd.DataFrame(picks).round(4).to_markdown(index=False))
    o = d[d.when == "open"].set_index(["fixtureId", "book", "kind", "line"])
    cc = d[d.when == "close"].set_index(["fixtureId", "book", "kind", "line"])
    m = o.join(cc[["p_book"]], rsuffix="_close").dropna(subset=["p_book", "p_book_close"])
    m = m[m.ev > 0.03]
    if len(m):
        moved = m.p_book_close - m.p_book
        out.append(f"\n## Line movement on the model's +3% EV picks at the open\n")
        out.append(f"{len(m)} picks; the book's probability for the picked side rose by "
                   f"{moved.mean():+.3f} on average from open to close; it moved towards the "
                   f"model on {(moved > 0).mean():.0%} and away on {(moved < 0).mean():.0%} "
                   f"(unchanged {(moved == 0).mean():.0%}).")
    (REP / "derivatives_vs_books.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
