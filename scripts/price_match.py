"""Price the full market board for one match.

    python scripts/price_match.py "Luke Littler" "Gian van Veen" --unit sets --best-of 7 \\
        --event wc [--odds 1.30 3.60] [--market-weight 0.8]

Ratings come from every Wikipedia match in data/raw up to today; parameters
from the latest reports/backtest_summary*.json. With --odds, the moneyline is
blended with the de-vigged market (logit weight --market-weight on the
market) and every child market is read off the distribution pinned to that
blended price.
"""
from __future__ import annotations

import argparse
import glob
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts.leg_model import LegParams  # noqa: E402
from darts.markets import fit_to_market, handicap, oneeighties, total_over  # noqa: E402
from darts.markov import Format  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import devig_power, inv_logit, logit, to_american  # noqa: E402
from darts.ratings import RatingParams, Ratings, win_prob  # noqa: E402


def latest_params():
    files = sorted(glob.glob(str(ROOT / "reports" / "backtest_summary*.json")),
                   key=lambda f: pathlib.Path(f).stat().st_mtime)
    s = json.load(open(files[-1]))
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    return LegParams(**s["leg_params"]), rp, s["info"].get("event_offsets", {})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("player_a"); ap.add_argument("player_b")
    ap.add_argument("--unit", choices=["legs", "sets"], required=True)
    ap.add_argument("--best-of", type=int, required=True)
    ap.add_argument("--event", default="eurotour")
    ap.add_argument("--odds", nargs=2, type=float)
    ap.add_argument("--market-weight", type=float, default=0.8)
    a = ap.parse_args()

    leg, rp, offsets = latest_params()
    w = D.load_wikipedia().dropna(subset=["p1_avg", "p2_avg"])
    R = Ratings(rp)
    for r in w.itertuples():
        o = offsets.get(r.event, 0.0)
        R.add(r.id1, r.date, r.p1_avg - o)
        R.add(r.id2, r.date, r.p2_avg - o)
    today = np.datetime64(pd.Timestamp.today().date())
    off = offsets.get(a.event, 0.0)
    mu_a, n_a = R.rating(full_key(a.player_a), today)
    mu_b, n_b = R.rating(full_key(a.player_b), today)
    mu_a += off; mu_b += off
    sd_a = np.sqrt(rp.form_sd ** 2 + 9.0 / (n_a + rp.n0))
    sd_b = np.sqrt(rp.form_sd ** 2 + 9.0 / (n_b + rp.n0))
    kw = {"final_set_two_clear": a.event == "wc"} if a.unit == "sets" else (
        {"two_clear": True, "sudden_death_at": a.best_of // 2 + 3} if a.event == "matchplay" else {})
    fmt = Format.best_of(a.best_of, a.unit, **kw)
    p_model = win_prob(mu_a, mu_b, sd_a, sd_b, fmt, leg)
    p = p_model
    print(f"{a.player_a}: expected avg {mu_a:.1f} ({n_a:.0f} eff. matches)")
    print(f"{a.player_b}: expected avg {mu_b:.1f} ({n_b:.0f} eff. matches)")
    print(f"model P({a.player_a}) = {p_model:.3f}")
    if a.odds:
        pm = devig_power(*a.odds)[0]
        p = float(inv_logit(a.market_weight * logit(pm) + (1 - a.market_weight) * logit(p_model)))
        print(f"market (de-vigged) = {pm:.3f}; blended = {p:.3f}")
    _, dist = fit_to_market(p, mu_a, mu_b, 0.5 * (sd_a + sd_b), fmt, leg)
    sc = dist["score"]
    unit = a.unit
    print(f"\nMoneyline  {a.player_a} {p:.3f} ({to_american(p)})   {a.player_b} {1-p:.3f} ({to_american(1-p)})")
    print(f"\n{unit.title()} handicap ({a.player_a})")
    for line in [-2.5, -1.5, 1.5, 2.5]:
        q = handicap(sc, line)
        print(f"  {line:+.1f}: {q:.3f} ({to_american(q)})")
    tot = sorted({a_ + b_ for (a_, b_) in sc})
    print(f"\nTotal {unit}")
    for line in [x + 0.5 for x in tot[:-1]]:
        q = total_over(sc, line)
        if 0.03 < q < 0.97:
            print(f"  over {line}: {q:.3f} ({to_american(q)})")
    print("\nCorrect score")
    for (x, y), q in sorted(sc.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {x}-{y}: {q:.3f}")
    if unit == "sets":
        lt = dist["legs"]
        exp_legs = sum((x + y) * q for (x, y), q in lt.items())
        print(f"\nExpected total legs: {exp_legs:.1f}")
    o = oneeighties(dist["legs"], mu_a, mu_b, leg)
    pmf = o["total_pmf"]
    mean = float(np.dot(np.arange(len(pmf)), pmf))
    print(f"\n180s (prior 180 rates; calibrate before betting): expected total {mean:.1f}")
    print(f"  most 180s: {a.player_a} {o['most_a']:.3f}  tie {o['most_tie']:.3f}  {a.player_b} {o['most_b']:.3f}")


if __name__ == "__main__":
    main()
