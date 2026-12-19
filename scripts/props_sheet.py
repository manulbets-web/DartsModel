"""Fair-odds sheet for prop markets, for every match on a board.

Reads a board CSV (its `model` rows carry the blended win chance and format), rebuilds each
match's distribution exactly as the board does, and prices the props in darts/props.py.
No API calls.  scripts/board.py runs this after each board.

    python scripts/props_sheet.py                       # newest board CSV
    python scripts/props_sheet.py reports/board/board_20261219T1131Z.csv
Writes reports/board/props_latest.md and props_<stamp>.csv.

Prices seen at a book (from a screenshot) go in logs/prop_quotes.csv with
    python scripts/props_sheet.py --score
which fills each quote's fair chance and EV from the newest props CSV and writes reports/prop_quotes.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts.markets import fit_to_market  # noqa: E402
from darts.markov import Format  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import american, pct  # noqa: E402
from darts.props import load_params, price  # noqa: E402

REP = ROOT / "reports" / "board"
QUOTES = ROOT / "logs" / "prop_quotes.csv"
MANUAL = REP / "props_manual.csv"
QCOLS = ["seen_utc", "fixtureId", "p1", "p2", "book", "market", "selection", "line", "american", "fair_p", "ev", "grade", "result", "pnl", "fair_p_v1"]
GROUPS = [("model", "From the match model"), ("player data", "180s (each player's own rate, Darts Nightly data)"),
          ("rough", "Checkouts, bullseyes, nine-darter, first dart (rough)")]


def parse_format(label: str) -> Format | None:
    m = re.match(r"first to (\d+) (legs|sets)", str(label))
    return Format(unit=m.group(2), first_to=int(m.group(1))) if m else None


def fair_american(p: float) -> str:
    return american(1 / p) if 0 < p < 1 else ""


def fixture_rows(base: dict, fair_p: float, mu1: float, mu2: float, n1: float, n2: float, sd: float, fmt: Format,
                 leg, pp, shift: float, dist: dict) -> list[dict]:
    """Prop rows for one match, from the distribution the board already pinned to the moneyline."""
    mid, gap = 0.5 * (mu1 + mu2), (mu1 - mu2) + shift
    head = {**{k: base[k] for k in ("fixtureId", "tournament", "start", "p1", "p2", "format")}, "win_p1": fair_p,
            "rated_matches_p1": round(float(n1), 1), "rated_matches_p2": round(float(n2), 1)}
    return [{**head, **row} for row in price(base["p1"], base["p2"], full_key(base["p1"]), full_key(base["p2"]),
                                             mid + gap / 2, mid - gap / 2, sd, fmt, leg, dist, pp)]


def build_rows(b: pd.DataFrame, model=None, fmts: dict | None = None) -> pd.DataFrame:
    import board as B
    leg, rp, offsets, R = model or B.load_model()
    pp = load_params()
    today = np.datetime64(dt.date.today())
    out = []
    for r in b[b.book == "model"].itertuples():
        fmt = (fmts or {}).get(r.fixtureId) or parse_format(r.format)
        if fmt is None:
            continue
        off = offsets.get(r.event if isinstance(r.event, str) else "", 0.0)
        mu1, n1 = R.rating(full_key(r.p1), today); mu2, n2 = R.rating(full_key(r.p2), today)
        mu1 += off; mu2 += off
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (n1 + n2) + rp.n0))
        shift, dist = fit_to_market(r.fair_p, mu1, mu2, sd, fmt, leg)
        out += fixture_rows(r._asdict(), r.fair_p, mu1, mu2, n1, n2, sd, fmt, leg, pp, shift, dist)
    return pd.DataFrame(out)


def price_manual(fixture_id: str, p1: str, p2: str, win_p1: float, fmt_label: str, event: str, start: str) -> None:
    """Price a match that is not on the board (a player the board has no rating for) from a win chance
    given by hand, usually a book's no-vig moneyline. Appended to props_manual.csv; --score reads it."""
    import board as B
    leg, rp, offsets, R = B.load_model()
    today = np.datetime64(dt.date.today())
    fmt = parse_format(fmt_label)
    off = offsets.get(event, 0.0)
    mu1, n1 = R.rating(full_key(p1), today); mu2, n2 = R.rating(full_key(p2), today)
    mu1 += off; mu2 += off
    sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (n1 + n2) + rp.n0))
    shift, dist = fit_to_market(win_p1, mu1, mu2, sd, fmt, leg)
    base = {"fixtureId": fixture_id, "tournament": "", "start": start, "p1": p1, "p2": p2, "format": fmt_label}
    t = pd.DataFrame(fixture_rows(base, win_p1, mu1, mu2, n1, n2, sd, fmt, leg, load_params(), shift, dist))
    if MANUAL.exists():
        old = pd.read_csv(MANUAL)
        t = pd.concat([old[old.fixtureId != fixture_id], t], ignore_index=True)
    t.to_csv(MANUAL, index=False)


def _short(name: str) -> str:
    return str(name).split(",")[0]


