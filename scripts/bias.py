"""Are some darts lines consistently off in one direction?

Uses every finished OddsPortal match with closing odds (average across books)
and, where available, Kalshi match markets. For each slice it compares the
de-vigged implied probability with the actual win rate:

    edge  = actual - implied           (positive: that side was underpriced)
    z     = sum(y - p) / sqrt(sum p(1-p))
    ROI   = mean(y * odds - 1) betting that side at the average closing odds

Average odds sit below the best available price, so the ROI column is a
conservative floor; a real bettor shopping lines does a few points better.

    python scripts/bias.py   -> reports/bias.md, reports/bias_*.csv
"""
from __future__ import annotations

import pathlib
import re
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts.odds import devig_power, logit  # noqa: E402

REP = ROOT / "reports"
POPULAR = ["littler", "van-gerwen", "humphries", "price", "smith-michael", "anderson-gary",
           "van-barneveld", "wright-peter", "rock-josh", "aspinall", "bunting", "cross-rob"]


def op_event(slug: str) -> str:
    s = slug or ""
    rules = [("wc", r"^pdc-world-championship"), ("matchplay", r"^world-matchplay"),
             ("grandprix", r"^world-grand-prix"), ("grandslam", r"grand-slam"),
             ("pcf", r"players-championship-finals"), ("floor_pc", r"^players-championship-\d+"),
             ("ukopen", r"uk-open"), ("euro_champ", r"european-championship"),
             ("premier", r"premier-league"), ("worldseries", r"darts-masters|world-series"),
             ("masters", r"masters"),
             ("eurotour", r"open|trophy|grand-prix|darts-championship|matchplay")]
    for name, rx in rules:
        if re.search(rx, s):
            return name
    return "other"


def slice_stats(g: pd.DataFrame, side: str) -> dict:
    y, p, o = g[f"y_{side}"].values, g[f"p_{side}"].values, g[f"o_{side}"].values
    n = len(y)
    if n == 0:
        return {"n": 0}
    return {"n": n, "implied": p.mean(), "actual": y.mean(), "edge": y.mean() - p.mean(),
            "z": (y - p).sum() / np.sqrt((p * (1 - p)).sum()),
            "roi_avg_odds": (y * o - 1).mean()}


def table(df: pd.DataFrame, by: str, side: str, min_n: int = 30) -> pd.DataFrame:
    rows = []
    for k, g in df.groupby(by, observed=True):
        s = slice_stats(g, side)
        if s["n"] >= min_n:
            rows.append({by: k, **s})
    return pd.DataFrame(rows).round(4)


def slope(df: pd.DataFrame) -> dict:
    """y_fav ~ a + b*logit(p_fav). b > 1: favourites underpriced (longshot bias)."""
    from scripts.backtest import logistic_fit
    x = logit(df.p_fav.values)
    b, se = logistic_fit(x, df.y_fav.values.astype(float))
    return {"intercept": b[0], "slope": b[1], "slope_se": se[1], "n": len(df)}


def prepare_op() -> pd.DataFrame:
    o = D.load_oddsportal()
    o = o[(o.status == "finished")].dropna(subset=["o1", "o2", "s1", "s2"])
    o = o[(o.s1 != o.s2) & (o.o1 > 1) & (o.o2 > 1)].copy()
    o = o.drop_duplicates(subset=["match_id"])
    pp = [devig_power(a, b) for a, b in zip(o.o1, o.o2)]
    o["p1"] = [x[0] for x in pp]
    o["p2"] = [x[1] for x in pp]
    o["y1"] = (o.s1 > o.s2).astype(int)
    o["overround"] = 1 / o.o1 + 1 / o.o2 - 1
    fav1 = o.p1 >= o.p2
    o["p_fav"] = np.where(fav1, o.p1, o.p2)
    o["o_fav"] = np.where(fav1, o.o1, o.o2)
    o["y_fav"] = np.where(fav1, o.y1, 1 - o.y1)
    o["p_dog"], o["o_dog"], o["y_dog"] = 1 - o.p_fav, np.where(fav1, o.o2, o.o1), 1 - o.y_fav
    o["p_first"], o["o_first"], o["y_first"] = o.p1, o.o1, o.y1
    o["event"] = o.tournament.map(op_event)
    o["unit"] = np.where(o.event.isin(["wc", "grandprix"]), "sets", "legs")
    o["year"] = o.date.dt.year
    o["fav_bin"] = pd.cut(o.p_fav, [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0], include_lowest=True)
    fs = np.where(fav1, o.p1_slug, o.p2_slug)
    o["fav_popular"] = pd.Series(fs, index=o.index).fillna("").map(
        lambda s: any(s.startswith(pfx) for pfx in POPULAR))
    ds = np.where(fav1, o.p2_slug, o.p1_slug)
    o["dog_popular"] = pd.Series(ds, index=o.index).fillna("").map(
        lambda s: any(s.startswith(pfx) for pfx in POPULAR))
    return o


