"""Checkout distribution and 180 level for the props sheet.

Sources (nothing free gives per-match checkouts or 180s):
  * Wikipedia per-player tournament tables, 2008-2014 majors (scrapers/wikipedia_stats.py):
    legs won, highest checkout, 180s, average.  A player's highest checkout over n legs won is
    the maximum of n checkouts, so P(max <= x) = F(x)^n gives the per-leg checkout distribution
    F by maximum likelihood at each threshold x, made monotone afterwards.
  * Published tournament totals used as modern anchors (constants below, with their source).

Output reports/props_checkout.json:
  x, g0      P(a leg-winning checkout is above x), at the reference average REF_AVG
  skill      d log g / d average for thresholds of 60 and above (0 below 40, linear between)
and adds "level_scale" to reports/props_180.json: the factor that makes the fitted 180 model
match the 180s per leg seen at this World Championship.

    python scripts/fit_props.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
from scipy.optimize import minimize_scalar

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts.wikistats import parse  # noqa: E402

REP = ROOT / "reports"
REF_AVG = 92.0
# Modern anchors.
#  170 finishes: 11 in 2,028 legs at the 2025/26 World Championship (pdc.tv stats update, node 19543).
#  180s per leg: winners 0.26 + losers 0.19 over 56 first-round matches of the 2026/27 World
#  Championship (thestatszone.com, "How matches are won"); 678 in 1,486 legs a year earlier (pdc.tv).
ANCHOR_170_PER_LEG = 11 / 2028
ANCHOR_180_PER_LEG = 0.45
XS = np.array([20.5, 30.5, 40.5, 50.5, 60.5, 70.5, 80.5, 90.5, 99.5, 110.5, 120.5, 124.5, 130.5, 140.5, 150.5, 160.5, 169.5])


def _nll(F, n, I):
    return -(np.where(I, n * np.log(F), np.log1p(-np.clip(F ** n, 0, 1 - 1e-12)))).sum()


def main() -> None:
    d = parse().dropna(subset=["high_checkout"])
    d = d[d.legs_won > 0]
    n, hc = d.legs_won.values, d.high_checkout.values
    g = np.array([1 - minimize_scalar(_nll, bounds=(1e-4, 1 - 1e-6), method="bounded", args=(n, hc <= x)).x for x in XS])
    g = np.minimum.accumulate(g)
    # skill: one slope on log g at 99.5, from players with an average
    a = d.dropna(subset=["avg"])
    na, ha, av = a.legs_won.values, a.high_checkout.values, a.avg.values
    base = g[list(XS).index(99.5)]

    def nll_c(c):
        G = np.clip(base * np.exp(c * (av - REF_AVG)), 1e-5, 0.9)
        return _nll(1 - G, na, ha <= 99.5)
    c = float(minimize_scalar(nll_c, bounds=(-0.05, 0.15), method="bounded").x)
    mean_avg = float(np.average(av, weights=na))
    old_170 = float(g[-1])
    # modern 170 rate (per leg won, field average about 95): raise the top of the curve to it and
    # interpolate log-linearly between 140.5 and 169.5
    top = ANCHOR_170_PER_LEG / np.exp(c * (95.0 - REF_AVG))
    i140 = list(XS).index(140.5)
    if top > g[-1]:
        for i in range(i140 + 1, len(XS)):
            w = (XS[i] - 140.5) / (169.5 - 140.5)
            g[i] = float(np.exp((1 - w) * np.log(g[i140]) + w * np.log(top)))
    out = {"x": XS.tolist(), "g0": [round(float(v), 5) for v in g], "ref_avg": REF_AVG, "skill": round(c, 4),
           "rows": int(len(d)), "legs_won": int(n.sum()), "span": [int(d.year.min()), int(d.year.max())],
           "mean_avg_of_fit": round(mean_avg, 1), "g170_old_era": round(old_170, 5), "g170_anchor": round(float(top), 5),
           "note": "2008-2014 majors; top of the curve raised to the 2025/26 World Championship's 170 rate"}
    (REP / "props_checkout.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("g0", "skill", "g170_old_era", "g170_anchor", "rows")}))

    # 180 level against this World Championship
    import fit_180s as F1
    P = json.load(open(REP / "props_180.json"))
    F = [f for f in F1.build() if f["event"] == "wc" and f["date"] >= "2026-12-01"]
    tot = legs = 0.0
    for f in F:
        r1 = P["a"] * np.exp(P["b"] * (f["a1"] - 100) + P["player_effect"].get(f["id1"], 0.0))
        r2 = P["a"] * np.exp(P["b"] * (f["a2"] - 100) + P["player_effect"].get(f["id2"], 0.0))
        tot += float((f["P"] * (r1 * f["v1"] + r2 * f["v2"])).sum())
        legs += float((f["P"] * f["L"]).sum())
    P["level_check"] = {"matches": len(F), "model_180s_per_leg": round(tot / legs, 3), "anchor": ANCHOR_180_PER_LEG}
    P["level_scale"] = round(ANCHOR_180_PER_LEG / (tot / legs), 3)
    (REP / "props_180.json").write_text(json.dumps(P, indent=1))
    print(P["level_check"], "scale", P["level_scale"])


if __name__ == "__main__":
    main()
