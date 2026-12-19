"""Fit the 180 model to the books' closing most-180s prices (bet365, DraftKings, FanDuel).

No free source gives 180 counts per match, so the books' own three-way "most 180s" prices are
used as the data.  Each player's 180s in a match ~ NegBin(mean = rate x visits thrown, size);
    rate = a * exp(b * (rating - 100) + u_player)
The match length and visits come from the leg model pinned to the closing moneyline, as on the
board.  a, b and size are fitted first (u = 0), then one u per player with at least MIN_MATCHES
priced matches, shrunk towards 0 (a normal prior with sd PRIOR_SD), by cross-entropy against the
median de-vigged book price of (player 1 most, tie, player 2 most).

What this can and cannot tell: most-180s prices pin down the two players' RELATIVE rates well and
the overall level only through the tie price, so `a` is weakly identified; scripts/fit_props.py
checks the level against tournament totals from Wikipedia where those exist.

    python scripts/fit_180s.py   -> reports/props_180.json, reports/props_180.md
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import nbinom

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts import data as D  # noqa: E402
from darts.leg_model import LegParams, expected_visits  # noqa: E402
from darts.markets import fit_to_market  # noqa: E402
from darts.odds import inv_logit, logit  # noqa: E402
from darts.ratings import RatingParams  # noqa: E402
from derivatives_vs_books import MARKET_WEIGHT, OP, REP, join_fixtures, load_markets, two_way  # noqa: E402

MIN_MATCHES, PRIOR_SD, MAX_N = 4, 0.25, 60
N = np.arange(MAX_N + 1)


def build() -> list[dict]:
    s = json.load(open(REP / "backtest_summary.json"))
    leg = LegParams(**s["leg_params"])
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    wt = pd.read_csv(REP / "backtest_all_predictions.csv", parse_dates=["date"])
    odds = pd.read_csv(OP / "odds_compact.csv").merge(load_markets(), on=["marketId", "outcomeId"], how="left")
    odds = odds.merge(join_fixtures(wt), on="fixtureId", how="inner")
    ml = odds[odds.marketId == 191].copy()
    ml["p"] = two_way(ml, "close_price")
    parent = ml[ml.side_idx == 0].dropna(subset=["p"]).groupby("fixtureId").p.median()
    m = odds[(odds.marketId == 193) & odds.close_price.notna()].copy()
    q = 1 / m.close_price
    tot = q.groupby([m.fixtureId, m.book]).transform("sum")
    cnt = q.groupby([m.fixtureId, m.book]).transform("size")
    m["p"] = (q / tot).where((cnt == 3) & (tot > 1.0) & (tot < 1.25))
    m = m.dropna(subset=["p"])
    out = []
    for fid, g in m.groupby("fixtureId"):
        if fid not in parent.index:
            continue
        w = wt.loc[g.widx.iloc[0]]
        fmt = D.match_format(w)
        if fmt is None or pd.isna(w.get("mu1")):
            continue
        flip = bool(g.flip.iloc[0])
        tgt = g.groupby("side_idx").p.median().reindex([0, 1, 2])
        if tgt.isna().any():
            continue
        tgt = (tgt / tgt.sum()).values
        if flip:
            tgt = tgt[::-1]                                   # to Wikipedia's player 1
        p_mkt = parent[fid] if not flip else 1 - parent[fid]
        p_pin = float(inv_logit(MARKET_WEIGHT * logit(p_mkt) + (1 - MARKET_WEIGHT) * logit(w.p_model)))
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (w.n1 + w.n2) + rp.n0))
        shift, dist = fit_to_market(p_pin, w.mu1, w.mu2, sd, fmt, leg)
        mid, gap = 0.5 * (w.mu1 + w.mu2), (w.mu1 - w.mu2) + shift
        a1, a2 = mid + gap / 2, mid - gap / 2
        e1, e2 = expected_visits(a1, a2, leg)
        by: dict = {}
        for (la, lb), p in dist["legs"].items():
            by[la + lb] = by.get(la + lb, 0.0) + p
        L = np.array(sorted(by)); P = np.array([by[k] for k in L])
        out.append({"fid": fid, "id1": w.id1, "id2": w.id2, "a1": a1, "a2": a2, "v1": e1 * L, "v2": e2 * L, "L": L, "P": P, "p_pin": p_pin,
                    "tgt": tgt, "date": str(w.date)[:10], "event": w.event, "unit": fmt.unit, "books": g.book.nunique()})
    return out


def most(f: dict, r1: float, r2: float, size: float) -> np.ndarray:
    m1, m2 = r1 * f["v1"][:, None], r2 * f["v2"][:, None]
    f1 = nbinom.pmf(N[None, :], size, size / (size + m1))
    f2 = nbinom.pmf(N[None, :], size, size / (size + m2))
    c2 = np.cumsum(f2, axis=1)
    lt = np.concatenate([np.zeros((len(m1), 1)), c2[:, :-1]], axis=1)       # P(X2 < n)
    p1 = (f["P"][:, None] * f1 * lt).sum()
    tie = (f["P"][:, None] * f1 * f2).sum()
    return np.array([p1, tie, max(1 - p1 - tie, 1e-9)])


def loss_one(f, a, b, size, u1=0.0, u2=0.0) -> float:
    q = most(f, a * np.exp(b * (f["a1"] - 100) + u1), a * np.exp(b * (f["a2"] - 100) + u2), size)
    return float(-(f["tgt"] * np.log(np.clip(q, 1e-9, 1))).sum())


def fit(F: list[dict], quiet: bool = False) -> tuple[float, float, float, dict, dict]:
    def obj(x):
        a, b, size = np.exp(x[0]), x[1], np.exp(x[2])
        return np.mean([loss_one(f, a, b, size) for f in F])
    x0 = np.array([np.log(0.07), 0.065, np.log(12.0)])
    r = minimize(obj, x0, method="Nelder-Mead", options={"xatol": 0.01, "fatol": 1e-6, "maxfev": 220})
    a, b, size = float(np.exp(r.x[0])), float(r.x[1]), float(np.exp(r.x[2]))
    by_player: dict = {}
    for i, f in enumerate(F):
        by_player.setdefault(f["id1"], []).append((i, 1))
        by_player.setdefault(f["id2"], []).append((i, 2))
    players = [p for p, v in by_player.items() if len(v) >= MIN_MATCHES]
    u = {p: 0.0 for p in players}
    for sweep in range(4):
        step = 0.0
        for p in players:
            def g(x):
                t = 0.0
                for i, side in by_player[p]:
                    f = F[i]
                    o = u.get(f["id2"] if side == 1 else f["id1"], 0.0)
                    t += loss_one(f, a, b, size, x if side == 1 else o, o if side == 1 else x)
                return t + 0.5 * (x / PRIOR_SD) ** 2 / 50          # prior worth 1/50 of a match per unit
            new = float(minimize_scalar(g, bounds=(-1.0, 1.0), method="bounded", options={"xatol": 0.01}).x)
            step = max(step, abs(new - u[p])); u[p] = new
        if not quiet:
            print(f"sweep {sweep}: largest change {step:.3f}", flush=True)
        if step < 0.02:
            break
    return a, b, size, u, by_player


def gap(F, a, b, size, u) -> float:
    """Mean absolute gap to the books' no-vig three-way price, in points."""
    return 100 * float(np.mean([np.abs(most(f, a * np.exp(b * (f["a1"] - 100) + u.get(f["id1"], 0.0)),
                                             a * np.exp(b * (f["a2"] - 100) + u.get(f["id2"], 0.0)), size) - f["tgt"]).mean() for f in F]))


