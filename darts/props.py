"""Fair prices for the prop markets books hang on a darts match.

Everything is priced from one picture of the match: the leg model pinned to the blended
moneyline (as on the board), a 180 rate per visit for each player and a checkout distribution.

  from the leg model alone      correct score, first set winner and score, first leg
  180s                          each player's own 180s per visit from Darts Nightly's open data
                                (darts/nightly.py), shrunk to the rate his rating implies;
                                total, player, most, first 180, first leg, first set
  checkouts                     league share of checkouts at each value (Darts Nightly, throw-by-throw
                                since 2024), tilted by the player's level; highest checkout, 100+,
                                first leg; 170s, bullseye finishes and nine-darters from their
                                televised rates per 180

`grade` says how far to trust a row: "model" (same engine as the backtested lines), "player data"
(180s) or "rough" (checkouts and nine-darters: league rates, no per-match history to test against).
Combination specials are priced by simulation in darts/specials.py.
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import binom, nbinom, norm

from . import nightly as N
from .leg_model import LegParams, expected_visits, hold_break
from .markov import Format, _r, _set_dist
from .ratings import _GH_W, _GH_X

REP = pathlib.Path(__file__).resolve().parents[1] / "reports"
MAX_N = 60


K170_PER_180 = 0.0077      # 170 finishes per 180 thrown, televised events 2024-26 (tournament-editions)
K9_PER_180 = 0.00117       # nine-dart legs per 180 thrown, same events
VISIT_FACTOR = 0.88        # real visits per leg over the leg model's (4.86 against 5.53, 61 rated players, 2026)
# From 2,974 legs with every dart recorded (reports/props_darts.json): the player who wins a leg throws 1.80 times
# the 180s per visit of the player who loses it and has 1.063 of the average visits against 0.938, so a player's
# 180s per leg scale by WIN_LEG when he wins it and LOSE_LEG when he loses it.
WIN_LEG, LOSE_LEG = 1.80 * 1.063, 0.938
FIRST_LEG_180 = 0.76       # the first leg of a match has fewer 180s: 36.0% of first legs against 44.3% of all legs


def leg_tilt(p_leg: float, usual: float) -> float:
    """A player's 180s per leg in this match over his usual, from how often he wins a leg here against usually."""
    f = lambda p: p * WIN_LEG + (1 - p) * LOSE_LEG
    return f(p_leg) / f(usual)


# Against real counts over 542 matches (reports/props_validation.md, double-start Grand Prix left out) the model's
# 180s ran 3.5% low, so rates are raised by STAGE_180; totals then go over the model's even-money line 48.7% of the time
# against 50.1% predicted, and 51.5% against 50.3% in the 68 matches with an 80%+ favourite.
# Tested and not used: a boost for big underdogs.  Players given under 20% threw 1.29 of their expected 180s, but
# the excess sits in a few high-count matches; boosting their rate by 25% made overs land only 43% of the time against
# 50% predicted in those matches and worsened most-180s log loss (0.9655 against 0.9612).
# Looked at again on 20 Dec 2026, when four books all had a 13% underdog's 180s about 0.7 above the model.  In the 68
# matches with an 80%+ favourite the underdog threw 209 against 167 expected and beat the model's own line 60% of the
# time, while the favourite (298 against 291) and the match total's median were right.  Raising the underdog by 10 to 18%
# centred his line but sent totals under theirs (over 43-46% against 50%); moving 180s from favourite to underdog made the
# favourite's line wrong (over 65%) and most-180s log loss worse.  So still unused: the shape is off in these matches
# (too many low counts, too few very high ones), and 68 matches cannot say how.  Treat an underdog-180 under as untested.
STAGE_180 = 1.03


def underdog_180(p_win: float) -> float:
    """Kept as a hook; returns 1 (see the note above)."""
    return 1.0


REF_AVG = 83.4             # level at which the league checkout shares apply: at 92 they give the 11.0%
                           # of legs won with a 100+ finish seen in the 2008-2014 majors tables


