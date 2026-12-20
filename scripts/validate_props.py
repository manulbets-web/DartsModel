"""End-to-end test of the prop prices against real match statistics (Sportradar trial data).

For every match with a stored closing moneyline and most-180s price that also has Sportradar statistics, the
match is priced exactly as on the board (leg model pinned to the closing moneyline) and compared with what happened:
  * 180s: predicted against actual counts; most-180s log loss for the model and for the books' no-vig close
  * checkouts: predicted against actual share of matches with a highest checkout over each line; 100+ counts
Caveat: the players' 180 rates (Darts Nightly) are season totals that include these matches, so the 180 test is
partly in sample; the checkout curve was fitted on the same statistics.  Writes reports/props_validation.md.

    python scripts/validate_props.py
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pandas as pd
from scipy.stats import nbinom

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import fit_180s as F1  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts import nightly as N  # noqa: E402
from darts.leg_model import LegParams, hold_break  # noqa: E402
from darts.props import STAGE_180, VISIT_FACTOR, leg_tilt, load_params, underdog_180  # noqa: E402

N_ = np.arange(61)


import json  # noqa: E402

LEG = LegParams(**json.load(open(ROOT / "reports" / "backtest_summary.json"))["leg_params"])


def main() -> None:
    pp = load_params()
    m = pd.read_csv(ROOT / "data" / "raw" / "sportradar" / "matches.csv")
    m = m[m.status == "closed"].dropna(subset=["home_scores_180s", "away_scores_180s", "home_checkouts"]).copy()
    m["d"] = pd.to_datetime(m.start.str[:10]); m["k1"] = m.home_name.map(full_key); m["k2"] = m.away_name.map(full_key)
    idx = {}
    for r in m.itertuples():
        idx.setdefault(frozenset((r.k1, r.k2)), []).append(r)
    rows = []
    for f in F1.build():
        # World Championship rows in the backtest table carry the day the table was built, not the match day
        tol = 12 if f["event"] == "wc" else 1
        c = [r for r in idx.get(frozenset((f["id1"], f["id2"])), []) if abs((r.d - pd.Timestamp(f["date"])).days) <= tol]
        if len(c) != 1:
            continue
        r = c[0]
        flip = r.k1 != f["id1"]
        x1, x2 = (r.away_scores_180s, r.home_scores_180s) if flip else (r.home_scores_180s, r.away_scores_180s)
        r1 = pp.rate180(f["a1"], f["id1"]) * STAGE_180 * underdog_180(f["p_pin"])
        r2 = pp.rate180(f["a2"], f["id2"]) * STAGE_180 * underdog_180(1 - f["p_pin"])
        h, k = hold_break(round(f["a1"] * 4) / 4, round(f["a2"] * 4) / 4, LEG)
        pl = 0.5 * (h + k)                                       # player 1's chance of a leg
        plain = (r1, r2)
        tilted = (r1 * leg_tilt(pl, N.leg_share(f["id1"])), r2 * leg_tilt(1 - pl, N.leg_share(f["id2"])))
        sd = 2.6
        size = float(np.clip(1.0 / (pp.b * sd) ** 2, 6.0, 200.0))
        v1, v2 = VISIT_FACTOR * f["v1"], VISIT_FACTOR * f["v2"]
        f1 = nbinom.pmf(N_[None, :], size, size / (size + r1 * v1[:, None])); f2 = nbinom.pmf(N_[None, :], size, size / (size + r2 * v2[:, None]))
        lt = np.concatenate([np.zeros((len(v1), 1)), np.cumsum(f2, axis=1)[:, :-1]], axis=1)
        p1 = float((f["P"][:, None] * f1 * lt).sum()); tie = float((f["P"][:, None] * f1 * f2).sum())
        q = np.array([p1, tie, 1 - p1 - tie])
        g1 = nbinom.pmf(N_[None, :], size, size / (size + tilted[0] * v1[:, None])); g2 = nbinom.pmf(N_[None, :], size, size / (size + tilted[1] * v2[:, None]))
        lt0 = np.concatenate([np.zeros((len(v1), 1)), np.cumsum(g2, axis=1)[:, :-1]], axis=1)
        q0 = np.array([float((f["P"][:, None] * g1 * lt0).sum()), float((f["P"][:, None] * g1 * g2).sum()), 0.0]); q0[2] = 1 - q0[0] - q0[1]
        out = 0 if x1 > x2 else (1 if x1 == x2 else 2)
        tot_pmf = sum(p * np.convolve(a, b) for p, a, b in zip(f["P"], f1, f2))
        line = float(np.argmin(np.abs(np.cumsum(tot_pmf) - 0.5))) + 0.5
        g = lambda x: 0.5 * (pp.checkout_above(x, f["a1"]) + pp.checkout_above(x, f["a2"]))
        hc = max(r.home_highest_checkout, r.away_highest_checkout)
        row = {"date": f["date"], "event": f["event"], "unit": f["unit"], "fav": max(f["p_pin"], 1 - f["p_pin"]),
               "x_fav": x1 if f["p_pin"] >= 0.5 else x2, "x_dog": x2 if f["p_pin"] >= 0.5 else x1, "x1": x1, "x2": x2, "e1": float((f["P"] * r1 * v1).sum()), "e2": float((f["P"] * r2 * v2).sum()), "p1fav": f["p_pin"] >= 0.5, "id1": f["id1"], "id2": f["id2"], "a1": f["a1"], "a2": f["a2"], "pr1": pp.prior180(f["a1"]), "pr2": pp.prior180(f["a2"]),
               "ll_model": -np.log(max(q[out], 1e-9)), "ll_plain": -np.log(max(q0[out], 1e-9)), "ll_book": -np.log(max(f["tgt"][out], 1e-9)), "line": line,
               "p_over": float(tot_pmf[int(line) + 1:].sum()), "over": float(x1 + x2 > line),
               "legs": r.home_checkouts + r.away_checkouts, "e_legs": float((f["P"] * f["L"]).sum()),
               "c100": r.home_checkouts_100s_plus + r.away_checkouts_100s_plus, "e_c100": float((f["P"] * f["L"]).sum()) * g(99.5)}
        for x in (100.5, 120.5, 140.5, 169.5):
            row[f"p_hc{x}"] = 1 - float((f["P"] * (1 - g(x)) ** f["L"]).sum()); row[f"hc{x}"] = float(hc > x)
        # Tails and each player's own line: is the spread of the 180 counts right, not only the middle?
        pm1, pm2 = (f["P"][:, None] * f1).sum(0), (f["P"][:, None] * f2).sum(0)
        fav_first = f["p_pin"] >= 0.5
        for tag, pmf, x in (("tot", tot_pmf, x1 + x2), ("fav", pm1 if fav_first else pm2, x1 if fav_first else x2),
                            ("dog", pm2 if fav_first else pm1, x2 if fav_first else x1)):
            c = np.cumsum(pmf)
            klo = max(int(np.searchsorted(c, 0.15, side="right")) - 1, 0)          # a low count the model gives about 10-15%
            khi = int(np.searchsorted(c, 0.85, side="left")) + 1                   # and a high one
            mid = float(np.argmin(np.abs(c - 0.5))) + 0.5
            row.update({f"p_lo_{tag}": float(c[klo]), f"lo_{tag}": float(x <= klo), f"p_hi_{tag}": float(1 - c[khi - 1]), f"hi_{tag}": float(x >= khi),
                        f"p_over_{tag}": float(pmf[int(mid) + 1:].sum()), f"over_{tag}": float(x > mid)})
        rows.append(row)
    t = pd.DataFrame(rows)
    t.to_csv(ROOT / "reports" / "props_validation_matches.csv", index=False)
    L = ["# Prop prices against real match statistics\n",
         f"{len(t)} matches with a closing moneyline, a most-180s close and Sportradar statistics, {t.date.min()} to {t.date.max()}. "
         "Each is priced as on the board from the closing moneyline. The 180 test is partly in sample (season rates include these "
         "matches) and the checkout curve was fitted on the same statistics, so read both as consistency checks.\n",
         "## 180s\n",
         f"- Legs: {t.legs.sum():.0f} played, {t.e_legs.sum():.0f} expected.",
         f"- 180s: {(t.x1 + t.x2).sum():.0f} thrown, {(t.e1 + t.e2).sum():.0f} expected (ratio {(t.x1 + t.x2).sum() / (t.e1 + t.e2).sum():.3f}).",
         f"- Total 180s at the model's own even-money line: over predicted {t.p_over.mean():.1%}, happened {t.over.mean():.1%}.",
         f"- Most 180s, log loss if a favourite's rate is raised for winning more legs than usual: {t.ll_plain.mean():.4f} (not used).",
         f"- Most 180s, log loss: model {t.ll_model.mean():.4f}, books' no-vig close {t.ll_book.mean():.4f} "
         f"(difference {t.ll_model.mean() - t.ll_book.mean():+.4f}, standard error {(t.ll_model - t.ll_book).std() / np.sqrt(len(t)):.4f}; lower is better).\n",
         "Spread of the counts, without the double-start Grand Prix. Low and high are counts the model gives roughly 10 to 15% each; "
         "the line is the model's own even-money line.\n",
         "| Count | low: predicted | happened | over the line: predicted | happened | high: predicted | happened |", "|---|---|---|---|---|---|---|",
         *[f"| {nm} | {u[f'p_lo_{k}'].mean():.1%} | {u[f'lo_{k}'].mean():.1%} | {u[f'p_over_{k}'].mean():.1%} | {u[f'over_{k}'].mean():.1%} | "
           f"{u[f'p_hi_{k}'].mean():.1%} | {u[f'hi_{k}'].mean():.1%} |"
           for u in [t[t.event != "grandprix"]] for k, nm in (("tot", "Match total"), ("fav", "Favourite"), ("dog", "Underdog"))],
         *[f"| Underdog, favourite at 80%+ ({len(u)} matches) | {u.p_lo_dog.mean():.1%} | {u.lo_dog.mean():.1%} | {u.p_over_dog.mean():.1%} | "
           f"{u.over_dog.mean():.1%} | {u.p_hi_dog.mean():.1%} | {u.hi_dog.mean():.1%} |" for u in [t[(t.event != "grandprix") & (t.fav >= 0.8)]]],
         *[f"| Favourite at 80%+ ({len(u)} matches) | {u.p_lo_fav.mean():.1%} | {u.lo_fav.mean():.1%} | {u.p_over_fav.mean():.1%} | "
           f"{u.over_fav.mean():.1%} | {u.p_hi_fav.mean():.1%} | {u.hi_fav.mean():.1%} |" for u in [t[(t.event != "grandprix") & (t.fav >= 0.8)]]],
         *[f"| Match total, favourite at 80%+ ({len(u)} matches) | {u.p_lo_tot.mean():.1%} | {u.lo_tot.mean():.1%} | {u.p_over_tot.mean():.1%} | "
           f"{u.over_tot.mean():.1%} | {u.p_hi_tot.mean():.1%} | {u.hi_tot.mean():.1%} |" for u in [t[(t.event != "grandprix") & (t.fav >= 0.8)]]],
         "",
         "## Checkouts\n",
         f"- 100+ checkouts: {t.c100.sum():.0f} hit, {t.e_c100.sum():.0f} expected.",
         "", "| Highest checkout over | predicted | happened |", "|---|---|---|"]
    for x in (100.5, 120.5, 140.5, 169.5):
        L.append(f"| {x:g} | {t[f'p_hc{x}'].mean():.1%} | {t[f'hc{x}'].mean():.1%} |")
    by = t.groupby("unit").apply(lambda d: pd.Series({"matches": len(d), "legs_played_over_expected": d.legs.sum() / d.e_legs.sum(), "ratio_180": (d.x1 + d.x2).sum() / (d.e1 + d.e2).sum(),
                                                       "per_leg_180_actual": (d.x1 + d.x2).sum() / d.legs.sum(), "per_leg_180_expected": (d.e1 + d.e2).sum() / d.e_legs.sum(),
                                                       "ll_model": d.ll_model.mean(), "ll_book": d.ll_book.mean()}), include_groups=False)
    L += ["", "By format (the sets matches here are the World Grand Prix, which is double-start and not modelled: far fewer 180s a leg):",
          "", by.round(3).to_markdown()]
    u = t[(t.event != "grandprix") & (t.fav >= 0.8)]
    L += ["", f"In the {len(u)} matches with an 80%+ favourite: the favourite threw {u.x_fav.sum():.0f} 180s against "
          f"{np.where(u.p1fav, u.e1, u.e2).sum():.0f} expected, the underdog {u.x_dog.sum():.0f} against {np.where(u.p1fav, u.e2, u.e1).sum():.0f}; "
          f"most-180s log loss there: model {u.ll_model.mean():.4f}, books {u.ll_book.mean():.4f}."]
    w = t[(t.event != "grandprix") & (t.fav >= 0.65) & (t.fav < 0.8)]
    L += [f"In the {len(w)} with a 65-80% favourite: favourite {w.x_fav.sum():.0f} against {np.where(w.p1fav, w.e1, w.e2).sum():.0f}, "
          f"underdog {w.x_dog.sum():.0f} against {np.where(w.p1fav, w.e2, w.e1).sum():.0f}; log loss model {w.ll_model.mean():.4f}, books {w.ll_book.mean():.4f}."]
    (ROOT / "reports" / "props_validation.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
