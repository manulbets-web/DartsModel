import numpy as np
import pandas as pd

from darts.leg_model import LegParams
from darts.markets import fit_to_market
from darts.markov import Format
from darts.props import PropParams, _lines_around, price


def _rows(fmt, pp=None):
    leg = LegParams()
    shift, dist = fit_to_market(0.62, 92.0, 90.0, 4.0, fmt, leg)
    pp = pp or PropParams(cx=np.array([20.5, 40.5, 99.5, 124.5, 169.5]), cg=np.array([0.8, 0.45, 0.11, 0.035, 0.005]), skill=0.026)
    mid, gap = 91.0, 2.0 + shift
    return pd.DataFrame(price("A", "B", "a", "b", mid + gap / 2, mid - gap / 2, 4.0, fmt, leg, dist, pp))


def test_sets_markets_are_coherent():
    t = _rows(Format.best_of(5, "sets"))
    for m in ("Correct score (sets)", "First set winner", "First set correct score (legs)", "First leg winner", "Most 180s", "First 180"):
        assert abs(t[t.market == m].fair_p.sum() - 1) < 1e-6, m
    cs = t[t.market == "Correct score (sets)"]
    assert abs(cs[cs.selection.str.startswith("A ")].fair_p.sum() - 0.62) < 1e-2
    fs = t[t.market == "First set correct score (legs)"]
    win = t[(t.market == "First set winner") & (t.selection == "A")].fair_p.iloc[0]
    assert abs(fs[fs.selection.str.startswith("A ")].fair_p.sum() - win) < 1e-9
    assert 0.5 < win < 0.62            # a set is shorter than the match, so the favourite is less sure of it


def test_overs_fall_as_the_line_rises():
    t = _rows(Format.best_of(11, "legs"))
    assert not (t.market == "First set winner").any()
    for m in ("Total 180s", "A 180s", "Highest checkout in match", "Total 100+ checkouts", "First leg checkout"):
        g = t[t.market == m].sort_values("line")
        assert len(g) >= 3 and g.fair_p.is_monotonic_decreasing, m
        assert g.fair_p.between(0, 1).all()
    hi = t[(t.market == "Highest checkout in match") & (t.line == 140.5)].fair_p.iloc[0]
    assert t[t.market == "170 checkout in match"].fair_p.iloc[0] < hi


def test_player_effect_moves_180s():
    base = PropParams()
    up = PropParams(effects={"a": 0.3})
    assert up.rate180(95, "a") > base.rate180(95, "a") == base.rate180(95, "b")
    t0, t1 = _rows(Format.best_of(11, "legs"), base), _rows(Format.best_of(11, "legs"), up)
    f = lambda t: t[(t.market == "Most 180s") & (t.selection == "A")].fair_p.iloc[0]
    assert f(t1) > f(t0)


def test_lines_around_centre():
    pmf = np.array([0.05, 0.1, 0.2, 0.3, 0.2, 0.1, 0.05])
    assert _lines_around(pmf) == [1.5, 2.5, 3.5]