@dataclass
class PropParams:
    a: float = 0.07            # 180s per visit at a 100 rating (prior for players with little data)
    b: float = 0.055           # log slope per rating point
    scale: float = 1.0         # event level factor (World Championship first round ran below the players' usual)
    skill: float = 0.0263      # log slope of P(checkout above x) per point of average, for x of 60 and more
    cdf: np.ndarray | None = None
    x92: np.ndarray | None = None
    g92: np.ndarray | None = None
    s92: np.ndarray | None = None
    first_dart: dict | None = None
    bull_tv: dict | None = None

    def bull(self, pid: str | None) -> float:
        """Share of a player's legs won on the bullseye: televised dart-by-dart data where he has enough, else Darts Nightly's."""
        if self.bull_tv and pid in self.bull_tv.get("player", {}):
            return float(self.bull_tv["player"][pid])
        return float(0.5 * (N.bull_share(pid) + self.bull_tv["league"])) if self.bull_tv else N.bull_share(pid)

    def prior180(self, rating: float) -> float:
        return float(self.a * np.exp(self.b * (rating - 100.0)))

    def rate180(self, rating: float, pid: str | None = None) -> float:
        return float(min(self.scale * N.rate180(pid, self.prior180(rating)), 0.5))

    def checkout_above(self, x: float, avg: float) -> float:
        """P(a leg-winning checkout is above x) for a player of this average.

        For x of 60 and up: the curve fitted to match statistics since 2024 (scripts/fit_checkout_sr.py), whose
        slope with the player's average steepens for big finishes.  Below 60: league shares of checkouts by value
        (Darts Nightly), tilted mildly, and scaled to meet the fitted curve at 60.5."""
        def league(v):
            g = float(self.cdf[int(np.floor(v)) + 1:].sum()) if v < 170 else 0.0
            w = float(np.clip((v - 40.0) / 20.0, 0.0, 1.0))
            return g * np.exp(self.skill * w * (avg - REF_AVG))
        if self.x92 is None:
            return float(np.clip(league(x), 1e-7, 0.97))

        def fitted(v):
            return float(np.exp(np.interp(v, self.x92, np.log(self.g92)) + np.interp(v, self.x92, self.s92) * (avg - 92.0)))
        if x >= 60.5:
            return float(np.clip(fitted(min(x, 169.5)), 1e-7, 0.97))
        join = fitted(60.5) / max(league(60.5), 1e-9)
        w = float(np.clip((x - 40.0) / 20.5, 0.0, 1.0))
        return float(np.clip(league(x) * join ** w, 1e-7, 0.97))


def load_params() -> PropParams:
    pp = PropParams(cdf=N.checkout_pmf())
    f = REP / "props_180.json"
    if f.exists():
        j = json.load(open(f))
        pp.a, pp.b = j["a"], j["b"]
        pp.scale = j.get("data_level_scale", 1.0)
    f = REP / "props_checkout.json"
    if f.exists():
        j = json.load(open(f))
        pp.skill = j.get("skill", pp.skill)
        if "x92" in j:
            pp.x92, pp.g92, pp.s92 = np.array(j["x92"]), np.array(j["g92"]), np.array(j["slope92"])
    f = REP / "props_darts.json"
    if f.exists():
        j = json.load(open(f))
        pp.first_dart, pp.bull_tv = j.get("first_dart"), j.get("bull_finish")
        if j.get("legs", 0) >= 1000:
            pp.cdf = np.array(j["checkout_pmf"])                 # televised checkouts by value, for finishes under 60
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


