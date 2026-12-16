import datetime as dt
import pathlib

from scrapers.oddsportal import parse_page
from scrapers.wikipedia import parse_wikitext

FIX = pathlib.Path(__file__).parent / "fixtures"


def test_wikipedia_bracket_formats():
    txt = (FIX / "bracket_snippet.txt").read_text()
    rows = parse_wikitext("2026 World Matchplay", txt)
    assert len(rows) == 2
    r = rows[0]
    assert r["p1"] == "Luke Littler" and r["p1_avg"] == 109.53
    assert r["first_to"] == 10 and r["unit"] == "legs" and r["date"] == "2026-07-20"


def test_oddsportal_rows():
    html = (FIX / "oddsportal_snippet.html").read_text()
    rows = parse_page(html, "t", "s", "u", today=dt.date(2026, 12, 16))
    assert rows and rows[0]["p1"] == "Rock J." and rows[0]["o1"] == "1.22"
    assert rows[0]["p1_slug"] == "rock-josh" and rows[0]["s2"] == "3"
