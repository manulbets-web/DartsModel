"""Joint simulation of a match for combination specials ("to win and hit the first 180", "180 in every set"...).

Uses the same inputs as darts/props.py: the two pinned averages, form on the night (the same Gauss-Hermite
nodes the pricing integrates over), each player's 180s per visit, his checkout distribution and bullseye share.
Each simulated match is played leg by leg, so everything that depends on who wins how many legs moves together.

A special is a list of conditions, all of which must hold:
    ("win", w)  ("first180", w)  ("most180", w)  ("hc", w)   w = 0 for player 1, 1 for player 2
    ("n180", w, k)  ("n100", w, k)  ("bull", w, k)           player w has at least k
    ("every", w)                                             player w hits a 180 in every set played
    ("tot180", k)  ("tot100", k)                             match totals of at least k
Simplifications: who throws first in the match is 50/50; visits per leg do not depend on who wins the leg;
the first 180 of a leg goes to a player in proportion to his 180s in it; a tie for highest checkout counts half.
"""
from __future__ import annotations

import numpy as np

from . import nightly as N
from .leg_model import LegParams, expected_visits, hold_break
from .markov import Format
from .props import FIRST_LEG_180, LOSE_LEG, STAGE_180, VISIT_FACTOR, WIN_LEG, PropParams, underdog_180
from .ratings import _GH_W, _GH_X


def _checkout_cdf(pp: PropParams, avg: float, p170: float) -> np.ndarray:
    above = lambda x: pp.checkout_above(x, avg)
    surv = np.array([above(x + 0.5) for x in range(1, 171)])          # P(checkout > x), x = 1..170
    surv = np.minimum.accumulate(np.clip(surv, 0, 1)); surv[-1] = 0.0
    return 1 - surv                                                   # cdf at values 1..170


