"""Pre-match player strength from past three-dart averages (walk-forward).

Rating = expected three-dart average in the next match:

    mu_i = (sum_k w_k * a_k + n0 * m0) / (sum_k w_k + n0)
    w_k  = 0.5 ** (age_k / half_life_days)

an exponentially weighted mean of the player's past match averages, shrunk
towards a prior m0 (a newcomer's expected level) with strength n0 matches.
Only matches strictly before the match date are used, so every prediction in
the backtest is genuinely out of sample.

The on-the-day spread of a player's average around the rating (`form_sd`) is
what turns a rating gap into a realistic upset probability: it is fitted from
the residuals and integrated over with Gauss-Hermite quadrature in
`win_prob`.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .leg_model import LegParams, hold_break
from .markov import Format, match_distribution


@dataclass
class RatingParams:
    half_life_days: float = 240.0
    n0: float = 3.0
    m0: float = 88.0
    form_sd: float = 4.5          # match-to-match sd of a player's average
    stage_shift: dict | None = None  # event-type adjustment to expected averages


class Ratings:
    def __init__(self, p: RatingParams = RatingParams()):
        self.p = p
        self.hist: dict[str, list[tuple[np.datetime64, float]]] = defaultdict(list)

    def rating(self, pid: str, date: np.datetime64) -> tuple[float, float]:
        """(mu, effective number of past matches) using matches before `date`."""
        h = self.hist.get(pid, [])
        if not h:
            return self.p.m0, 0.0
        d = np.array([x[0] for x in h], dtype="datetime64[D]")
        a = np.array([x[1] for x in h])
        age = (np.datetime64(date, "D") - d).astype(float)
        mask = age > 0
        if not mask.any():
            return self.p.m0, 0.0
        w = 0.5 ** (age[mask] / self.p.half_life_days)
        n = w.sum()
        mu = (np.dot(w, a[mask]) + self.p.n0 * self.p.m0) / (n + self.p.n0)
        return float(mu), float(n)

    def add(self, pid: str, date, avg: float) -> None:
        if avg is not None and np.isfinite(avg):
            self.hist[pid].append((np.datetime64(date, "D"), float(avg)))


_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(5)
_GH_W = _GH_W / _GH_W.sum()


def win_prob(mu_a: float, mu_b: float, sd_a: float, sd_b: float, fmt: Format,
             leg: LegParams = LegParams(), want_dist: bool = False):
    """P(A wins) integrating over both players' form on the day.

    Averages are rounded to 0.25 so the Markov results cache well.
    With want_dist=True also returns the mixed score/legs distributions.
    """
    p_tot = 0.0
    score: dict = defaultdict(float)
    legs: dict = defaultdict(float)
    ltf: dict = defaultdict(float)
    for xa, wa in zip(_GH_X, _GH_W):
        for xb, wb in zip(_GH_X, _GH_W):
            aa = round((mu_a + sd_a * xa) * 4) / 4
            ab = round((mu_b + sd_b * xb) * 4) / 4
            h, b = hold_break(aa, ab, leg)
            r = match_distribution(h, b, fmt)
            w = wa * wb
            p_tot += w * r["p_a"]
            if want_dist:
                for k, v in r["score"].items():
                    score[k] += w * v
                for k, v in r["legs"].items():
                    legs[k] += w * v
                for k, v in r["legs_thrown_first"].items():
                    ltf[k] += w * v
    if want_dist:
        return p_tot, {"score": dict(score), "legs": dict(legs), "legs_thrown_first": dict(ltf)}
    return p_tot
