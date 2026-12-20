import numpy as np
import pandas as pd

from darts.leg_model import LegParams
from darts.markets import fit_to_market
from darts.markov import Format
from darts.names import full_key
from darts.props import PropParams, _lines_around, load_params, price


def _rows(fmt, pp=None):
    leg = LegParams()
    shift, dist = fit_to_market(0.62, 92.0, 90.0, 4.0, fmt, leg)
    pp = pp or load_params()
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
    for m in ("Total 180s", "A 180s", "Highest checkout in match", "First leg checkout"):
        g = t[t.market == m].sort_values("line")
        assert len(g) >= 3 and g.fair_p.is_monotonic_decreasing, m
        assert g.fair_p.between(0, 1).all()
    hi = t[(t.market == "Highest checkout in match") & (t.line == 140.5)].fair_p.iloc[0]
    assert t[t.market == "170 checkout in match"].fair_p.iloc[0] < hi


def test_player_data_moves_180s():
    pp = load_params()
    hi, lo = pp.rate180(92, full_key("Luke Littler")), pp.rate180(92, full_key("Lisa Ashton"))
    assert hi > pp.prior180(92) > lo                       # same rating, their own records pull them apart
    assert pp.rate180(92, "nobody at all") == pp.prior180(92) * pp.scale


def test_lines_around_centre():
    pmf = np.array([0.05, 0.1, 0.2, 0.3, 0.2, 0.1, 0.05])
    assert _lines_around(pmf) == [1.5, 2.5, 3.5]


def test_simulated_markets_are_coherent():
    from darts.specials import prob, simulate
    leg, fmt = LegParams(), Format.best_of(5, "sets")
    shift, _ = fit_to_market(0.62, 92.0, 90.0, 4.0, fmt, leg)
    gap = 2.0 + shift
    S = simulate(91.0 + gap / 2, 91.0 - gap / 2, 4.0, fmt, leg, load_params(), "a", "b", n=20_000, p_win=0.62)
    P = lambda *c: prob(S, [list(x) for x in c])
    assert abs(P(("win", 0)) - 0.62) < 0.02
    # markets that split every match add to one
    assert abs(P(("most180", 0)) + P(("most180", 1)) + P(("tie180",)) - 1) < 1e-9
    assert abs(P(("hc3", 0)) + P(("hc3", 1)) + P(("hctie",)) - 1) < 1e-9
    assert abs(sum(P(("s1legs", k)) for k in (3, 4, 5)) - 1) < 1e-9
    assert abs(P(("s1win", 0)) + P(("s1win", 1)) - 1) < 1e-9
    assert abs(P(("first180", 0)) + P(("first180", 1)) + P(("first180", -1)) - 1) < 1e-9
    # a handicap of half a 180 is "most 180s"; the other side takes the ties
    assert abs(P(("h180", 0, -0.5)) - P(("most180", 0))) < 1e-9
    assert abs(P(("h180", 0, -0.5)) + P(("h180", 1, 0.5)) - 1) < 1e-9
    # set spreads against total sets: 3-0 is the only way to win by three, and the only match of three sets either way
    assert abs(P(("margin", 0, 3)) + P(("margin", 1, 3)) + P(("totsets", 4)) - 1) < 1e-9
    assert abs(P(("margin", 0, 2)) + P(("margin", 1, -1)) - 1) < 1e-9
    # "neither" is what is left, and a void-if-tie price is the three-way price with the tie taken out
    a, b = [["win", 0], ["most180", 0]], [["win", 1], ["most180", 1]]
    assert abs(prob(S, a) + prob(S, b) + prob(S, [["none_of", [a, b]]]) - 1) < 1e-9
    void = ["given", [["none_of", [[["hctie"]]]]]]
    assert abs(prob(S, [["hc3", 0], void]) - P(("hc3", 0)) / (1 - P(("hctie",)))) < 1e-9
    # rarer things are rarer
    assert P(("setco", 0, 80, 1)) < P(("setco", 0, 40, 1)) and P(("setco", 0, 40, 2)) < P(("setco", 0, 40, 1))
    assert P(("flbull",), ("llbull",)) < P(("flbull",)) < P(("totbull", 1))
    assert P(("everyany",)) >= max(P(("every", 0)), P(("every", 1)))
