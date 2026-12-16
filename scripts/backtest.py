"""Walk-forward backtest: fit, predict every match out of sample, score it
against the closing line and the result, and write reports/backtest.md.

    python scripts/backtest.py [--test-from 2023-01-01] [--fit-max 1500]

Steps
 1. Leg model (k, cv): maximum likelihood of final scores given in-match
    averages, on matches before --test-from.
 2. Ratings (half-life, n0, m0): minimise squared error predicting each
    match's average from past averages, before --test-from.
 3. form_sd: spread of match averages around the pre-match rating.
 4. Predict P(p1 wins) for every match from --test-from on, using only
    earlier matches, and compare with the de-vigged OddsPortal close.
 5. Score-distribution check: with the moneyline pinned to the market, are
    total legs/sets and handicap outcomes calibrated? (validates the
    derivative pricer).
"""
from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts import kalshi as K  # noqa: E402
from darts.leg_model import LegParams, hold_break  # noqa: E402
from darts.markets import fit_to_market, handicap, total_over  # noqa: E402
from darts.markov import match_distribution  # noqa: E402
from darts.odds import devig_power, devig_proportional, logit  # noqa: E402
from darts.ratings import RatingParams, Ratings, win_prob  # noqa: E402

REP = ROOT / "reports"
TAG = ""


def fit_leg_params(train: pd.DataFrame, n_max: int, seed: int = 0) -> tuple[LegParams, pd.DataFrame]:
    t = train.dropna(subset=["p1_avg", "p2_avg"])
    t = t[t.score_consistent & (t.event != "grandprix")]
    if len(t) > n_max:
        t = t.sample(n_max, random_state=seed)
    fmts = [D.match_format(r) for r in t.itertuples()]
    grid = []
    for k, cv in itertools.product([-2.0, -1.0, 0.0, 1.0], [0.08, 0.11, 0.14, 0.17]):
        lp = LegParams(k=k, cv=cv)
        ll = 0.0
        for r, f in zip(t.itertuples(), fmts):
            h, b = hold_break(round(r.p1_avg * 4) / 4, round(r.p2_avg * 4) / 4, lp)
            p = match_distribution(h, b, f)["score"].get((int(r.p1_score), int(r.p2_score)), 1e-9)
            ll += np.log(max(p, 1e-9))
        grid.append({"k": k, "cv": cv, "loglik": ll, "n": len(t)})
    g = pd.DataFrame(grid).sort_values("loglik", ascending=False)
    best = g.iloc[0]
    return LegParams(k=float(best.k), cv=float(best.cv)), g


def event_offsets(train: pd.DataFrame) -> dict:
    """Mean average by event type minus the overall mean (training data only).

    Grand Prix is double-in and the World Championship is played on stage in
    sets, so raw averages are not comparable across events. Ratings are kept
    on a neutral scale and the event's offset is added back for prediction.
    """
    a = pd.concat([train[["event", "p1_avg"]].rename(columns={"p1_avg": "a"}),
                   train[["event", "p2_avg"]].rename(columns={"p2_avg": "a"})]).dropna()
    g = a.groupby("event").a.agg(["mean", "size"])
    overall = a.a.mean()
    # shrink small events towards zero
    return {e: float((r["mean"] - overall) * r["size"] / (r["size"] + 50)) for e, r in g.iterrows()}


def fit_score_likelihood(val: pd.DataFrame, n0: float, max_n: int = 1400, seed: int = 0):
    """Grid-search (k, cv, form_sd) on the pre-match likelihood of exact scores.

    Uses pre-match ratings only, so it fits exactly what the pricer is used
    for: the whole score distribution (winner, margin and length together).
    """
    v = val[val.score_consistent]
    if len(v) > max_n:
        v = v.sample(max_n, random_state=seed)
    fmts = [D.match_format(r) for r in v.itertuples()]
    rows = []
    for k, cv, fs in itertools.product([1.5], [0.12, 0.14, 0.16], [1.5, 2.0, 2.5, 3.0]):
        lp = LegParams(k=k, cv=cv)
        ll, lw = 0.0, 0.0
        for r, f in zip(v.itertuples(), fmts):
            if f is None:
                continue
            s1 = np.sqrt(fs ** 2 + 9.0 / (r.n1 + n0))
            s2 = np.sqrt(fs ** 2 + 9.0 / (r.n2 + n0))
            pw, dist = win_prob(r.mu1, r.mu2, s1, s2, f, lp, want_dist=True)
            ll += np.log(max(dist["score"].get((int(r.p1_score), int(r.p2_score)), 1e-9), 1e-9))
            pw = min(max(pw, 1e-6), 1 - 1e-6)
            lw += np.log(pw if r.y == 1 else 1 - pw)
        rows.append({"k": k, "cv": cv, "form_sd": fs, "score_loglik": ll, "winner_loglik": lw, "n": len(v)})
    g = pd.DataFrame(rows).sort_values("score_loglik", ascending=False)
    b = g.iloc[0]
    return LegParams(k=float(b.k), cv=float(b.cv)), float(b.form_sd), g


