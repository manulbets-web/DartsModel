"""Price every derivative market from one match distribution.

Market hierarchy (parent -> child), all priced from the same leg model:

  0  Tournament outright           <- simulate the bracket with match probs
  1  Match winner (moneyline)      <- P(A wins match)
  2  Set/leg handicap, total sets/legs, correct score
                                   <- full score distribution
  3  Legs-level props: total legs in a sets match, first leg / first set
  4  Scoring props: total 180s, player 180s, most 180s (3-way, tie)
                                   <- visits thrown x per-visit 180 rate
  5  Checkout props: highest checkout, 170 finish, nine-darter
                                   <- not modelled yet (needs checkout data)

`fit_to_market` re-centres the model so its moneyline equals a target price
(the de-vigged market or a model/market blend) and then reads the children off
that same distribution, so all children are coherent with the parent.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq
from scipy.stats import nbinom

from .leg_model import LegParams, expected_visits
from .markov import Format
from .ratings import win_prob


def moneyline(score: dict) -> float:
    return sum(p for (a, b), p in score.items() if a > b)


def handicap(score: dict, line: float) -> float:
    """P(A covers A's handicap `line`), e.g. line=-1.5 => A wins by 2+."""
    return sum(p for (a, b), p in score.items() if (a - b) + line > 0)


def total_over(score: dict, line: float) -> float:
    return sum(p for (a, b), p in score.items() if a + b > line)


def correct_score(score: dict) -> dict:
    return dict(sorted(score.items(), key=lambda kv: -kv[1]))


def rate_180(avg: float) -> float:
    """Per-visit 180 probability as a function of average.

    Default prior until player 180 data is added: about 0.07 per visit at a
    100 average and 0.037 at 90 (roughly 0.35 and 0.2 per leg).
    """
    return 0.07 * math.exp(0.065 * (avg - 100.0))


def oneeighties(legs_dist: dict, avg_a: float, avg_b: float, leg: LegParams = LegParams(),
                r_a: float | None = None, r_b: float | None = None, size: float = 12.0,
                max_n: int = 60) -> dict:
    """Total-180s and most-180s pricing.

    Each player's 180s ~ NegBin(mean = rate * visits, size) given the total legs
    played, mixed over the total-legs distribution of the match.
    """
    r_a = rate_180(avg_a) if r_a is None else r_a
    r_b = rate_180(avg_b) if r_b is None else r_b
    ea, eb = expected_visits(avg_a, avg_b, leg)
    tot = np.zeros(2 * max_n + 1)
    pa = pb = tie = 0.0
    n = np.arange(max_n + 1)
    by_total: dict = {}
    for (la, lb), p in legs_dist.items():
        by_total[la + lb] = by_total.get(la + lb, 0.0) + p
    for L, p in by_total.items():
        ma, mb = r_a * ea * L, r_b * eb * L
        fa = nbinom.pmf(n, size, size / (size + ma))
        fb = nbinom.pmf(n, size, size / (size + mb))
        tot += p * np.convolve(fa, fb)
        J = np.outer(fa, fb)
        pa += p * np.tril(J, -1).sum()
        pb += p * np.triu(J, 1).sum()
        tie += p * np.trace(J)
    return {"total_pmf": tot, "most_a": pa, "most_b": pb, "most_tie": tie,
            "mean_a": sum(p * r_a * ea * L for L, p in by_total.items()),
            "mean_b": sum(p * r_b * eb * L for L, p in by_total.items())}


def fit_to_market(target_p: float, mu_a: float, mu_b: float, sd: float, fmt: Format,
                  leg: LegParams = LegParams()) -> tuple[float, dict]:
    """Shift the rating gap until P(A wins) equals `target_p`.

    Keeps the pair's mean level (which sets match length and the throw
    advantage) and moves the gap symmetrically. Returns (shift, distribution).
    """
    mid = 0.5 * (mu_a + mu_b)
    gap0 = mu_a - mu_b

    def f(gap):
        return win_prob(mid + gap / 2, mid - gap / 2, sd, sd, fmt, leg) - target_p
    lo, hi = -40.0, 40.0
    if f(lo) > 0 or f(hi) < 0:
        gap = lo if f(lo) > 0 else hi
    else:
        gap = brentq(f, lo, hi, xtol=0.01)
    _, dist = win_prob(mid + gap / 2, mid - gap / 2, sd, sd, fmt, leg, want_dist=True)
    return gap - gap0, dist
