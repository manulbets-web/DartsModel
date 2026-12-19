"""Checkout curve from Sportradar match statistics (trial data, data/raw/sportradar/matches.csv).

Each player-match gives legs won (his checkouts) and his highest checkout, so P(highest <= x) = (1 - g)^n
with g = P(a leg-winning checkout is above x).  At each threshold x, g = g92(x) * exp(slope(x) * (average - 92))
is fitted by maximum likelihood over televised and European Tour matches since 2024.
Writes the table into reports/props_checkout.json (keys x92, g92, slope92); darts/props.py reads it.

    python scripts/fit_checkout_sr.py
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = pathlib.Path(__file__).resolve().parents[1]
XS = [60.5, 70.5, 80.5, 90.5, 99.5, 110.5, 120.5, 130.5, 140.5, 150.5, 160.5, 169.5]


def main() -> None:
    m = pd.read_csv(ROOT / "data" / "raw" / "sportradar" / "matches.csv")
    m = m[(m.status == "closed") & (m.start.str[:4] >= "2024")].dropna(subset=["home_checkouts", "away_checkouts"])
    P = pd.concat([pd.DataFrame({"n": m[f"{q}_checkouts"], "hc": m[f"{q}_highest_checkout"], "avg": m[f"{q}_average_3_darts"],
                                 "c100": m[f"{q}_checkouts_100s_plus"]}) for q in ("home", "away")])
    P = P[(P.n > 0) & P.hc.notna() & P.avg.notna()]
    n, hc, av = P.n.values, P.hc.values, P.avg.values
    g92, slope = [], []
    for x in XS:
        def f(par):
            F = 1 - np.clip(np.exp(par[0] + par[1] * (av - 92)), 1e-6, 0.95)
            return -(np.where(hc <= x, n * np.log(F), np.log1p(-np.clip(F ** n, 0, 1 - 1e-12)))).sum()
        r = minimize(f, [np.log(0.05), 0.03], method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-6})
        g92.append(float(np.exp(r.x[0]))); slope.append(float(r.x[1]))
    g92 = np.minimum.accumulate(np.array(g92)).tolist()
    f = ROOT / "reports" / "props_checkout.json"
    j = json.load(open(f)) if f.exists() else {}
    j.update({"x92": XS, "g92": [round(v, 5) for v in g92], "slope92": [round(v, 4) for v in slope],
              "sr_rows": int(len(P)), "sr_legs_won": int(n.sum()), "sr_100plus_per_leg_won": round(float(P.c100.sum() / n.sum()), 4),
              "sr_note": "Sportradar trial data, televised and European Tour matches since 2024; average is the player's match average"})
    f.write_text(json.dumps(j, indent=1))
    print(pd.DataFrame({"x": XS, "g at 92": g92, "slope": slope}).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
