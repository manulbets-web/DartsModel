"""Player and league rates from Darts Nightly's open data (CC BY 4.0; data/raw/dartsnightly/SOURCE.txt).

  rate180(key, prior)   a player's 180s per visit: 2024-2026 visit counts, recent seasons weighted more,
                        shrunk towards `prior` (the rate expected from the player's rating) by PRIOR_VISITS
  checkout_pmf()        league share of leg-winning checkouts at each value 2..170 (throw-by-throw data since 2024)
  bull_share(key)       share of a player's winning doubles that are the bullseye, shrunk to the league's
  nine_dart_rate(stage) nine-dart legs per leg played
"""
from __future__ import annotations

import pathlib
from functools import lru_cache

import numpy as np
import pandas as pd

from .names import full_key

SRC = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw" / "dartsnightly"
# 2026 rate = 0.77 x 2025 + 0.16 x 2024 across 244 players: last season carries most of the signal
SEASON_W = {2026: 1.0, 2025: 0.3, 2024: 0.1}
PRIOR_VISITS = 600.0
PRIOR_DOUBLES = 150.0


@lru_cache(maxsize=1)
def _seasons() -> pd.DataFrame:
    ps = pd.read_csv(SRC / "player-seasons.csv")
    ps = ps[(ps.scope == "all") & ps.season.isin(list(SEASON_W)) & (ps.visits > 0)].copy()
    ps["key"] = ps.name.map(full_key)
    ps["w"] = ps.season.map(SEASON_W)
    g = ps.assign(v=ps.visits * ps.w, n=ps.b180 * ps.w, raw_v=ps.visits, lw=ps.legs_won * ps.w,
                  lp=(ps.legs_won + ps.legs_lost) * ps.w).groupby("key")[["v", "n", "raw_v", "lw", "lp"]].sum()
    return g


def visits(key: str) -> float:
    g = _seasons()
    return float(g.raw_v.get(key, 0.0))


def rate180(key: str, prior: float) -> float:
    g = _seasons()
    if key not in g.index:
        return prior
    r = g.loc[key]
    return float((r.n + PRIOR_VISITS * prior) / (r.v + PRIOR_VISITS))


def leg_share(key: str) -> float:
    """Share of legs the player usually wins (2024-26), shrunk to a half: the setting his 180 rate was earned in."""
    g = _seasons()
    if key not in g.index:
        return 0.5
    r = g.loc[key]
    return float((r.lw + 100.0) / (r.lp + 200.0))


@lru_cache(maxsize=1)
def checkout_pmf() -> np.ndarray:
    c = pd.read_csv(SRC / "checkout-by-score.csv")
    p = np.zeros(171)
    p[c.score_left.values] = c.checked_out.values
    return p / p.sum()


@lru_cache(maxsize=1)
def _doubles() -> tuple[pd.DataFrame, float]:
    d = pd.read_csv(SRC / "player-doubles.csv")
    d = d[d.season.isin(list(SEASON_W))].copy()
    d["key"] = d.name.map(full_key)
    d["bull"] = np.where(d.target == "DB", d.hits, 0)
    g = d.groupby("key")[["hits", "bull"]].sum()
    lg = pd.read_csv(SRC / "league-doubles.csv")
    lg = lg[lg.season.isin(list(SEASON_W))]
    return g, float(lg[lg.target == "DB"].hits.sum() / lg.hits.sum())


def bull_share(key: str | None = None) -> float:
    g, league = _doubles()
    if key is None or key not in g.index:
        return league
    r = g.loc[key]
    return float((r.bull + PRIOR_DOUBLES * league) / (r.hits + PRIOR_DOUBLES))


@lru_cache(maxsize=4)
def nine_dart_rate(stage: str = "tv") -> float:
    ll = pd.read_csv(SRC / "leg-lengths.csv")
    ll = ll[ll.stage == stage]
    return float(ll[ll.darts == 9].legs.sum() / ll.legs.sum())


def league_rate180() -> float:
    ps = pd.read_csv(SRC / "player-seasons.csv")
    ps = ps[(ps.scope == "tv") & ps.season.isin(list(SEASON_W)) & (ps.visits > 0)]
    return float(ps.b180.sum() / ps.visits.sum())