AVG_SLOPE, AVG_ICPT, AVG_SD = 0.919, 7.07, 5.2      # match average against the pinned average (see price())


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
    g180 = "player data"
    # No favourite's bonus on the match total: scaling a player's rate by how often he wins a leg here against
    # usually made most-180s prices slightly worse on 537 real matches (log loss 0.9694 against 0.9679 without).
    # The winner-of-the-leg effect is kept inside a match only, in darts/specials.py.
    p_a = float(sum(p for (x, y), p in dist["score"].items() if x > y))
    ra = pp.rate180(a_mu, id1) * STAGE_180 * underdog_180(p_a)
    rb = pp.rate180(b_mu, id2) * STAGE_180 * underdog_180(1 - p_a)
    # Spread of the count. Given the average a player actually throws, single-match 180 counts in the
    # 2008-2014 tables are Poisson (variance 0.89 of Poisson, 255 matches), so the extra spread is the
    # player's form on the night: a rate that moves exp(b x form) has CV about b x sd.  The size fitted
    # to books' tie prices (near Poisson) is not used: de-vigging overstates the long-priced tie.
    size = float(np.clip(1.0 / max((pp.b * sd) ** 2, 1e-6), 6.0, 200.0))
    ea, eb = (VISIT_FACTOR * v for v in expected_visits(a_mu, b_mu, leg))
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
    add("First leg 180", "yes", 1 - float(np.exp(-FIRST_LEG_180 * (ra * ea + rb * eb))), g180)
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
    joint = dist["legs"]
    ela = sum(p * la for (la, lb), p in joint.items()); elb = sum(p * lb for (la, lb), p in joint.items())
    def above(x, who):
        return pp.checkout_above(x, a_mu if who == 0 else b_mu)

    def highest_over(x):
        ga, gb = above(x, 0), above(x, 1)
        return 1 - sum(p * (1 - ga) ** la * (1 - gb) ** lb for (la, lb), p in joint.items())
    for ln in [100.5, 105.5, 110.5, 115.5] + [x + 0.5 for x in range(118, 131)] + [135.5, 140.5, 150.5]:   # books move this line a point at a time
        add("Highest checkout in match", "over", highest_over(ln), "rough", ln, show=ln in (110.5, 120.5, 130.5))
    add("170 checkout in match", "yes", highest_over(169.5), "rough")
    ga, gb = above(99.5, 0), above(99.5, 1)
    maxl = max(max(k) for k in joint) + 1
    pmf = np.zeros(2 * maxl + 1)
    pa_n, pb_n = np.zeros(maxl + 1), np.zeros(maxl + 1)          # each player's count of 100+ checkouts
    for (la, lb), p in joint.items():
        fa_, fb_ = binom.pmf(np.arange(la + 1), la, ga), binom.pmf(np.arange(lb + 1), lb, gb)
        pmf[:la + lb + 1] += p * np.convolve(fa_, fb_)
        pa_n[:la + 1] += p * fa_; pb_n[:lb + 1] += p * fb_
    add_overs("Total 100+ checkouts", pmf, "rough")
    for name, f_ in ((p1, pa_n), (p2, pb_n)):
        add(f"{name} 100+ checkouts", "1 or more", 1 - f_[0], "rough")
        add(f"{name} 100+ checkouts", "2 or more", 1 - f_[0] - f_[1], "rough")
    for ln in (40.5, 50.5, 60.5):
        add("First leg checkout", "over", first_leg * above(ln, 0) + (1 - first_leg) * above(ln, 1), "rough", ln, show=ln == 40.5)
    ba, bb = pp.bull(id1), pp.bull(id2)
    for name, sh, idx in ((p1, ba, 0), (p2, bb, 1)):
        add(f"{name} bullseye finish", "1 or more", 1 - sum(p * (1 - sh) ** k[idx] for k, p in joint.items()), "rough")
    if pp.first_dart:                                           # 50/50 on who throws the match's first dart
        fd = pp.first_dart
        t20 = 0.5 * (fd["t20"].get(id1, fd["league"]["t20"]) + fd["t20"].get(id2, fd["league"]["t20"]))
        s20 = 0.5 * (fd["s20"].get(id1, fd["league"]["s20"]) + fd["s20"].get(id2, fd["league"]["s20"]))
        add("First dart of match", "single 20", s20, "rough"); add("First dart of match", "treble 20", t20, "rough")
        add("First dart of match", "any other", max(1 - s20 - t20, 0.0), "rough")
    add("Nine-dart finish", "yes", 1 - float(np.exp(-K9_PER_180 * (mean_a + mean_b))), "rough")
    # Match average. Against the model's pinned average, players in 1,144 player-matches with Sportradar statistics
    # posted 0.919 x pinned + 7.07, with a spread of 5.3 around it (5.2 at 10 to 20 legs). One spread for every format.
    for name, mu in ((p1, a_mu), (p2, b_mu)):
        m = AVG_SLOPE * mu + AVG_ICPT
        for x in np.arange(np.floor(m) - 5.5, np.floor(m) + 6.5, 1.0):
            add(f"{name} match average", "over", float(norm.sf(x, m, AVG_SD)), "rough", float(x), show=abs(x - m) <= 0.5)
    for r in rows:
        r.update({"exp_180s_p1": mean_a, "exp_180s_p2": mean_b})
    return rows