def walk_forward_mu(df: pd.DataFrame, rp: RatingParams, offsets: dict | None = None) -> pd.DataFrame:
    R = Ratings(rp)
    off = offsets or {}
    mu1, mu2, n1, n2 = [], [], [], []
    for date, grp in df.groupby("date", sort=True):
        for r in grp.itertuples():
            o = off.get(r.event, 0.0)
            m, n = R.rating(r.id1, date)
            mu1.append(m + o); n1.append(n)
            m, n = R.rating(r.id2, date)
            mu2.append(m + o); n2.append(n)
        for r in grp.itertuples():
            o = off.get(r.event, 0.0)
            R.add(r.id1, date, r.p1_avg - o)
            R.add(r.id2, date, r.p2_avg - o)
    out = df.sort_values("date", kind="stable").copy()
    out["mu1"], out["mu2"], out["n1"], out["n2"] = mu1, mu2, n1, n2
    return out


def tune_ratings(df: pd.DataFrame, cutoff, offsets: dict | None = None) -> tuple[RatingParams, pd.DataFrame]:
    rows = []
    for hl, n0, m0 in itertools.product([90, 180, 365, 730], [1.0, 3.0, 6.0], [84.0, 87.0, 90.0]):
        rp = RatingParams(half_life_days=hl, n0=n0, m0=m0)
        w = walk_forward_mu(df, rp, offsets)
        tr = w[(w.date < cutoff)]
        e = np.concatenate([(tr.p1_avg - tr.mu1).dropna(), (tr.p2_avg - tr.mu2).dropna()])
        rows.append({"half_life": hl, "n0": n0, "m0": m0, "rmse": float(np.sqrt(np.mean(e ** 2))),
                     "n": len(e)})
    g = pd.DataFrame(rows).sort_values("rmse")
    b = g.iloc[0]
    return RatingParams(half_life_days=float(b.half_life), n0=float(b.n0), m0=float(b.m0)), g


def score(y, p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    y = np.asarray(y, float)
    return {"n": int(len(y)), "logloss": float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))),
            "brier": float(np.mean((p - y) ** 2))}


def calib_table(y, p, bins=(0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0)):
    c = pd.cut(p, bins, include_lowest=True)
    t = pd.DataFrame({"y": y, "p": p, "bin": c}).groupby("bin", observed=True).agg(
        n=("y", "size"), predicted=("p", "mean"), actual=("y", "mean"))
    t["z"] = (t.actual - t.predicted) / np.sqrt(t.predicted * (1 - t.predicted) / t.n)
    return t.round(3)