def markdown(t: pd.DataFrame, stamp: str) -> str:
    L = [f"# Prop fair odds {stamp}\n",
         "The model's fair price for prop markets on each upcoming match, with no margin. A book price is worth a look only "
         "when its odds are better than Fair odds by more than the model's own error; books take 6% to 19% on these markets.\n",
         "Trust differs by section. The match-model rows come from the same engine as the board. The 180s rows use each player's "
         "own 180s per visit since 2024, independent of any book. The checkout rows use league-wide rates tilted by the player's "
         "level, fitted on real match statistics. First dart and bullseye rows come from 214 matches with every dart recorded and "
         "are rough. Combination specials are priced on request by simulation (reports/special_quotes.md).\n",
         "180, checkout, bullseye and nine-dart rates are adapted from Darts Nightly (dartsnightly.com), CC BY 4.0.\n"]
    t = t.assign(_s=pd.to_datetime(t.start, utc=True)).sort_values(["_s", "fixtureId"], kind="stable")
    for _fid, g in t.groupby("fixtureId", sort=False):
        h = g.iloc[0]
        when = h._s.tz_convert("America/New_York").strftime("%a %d %b %H:%M")
        L.append(f"## {_short(h.p1)} v {_short(h.p2)}\n")
        thin = [n for n, k in ((h.p1, h.rated_matches_p1), (h.p2, h.rated_matches_p2)) if k < 5]
        L.append(f"{when} ET, {h.tournament}, {h.format}. {_short(h.p1)} to win {pct(h.win_p1)}. "
                 f"Expected 180s: {_short(h.p1)} {h.exp_180s_p1:.1f}, {_short(h.p2)} {h.exp_180s_p2:.1f}."
                 + (f" Thin history for {', '.join(_short(n) for n in thin)}: treat every row as rough." if thin else "") + "\n")
        for grade, title in GROUPS:
            s = g[(g.grade == grade) & g.show.astype(bool)]
            if not len(s):
                continue
            sel = [f"{_short(x) if x in (h.p1, h.p2) else x.replace(h.p1, _short(h.p1)).replace(h.p2, _short(h.p2))}"
                   + ("" if pd.isna(ln) else f" {ln:g}") for x, ln in zip(s.selection, s.line)]
            mk = [m.replace(h.p1, _short(h.p1)).replace(h.p2, _short(h.p2)) for m in s.market]
            d = pd.DataFrame({"Market": mk, "Selection": sel, "Fair %": s.fair_p.map(pct), "Fair odds": s.fair_p.map(fair_american)})
            d.loc[d.Market.duplicated(), "Market"] = ""
            L.append(f"**{title}**\n")
            L.append(d.to_markdown(index=False, disable_numparse=True, colalign=["left", "left", "right", "right"]) + "\n")
    return "\n".join(L)


def write(t: pd.DataFrame, stamp: str) -> pd.DataFrame:
    if len(t):
        t.to_csv(REP / f"props_{stamp}.csv", index=False)
        (REP / "props_latest.md").write_text(markdown(t, stamp))
    return t


def score_quotes() -> None:
    """Fill fair chance and EV for logged book quotes that have none, from the newest props CSV."""
    q = pd.read_csv(QUOTES, dtype={"american": str})
    props = pd.read_csv(sorted(REP.glob("props_2*.csv"))[-1])
    if MANUAL.exists():                                      # matches priced by hand (not on the board)
        props = pd.concat([props, pd.read_csv(MANUAL)], ignore_index=True)
    key = lambda d: d.fixtureId.astype(str) + "|" + d.market + "|" + d.selection + "|" + d.line.fillna(-1).astype(float).round(1).astype(str)
    look = dict(zip(key(props), zip(props.fair_p, props.grade)))
    q["grade"] = q.grade.astype(object)
    for i, k in zip(q.index, key(q.assign(selection=q.selection.replace({"under": "over", "no": "yes"})))):
        if pd.isna(q.at[i, "fair_p"]) and k in look:
            a = float(q.at[i, "american"])
            dec = 1 + (a / 100 if a > 0 else 100 / -a)
            fair = 1 - look[k][0] if q.at[i, "selection"] in ("under", "no") else look[k][0]
            q.at[i, "fair_p"], q.at[i, "grade"] = fair, look[k][1]
            q.at[i, "ev"] = fair * dec - 1
    q.to_csv(QUOTES, index=False)
    d = pd.DataFrame({"Seen (UTC)": q.seen_utc, "Match": q.p1.map(_short) + " v " + q.p2.map(_short), "Book": q.book, "Market": q.market,
                      "Selection": q.selection + q.line.map(lambda v: "" if pd.isna(v) else f" {v:g}"),
                      "Odds": q.american.map(lambda a: a if str(a).startswith("-") else f"+{str(a).lstrip('+')}"),
                      "Fair %": q.fair_p.map(pct), "EV": q.ev.map(lambda v: pct(v, signed=True)), "Trust": q.grade.fillna(""),
                      "Result": q.result.fillna("")})
    n = q.fair_p.notna().sum()
    txt = ["# Prop quotes seen at books\n",
           f"{len(q)} prices logged from screenshots, {n} matched to a model price. Nothing here is a pick: this is the forward record "
           "that will show, once results are filled in, whether the prop prices are any good.\n",
           d.to_markdown(index=False, disable_numparse=True)]
    (ROOT / "reports" / "prop_quotes.md").write_text("\n".join(txt) + "\n")
    print(f"{len(q)} quotes, {n} priced")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?")
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--manual", nargs=7, metavar=("ID", "P1", "P2", "WIN_P1", "FORMAT", "EVENT", "START"),
                    help="price a match that is not on the board from a win chance given by hand")
    a = ap.parse_args()
    if a.manual:
        m = a.manual
        price_manual(m[0], m[1], m[2], float(m[3]), m[4], m[5], m[6]); return
    if a.score:
        score_quotes(); return
    f = pathlib.Path(a.board) if a.board else sorted(REP.glob("board_2*.csv"))[-1]
    stamp = re.search(r"board_(\w+)\.csv", f.name).group(1)
    t = write(build_rows(pd.read_csv(f)), stamp)
    print(f"{t.fixtureId.nunique()} matches, {len(t)} prices -> {REP / 'props_latest.md'}")


if __name__ == "__main__":
    main()