def main() -> None:
    F = sorted(build(), key=lambda f: f["date"])
    print(len(F), "matches with a three-way most-180s close", flush=True)
    # held-out check: fit on the first 70% of matches by date, score the rest
    cut = int(0.7 * len(F))
    ta, tb, ts, tu, _ = fit(F[:cut], quiet=True)
    hold = {"train": cut, "test": len(F) - cut, "from": F[cut]["date"],
            "placeholder": gap(F[cut:], 0.07, 0.065, 12.0, {}), "fitted_global": gap(F[cut:], ta, tb, ts, {}),
            "with_player_effects": gap(F[cut:], ta, tb, ts, tu)}
    print("held out:", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in hold.items()}, flush=True)
    a, b, size, u, by_player = fit(F)
    players = list(u)
    g0, g1, g2 = gap(F, 0.07, 0.065, 12.0, {}), gap(F, a, b, size, {}), gap(F, a, b, size, u)
    names = {}
    wt = pd.read_csv(REP / "backtest_all_predictions.csv", usecols=["id1", "id2", "p1", "p2"])
    for r_ in wt.itertuples():
        names[r_.id1] = r_.p1; names[r_.id2] = r_.p2
    out = {"a": a, "b": b, "size": size, "prior_sd": PRIOR_SD, "matches": len(F), "span": [F[0]["date"], F[-1]["date"]],
           "mean_abs_gap_points": {"placeholder": g0, "fitted_global": g1, "with_player_effects": g2}, "held_out": hold,
           "player_effect": {p: round(v, 3) for p, v in sorted(u.items(), key=lambda kv: -kv[1])},
           "player_matches": {p: len(by_player[p]) for p in players}, "player_name": {p: names.get(p, p) for p in players}}
    old = REP / "props_180.json"
    if old.exists():
        prev = json.load(open(old))
        for k in ("level_check", "level_scale"):
            if k in prev:
                out[k] = prev[k]
    old.write_text(json.dumps(out, indent=1))
    top = sorted(u.items(), key=lambda kv: -kv[1])
    md = ["# 180 model fitted to the books' most-180s prices", "",
          f"{len(F)} matches, {out['span'][0]} to {out['span'][1]}. rate per visit = {a:.4f} x exp({b:.4f} x (rating - 100) + player effect); NegBin size {size:.1f}.", "",
          f"Mean absolute gap to the books' no-vig price, all matches (in sample): placeholder {g0:.1f} points, fitted {g1:.1f}, with player effects {g2:.1f}.", "",
          f"Held out (fitted on the first {cut} matches, scored on the {len(F) - cut} from {hold['from']}): placeholder {hold['placeholder']:.1f}, fitted {hold['fitted_global']:.1f}, with player effects {hold['with_player_effects']:.1f}.", "",
          "The level `a` is weakly identified from these prices (only the tie price carries it); scripts/fit_props.py rescales it to 180s per leg at this World Championship.", "",
          "| most 180s for their average | effect | matches | | fewest 180s for their average | effect | matches |", "|---|---|---|---|---|---|---|"]
    for (p, v), (p2, v2) in zip(top[:12], top[::-1][:12]):
        md.append(f"| {names.get(p, p)} | {v:+.2f} | {len(by_player[p])} | | {names.get(p2, p2)} | {v2:+.2f} | {len(by_player[p2])} |")
    (REP / "props_180.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