def logistic_fit(X, y):
    """Plain IRLS logistic regression (no extra dependency). Returns coef, se."""
    X = np.column_stack([np.ones(len(X)), X])
    beta = np.zeros(X.shape[1])
    for _ in range(50):
        eta = X @ beta
        p = 1 / (1 + np.exp(-eta))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None])
        g = X.T @ (y - p)
        step = np.linalg.solve(H, g)
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    cov = np.linalg.inv(H)
    return beta, np.sqrt(np.diag(cov))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-from", default="2023-01-01")
    ap.add_argument("--fit-max", type=int, default=1500)
    ap.add_argument("--no-event-offsets", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--fit-mode", choices=["score", "averages"], default="score",
                    help="score: fit leg cv/k and form_sd jointly by the pre-match likelihood of "
                         "exact final scores (default); averages: leg model from in-match averages")
    a = ap.parse_args()
    cutoff = pd.Timestamp(a.test_from)
    REP.mkdir(exist_ok=True)
    global TAG
    TAG = a.tag

    w = D.load_wikipedia()
    w = w.dropna(subset=["p1_avg", "p2_avg"])
    o = D.load_oddsportal() if (D.RAW / "oddsportal_matches.csv").exists() else None
    if o is not None and len(o):
        w = D.join_odds(w, o)
    if (D.RAW / "kalshi" / "trades.csv").exists():
        w = K.join_to_wikipedia(w, K.load_matches())
    info = {"matches": len(w), "date_min": str(w.date.min().date()), "date_max": str(w.date.max().date()),
            "events": w.event.value_counts().to_dict(),
            "score_inconsistent": int((~w.score_consistent).sum())}

    train = w[w.date < cutoff]
    offsets = {} if a.no_event_offsets else event_offsets(train)
    info["event_offsets"] = offsets
    leg, leg_grid = fit_leg_params(train, a.fit_max) if a.fit_mode == "averages" else (LegParams(), pd.DataFrame())
    rp, rat_grid = tune_ratings(w, cutoff, offsets)

    wf = walk_forward_mu(w, rp, offsets)
    tr = wf[(wf.date < cutoff) & (wf.n1 >= 5) & (wf.n2 >= 5)]
    resid = np.concatenate([tr.p1_avg - tr.mu1, tr.p2_avg - tr.mu2])
    info["residual_sd_of_averages"] = float(np.std(resid))
    if a.fit_mode == "score":
        val = wf[(wf.date >= cutoff - pd.Timedelta(days=730)) & (wf.date < cutoff)]
        leg, rp.form_sd, jg = fit_score_likelihood(val, rp.n0)
        jg.to_csv(REP / "joint_fit_grid.csv", index=False)
        info["fit_mode"] = "score"
    # form_sd is chosen for prediction: best log loss on pre-cutoff matches.
    # (The raw residual sd overstates it: in-match averages are noisy and
    # partly driven by the result itself, which made the model underconfident.)
    val = wf[(wf.date >= cutoff - pd.Timedelta(days=730)) & (wf.date < cutoff) & wf.score_consistent]
    vf = [D.match_format(r) for r in val.itertuples()]
    fs_rows = []
    for fs in ([] if a.fit_mode == "score" else [2.0, 3.0, 4.0, 5.0]):
        ps, ys = [], []
        for r, f in zip(val.itertuples(), vf):
            if f is None:
                continue
            s1 = np.sqrt(fs ** 2 + 9.0 / (r.n1 + rp.n0))
            s2 = np.sqrt(fs ** 2 + 9.0 / (r.n2 + rp.n0))
            ps.append(win_prob(r.mu1, r.mu2, s1, s2, f, leg)); ys.append(r.y)
        fs_rows.append({"form_sd": fs, **score(ys, ps)})
    if fs_rows:
        fsg = pd.DataFrame(fs_rows).sort_values("logloss")
        fsg.to_csv(REP / "form_sd_grid.csv", index=False)
        rp.form_sd = float(fsg.iloc[0].form_sd)

    test = wf[wf.date >= cutoff].copy()
    test = test[test.score_consistent]
    fmts = [D.match_format(r) for r in test.itertuples()]
    test["fmt_ok"] = [f is not None for f in fmts]
    preds = []
    for r, f in zip(test.itertuples(), fmts):
        if f is None:
            preds.append(np.nan); continue
        s1 = np.sqrt(rp.form_sd ** 2 + 9.0 / (r.n1 + rp.n0))
        s2 = np.sqrt(rp.form_sd ** 2 + 9.0 / (r.n2 + rp.n0))
        preds.append(win_prob(r.mu1, r.mu2, s1, s2, f, leg))
    test["p_model"] = preds
    test = test.dropna(subset=["p_model"])

    has = test.dropna(subset=["close_o1", "close_o2"]).copy() if "close_o1" in test else test.iloc[0:0]
    if len(has):
        has["overround"] = 1 / has.close_o1 + 1 / has.close_o2 - 1
        has["p_close"] = [devig_power(x, y)[0] for x, y in zip(has.close_o1, has.close_o2)]
        has["p_close_prop"] = [devig_proportional(x, y)[0] for x, y in zip(has.close_o1, has.close_o2)]

    res = {"info": info, "leg_params": leg.__dict__, "rating_params": rp.__dict__}
    res["all_test"] = score(test.y, test.p_model)
    if len(has):
        res["with_odds"] = {
            "model": score(has.y, has.p_model),
            "close_power": score(has.y, has.p_close),
            "close_proportional": score(has.y, has.p_close_prop),
            "median_overround": float(has.overround.median()),
        }
        lm, lc = logit(has.p_model), logit(has.p_close)
        res["closing_line_fit"] = {
            "corr_logit": float(np.corrcoef(lm, lc)[0, 1]),
            "mae_prob": float(np.mean(np.abs(has.p_model - has.p_close))),
            "median_abs_prob": float(np.median(np.abs(has.p_model - has.p_close))),
        }
        b, se = logistic_fit(np.column_stack([lc, lm - lc]), has.y.values.astype(float))
        res["info_beyond_close"] = {"intercept": b[0], "b_close": b[1], "b_model_minus_close": b[2],
                                    "se": se.tolist()}
        # blends
        blends = {}
        for wt in [0.0, 0.1, 0.2, 0.3, 0.5]:
            pb = 1 / (1 + np.exp(-((1 - wt) * lc + wt * lm)))
            blends[str(wt)] = score(has.y, pb)
        res["blend_model_weight"] = blends

        # derivative check: pin the moneyline to the close, read score distribution
        rows = []
        for r in has.itertuples():
            f = D.match_format(r)
            s1 = np.sqrt(rp.form_sd ** 2 + 9.0 / (r.n1 + rp.n0))
            _, dist = fit_to_market(r.p_close, r.mu1, r.mu2, s1, f, leg)
            sc = dist["score"]
            tot = int(r.p1_score + r.p2_score)
            margin = int(r.p1_score - r.p2_score)
            exp_tot = sum((a + b) * p for (a, b), p in sc.items())
            # median total line and favourite -1.5 handicap
            fav_is_1 = r.p_close >= 0.5
            line = -1.5
            p_cover = handicap(sc, line) if fav_is_1 else handicap({(b, a): p for (a, b), p in sc.items()}, line)
            covered = (margin >= 2) if fav_is_1 else (-margin >= 2)
            p_cdf = sum(p for (a, b), p in sc.items() if a + b < tot) + 0.5 * sum(
                p for (a, b), p in sc.items() if a + b == tot)
            p_over_mid = total_over(sc, np.floor(exp_tot) + 0.5)
            rows.append({"unit": r.unit, "event": r.event, "exp_total": exp_tot, "total": tot,
                         "pit": p_cdf, "p_fav_cover_1_5": p_cover, "fav_covered_1_5": int(covered),
                         "line_mid": np.floor(exp_tot) + 0.5, "p_over_mid": p_over_mid,
                         "over_mid": int(tot > np.floor(exp_tot) + 0.5)})
        dv = pd.DataFrame(rows)
        dv.to_csv(REP / "derivative_check.csv", index=False)
        res["derivative_check"] = {
            "n": len(dv),
            "total_mean_pred": float(dv.exp_total.mean()), "total_mean_actual": float(dv.total.mean()),
            "pit_mean": float(dv.pit.mean()), "pit_sd": float(dv.pit.std()),
            "fav_-1.5_pred": float(dv.p_fav_cover_1_5.mean()), "fav_-1.5_actual": float(dv.fav_covered_1_5.mean()),
            "over_mid_pred": float(dv.p_over_mid.mean()), "over_mid_actual": float(dv.over_mid.mean()),
            "by_unit": dv.groupby("unit").agg(n=("total", "size"), pred_total=("exp_total", "mean"),
                                              act_total=("total", "mean"), pred_cover=("p_fav_cover_1_5", "mean"),
                                              act_cover=("fav_covered_1_5", "mean")).round(3).to_dict("index"),
        }
        has.to_csv(REP / "backtest_predictions.csv", index=False)
        calib_table(has.y.values, has.p_model.values).to_csv(REP / "calibration_model.csv")
        calib_table(has.y.values, has.p_close.values).to_csv(REP / "calibration_close.csv")
    if "k_close" in test:
        kk = test.dropna(subset=["k_close", "k_open"])
        kk = kk[(kk.k_suspect == 0) & (kk.k_pre_vol >= 50)]
        if len(kk) >= 20:
            lm, lc, lo = logit(kk.p_model), logit(kk.k_close), logit(kk.k_open)
            mb, mse_ = logistic_fit(np.column_stack([lc, lm - lc]), kk.y.values.astype(float))
            # does the model's gap to the opening price predict where the line goes?
            x, yv = lm - lo, lc - lo
            beta = float(np.polyfit(x, yv, 1)[0])
            res["kalshi"] = {
                "n": len(kk), "model": score(kk.y, kk.p_model), "kalshi_close": score(kk.y, kk.k_close),
                "kalshi_open": score(kk.y, kk.k_open),
                "corr_logit_model_close": float(np.corrcoef(lm, lc)[0, 1]),
                "mae_model_close": float(np.mean(np.abs(kk.p_model - kk.k_close))),
                "move_on_model_gap_slope": beta,
                "move_corr": float(np.corrcoef(x, yv)[0, 1]),
                "share_moves_toward_model": float(np.mean(np.sign(yv[np.abs(x) > 0.1]) == np.sign(x[np.abs(x) > 0.1]))),
                "n_moves_tested": int((np.abs(x) > 0.1).sum()),
                "info_beyond_close": {"b_close": mb[1], "b_model_minus_close": mb[2], "se": mse_.tolist()},
            }
            kk.to_csv(REP / "backtest_kalshi.csv", index=False)
    test.to_csv(REP / "backtest_all_predictions.csv", index=False)
    leg_grid.to_csv(REP / "leg_param_grid.csv", index=False)
    rat_grid.to_csv(REP / "rating_param_grid.csv", index=False)
    (REP / f"backtest_summary{TAG}.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
