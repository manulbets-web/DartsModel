"""Is the score distribution right, not just the winner?

For every out-of-sample match in reports/backtest_all_predictions.csv, rebuild
the model's full score distribution and compare with the actual score:
total legs/sets (mean, PIT), favourite -1.5 handicap, and over/under at the
line nearest the model's median. Calibrated derivatives need these to match.

    python scripts/derivative_check.py -> reports/derivative_check_model.json
"""
from __future__ import annotations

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
from darts.markets import handicap  # noqa: E402
from darts.ratings import RatingParams, win_prob  # noqa: E402

REP = ROOT / "reports"


def main() -> None:
    s = json.load(open(REP / "backtest_summary.json"))
    leg = LegParams(**s["leg_params"])
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    t = pd.read_csv(REP / "backtest_all_predictions.csv", parse_dates=["date"]).dropna(subset=["p_model"])
    rows = []
    for r in t.itertuples():
        f = D.match_format(r)
        if f is None:
            continue
        s1 = np.sqrt(rp.form_sd ** 2 + 9.0 / (r.n1 + rp.n0))
        s2 = np.sqrt(rp.form_sd ** 2 + 9.0 / (r.n2 + rp.n0))
        _, dist = win_prob(r.mu1, r.mu2, s1, s2, f, leg, want_dist=True)
        sc = dist["score"]
        tot = int(r.p1_score + r.p2_score)
        tots = {}
        for (a, b), p in sc.items():
            tots[a + b] = tots.get(a + b, 0) + p
        ks = sorted(tots)
        cdf = np.cumsum([tots[k] for k in ks])
        med = ks[int(np.searchsorted(cdf, 0.5))]
        line = med - 0.5 if tots.get(med, 0) and cdf[ks.index(med)] - tots[med] > 0.5 else med + 0.5
        line = med + 0.5 if abs(sum(p for k, p in tots.items() if k > med + 0.5) - 0.5) < abs(
            sum(p for k, p in tots.items() if k > med - 0.5) - 0.5) else med - 0.5
        fav1 = r.p_model >= 0.5
        flip = sc if fav1 else {(b, a): p for (a, b), p in sc.items()}
        margin = (r.p1_score - r.p2_score) * (1 if fav1 else -1)
        rows.append({
            "unit": r.unit, "event": r.event,
            "exp_total": sum(k * p for k, p in tots.items()), "total": tot,
            "pit": sum(p for k, p in tots.items() if k < tot) + 0.5 * tots.get(tot, 0),
            "line": line, "p_over": sum(p for k, p in tots.items() if k > line), "over": int(tot > line),
            "p_fav_m15": handicap(flip, -1.5), "fav_m15": int(margin >= 2),
            "p_fav_win": max(r.p_model, 1 - r.p_model), "fav_win": int(margin > 0),
        })
    d = pd.DataFrame(rows)
    d.to_csv(REP / "derivative_check_model.csv", index=False)

    def z(act, pred):
        return float((act.sum() - pred.sum()) / np.sqrt((pred * (1 - pred)).sum()))
    res = {"n": len(d)}
    for unit, g in d.groupby("unit"):
        res[unit] = {
            "n": len(g),
            "total_mean_pred": g.exp_total.mean(), "total_mean_actual": g.total.mean(),
            "pit_mean": g.pit.mean(), "pit_sd": g.pit.std(), "pit_sd_ideal": 1 / np.sqrt(12),
            "over_mid_pred": g.p_over.mean(), "over_mid_actual": g.over.mean(), "over_z": z(g.over, g.p_over),
            "fav_-1.5_pred": g.p_fav_m15.mean(), "fav_-1.5_actual": g.fav_m15.mean(),
            "fav_-1.5_z": z(g.fav_m15, g.p_fav_m15),
            "fav_win_pred": g.p_fav_win.mean(), "fav_win_actual": g.fav_win.mean(),
        }
    (REP / "derivative_check_model.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
