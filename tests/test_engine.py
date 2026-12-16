import math

import pytest

from darts.leg_model import LegParams, hold_break, visits_pmf
from darts.markets import handicap, oneeighties, total_over
from darts.markov import Format, match_distribution
from darts.names import full_key, initial_key, initial_key_from_full
from darts.odds import devig_power, devig_proportional, devig_shin


@pytest.mark.parametrize("fmt", [
    Format.best_of(11, "legs"),
    Format.best_of(19, "legs", two_clear=True, sudden_death_at=12),
    Format.best_of(5, "sets"),
    Format.best_of(13, "sets", final_set_two_clear=True),
])
def test_distribution_sums_to_one_and_symmetric(fmt):
    h, b = hold_break(95, 95)
    r = match_distribution(h, b, fmt)
    assert math.isclose(sum(r["score"].values()), 1, abs_tol=1e-9)
    assert math.isclose(sum(r["legs"].values()), 1, abs_tol=1e-9)
    assert math.isclose(r["p_a"], 0.5, abs_tol=1e-9)


def test_hold_exceeds_break_and_strength_monotone():
    h, b = hold_break(95, 95)
    assert h > 0.5 > b and math.isclose(h + b, 1, abs_tol=1e-9)
    p_prev = 0
    for avg in [85, 90, 95, 100, 105]:
        p = match_distribution(*hold_break(avg, 95), Format.best_of(11, "legs"))["p_a"]
        assert p > p_prev
        p_prev = p


def test_longer_format_favours_favourite():
    h, b = hold_break(100, 95)
    short = match_distribution(h, b, Format.best_of(11, "legs"))["p_a"]
    long_ = match_distribution(h, b, Format.best_of(21, "legs"))["p_a"]
    assert long_ > short


def test_legs_first_to_one_is_single_leg():
    h, b = hold_break(100, 90)
    r = match_distribution(h, b, Format(unit="legs", first_to=1))
    assert math.isclose(r["p_a"], 0.5 * (h + b), abs_tol=1e-6)


def test_visits_pmf_normalised():
    f = visits_pmf(95.0, 1.5, 0.22)
    assert math.isclose(f.sum(), 1, abs_tol=1e-9)


def test_handicap_and_totals_consistent():
    r = match_distribution(*hold_break(100, 95), Format.best_of(11, "legs"))
    sc = r["score"]
    assert math.isclose(handicap(sc, 0.5) , r["p_a"] + 0.0, abs_tol=1e-9) or handicap(sc, 0.5) >= r["p_a"]
    assert total_over(sc, 5.5) == pytest.approx(1.0)   # at least 6 legs in a first-to-6
    assert total_over(sc, 10.5) == pytest.approx(sum(p for (a, b), p in sc.items() if a + b == 11))


def test_180s_probabilities_sum():
    r = match_distribution(*hold_break(98, 96), Format.best_of(11, "legs"))
    o = oneeighties(r["legs"], 98, 96)
    assert o["total_pmf"].sum() == pytest.approx(1.0, abs=1e-6)
    assert o["most_a"] + o["most_b"] + o["most_tie"] == pytest.approx(1.0, abs=1e-6)


def test_devig_methods_sum_to_one():
    for f in (devig_proportional, devig_power, devig_shin):
        p1, p2 = f(1.30, 3.40)
        assert p1 + p2 == pytest.approx(1.0, abs=1e-9)
        assert p1 > 0.7


def test_name_keys():
    assert full_key("Raymond van Barneveld") == full_key("van-barneveld-raymond")
    assert initial_key("van Barneveld R.") == initial_key_from_full("Raymond van Barneveld")
    assert initial_key("Littler L.") == initial_key_from_full("Luke Littler")
