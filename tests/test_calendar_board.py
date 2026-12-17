import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from darts import calendar as C
from darts.markov import Format
from scripts import board as B
from scripts import grade_picks as G
from scripts import render_calendar as RC

UTC = "UTC"


@pytest.fixture(scope="module")
def cal():
    return C.load()


def ts(s):
    return pd.Timestamp(s, tz=UTC)


def test_calendar_rows_parse(cal):
    assert (cal.start <= cal.end).all()
    for _, r in cal.iterrows():
        ZoneInfo(r["tz"])
        C.session_starts(r)                      # every session time parses
        assert r["model"] in RC.BOARD
        assert r["kind"] in C.KIND_RX or r["kind"] in ("protour", "worldcup")
        assert r["format_rule"] in ("wc", "legs6", "pl_finals", "eurotour", "worldseries", "manual", "none")


def test_find_row(cal):
    assert C.find_row(cal, "Premier League", ts("2027-02-04T19:00Z"))["event"] == "Premier League Night 1"
    assert C.find_row(cal, "ANZ Premier League", ts("2027-02-04T19:00Z")) is None
    assert C.find_row(cal, "PDC European Tour - Baltic Sea Darts Open", ts("2027-02-13T12:00Z"))["event"] == "European Tour 1"
    assert C.find_row(cal, "PDC World Championship", ts("2026-12-21T19:00Z"))["format"] == "bo5 sets"
    assert C.find_row(cal, "PDC European Tour - Baltic Sea Darts Open", ts("2027-02-17T12:00Z")) is None


def _fx(i, start, a, b):
    return {"fixtureId": f"f{i}", "start": ts(start), "p1": a, "p2": b}


def test_eurotour_late_rounds(cal):
    row = C.find_row(cal, "PDC European Tour - X Darts Open", ts("2027-02-14T17:00Z"))
    qf = [_fx(i, f"2027-02-14T{17 + i // 2}:{30 * (i % 2):02d}Z", 2 * i, 2 * i + 1) for i in range(4)]
    sf = [_fx(4, "2027-02-14T20:00Z", 0, 2), _fx(5, "2027-02-14T20:30Z", 4, 6)]
    fin = [_fx(6, "2027-02-14T21:30Z", 0, 4)]
    r3 = _fx(9, "2027-02-14T11:00Z", 20, 21)            # afternoon round 3
    allf = qf + sf + fin + [r3]
    got = {f["fixtureId"]: C.infer_format(row, f, allf)[0] for f in allf}
    assert [got[f"f{i}"].first_to for i in range(7)] == [6, 6, 6, 6, 7, 7, 8]
    assert got["f9"].first_to == 6
    # semi-finals alone (quarter-finals not listed): format unknown
    assert C.infer_format(row, sf[0], sf + fin)[0] is None
    # Saturday: first to 6
    sat = _fx(10, "2027-02-13T18:00Z", 30, 31)
    assert C.infer_format(row, sat, [sat])[0].first_to == 6


def test_pl_finals_and_nights(cal):
    fin = C.find_row(cal, "Premier League", ts("2027-05-27T19:00Z"))
    fx = [_fx(0, "2027-05-27T19:00Z", 1, 2), _fx(1, "2027-05-27T19:45Z", 3, 4), _fx(2, "2027-05-27T21:00Z", 1, 3)]
    assert [C.infer_format(fin, f, fx)[0].first_to for f in fx] == [10, 10, 11]
    night = C.find_row(cal, "Premier League", ts("2027-02-11T19:00Z"))
    assert C.infer_format(night, fx[0] | {"start": ts("2027-02-11T19:00Z")}, [])[0].first_to == 6


def test_knockout_needs_distinct_first_round():
    fx = [_fx(i, f"2027-01-15T1{i}:00Z", 0, i + 1) for i in range(4)]   # player 0 repeats
    assert C.knockout_rounds(fx, [(4, 6), (2, 7), (1, 8)]) == {}


def test_render_times_handle_dst(cal):
    munich = cal[cal.event == "European Tour 5"].iloc[0]
    assert RC.starts(munich, RC.ET) == "Sat 8:00am, 2:00pm · Sun 7:00am, 1:00pm · Mon 6:00am, 12:00pm\\*"
    wc_final = cal[cal.event == "World Championship: Final"].iloc[0]
    assert RC.starts(wc_final, RC.UK) == "8:00pm"
    assert "TBC" == RC.starts(cal[cal.event == "UK Open"].iloc[0], RC.ET)


