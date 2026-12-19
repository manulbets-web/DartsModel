"""Sportradar dart-by-dart timelines -> one row per dart and one row per leg.

Timeline events used: `first_throw` (who throws first in the match), `dart` (segment, multiplier; the bull is
50 x 1, the outer bull 25 x 1), `period_score` (a leg won) and `leg_score_change` (a set won).
"""
from __future__ import annotations

import pandas as pd

DART_COLS = ["set", "leg", "who", "seg", "mult", "co", "bust", "first"]


def parse(j: dict) -> pd.DataFrame:
    """One row per dart: set and leg numbers (from 1; leg counts through the whole match), who ('h'/'a'),
    segment, multiplier, checkout attempt, bust, and who threw first in the match."""
    rows, st, lg, first = [], 1, 1, ""
    for e in j.get("timeline", []):
        t = e.get("type")
        if t == "first_throw":
            first = (e.get("competitor") or "")[:1]
        elif t == "dart":
            rows.append((st, lg, (e.get("competitor") or "")[:1], e.get("dart_score"), e.get("dart_score_multiplier"),
                         int(bool(e.get("is_checkout_attempt"))), int(bool(e.get("is_bust"))), first))
        elif t == "period_score":
            lg += 1
        elif t == "leg_score_change":
            st += 1
    d = pd.DataFrame(rows, columns=DART_COLS)
    return fix_legs_format(d)


def fix_legs_format(d: pd.DataFrame) -> pd.DataFrame:
    """In a legs-format match each leg arrives as a `leg_score_change`, so the set counter did the counting."""
    if len(d) and d.leg.nunique() == 1 and d.set.nunique() > 1:
        d = d.assign(leg=d.set, set=1)
    return d


def legs(d: pd.DataFrame) -> pd.DataFrame:
    """One row per completed leg of one match: who threw first, who won, darts and 180s for each player,
    the checkout value and whether it finished on the bull, and the first dart of the leg."""
    out = []
    d = d.assign(pts=d.seg * d.mult, visit=(d.groupby(["leg", "who"]).cumcount() // 3))
    n_legs = d.leg.max()
    for lg, g in d.groupby("leg", sort=True):
        last = g.iloc[-1]
        finished = last.mult == 2 or (last.seg == 50 and last.mult == 1)
        if not finished and lg == n_legs:
            continue                                            # trailing darts of an unfinished leg
        w = last.who
        v = g.groupby(["who", "visit"]).agg(pts=("pts", "sum"), bust=("bust", "max")).reset_index()
        v180 = v[(v.pts == 180)].groupby("who").size()
        wv = g[g.who == w]
        lastv = wv[wv.visit == wv.visit.max()]
        # darts in the leg's order that scored a 180, to find who hit the first one
        first180 = ""
        if len(v180):
            cs = g.assign(run=g.groupby(["who", "visit"]).pts.transform("sum"))
            first180 = cs[cs.run == 180].iloc[0].who
        out.append({"set": int(g.set.iloc[0]), "leg": int(lg), "starts": g.who.iloc[0], "winner": w,
                    "darts_h": int((g.who == "h").sum()), "darts_a": int((g.who == "a").sum()),
                    "n180_h": int(v180.get("h", 0)), "n180_a": int(v180.get("a", 0)), "first180": first180,
                    "checkout": int(lastv.pts.sum()), "bull_finish": int(last.seg == 50),
                    "first_seg": int(g.seg.iloc[0]), "first_mult": int(g.mult.iloc[0]), "finished": int(finished)})
    return pd.DataFrame(out)
