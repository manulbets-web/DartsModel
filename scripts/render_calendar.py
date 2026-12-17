"""Write the upcoming-events calendar into README.md (between the calendar markers).

    python scripts/render_calendar.py            # events ending today or later
    python scripts/render_calendar.py --today 2027-02-01

Start times are shown in US Eastern and UK time, worked out per day from each
event's local session times (so daylight-saving changes are handled).
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import calendar as C  # noqa: E402

README = ROOT / "README.md"
START, END = "<!-- calendar:start -->", "<!-- calendar:end -->"
ET, UK = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")
BOARD = {"log": "Log picks (legs)", "watch": "Watch only (sets)", "manual": "Manual `--format`",
         "sets": "Not priced (sets)", "none": "Not modelled"}


def _clock(t: dt.datetime) -> str:
    h = t.hour % 12 or 12
    return f"{h}:{t.minute:02d}{'am' if t.hour < 12 else 'pm'}"


def _days(a: dt.date, b: dt.date) -> str:
    if a == b:
        return f"{a:%a} {a.day} {a:%b}"
    if a.month == b.month:
        return f"{a:%a} {a.day} – {b:%a} {b.day} {b:%b}"
    return f"{a:%a} {a.day} {a:%b} – {b:%a} {b.day} {b:%b}"


def starts(row, tz: ZoneInfo) -> str:
    """'Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm' style, grouping days with equal times."""
    groups: list[list] = []            # [[first_day, last_day, text], ...]
    for d, ts in C.day_times(row):
        if not ts:
            continue
        local = ZoneInfo(row["tz"])
        txt = ", ".join(_clock(dt.datetime.combine(d, dt.time.fromisoformat(t), tzinfo=local).astimezone(tz))
                        for t in ts)
        if groups and groups[-1][2] == txt and (d - groups[-1][1]).days == 1:
            groups[-1][1] = d
        else:
            groups.append([d, d, txt])
    if not groups:
        return "TBC"
    one_day = row["start"] == row["end"]
    parts = []
    for a, b, txt in groups:
        if one_day:
            parts.append(txt)
        elif len(groups) == 1 and (b - a).days >= 2:
            parts.append(f"daily {txt}")
        else:
            parts.append(f"{a:%a}{'–' + format(b, '%a') if b != a else ''} {txt}")
    s = " · ".join(parts)
    return s + ("\\*" if row["times"] == "pattern" else "")


def render(today: dt.date) -> str:
    cal = C.load()
    up = cal[cal.end >= today].sort_values(["start", "end"])
    main, floor = up[up.kind != "protour"], up[up.kind == "protour"]
    out = [f"_Updated {today:%a} {today.day} {today:%b %Y}. Start times are the first match of each "
           "session; ET is US Eastern._\n",
           "| Dates | Event | Where | Format | Starts (ET) | Starts (UK) | Board |",
           "|---|---|---|---|---|---|---|"]
    year = None
    for _, r in main.iterrows():
        if r["start"].year != year:
            year = r["start"].year
            out.append(f"| **{year}** | | | | | | |")
        out.append(f"| {_days(r['start'], r['end'])} | {r['event']} | {r['where']} | {r['format']} | "
                   f"{starts(r, ET)} | {starts(r, UK)} | {BOARD.get(r['model'], r['model'])} |")
    out += ["",
            "\\* Last season's session times for this event; the PDC confirms each schedule nearer "
            "the date. TBC: not yet published.",
            "",
            "**Board** says what `scripts/board.py` does with the event: _Log picks_ prices "
            "handicaps and totals and logs bets above +3% EV for paper trading; _Watch only_ "
            "prices sets matches but logs them as a separate, unbacked tier; _Manual_ events "
            "change format by round, so they are priced only when run with `--format BEST_OF legs`.",
            ""]
    if len(floor):
        out += ["<details><summary>Players Championship (floor) events</summary>\n",
                "| Dates | Events | Where |", "|---|---|---|"]
        out += [f"| {_days(r['start'], r['end'])} | {r['event']} | {r['where']} |" for _, r in floor.iterrows()]
        out += ["", "</details>", ""]
    out.append("Sources: PDC 2027 calendar as reported by Sky Sports (25 Sep 2026 and Dec 2026), "
               "Premier League schedule (Flashscore, Sky Sports), World Championship daily schedule "
               "(bet365 News, 30 Nov 2026), Bahrain Darts Masters (News of Bahrain), Dubai Darts "
               "Masters (Platinumlist). Other 2027 World Series events are not announced yet. "
               "Edit `data/calendar.csv` to change anything here.")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", type=dt.date.fromisoformat,
                    default=dt.datetime.now(ET).date())
    a = ap.parse_args()
    text = README.read_text()
    block = f"{START}\n{render(a.today)}\n{END}"
    if START in text:
        text = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        raise SystemExit(f"README.md has no {START} marker")
    README.write_text(text)
    print("calendar written:", a.today)


if __name__ == "__main__":
    main()