def test_genuine_pairs_and_impossible_lines():
    g = pd.DataFrame({"book": ["bet365"] * 4 + ["fanduel"] * 2,
                      "marketId": [1, 1, 2, 2, 3, 3], "outcomeId": [10, 11, 20, 21, 30, 31],
                      "price": [1.9, 1.9, 1.05, 1.05, 1.5, 2.6],
                      "marketType": ["spreads"] * 4 + ["totals"] * 2,
                      "line": [-1.5, -1.5, -5.5, -5.5, 4.0, 4.0], "side_idx": [0, 1, 0, 1, 0, 1]})
    kept = B.genuine_pairs(g)
    assert set(kept.marketId) == {1, 3}                  # market 2 sums to 1.90: pseudo-pair
    dist = {"score": {(6, 0): .2, (6, 3): .3, (4, 6): .3, (2, 6): .2}, "legs": {}}
    rows = B.price_lines(kept, Format(unit="legs", first_to=6), dist, "A", "B")
    assert {r["marketId"] for r in rows} == {1}          # total 4.0: every score is over
    a = next(r for r in rows if r["outcomeId"] == 10)    # A -1.5 wins on 6-0, 6-3
    assert a["fair_p"] == pytest.approx(0.5)


def test_lines_fit():
    g = pd.DataFrame({"marketType": ["spreads", "totals"], "line": [-6.5, 10.5]})
    assert not B.lines_fit(g, Format(unit="legs", first_to=6))
    assert B.lines_fit(g, Format(unit="legs", first_to=7))


def test_log_picks_dedupes(tmp_path):
    b = pd.DataFrame({"fixtureId": ["x", "x", "x"], "tournamentId": 1, "tournament": "T", "event": "premier",
                      "start": [ts("2027-02-04T19:00Z")] * 3, "p1": "A", "p2": "B", "format": "first to 6 legs",
                      "book": ["bet365", "bet365", "model"], "marketId": [1, 1, None],
                      "outcomeId": [10, 11, None], "market": ["spreads", "spreads", "moneyline"],
                      "line": -1.5, "side": "s", "unit": "legs", "price": [2.0, 1.8, None],
                      "fair_p": [.55, .45, .6], "ev": [.10, -.19, None], "backtested": [True, True, None]})
    p = tmp_path / "picks.csv"
    now = ts("2027-02-04T18:00Z")
    assert B.log_picks(b, now, p) == 1
    assert B.log_picks(b, now, p) == 0
    d = pd.read_csv(p)
    assert d.tier.tolist() == ["log"] and d.minutes_to_start.tolist() == [60]


def test_grade_rows():
    rows = pd.DataFrame({"book": ["bet365"] * 4, "outcomeId": [10, 11, 20, 30], "price": [2.0, 1.9, 2.2, 1.8],
                         "result": None, "pnl": None, "graded_at": None, "close_price": None,
                         "close_fair_p": None, "clv": None, "ev_close": None})
    res = {0: "WIN", 1: "LOSE", 2: "PUSH", 3: None}
    closes = {("bet365", 10): 1.8, ("bet365", 11): 2.0}
    out = G.grade_rows(rows, res, closes, {10: 11, 11: 10}, "now")
    assert out.pnl.tolist()[:3] == [1.0, -1.0, 0.0]
    assert pd.isna(out.result.iloc[3])                   # unfinished waits
    assert out.clv.iloc[0] == pytest.approx(2.0 / 1.8 - 1, abs=1e-4)
    fair = (1 / 1.8) / (1 / 1.8 + 1 / 2.0)
    assert out.ev_close.iloc[0] == pytest.approx(fair * 2.0 - 1, abs=1e-4)


def test_results_from_scores_in_each_unit():
    # Humphries 3-0 Bates in sets, 9-2 in legs (sets 3-0, 3-2, 3-0)
    s = {"scores": {"periods": {"p1": {"participant1Score": 3, "participant2Score": 0},
                                "p2": {"participant1Score": 3, "participant2Score": 2},
                                "p3": {"participant1Score": 3, "participant2Score": 0},
                                "result": {"participant1Score": 3, "participant2Score": 0}}}}
    final, legs = G.parse_scores(s)
    assert final == (3, 0) and legs == (9, 2)
    base = {"p1": "Humphries, Luke", "p2": "Bates, Owen", "format": "first to 3 sets"}
    def r(side, unit, **kw):
        return pd.Series({**base, "side": side, "unit": unit, "pick_side": None, "pick_line": None, **kw})
    assert G.result_from_score(r("over 3.5 sets", "sets"), final, legs) == "LOSE"
    assert G.result_from_score(r("over 10.5 legs", "legs"), final, legs) == "WIN"   # FanDuel leg line
    assert G.result_from_score(r("Bates, Owen +2.5 sets", "sets"), final, legs) == "LOSE"
    assert G.result_from_score(r("Bates, Owen +7.0 legs", "legs"), final, legs) == "PUSH"
    assert G.result_from_score(r("x", "legs", pick_side="p1", pick_line=-6.5), final, legs) == "WIN"
    # unfinished: nobody has reached 3 sets
    assert G.result_from_score(r("over 3.5 sets", "sets"), (2, 1), (8, 5)) is None


def test_settlement_parse():
    s = {"markets": {"1950": {"outcomes": {"1950": {"players": {"0": {"result": "WIN"}}},
                                           "1951": {"players": {"0": {"result": "LOSE"}}}}}}}
    assert G.parse_settlements(s) == {1950: "WIN", 1951: "LOSE"}
