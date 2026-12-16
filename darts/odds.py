"""Odds conversion and margin removal."""
from __future__ import annotations

import numpy as np
from scipy.optimize import brentq


def implied(dec_odds) -> np.ndarray:
    return 1.0 / np.asarray(dec_odds, dtype=float)


def devig_proportional(o1: float, o2: float) -> tuple[float, float]:
    q1, q2 = 1 / o1, 1 / o2
    s = q1 + q2
    return q1 / s, q2 / s


def devig_power(o1: float, o2: float) -> tuple[float, float]:
    """Power method: p_i = q_i**c with sum 1. Shrinks longshots more than
    proportional removal, which suits markets with a favourite-longshot bias."""
    q1, q2 = 1 / o1, 1 / o2
    if q1 + q2 <= 1:
        return devig_proportional(o1, o2)
    c = brentq(lambda c: q1 ** c + q2 ** c - 1, 1.0, 10.0)
    return q1 ** c, q2 ** c


def devig_shin(o1: float, o2: float) -> tuple[float, float]:
    q = np.array([1 / o1, 1 / o2])
    s = q.sum()
    if s <= 1:
        return tuple(q / s)

    def f(z):
        p = (np.sqrt(z ** 2 + 4 * (1 - z) * q ** 2 / s) - z) / (2 * (1 - z))
        return p.sum() - 1
    z = brentq(f, 0.0, 0.4)
    p = (np.sqrt(z ** 2 + 4 * (1 - z) * q ** 2 / s) - z) / (2 * (1 - z))
    return float(p[0]), float(p[1])


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def inv_logit(x):
    return 1 / (1 + np.exp(-np.asarray(x, dtype=float)))


def to_american(p: float) -> str:
    if p <= 0 or p >= 1:
        return "n/a"
    return f"-{round(100 * p / (1 - p))}" if p >= 0.5 else f"+{round(100 * (1 - p) / p)}"