def simulate(a_mu: float, b_mu: float, sd: float, fmt: Format, leg: LegParams, pp: PropParams, id1: str, id2: str,
             n: int = 60_000, seed: int = 7, p_win: float = 0.5) -> dict:
    rng = np.random.default_rng(seed)
    nodes = [(i, j) for i in range(len(_GH_X)) for j in range(len(_GH_X))]
    w = np.array([_GH_W[i] * _GH_W[j] for i, j in nodes]); w = w / w.sum()
    pick = rng.choice(len(nodes), size=n, p=w)
    H, K, EA, EB, ZA, ZB = (np.zeros(len(nodes)) for _ in range(6))
    for q, (i, j) in enumerate(nodes):
        aa, ab = round((a_mu + sd * _GH_X[i]) * 4) / 4, round((b_mu + sd * _GH_X[j]) * 4) / 4
        H[q], K[q] = hold_break(aa, ab, leg)
        EA[q], EB[q] = (VISIT_FACTOR * v for v in expected_visits(aa, ab, leg))
        ZA[q], ZB[q] = sd * _GH_X[i], sd * _GH_X[j]
    h, k = H[pick], K[pick]
    # Within a match a leg's winner throws WIN_LEG of his average 180s in it and its loser LOSE_LEG; dividing by the
    # player's own mix of won and lost legs here keeps his match total where the sheet has it.
    pa = 0.5 * (h + k)
    ra = pp.rate180(a_mu, id1) * STAGE_180 * underdog_180(p_win) / (pa * WIN_LEG + (1 - pa) * LOSE_LEG)
    rb = pp.rate180(b_mu, id2) * STAGE_180 * underdog_180(1 - p_win) / ((1 - pa) * WIN_LEG + pa * LOSE_LEG)
    la_ = ra * np.exp(pp.b * ZA[pick]) * EA[pick]                     # 180s per leg, moving with form
    lb_ = rb * np.exp(pp.b * ZB[pick]) * EB[pick]
    sets = fmt.unit == "sets"
    need_sets, need_legs = (fmt.first_to, fmt.legs_per_set) if sets else (1, fmt.first_to)
    # first pass with league-level 170 rate to get expected legs won, then exact tail
    S = dict(sa=np.zeros(n, int), sb=np.zeros(n, int), ga=np.zeros(n, int), gb=np.zeros(n, int), LA=np.zeros(n, int), LB=np.zeros(n, int),
             n180a=np.zeros(n, int), n180b=np.zeros(n, int), first=np.full(n, -1), n100a=np.zeros(n, int), n100b=np.zeros(n, int),
             hca=np.zeros(n, int), hcb=np.zeros(n, int), bulla=np.zeros(n, int), bullb=np.zeros(n, int),
             everya=np.ones(n, bool), everyb=np.ones(n, bool), seta=np.zeros(n, int), setb=np.zeros(n, int),
             # first set and first leg, for the markets books hang on them
             s1a=np.zeros(n, int), s1b=np.zeros(n, int), fs180a=np.zeros(n, int), fs180b=np.zeros(n, int),
             fshca=np.zeros(n, int), fshcb=np.zeros(n, int), fl180=np.zeros(n, bool), flco=np.zeros(n, int),
             flwin=np.zeros(n, bool), everyany=np.ones(n, bool), first100=np.full(n, -1), flbull=np.zeros(n, bool),
             llbull=np.zeros(n, bool), llco=np.zeros(n, int), f4a=np.zeros(n, int), f4b=np.zeros(n, int))
    for t_ in (40, 80):                                               # checkouts of 40+ and 80+ in the current set, and the
        for w_ in "ab":                                               # fewest in any finished set
            S[f"c{t_}{w_}"] = np.zeros(n, int); S[f"m{t_}{w_}"] = np.full(n, 99)
        S[f"m{t_}t"] = np.full(n, 99)
    cdfa, cdfb = _checkout_cdf(pp, a_mu, 0.0), _checkout_cdf(pp, b_mu, 0.0)
    bull = []
    for key, cdf in ((id1, cdfa), (id2, cdfb)):
        pm = np.diff(np.concatenate([[0.0], cdf])); forced = pm[[160, 163, 166, 169]].sum()
        bull.append(max((pp.bull(key) - forced) / (1 - forced), 0.0))
    set_start = rng.random(n) < 0.5                                    # True: player 1 throws first
    a_throws = set_start.copy()
    active = np.ones(n, bool)
    for _ in range((2 * need_sets - 1) * (2 * need_legs - 1)):
        if not active.any():
            break
        a_wins = rng.random(n) < np.where(a_throws, h, k)
        fl = FIRST_LEG_180 if _ == 0 else 1.0                      # a leg's winner throws more 180s in it than its loser
        xa = rng.poisson(la_ * fl * np.where(a_wins, WIN_LEG, LOSE_LEG)); xb = rng.poisson(lb_ * fl * np.where(a_wins, LOSE_LEG, WIN_LEG))
        xa, xb = np.where(active, xa, 0), np.where(active, xb, 0)
        any180 = (xa + xb) > 0
        a_first = rng.random(n) < xa / np.maximum(xa + xb, 1)
        S["first"] = np.where((S["first"] < 0) & any180, np.where(a_first, 0, 1), S["first"])
        S["n180a"] += xa; S["n180b"] += xb; S["seta"] += xa; S["setb"] += xb
        in1 = active & ((S["sa"] + S["sb"]) == 0)
        S["fs180a"] += np.where(in1, xa, 0); S["fs180b"] += np.where(in1, xb, 0)
        u = rng.random(n)
        co = np.where(a_wins, np.searchsorted(cdfa, u), np.searchsorted(cdfb, u)) + 1
        co = np.minimum(co, 170)
        isb = np.isin(co, (161, 164, 167, 170)) | (rng.random(n) < np.where(a_wins, bull[0], bull[1]))
        wa, wb = active & a_wins, active & ~a_wins
        if _ == 0:
            S["fl180"], S["flco"], S["flwin"], S["flbull"] = any180.copy(), co.copy(), a_wins.copy(), isb.copy()
        if _ < 4:
            S["f4a"] += xa > 0; S["f4b"] += xb > 0
        S["llbull"], S["llco"] = np.where(active, isb, S["llbull"]), np.where(active, co, S["llco"])
        S["first100"] = np.where((S["first100"] < 0) & active & (co >= 100), np.where(a_wins, 0, 1), S["first100"])
        for t_ in (40, 80):
            S[f"c{t_}a"] += wa & (co >= t_); S[f"c{t_}b"] += wb & (co >= t_)
        S["s1a"] += in1 & a_wins; S["s1b"] += in1 & ~a_wins
        S["fshca"] = np.where(in1 & a_wins, np.maximum(S["fshca"], co), S["fshca"]); S["fshcb"] = np.where(in1 & ~a_wins, np.maximum(S["fshcb"], co), S["fshcb"])
        S["n100a"] += wa & (co >= 100); S["n100b"] += wb & (co >= 100)
        S["hca"] = np.where(wa, np.maximum(S["hca"], co), S["hca"]); S["hcb"] = np.where(wb, np.maximum(S["hcb"], co), S["hcb"])
        S["bulla"] += wa & isb; S["bullb"] += wb & isb
        S["ga"] += wa; S["gb"] += wb; S["LA"] += wa; S["LB"] += wb
        set_done = active & ((S["ga"] >= need_legs) | (S["gb"] >= need_legs))
        S["sa"] += set_done & (S["ga"] >= need_legs); S["sb"] += set_done & (S["gb"] >= need_legs)
        S["everya"] &= ~(set_done & (S["seta"] == 0)); S["everyb"] &= ~(set_done & (S["setb"] == 0))
        S["everyany"] &= ~(set_done & ((S["seta"] + S["setb"]) == 0))
        for t_ in (40, 80):
            ca, cb = S[f"c{t_}a"], S[f"c{t_}b"]
            S[f"m{t_}a"] = np.where(set_done, np.minimum(S[f"m{t_}a"], ca), S[f"m{t_}a"])
            S[f"m{t_}b"] = np.where(set_done, np.minimum(S[f"m{t_}b"], cb), S[f"m{t_}b"])
            S[f"m{t_}t"] = np.where(set_done, np.minimum(S[f"m{t_}t"], ca + cb), S[f"m{t_}t"])
        for kk in ("ga", "gb", "seta", "setb", "c40a", "c40b", "c80a", "c80b"):
            S[kk] = np.where(set_done, 0, S[kk])
        set_start = np.where(set_done, ~set_start, set_start)
        a_throws = np.where(set_done, set_start, ~a_throws)
        active &= ~((S["sa"] >= need_sets) | (S["sb"] >= need_sets))
    S["win"] = S["sa"] > S["sb"]
    S["n"] = n
    return S


