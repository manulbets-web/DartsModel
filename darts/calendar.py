"""Event calendar (data/calendar.csv): dates, session start times and format rules.

The calendar is the board's list of what it may price. A fixture from OddsPapi is
priced only if its tournament name matches a calendar row's kind and its local
start date falls inside that row's dates. The row's `format_rule` then gives the
match format:

  wc           World Championship round by date (sets; watch only)
  legs6        every match first to 6 legs (Premier League league nights)
  pl_finals    Premier League Finals Night: two semi-finals first to 10, final first to 11
  eurotour     first to 6 legs; on the last day's evening session the quarter-finals
               are first to 6, semi-finals first to 7, final first to 8
  worldseries  day 1 first to 6; last day quarter-finals 6, semi-finals 7, final 8
  manual       formats vary by round: priced only with --format
  none         not priced

`sessions` holds local start times by day: `*=13:00,19:00;L=12:00,18:00` means
13:00 and 19:00 every day, 12:00 and 18:00 on the last day; `0=`, `1=` ... name a
day by its offset from the start date.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
from zoneinfo import ZoneInfo

import pandas as pd

from darts.markov import Format

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "calendar.csv"

# OddsPapi tournament names for each calendar kind
KIND_RX = {
    "wc": r"World Championship",
    "premier": r"^Premier League$",
    "eurotour": r"European Tour|Darts Open|Darts Trophy|Darts Grand Prix|Darts Championship|Grand Prix de France",
    "worldseries": r"World Series of Darts - (?!Finals)|Darts Masters",
    "masters": r"^World Masters$",
    "ukopen": r"UK Open",
    "matchplay": r"^World Matchplay$",
    "grandprix": r"World Grand Prix",
    "grandslam": r"Grand Slam",
    "pcf": r"Players Championship Finals",
    "euro_champ": r"^European Championship$",
    "wsfinals": r"World Series of Darts - Finals",
    "euro_open": r"^European Open$",
}

# 2026/27 World Championship rounds by last date (best of N sets)
WC_ROUNDS = [("2026-12-19", 5), ("2026-12-23", 5), ("2026-12-29", 7), ("2026-12-30", 7),
             ("2027-01-01", 9), ("2027-01-02", 11), ("2027-01-03", 13)]
# knockout finishing sessions: (matches in round, legs to win) in round order
FINAL_SESSION = {"eurotour": [(4, 6), (2, 7), (1, 8)],
                 "worldseries": [(4, 6), (2, 7), (1, 8)],
                 "pl_finals": [(2, 10), (1, 11)]}
EVENING_FROM = dt.time(17, 30)   # European Tour last-day evening session (local)


def load(path: pathlib.Path = PATH) -> pd.DataFrame:
    c = pd.read_csv(path, dtype=str, keep_default_na=False)
    c["start"] = pd.to_datetime(c.start).dt.date
    c["end"] = pd.to_datetime(c.end).dt.date
    return c


def day_times(row) -> list[tuple[dt.date, list[str]]]:
    """[(local date, ['13:00', '19:00']), ...] for every day of the event."""
    spec: dict[str, list[str]] = {}
    for part in filter(None, (row["sessions"] or "").split(";")):
        k, v = part.split("=")
        spec[k.strip()] = [t.strip() for t in v.split(",") if t.strip()]
    n = (row["end"] - row["start"]).days + 1
    out = []
    for i in range(n):
        key = "L" if i == n - 1 and "L" in spec else str(i)
        out.append((row["start"] + dt.timedelta(days=i), spec.get(key, spec.get("*", []))))
    return out


def session_starts(row) -> list[dt.datetime]:
    """Session start times as aware datetimes in the row's local time zone."""
    tz = ZoneInfo(row["tz"])
    return [dt.datetime.combine(d, dt.time.fromisoformat(t), tzinfo=tz)
            for d, ts in day_times(row) for t in ts]


def find_row(cal: pd.DataFrame, tournament: str, start_utc: pd.Timestamp):
    """The calendar row a fixture belongs to, or None."""
    for _, r in cal.iterrows():
        rx = KIND_RX.get(r["kind"])
        if not rx or not re.search(rx, tournament or ""):
            continue
        local = start_utc.tz_convert(r["tz"]).date()
        if r["start"] <= local <= r["end"]:
            return r
    return None


def wc_format(local_date: dt.date) -> Format:
    d = local_date.isoformat()
    for last_day, bo in WC_ROUNDS:
        if d <= last_day:
            return Format.best_of(bo, "sets", final_set_two_clear=True)
    return Format.best_of(13, "sets", final_set_two_clear=True)


def knockout_rounds(fixtures: list[dict], schedule: list[tuple[int, int]]) -> dict[str, int]:
    """Legs-to-win for each fixture of a finishing session, by start order.

    `fixtures` are every fixture of the session (finished ones included) with keys
    fixtureId, start, p1, p2. The first round must be fully visible and its matches
    must involve distinct players (a later-round match always repeats a player from
    an earlier one); otherwise nothing is returned and the caller treats the format
    as unknown.
    """
    fx = sorted(fixtures, key=lambda f: (f["start"], f["fixtureId"]))
    n0 = schedule[0][0]
    first = fx[:n0]
    players = {p for f in first for p in (f["p1"], f["p2"])}
    if len(first) < n0 or len(players) != 2 * n0:
        return {}
    out, i = {}, 0
    for n, ft in schedule:
        for f in fx[i:i + n]:
            out[f["fixtureId"]] = ft
        i += n
    return out


def infer_format(row, fixture: dict, same_event: list[dict]) -> tuple[Format | None, str]:
    """(format, note) for one fixture; format None when it cannot be told.

    `same_event` holds every fixture of the same calendar row seen in the OddsPapi
    window (any status), as dicts with fixtureId, start (UTC Timestamp), p1, p2.
    """
    rule = row["format_rule"]
    tz = row["tz"]
    local = fixture["start"].tz_convert(tz)
    if rule == "wc":
        return wc_format(local.date()), "wc round by date"
    if rule == "legs6":
        return Format(unit="legs", first_to=6), "first to 6"
    if rule in FINAL_SESSION or rule == "eurotour":
        sched = FINAL_SESSION.get(rule) or FINAL_SESSION["eurotour"]
        last_day = local.date() == row["end"]
        in_final = (rule == "pl_finals") or (last_day and (rule == "worldseries" or local.time() >= EVENING_FROM))
        if not in_final:
            return Format(unit="legs", first_to=6), "first to 6"

        def same_session(f):
            t = f["start"].tz_convert(tz)
            return t.date() == row["end"] and (rule != "eurotour" or t.time() >= EVENING_FROM)
        ft = knockout_rounds([f for f in same_event if same_session(f)], sched).get(fixture["fixtureId"])
        if ft is None:
            return None, "late round not identified"
        return Format(unit="legs", first_to=ft), f"first to {ft} (late round)"
    return None, f"format rule '{rule}'"
