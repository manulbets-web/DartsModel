"""From three-dart averages to leg-win probabilities (on and against the throw).

Structural model
----------------
A player who averages `avg` needs, on average, about 3*501/avg darts to score
501. Finishing costs extra darts at the double and the match average is
flattered by legs a player loses (no doubles thrown), so the expected darts to
finish a leg are

    m(avg) = 3 * 501 / avg + k        (k = finishing penalty, in darts)

Darts-to-finish D is Gamma distributed with mean m and coefficient of
variation `cv`; the number of visits is V = ceil(D / 3). Legs are races:

    P(A wins | A throws first)  = P(V_A <= V_B)
    P(A wins | B throws first)  = P(V_A <  V_B)

This gives the throw advantage for free, and makes it grow with standard
(stronger players finish in fewer visits, so going first matters more), which
a plain Elo-with-throw-bonus model has to assume.

`k` and `cv` are fitted by maximum likelihood on match scores given in-match
averages (see `fit_leg_params`). Pre-match prediction then integrates over
each player's form on the day (`form_sd`, see darts/ratings.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import stats

MAX_VISITS = 40


@dataclass(frozen=True)
class LegParams:
    k: float = 1.5      # finishing penalty, darts
    cv: float = 0.22    # coefficient of variation of darts-to-finish


@lru_cache(maxsize=100_000)
def visits_pmf(avg: float, k: float, cv: float) -> np.ndarray:
    avg = max(float(avg), 40.0)
    m = 3 * 501 / avg + k
    shape = 1 / cv ** 2
    scale = m / shape
    edges = 3 * np.arange(0, MAX_VISITS + 1)   # V=v  <=>  D in (3(v-1), 3v]
    cdf = stats.gamma.cdf(edges, a=shape, scale=scale)
    pmf = np.diff(cdf)
    pmf[-1] += 1 - cdf[-1]
    pmf = np.clip(pmf, 0, None)
    return pmf / pmf.sum()                  # index i -> V = i+1 visits


def hold_break(avg_a: float, avg_b: float, p: LegParams = LegParams()) -> tuple[float, float]:
    """(P(A wins leg | A throws first), P(A wins leg | B throws first))."""
    fa = visits_pmf(round(avg_a, 2), p.k, p.cv)
    fb = visits_pmf(round(avg_b, 2), p.k, p.cv)
    sb_ge = np.cumsum(fb[::-1])[::-1]          # P(V_B >= v)
    sb_gt = np.append(sb_ge[1:], 0.0)          # P(V_B >  v)
    hold = float(np.dot(fa, sb_ge))
    brk = float(np.dot(fa, sb_gt))
    return hold, brk


def expected_visits(avg_a: float, avg_b: float, p: LegParams = LegParams()) -> tuple[float, float]:
    """Expected visits each player throws per leg (averaged over who starts)."""
    fa = visits_pmf(round(avg_a, 2), p.k, p.cv)
    fb = visits_pmf(round(avg_b, 2), p.k, p.cv)
    v = np.arange(1, MAX_VISITS + 1)
    # leg ends at the first finisher; A first: A finishes at visit va if va<=vb,
    # else B finishes at vb (A threw vb visits). B first: symmetric.
    VA, VB = np.meshgrid(v, v, indexing="ij")
    P = np.outer(fa, fb)
    # A throws first
    a_vis_1 = np.where(VA <= VB, VA, VB)
    b_vis_1 = np.where(VA <= VB, VA - 1, VB)
    # B throws first
    a_vis_2 = np.where(VB <= VA, VB - 1, VA)
    b_vis_2 = np.where(VB <= VA, VB, VA)
    ea = 0.5 * ((P * a_vis_1).sum() + (P * a_vis_2).sum())
    eb = 0.5 * ((P * b_vis_1).sum() + (P * b_vis_2).sum())
    return float(ea), float(eb)
