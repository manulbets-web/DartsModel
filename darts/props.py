"""Fair prices for the prop markets books hang on a darts match.

Everything is priced from one picture of the match: the leg model pinned to the blended
moneyline (as on the board), a 180 rate per visit and a checkout distribution per leg won.

  from the leg model alone      correct score, first set winner and score, first leg
  180 model (reports/props_180.json, fitted to books' most-180s prices; scripts/fit_180s.py)
                                total 180s, each player's 180s, most 180s, first 180
  checkout curve (reports/props_checkout.json, 2008-2014 tournament tables; scripts/fit_props.py)
                                highest checkout, a 170 finish, 100+ checkouts, first-leg checkout

`grade` on each row says how far to trust it: "model" (same engine as the backtested lines),
"fitted to books" (180s) or "rough" (checkouts: old data, no per-match history to test against).
Not priced: nine-dart finish and first dart of the match (no data), and combination specials.
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import binom, nbinom

from .leg_model import LegParams, expected_visits, hold_break
from .markov import Format, _r, _set_dist
from .ratings import _GH_W, _GH_X

REP = pathlib.Path(__file__).resolve().parents[1] / "reports"
MAX_N = 60


@dataclass
class PropParams:
    a: float = 0.07
    b: float = 0.065
    size: float = 12.0
    scale: float = 1.0
    effects: dict = field(default_factory=dict)
    cx: np.ndarray | None = None
    cg: np.ndarray | None = None
    ref_avg: float = 92.0
    skill: float = 0.0
    fitted_180: bool = False

    def rate180(self, rating: float, pid: str | None = None) -> float:
        return float(min(self.a * self.scale * np.exp(self.b * (rating - 100.0) + self.effects.get(pid, 0.0)), 0.5))

    def checkout_above(self, x: float, avg: float) -> float:
        """P(a leg-winning checkout is above x) for a player of this average."""
        if self.cx is None:
            return float("nan")
        g = float(np.exp(np.interp(x, self.cx, np.log(self.cg))))
        w = float(np.clip((x - 40.0) / 20.0, 0.0, 1.0))
        return float(np.clip(g * np.exp(self.skill * w * (avg - self.ref_avg)), 1e-6, 0.97))


def load_params() -> PropParams:
    pp = PropParams()
    f = REP / "props_180.json"
    if f.exists():
        j = json.load(open(f))
        pp.a, pp.b, pp.size = j["a"], j["b"], j["size"]
        pp.scale = j.get("level_scale", 1.0)
        pp.effects = j.get("player_effect", {})
        pp.fitted_180 = True
    f = REP / "props_checkout.json"
    if f.exists():
        j = json.load(open(f))
        pp.cx, pp.cg = np.array(j["x"]), np.array(j["g0"])
        pp.ref_avg, pp.skill = j["ref_avg"], j["skill"]
    return pp


def _first_set(a_mu: float, b_mu: float, sd: float, fmt: Format, leg: LegParams) -> tuple[dict, float]:
    """First-set legs score and first-leg win chance for A, over form, 50/50 on who throws first."""
    fs: dict = {}
    first_leg = 0.0
    for xa, wa in zip(_GH_X, _GH_W):
        for xb, wb in zip(_GH_X, _GH_W):
            aa = round((a_mu + sd * xa) * 4) / 4
            ab = round((b_mu + sd * xb) * 4) / 4
            h, k = hold_break(aa, ab, leg)
            first_leg += wa * wb * 0.5 * (h + k)
            if fmt.unit != "sets":
                continue
            for st in (True, False):
                for _won, x, y, _nf, q in _set_dist(_r(h), _r(k), fmt.legs_per_set, st, False, 0):
                    fs[(x, y)] = fs.get((x, y), 0.0) + wa * wb * 0.5 * q
    return fs, first_leg


def _lines_around(pmf: np.ndarray, n: int = 3) -> list[float]:
    """Half-point lines centred on the one closest to an even over/under."""
    cdf = np.cumsum(pmf)
    k = int(np.argmin(np.abs(cdf - 0.5)))          # line k + 0.5: under = cdf[k]
    lo = max(k - n // 2, 0)
    return [i + 0.5 for i in range(lo, lo + n)]


def price(p1: str, p2: str, id1: str, id2: str, a_mu: float, b_mu: float, sd: float, fmt: Format,
          leg: LegParams, dist: dict, pp: PropParams) -> list[dict]:
    rows: list[dict] = []

    def add(market, selection, p, grade, line=None, show=True):
        if p is not None and np.isfinite(p):
            rows.append({"market": market, "selection": selection, "line": line, "fair_p": float(p), "grade": grade, "show": show})

    def add_overs(market, pmf, grade):
        """Over prices at every half-point line between 2% and 98%; the sheet shows the three around even money."""
        mid = set(_lines_around(pmf))
        for k in range(len(pmf) - 1):
            over = float(pmf[k + 1:].sum())
            if 0.02 < over < 0.98 or (k + 0.5) in mid:
                add(market, "over", over, grade, k + 0.5, show=(k + 0.5) in mid)

    # ---- leg model -------------------------------------------------------------------
    unit = fmt.unit
    for (x, y), p in sorted(dist["score"].items(), key=lambda kv: (kv[0][0] < kv[0][1], -abs(kv[0][0] - kv[0][1]))):
        add(f"Correct score ({unit})", f"{p1 if x > y else p2} {max(x, y)}-{min(x, y)}", p, "model")
    fs, first_leg = _first_set(a_mu, b_mu, sd, fmt, leg)
    if fs:
        pa = sum(p for (x, y), p in fs.items() if x > y)
        add("First set winner", p1, pa, "model"); add("First set winner", p2, 1 - pa, "model")
        for (x, y), p in sorted(fs.items(), key=lambda kv: (kv[0][0] < kv[0][1], -abs(kv[0][0] - kv[0][1]))):
            add("First set correct score (legs)", f"{p1 if x > y else p2} {max(x, y)}-{min(x, y)}", p, "model")
    add("First leg winner", p1, first_leg, "model"); add("First leg winner", p2, 1 - first_leg, "model")

    # ---- 180s ------------------------------------------------------------------------
    g180 = "fitted to books" if pp.fitted_180 else "rough"
    ra, rb = pp.rate180(a_mu, id1), pp.rate180(b_mu, id2)
    # Spread of the count. Given the average a player actually throws, single-match 180 counts in the
    # 2008-2014 tables are Poisson (variance 0.89 of Poisson, 255 matches), so the extra spread is the
    # player's form on the night: a rate that moves exp(b x form) has CV about b x sd.  The size fitted
    # to books' tie prices (near Poisson) is not used: de-vigging overstates the long-priced tie.
    size = float(np.clip(1.0 / max((pp.b * sd) ** 2, 1e-6), 6.0, 200.0))
    ea, eb = expected_visits(a_mu, b_mu, leg)
    n = np.arange(MAX_N + 1)
    by_total: dict = {}
    for (la, lb), p in dist["legs"].items():
        by_total[la + lb] = by_total.get(la + lb, 0.0) + p
    fa_m, fb_m, tot = np.zeros(MAX_N + 1), np.zeros(MAX_N + 1), np.zeros(2 * MAX_N + 1)
    most = np.zeros(3)
    none = 0.0
    for L, p in by_total.items():
        fa = nbinom.pmf(n, size, size / (size + ra * ea * L))
        fb = nbinom.pmf(n, size, size / (size + rb * eb * L))
        fa_m += p * fa; fb_m += p * fb; tot += p * np.convolve(fa, fb)
        J = np.outer(fa, fb)
        most += p * np.array([np.tril(J, -1).sum(), np.trace(J), np.triu(J, 1).sum()])
        none += p * fa[0] * fb[0]
    add_overs("Total 180s", tot, g180)
    for name, f in ((p1, fa_m), (p2, fb_m)):
        add_overs(f"{name} 180s", f, g180)
    add("Most 180s", p1, most[0], g180); add("Most 180s", "tie", most[1], g180); add("Most 180s", p2, most[2], g180)
    q = ra + rb - ra * rb
    first = ra * (1 - rb / 2) / q if q > 0 else 0.5            # visits alternate; 50/50 on who throws first
    add("First 180", p1, first, g180); add("First 180", p2, 1 - first, g180)
    add("First leg 180", "yes", 1 - float(np.exp(-(ra * ea + rb * eb))), g180)
    if fs:                                                  # 180s in the first set, over its length in legs
        fs_tot = np.zeros(2 * MAX_N + 1)
        by_len: dict = {}
        for (x, y), p in fs.items():
            by_len[x + y] = by_len.get(x + y, 0.0) + p
        for L, p in by_len.items():
            fs_tot += p * np.convolve(nbinom.pmf(n, size, size / (size + ra * ea * L)), nbinom.pmf(n, size, size / (size + rb * eb * L)))
        add_overs("First set 180s", fs_tot, g180)
    mean_a, mean_b = float((n * fa_m).sum()), float((n * fb_m).sum())

    # ---- checkouts -------------------------------------------------------------------
    if pp.cx is not None:
        joint = dist["legs"]

        def highest_over(x):
            ga, gb = pp.checkout_above(x, a_mu), pp.checkout_above(x, b_mu)
            return 1 - sum(p * (1 - ga) ** la * (1 - gb) ** lb for (la, lb), p in joint.items())
        for ln in (100.5, 110.5, 120.5, 124.5, 130.5, 140.5, 150.5):
            add("Highest checkout in match", "over", highest_over(ln), "rough", ln)
        add("170 checkout in match", "yes", highest_over(169.5), "rough")
        ga, gb = pp.checkout_above(99.5, a_mu), pp.checkout_above(99.5, b_mu)
        maxl = max(max(k) for k in joint) + 1
        k = np.arange(2 * maxl + 1)
        pmf = np.zeros(2 * maxl + 1)
        for (la, lb), p in joint.items():
            pmf[:la + lb + 1] += p * np.convolve(binom.pmf(np.arange(la + 1), la, ga), binom.pmf(np.arange(lb + 1), lb, gb))
        add_overs("Total 100+ checkouts", pmf, "rough")
        for name, g_, idx in ((p1, ga, 0), (p2, gb, 1)):
            none_ = sum(p * (1 - g_) ** kk[idx] for kk, p in joint.items())
            add(f"{name} 100+ checkout", "yes", 1 - none_, "rough")
        for ln in (40.5, 50.5, 60.5):
            add("First leg checkout", "over", first_leg * pp.checkout_above(ln, a_mu) + (1 - first_leg) * pp.checkout_above(ln, b_mu), "rough", ln)
    for r in rows:
        r.update({"exp_180s_p1": mean_a, "exp_180s_p2": mean_b})
    return rows