def kalshi_section() -> str:
    """Kalshi KXDARTSMATCH: favourite-longshot and open-vs-close, one row per match."""
    if not (D.RAW / "kalshi" / "trades.csv").exists():
        return "No Kalshi data yet.\n"
    from darts import kalshi as K
    k_all = K.load_matches()
    m = pd.read_csv(D.RAW / "kalshi" / "markets.csv", low_memory=False)
    rules = m[m.series_ticker == "KXDARTSMATCH"].groupby("event_ticker").rules_primary.first()

    def comp(t):
        t = t or ""
        for name, rx in [("MODUS Super Series", "Modus"), ("PDC World Championship", "World (Darts )?Championship"),
                         ("Players Championship Finals", "Players Championship Finals"),
                         ("Players Championship (floor)", "Players Championship"), ("Grand Slam", "Grand Slam"),
                         ("Premier League", "Premier League"), ("European Championship", "European Championship")]:
            if re.search(rx, t):
                return name
        return "other"
    k_all["competition"] = [comp(rules.get(e, "")) for e in k_all.event_ticker]
    mix = k_all.groupby("competition").agg(matches=("event_ticker", "size"),
                                           median_prematch_contracts=("pre_vol", "median"),
                                           prematch_contracts=("pre_vol", "sum"))
    mix["share"] = mix.prematch_contracts / mix.prematch_contracts.sum()
    mix = mix.sort_values("prematch_contracts", ascending=False).round(3)
    mix.to_csv(REP / "kalshi_competition_mix.csv")
    out = [f"Kalshi darts match markets since {k_all.start.min().date()}: {len(k_all)} matches. "
           "Where the pre-match volume is:\n", mix.to_markdown(), ""]
    k = k_all[k_all.y.notna() & k_all.close_p.notna() & ~k_all.suspect & k_all.liquid].copy()
    out.append(f"Settled matches with >=50 contracts traded before the session start "
               f"(in-play leakage removed): **{len(k)}** (all competitions).\n")
    if not len(k):
        return "\n".join(out)
    rows = []
    for col in ["open_p", "close_p"]:
        fav1 = k[col] >= 0.5
        p_fav = np.where(fav1, k[col], 1 - k[col])
        y_fav = np.where(fav1, k.y, 1 - k.y)
        t = pd.DataFrame({"p": p_fav, "y": y_fav})
        t["bin"] = pd.cut(t.p, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], include_lowest=True)
        for b, g in t.groupby("bin", observed=True):
            rows.append({"price": col.replace("_p", ""), "favourite_bin": str(b), "n": len(g),
                         "price_mean": g.p.mean(), "actual": g.y.mean(),
                         "edge": g.y.mean() - g.p.mean(),
                         "z": (g.y - g.p).sum() / np.sqrt((g.p * (1 - g.p)).sum()),
                         "roi_fav_at_price": (g.y / g.p - 1).mean()})
        rows.append({"price": col.replace("_p", ""), "favourite_bin": "all", "n": len(t),
                     "price_mean": t.p.mean(), "actual": t.y.mean(), "edge": t.y.mean() - t.p.mean(),
                     "z": (t.y - t.p).sum() / np.sqrt((t.p * (1 - t.p)).sum()),
                     "roi_fav_at_price": (t.y / t.p - 1).mean()})
    tab = pd.DataFrame(rows).round(4)
    tab.to_csv(REP / "bias_kalshi.csv", index=False)
    out.append("Favourite win rate vs price (ROI ignores Kalshi fees):\n")
    out.append(tab.to_markdown(index=False))
    mv = k.close_p - k.open_p
    out.append(f"\nOpen to close: mean absolute move {mv.abs().mean():.3f}; "
               f"Brier open {((k.open_p - k.y) ** 2).mean():.4f} vs close {((k.close_p - k.y) ** 2).mean():.4f}.")
    return "\n".join(out) + "\n"


def main() -> None:
    REP.mkdir(exist_ok=True)
    o = prepare_op()
    o.to_csv(REP / "bias_matches.csv", index=False)
    parts = ["# Directional bias in darts closing lines\n",
             f"OddsPortal finished matches with closing odds: **{len(o)}** "
             f"({o.date.min().date()} to {o.date.max().date()}), "
             f"median overround {o.overround.median():.1%}. Probabilities are de-vigged "
             "with the power method; ROI uses the average closing odds.\n"]
    sections = [
        ("Favourite by implied probability", table(o, "fav_bin", "fav", 20)),
        ("Favourites by event", table(o, "event", "fav", 30)),
        ("Favourites by format", table(o, "unit", "fav", 30)),
        ("Favourites by year", table(o, "year", "fav", 30)),
        ("First-listed player", table(o.assign(all="all"), "all", "first", 30)),
        ("Popular player as favourite", table(o, "fav_popular", "fav", 30)),
        ("Popular player as underdog (underdog side shown)", table(o, "dog_popular", "dog", 30)),
    ]
    for title, t in sections:
        parts.append(f"\n## {title}\n")
        parts.append(t.to_markdown(index=False) if len(t) else "_not enough matches_")
        t.to_csv(REP / f"bias_{re.sub(r'[^a-z]+', '_', title.lower()).strip('_')}.csv", index=False)
    s = slope(o)
    parts.append("\n## Favourite-longshot slope\n")
    parts.append(f"Logistic fit of favourite wins on logit(implied): slope **{s['slope']:.3f}** "
                 f"(se {s['slope_se']:.3f}, n={s['n']}). A slope above 1 means favourites win more "
                 "often than the price says (longshots overpriced); below 1 the reverse.\n")
    parts.append("\n## Kalshi\n")
    parts.append(kalshi_section())
    (REP / "bias.md").write_text("\n".join(parts))
    print("\n".join(parts))


if __name__ == "__main__":
    main()
