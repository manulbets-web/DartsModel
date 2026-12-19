"""Rates that need dart-by-dart data (Sportradar timelines, data/raw/sportradar/darts/*.csv.gz).

Builds data/derived/sr_legs.csv (one row per leg) and reports/props_darts.json:
  first_dart     share of legs opened with a treble 20, single 20, anything else; per player, shrunk to the field
  bull_finish    share of legs won on the bullseye; per player, shrunk
  checkout_pmf   share of leg-winning checkouts at each value 2..170 (televised matches)
  leg180         180s per leg for the player who throws first and second, and for the leg's winner and loser
  first180       how often the match's first 180 goes to the player who threw first in the match
Also prints checks of the simulator's simplifications.

    python scripts/fit_darts.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts.names import full_key  # noqa: E402
from darts.timeline import fix_legs_format, legs  # noqa: E402

SR = ROOT / "data" / "raw" / "sportradar"
PRIOR_LEGS = 60.0


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    m = pd.read_csv(SR / "matches.csv").set_index("id")
    L, first = [], []
    for f in sorted((SR / "darts").glob("*.csv.gz")):
        mid = f.name.replace(".csv.gz", "").replace("sr_sport_event_", "sr:sport_event:")
        if mid not in m.index:
            continue
        d = pd.read_csv(f)
        if not len(d):
            continue                                            # older matches come back with no dart events
        d = fix_legs_format(d)
        r = m.loc[mid]
        g = legs(d)
        if len(g) != (r.home_checkouts + r.away_checkouts):
            continue                                            # timeline and summary disagree: leave the match out
        key = {"h": full_key(r.home_name), "a": full_key(r.away_name)}
        g.insert(0, "match", mid); g["start"] = r.start; g["competition"] = r.competition
        g["match_first"] = d["first"].iloc[0] if isinstance(d["first"].iloc[0], str) else g.starts.iloc[0]
        g["k_h"], g["k_a"] = key["h"], key["a"]
        L.append(g)
        # each player's first dart of each leg
        fd = d.groupby(["leg", "who"]).head(1)
        first.append(pd.DataFrame({"match": mid, "leg": fd.leg.values, "key": fd.who.map(key).values, "seg": fd.seg.values, "mult": fd.mult.values}))
    return pd.concat(L, ignore_index=True), pd.concat(first, ignore_index=True)


def shrink(hit: pd.Series, n: pd.Series, league: float, k: float) -> dict:
    return {i: round(float((hit[i] + k * league) / (n[i] + k)), 4) for i in n.index if n[i] >= 20}


def main() -> None:
    L, F = build()
    (ROOT / "data" / "derived").mkdir(parents=True, exist_ok=True)
    L.to_csv(ROOT / "data" / "derived" / "sr_legs.csv", index=False)
    nm = L.match.nunique()
    out = {"matches": int(nm), "legs": int(len(L))}
    # --- first dart of a leg
    F["kind"] = np.where((F.seg == 20) & (F.mult == 3), "t20", np.where((F.seg == 20) & (F.mult == 1), "s20", "other"))
    lg = F.kind.value_counts(normalize=True)
    g = F.groupby("key").kind.value_counts().unstack(fill_value=0)
    n = g.sum(axis=1)
    out["first_dart"] = {"league": {k: round(float(lg.get(k, 0)), 4) for k in ("s20", "t20", "other")}, "n": int(len(F)),
                         "t20": shrink(g.get("t20", n * 0), n, float(lg.get("t20", 0)), 80.0),
                         "s20": shrink(g.get("s20", n * 0), n, float(lg.get("s20", 0)), 80.0)}
    mf = L.sort_values(["match", "leg"]).groupby("match").head(1)
    out["first_dart"]["match_first_dart"] = {"t20": round(float(((mf.first_seg == 20) & (mf.first_mult == 3)).mean()), 4),
                                             "s20": round(float(((mf.first_seg == 20) & (mf.first_mult == 1)).mean()), 4), "matches": int(len(mf))}
    # --- bullseye finishes
    L["wkey"] = np.where(L.winner == "h", L.k_h, L.k_a)
    b = L.groupby("wkey").bull_finish.agg(["sum", "count"])
    league_b = float(L.bull_finish.mean())
    out["bull_finish"] = {"league": round(league_b, 4), "player": shrink(b["sum"], b["count"], league_b, PRIOR_LEGS)}
    # --- checkout values
    pmf = np.bincount(L.checkout.clip(0, 170), minlength=171).astype(float)
    out["checkout_pmf"] = [round(float(v), 6) for v in pmf / pmf.sum()]
    fl = L.sort_values(["match", "leg"]).groupby("match").head(1)
    out["first_leg"] = {"checkout_over_40.5": round(float((fl.checkout > 40.5).mean()), 4), "any_180": round(float(((fl.n180_h + fl.n180_a) > 0).mean()), 4),
                        "all_legs_checkout_over_40.5": round(float((L.checkout > 40.5).mean()), 4), "all_legs_any_180": round(float(((L.n180_h + L.n180_a) > 0).mean()), 4)}
    # --- 180s by role in the leg
    st = np.where(L.starts == "h", L.n180_h, L.n180_a); nd = np.where(L.starts == "h", L.n180_a, L.n180_h)
    wn = np.where(L.winner == "h", L.n180_h, L.n180_a); ls = np.where(L.winner == "h", L.n180_a, L.n180_h)
    dw = np.where(L.winner == "h", L.darts_h, L.darts_a); dl = np.where(L.winner == "h", L.darts_a, L.darts_h)
    out["leg180"] = {"thrower_first": round(float(st.mean()), 4), "thrower_second": round(float(nd.mean()), 4),
                     "winner": round(float(wn.mean()), 4), "loser": round(float(ls.mean()), 4),
                     "visits_winner": round(float(np.ceil(dw / 3).mean()), 3), "visits_loser": round(float(np.ceil(dl / 3).mean()), 3),
                     "hold": round(float((L.starts == L.winner).mean()), 4)}
    # --- first 180 of the match
    f180 = L[L.first180 != ""].sort_values(["match", "leg"]).groupby("match").head(1)
    out["first180"] = {"matches_with_a_180": round(float(len(f180) / nm), 4), "to_match_first_thrower": round(float((f180.first180 == f180.match_first).mean()), 4),
                       "to_leg_first_thrower": round(float((f180.first180 == f180.starts).mean()), 4)}
    out["nine_darters"] = int(((dw == 9)).sum())
    (ROOT / "reports" / "props_darts.json").write_text(json.dumps(out, indent=1))
    show = {k: v for k, v in out.items() if k != "checkout_pmf"}
    for k in ("first_dart", "bull_finish"):
        show[k] = {kk: (vv if not isinstance(vv, dict) or kk in ("league", "match_first_dart") else f"{len(vv)} players") for kk, vv in out[k].items()}
    print(json.dumps(show, indent=1))
    c = np.cumsum(pmf[::-1])[::-1] / pmf.sum()
    print("P(checkout above x):", {x: round(float(c[int(x) + 1]), 4) for x in (40.5, 60.5, 99.5, 120.5, 140.5, 169.5)})


if __name__ == "__main__":
    main()