def _mask(S: dict, conds: list) -> np.ndarray:
    """Weight of each simulated match under a list of conditions that must all hold."""
    ok = np.ones(S["n"], float)
    ab = lambda w, name: S[name + ("a" if w == 0 else "b")]
    for c in conds:
        t = c[0]
        if t == "win":
            ok *= S["win"] if c[1] == 0 else ~S["win"]
        elif t == "first180":                                 # -1: no 180 in the match
            ok *= S["first"] == c[1]
        elif t == "most180":
            ok *= ab(c[1], "n180") > ab(1 - c[1], "n180")
        elif t == "tie180":
            ok *= S["n180a"] == S["n180b"]
        elif t == "h180":                                     # 180s handicap: his 180s plus c[2] beat the other's
            ok *= ab(c[1], "n180") + c[2] > ab(1 - c[1], "n180")
        elif t == "hc":                                       # two-way: a tie pays half
            mine, other = ab(c[1], "hc"), ab(1 - c[1], "hc")
            ok *= (mine > other) + 0.5 * (mine == other)
        elif t == "hc3":                                      # three-way: a tie is its own outcome
            ok *= ab(c[1], "hc") > ab(1 - c[1], "hc")
        elif t == "hctie":
            ok *= S["hca"] == S["hcb"]
        elif t == "c170":
            ok *= ab(c[1], "hc") == 170
        elif t in ("n180", "n100", "bull"):
            ok *= ab(c[1], t) >= c[2]
        elif t == "every":
            ok *= ab(c[1], "every")
        elif t == "everyany":
            ok *= S["everyany"]
        elif t == "tot180":
            ok *= (S["n180a"] + S["n180b"]) >= c[1]
        elif t == "tot100":
            ok *= (S["n100a"] + S["n100b"]) >= c[1]
        elif t == "totbull":
            ok *= (S["bulla"] + S["bullb"]) >= c[1]
        elif t == "most100":
            ok *= ab(c[1], "n100") > ab(1 - c[1], "n100")
        elif t == "tie100":
            ok *= S["n100a"] == S["n100b"]
        elif t == "first100":
            ok *= S["first100"] == c[1]
        elif t == "margin":                                   # wins by c[2] sets or more (negative: loses by no more)
            ok *= (ab(c[1], "s") - ab(1 - c[1], "s")) >= c[2]
        elif t == "totsets":
            ok *= (S["sa"] + S["sb"]) >= c[1]
        elif t == "s1win":
            ok *= ab(c[1], "s1") > ab(1 - c[1], "s1")
        elif t == "s1legs":
            ok *= (S["s1a"] + S["s1b"]) == c[1]
        elif t == "s1legs_min":
            ok *= (S["s1a"] + S["s1b"]) >= c[1]
        elif t == "s1margin":
            ok *= ab(c[1], "s1") + c[2] > ab(1 - c[1], "s1")
        elif t == "s1most180":
            ok *= ab(c[1], "fs180") > ab(1 - c[1], "fs180")
        elif t == "s1tie180":
            ok *= S["fs180a"] == S["fs180b"]
        elif t == "s1tot180":
            ok *= (S["fs180a"] + S["fs180b"]) >= c[1]
        elif t == "s1hc":
            ok *= ab(c[1], "fshc") > ab(1 - c[1], "fshc")
        elif t == "s1hctie":
            ok *= S["fshca"] == S["fshcb"]
        elif t == "flbull":
            ok *= S["flbull"]
        elif t == "llbull":
            ok *= S["llbull"]
        elif t == "llco":
            ok *= S["llco"] >= c[1]
        elif t == "setco":                                    # c[3]+ checkouts of c[2]+ in every set; player 2 = both together
            ok *= S[f"m{c[2]}{'abt'[c[1]]}"] >= c[3]
        elif t == "f4":
            ok *= ab(c[1], "f4") == 4
        elif t == "none_of":                                  # none of several outcomes that cannot happen together
            ok *= 1 - sum(_mask(S, [tuple(x) for x in alt]) for alt in c[1])
        elif t == "given":
            pass
        else:
            raise ValueError(t)
    return ok


def prob(S: dict, conds: list) -> float:
    """Chance that every condition holds. ("given", [...]) makes it conditional: a bet that is void otherwise."""
    conds = [tuple(c) for c in conds]
    given = [x for c in conds if c[0] == "given" for x in c[1]]
    if given:
        g = _mask(S, [tuple(x) for x in given])
        return float((_mask(S, conds) * g).mean() / g.mean())
    return float(_mask(S, conds).mean())
