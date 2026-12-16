"""Exact leg -> set -> match probability engine.

Everything in darts is decided leg by leg, and the throw alternates, so a match
is a Markov chain over (legs won, sets won, who throws next). Given two leg
probabilities

    hold  = P(A wins a leg | A throws first)
    brk   = P(A wins a leg | B throws first)

this module returns the exact joint distribution of the final score, which
prices every score-based market at once (moneyline, set/leg handicaps, total
legs/sets, correct score, and the number of legs each player throws first,
which the 180s model needs).

Formats covered
---------------
* legs:  first to N legs, throw alternates every leg.  Optional
  `two_clear` (World Matchplay style: lead by two, sudden-death leg once both
  reach `sudden_death_at`).
* sets:  first to S sets, each set first to L legs (L=3 at the PDC worlds),
  throw alternates every leg and the first throw of each set alternates.
  Optional `final_set_two_clear` (deciding set must be won by two clear legs,
  sudden death at 5-5).

Who throws first in the match is settled by a bull-up, so by default the
result is the 50/50 mixture of both starts.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Format:
    unit: str                 # "legs" or "sets"
    first_to: int             # legs (legs format) or sets (sets format) to win
    legs_per_set: int = 3     # sets format: legs needed to win a set
    two_clear: bool = False   # legs format: must lead by two
    sudden_death_at: int | None = None   # legs format: both on this many -> one deciding leg
    final_set_two_clear: bool = False    # sets format: deciding set by two clear legs
    final_set_sd_at: int = 5             # ... sudden-death leg at 5-5

    @staticmethod
    def best_of(n: int, unit: str, **kw) -> "Format":
        return Format(unit=unit, first_to=n // 2 + 1, **kw)


def _r(x: float) -> float:
    return round(float(x), 6)


# ---------------------------------------------------------------- legs ------
@lru_cache(maxsize=200_000)
def _legs_dist(hold: float, brk: float, first_to: int, a_starts: bool,
               two_clear: bool, sd_at: int | None) -> tuple:
    """Distribution over final (legsA, legsB, legsA_thrown_first) for a legs match.

    Returns a tuple of ((a, b, n_a_first), prob) pairs.
    """
    # state: (a, b, a_throws_next) -> prob ; also track legs A started
    from collections import defaultdict
    frontier = {(0, 0, a_starts, 0): 1.0}
    done = defaultdict(float)
    while frontier:
        nxt = defaultdict(float)
        for (a, b, a_next, na_first), p in frontier.items():
            pa = hold if a_next else brk
            naf = na_first + (1 if a_next else 0)
            for win_a, q in ((True, pa), (False, 1.0 - pa)):
                a2, b2 = (a + 1, b) if win_a else (a, b + 1)
                pp = p * q
                if _legs_finished(a2, b2, first_to, two_clear, sd_at, a, b):
                    done[(a2, b2, naf)] += pp
                else:
                    nxt[(a2, b2, not a_next, naf)] += pp
        frontier = nxt
        if len(done) > 5000:  # safety
            break
    return tuple(done.items())


def _legs_finished(a: int, b: int, first_to: int, two_clear: bool,
                   sd_at: int | None, a_prev: int, b_prev: int) -> bool:
    if not two_clear:
        return a >= first_to or b >= first_to
    if sd_at is not None and a_prev == sd_at and b_prev == sd_at:
        return True  # the sudden-death leg has just been played
    return (a >= first_to or b >= first_to) and abs(a - b) >= 2


def legs_match(hold: float, brk: float, fmt: Format, p_a_starts: float = 0.5) -> dict:
    """Score distribution for a legs-format match. Keys (legsA, legsB)."""
    out: dict = {}
    first_legs: dict = {}
    for a_starts, w in ((True, p_a_starts), (False, 1.0 - p_a_starts)):
        if w == 0:
            continue
        for (a, b, naf), p in _legs_dist(_r(hold), _r(brk), fmt.first_to, a_starts,
                                         fmt.two_clear, fmt.sudden_death_at):
            out[(a, b)] = out.get((a, b), 0.0) + w * p
            first_legs[(a, b, naf)] = first_legs.get((a, b, naf), 0.0) + w * p
    return {"score": out, "score_with_throw": first_legs}


# ---------------------------------------------------------------- sets ------
@lru_cache(maxsize=200_000)
def _set_dist(hold: float, brk: float, legs_to_win: int, a_starts: bool,
              two_clear: bool, sd_at: int) -> tuple:
    """Distribution over (A won set, legsA, legsB, legs A threw first) for one set."""
    d = _legs_dist(hold, brk, legs_to_win, a_starts, two_clear, sd_at if two_clear else None)
    return tuple(((a > b), a, b, naf, p) for (a, b, naf), p in d)


def sets_match(hold: float, brk: float, fmt: Format, p_a_starts: float = 0.5) -> dict:
    """Joint distribution for a sets-format match.

    Returns
      score:  {(setsA, setsB): p}
      legs:   {(legsA_total, legsB_total): p}
      joint:  {(setsA, setsB, legsA, legsB, legs A threw first): p}
    """
    from collections import defaultdict
    S, L = fmt.first_to, fmt.legs_per_set
    hold, brk = _r(hold), _r(brk)
    joint = defaultdict(float)
    for a_starts_match, w in ((True, p_a_starts), (False, 1.0 - p_a_starts)):
        if w == 0:
            continue
        # state: (setsA, setsB, legsA, legsB, naf) ; set k starter alternates
        frontier = {(0, 0, 0, 0, 0): w}
        while frontier:
            nxt = defaultdict(float)
            for (sa, sb, la, lb, naf), p in frontier.items():
                k = sa + sb
                a_starts_set = a_starts_match if k % 2 == 0 else not a_starts_match
                deciding = (sa == S - 1 and sb == S - 1)
                tc = fmt.final_set_two_clear and deciding
                for a_won, x, y, nf, q in _set_dist(hold, brk, L, a_starts_set, tc,
                                                    fmt.final_set_sd_at):
                    sa2, sb2 = (sa + 1, sb) if a_won else (sa, sb + 1)
                    st = (sa2, sb2, la + x, lb + y, naf + nf)
                    if sa2 == S or sb2 == S:
                        joint[st] += p * q
                    else:
                        nxt[st] += p * q
            frontier = nxt
    score, legs = defaultdict(float), defaultdict(float)
    for (sa, sb, la, lb, naf), p in joint.items():
        score[(sa, sb)] += p
        legs[(la, lb)] += p
    return {"score": dict(score), "legs": dict(legs), "joint": dict(joint)}


# --------------------------------------------------------------- facade -----
def match_distribution(hold: float, brk: float, fmt: Format, p_a_starts: float = 0.5) -> dict:
    """Uniform output for both formats.

    score       {(a, b): p} in the match's own unit (legs or sets)
    legs        {(legsA, legsB): p} total legs won by each player
    legs_thrown_first  {(total_legs, n_A_threw_first): p}
    p_a         P(A wins match)
    """
    if fmt.unit == "legs":
        r = legs_match(hold, brk, fmt, p_a_starts)
        legs = r["score"]
        ltf: dict = {}
        for (a, b, naf), p in r["score_with_throw"].items():
            ltf[(a + b, naf)] = ltf.get((a + b, naf), 0.0) + p
        score = legs
    else:
        r = sets_match(hold, brk, fmt, p_a_starts)
        score, legs = r["score"], r["legs"]
        ltf = {}
        for (sa, sb, la, lb, naf), p in r["joint"].items():
            ltf[(la + lb, naf)] = ltf.get((la + lb, naf), 0.0) + p
    p_a = sum(p for (a, b), p in score.items() if a > b)
    return {"score": score, "legs": legs, "legs_thrown_first": ltf, "p_a": p_a}
