"""Live board: upcoming matches' book lines vs the pinned model, with pick logging.

Runs on GitHub Actions (OddsPapi is reachable there). Quota per run: one
`/fixtures` request for the next 48 hours plus one `/odds-by-tournaments`
request per bookmaker (three), so 4 of the free plan's 250 a month.

What it prices: every upcoming PDC fixture whose tournament and date match a row
of `data/calendar.csv`. The row gives the match format (by event, and for the
last sessions of European Tour, World Series and Premier League Finals nights,
by round, worked out from the order of that session's fixtures). `--format`
overrides it, for events whose format changes by round (UK Open, Matchplay ...).

For every fixture:
  * players' ratings from all Wikipedia matches to date (event offset applied)
  * parent: median de-vigged moneyline across books, blended 80/20 with model
  * every genuine two-way handicap / total line each book quotes is priced off the
    pinned distribution (pseudo-pairs, one-sided quotes and lines no score can
    decide are dropped, as in the backtest)
  * most 180s priced with the prior 180 rate (flagged: not calibrated)

Picks (EV above +3% on a handicap or total) are appended to logs/picks.csv,
once per line, at the first price seen: tier `log` for legs-format lines with
a known format (the backtested angle), tier `watch` for the rest.

    python scripts/board.py                              # everything in the next 48 h
    python scripts/board.py --tournament 670 --format 19 legs
      -> reports/board/board_<UTC timestamp>.csv, board_latest.md, logs/picks.csv
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from darts import calendar as C  # noqa: E402
from darts import data as D  # noqa: E402
from darts.leg_model import LegParams  # noqa: E402
from darts.markets import fit_to_market  # noqa: E402
from darts.props import load_params  # noqa: E402
from darts.markov import Format  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import american, devig_power, inv_logit, logit, pct  # noqa: E402
from darts.ratings import RatingParams, Ratings, win_prob  # noqa: E402
from scrapers.oddspapi import DARTS, SKIP_TOURNAMENT, Api  # noqa: E402

from props_sheet import fixture_rows, write as write_props  # noqa: E402

REP = ROOT / "reports" / "board"
LOG = ROOT / "logs" / "picks.csv"
BOOKS = ["bet365", "fanduel", "draftkings"]
MARKET_WEIGHT = 0.8
EV_MIN = 0.03
PICK_COLS = ["pick_id", "logged_at", "minutes_to_start", "fixtureId", "tournamentId", "tournament",
             "event", "start", "p1", "p2", "format", "book", "marketId", "outcomeId", "market", "line",
             "side", "pick_side", "pick_line", "unit", "price", "fair_p", "ev", "tier",
             "close_price", "close_fair_p", "clv", "ev_close", "result", "pnl", "graded_at"]


def fmt_label(f: Format | None) -> str:
    return "" if f is None else f"first to {f.first_to} {f.unit}"


def load_model():
    s = json.load(open(ROOT / "reports" / "backtest_summary.json"))
    leg = LegParams(**s["leg_params"])
    rp = RatingParams(**{k: v for k, v in s["rating_params"].items() if k in RatingParams.__annotations__})
    offsets = s["info"].get("event_offsets", {})
    w = D.load_wikipedia().dropna(subset=["p1_avg", "p2_avg"])
    R = Ratings(rp)
    for r in w.itertuples():
        o = offsets.get(r.event, 0.0)
        R.add(r.id1, r.date, r.p1_avg - o)
        R.add(r.id2, r.date, r.p2_avg - o)
    return leg, rp, offsets, R


def discover(api: Api, hours: float, tournaments: set[int] | None) -> pd.DataFrame:
    """Every non-skipped darts fixture from 14 h ago to `hours` ahead (any status)."""
    now = pd.Timestamp.now(tz="UTC")
    fx = api.get("/fixtures", sportId=DARTS, **{
        "from": (now - pd.Timedelta(hours=14)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": (now + pd.Timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    rows = []
    for f in fx:
        name = f.get("tournamentName") or ""
        if SKIP_TOURNAMENT.search(name) or (tournaments and f.get("tournamentId") not in tournaments):
            continue
        rows.append({"fixtureId": f["fixtureId"], "tournamentId": f.get("tournamentId"), "tournament": name,
                     "start": pd.Timestamp(f["startTime"]), "statusId": f.get("statusId"),
                     "p1": f.get("participant1Name"), "p2": f.get("participant2Name"),
                     "p1id": f.get("participant1Id"), "p2id": f.get("participant2Id")})
    return pd.DataFrame(rows)


def attach_format(fx: pd.DataFrame, cal: pd.DataFrame, override: Format | None) -> pd.DataFrame:
    """Calendar row, event kind and match format for each fixture."""
    rows = {f.fixtureId: C.find_row(cal, f.tournament, f.start) for f in fx.itertuples()}
    fx = fx.assign(cal_idx=[None if rows[i] is None else rows[i].name for i in fx.fixtureId])
    out = []
    for f in fx.itertuples():
        r = rows[f.fixtureId]
        if override is not None:
            fmt, note = override, "--format"
        elif r is None:
            continue
        else:
            same = [{"fixtureId": g.fixtureId, "start": g.start, "p1": g.p1id, "p2": g.p2id}
                    for g in fx[fx.cal_idx == f.cal_idx].itertuples()]
            fmt, note = C.infer_format(r, {"fixtureId": f.fixtureId, "start": f.start}, same)
            if fmt is None and r["format_rule"] == "none":
                continue
        out.append({**f._asdict(), "kind": None if r is None else r["kind"],
                    "event_name": None if r is None else r["event"], "fmt": fmt, "fmt_note": note})
    return pd.DataFrame(out).drop(columns=["Index", "cal_idx"], errors="ignore")


def collect(api: Api, fixtures: pd.DataFrame) -> pd.DataFrame:
    """Prices for the given upcoming fixtures, one request per bookmaker."""
    ids = sorted({int(t) for t in fixtures.tournamentId})
    want = set(fixtures.fixtureId)
    rows = []
    for bk in BOOKS:
        try:
            data = api.get("/odds-by-tournaments", tournamentIds=",".join(map(str, ids)), bookmaker=bk)
        except RuntimeError as e:
            if len(ids) > 1 and "-> 400" in str(e):
                data = [x for t in ids for x in api.get("/odds-by-tournaments", tournamentIds=t, bookmaker=bk)]
            else:
                raise
        for f in data:
            if f.get("fixtureId") not in want:
                continue
            bo = (f.get("bookmakerOdds") or {}).get(bk) or {}
            for mid, md in (bo.get("markets") or {}).items():
                for oid, od in (md.get("outcomes") or {}).items():
                    for pid, pl in (od.get("players") or {}).items():
                        if not pl.get("active", True) or not pl.get("price"):
                            continue
                        rows.append({"fixtureId": f["fixtureId"], "book": bk, "marketId": int(mid),
                                     "outcomeId": int(oid), "price": float(pl["price"])})
    return pd.DataFrame(rows)


def genuine_pairs(g: pd.DataFrame) -> pd.DataFrame:
    """Two-way lines only: both sides quoted, implied probabilities summing to 0.98-1.30."""
    q = 1 / g.price
    key = [g.book, g.marketId]
    n = q.groupby(key).transform("size")
    s = q.groupby(key).transform("sum")
    return g[(n == 2) & (s > 0.98) & (s < 1.30)]


def price_lines(g: pd.DataFrame, fmt: Format, dist: dict, p1: str, p2: str) -> list[dict]:
    """Model probability and EV for each handicap / total line of one fixture."""
    out = []
    for r in g.itertuples():
        unit = fmt.unit
        if fmt.unit == "sets":
            # OddsPapi files set and leg lines alike under "Leg Handicap"/"Total Legs"
            lim = fmt.first_to if r.marketType == "spreads" else 2 * fmt.first_to - 1
            same = g[(g.book == r.book) & (g.marketType == r.marketType)].line.abs().max()
            unit = "legs" if same > lim else "sets"
        sc = dist["score"] if unit == fmt.unit else dist["legs"]
        if r.marketType == "spreads":
            h = r.line if r.side_idx == 0 else -r.line
            sgn = 1 if r.side_idx == 0 else -1
            pw = sum(p for (x, y), p in sc.items() if sgn * (x - y) + h > 0)
            pp = sum(p for (x, y), p in sc.items() if sgn * (x - y) + h == 0)
            side = f"{p1 if r.side_idx == 0 else p2} {h:+g} {unit}"
            pick_side, pick_line = ("p1" if r.side_idx == 0 else "p2"), h
        else:
            over = r.side_idx == 0
            pw = sum(p for (x, y), p in sc.items() if ((x + y) > r.line) == over and (x + y) != r.line)
            pp = sum(p for (x, y), p in sc.items() if (x + y) == r.line)
            side = f"{'over' if over else 'under'} {r.line:g} {unit}"
            pick_side, pick_line = ("over" if over else "under"), r.line
        pl = max(1 - pw - pp, 0)
        if pw < 1e-9 or pl < 1e-9:
            continue        # no possible score decides this line (e.g. "total legs 4.0" in a first to 6)
        out.append({"book": r.book, "marketId": r.marketId, "outcomeId": r.outcomeId,
                    "market": r.marketType, "line": r.line, "side": side, "pick_side": pick_side,
                    "pick_line": pick_line, "price": r.price,
                    "fair_p": pw / (pw + pl), "ev": pw * (r.price - 1) - pl, "unit": unit})
    return out


def lines_fit(g: pd.DataFrame, fmt: Format) -> bool:
    """False when a legs-format fixture's book lines go beyond what the format allows
    (a sign the round, and so the format, was misread)."""
    if fmt.unit != "legs":
        return True
    sp = g[g.marketType == "spreads"].line.abs()
    tot = g[g.marketType == "totals"].line
    return not ((sp > fmt.first_to).any() or (tot > 2 * fmt.first_to - 1).any())


def log_picks(b: pd.DataFrame, now: pd.Timestamp, path: pathlib.Path = LOG) -> int:
    """Append new picks (EV > EV_MIN on handicaps and totals); returns how many."""
    c = b[(b.book != "model") & b.market.isin(["spreads", "totals"]) & (b.ev > EV_MIN)].copy()
    if not len(c):
        return 0
    c["pick_id"] = c.fixtureId + ":" + c.book + ":" + c.outcomeId.astype(int).astype(str)
    old = pd.read_csv(path, dtype={"pick_id": str}) if path.exists() else pd.DataFrame(columns=PICK_COLS)
    c = c[~c.pick_id.isin(set(old.pick_id))].drop_duplicates("pick_id")
    if not len(c):
        return 0
    c["logged_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    c["minutes_to_start"] = ((pd.to_datetime(c.start, utc=True) - now).dt.total_seconds() / 60).round(0)
    c["tier"] = np.where(c.backtested.astype(bool), "log", "watch")
    for col in PICK_COLS:
        if col not in c:
            c[col] = np.nan
    path.parent.mkdir(parents=True, exist_ok=True)
    full = pd.concat([old.reindex(columns=PICK_COLS), c[PICK_COLS]], ignore_index=True) if len(old) else c[PICK_COLS]
    full.to_csv(path, index=False)
    return len(c)


def _display(t: pd.DataFrame) -> pd.DataFrame:
    """The board's table as people read it: American odds and percentages (the CSVs keep decimal)."""
    return pd.DataFrame({
        "Start (ET)": t.start_et, "Player 1": t.p1, "Player 2": t.p2, "Format": t.format, "Book": t.book, "Bet": t.side,
        "Odds": t.price.map(american),
        "Book %": (1 / t.price).map(pct),
        "Fair %": t.fair_p.map(pct),
        "EV": t.ev.map(lambda v: pct(v, signed=True)),
    })


def board_markdown(b: pd.DataFrame, ts: str, n_new: int) -> str:
    b = b.copy()
    b["start_et"] = pd.to_datetime(b.start, utc=True).dt.tz_convert("America/New_York").dt.strftime("%a %d %b %H:%M")
    bt = b.backtested.fillna(False).astype(bool)
    top = b[(b.book != "model") & (b.ev > EV_MIN) & bt].sort_values("ev", ascending=False)
    watch = b[(b.book != "model") & (b.ev > EV_MIN) & ~bt & (b.market != "most_180s")] \
        .sort_values("ev", ascending=False).head(15)
    lines = [f"# Board {ts}\n",
             f"{b.fixtureId.nunique()} upcoming matches ({', '.join(sorted(b.tournament.unique()))}); "
             f"{len(b[b.book != 'model'])} book prices; {n_new} new picks logged. Times are US Eastern.\n",
             "Odds are American. Book % is the chance the price implies, with the book's margin left in; "
             "Fair % is the model's chance; EV is the expected return per $1 staked at that price.\n",
             "Fair odds for correct score, first set, 180s and checkouts on these matches: [prop fair odds](props_latest.md).\n",
             "## Log tier: legs-format handicaps and totals with model EV above 3%\n",
             "(the line types where the market-pinned model beat the books' closing prices in "
             "the 2026 backtest)\n",
             _display(top).to_markdown(index=False, colalign=["left"] * 6 + ["right"] * 4) if len(top) else "_none_",
             "\n## Watch only: sets matches and rounds whose format could not be told\n",
             _display(watch).to_markdown(index=False, colalign=["left"] * 6 + ["right"] * 4) if len(watch) else "_none_"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tournament", type=int, nargs="*", help="OddsPapi tournament ids (default: all)")
    ap.add_argument("--format", nargs=2, metavar=("BEST_OF", "UNIT"), help="override, e.g. 19 legs")
    ap.add_argument("--event", help="event key for the rating offset (default: from the calendar)")
    ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--no-log", action="store_true", help="do not append picks to logs/picks.csv")
    a = ap.parse_args()
    REP.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now(tz="UTC")
    api = Api()
    fx = discover(api, a.hours, set(a.tournament) if a.tournament else None)
    override = Format.best_of(int(a.format[0]), a.format[1]) if a.format else None
    if len(fx):
        fx = attach_format(fx, C.load(), override)
    up = fx[(fx.statusId == 0) & (fx.start > now)] if len(fx) else fx
    if not len(up):
        print("no upcoming calendar fixtures in the next", a.hours, "hours"); return
    print(len(up), "upcoming fixtures:", up.groupby("tournament").size().to_dict())
    raw = collect(api, up)
    if not len(raw):
        print("no odds for upcoming fixtures"); return
    raw.to_csv(REP / "raw_latest.csv", index=False)
    print(len(raw), "prices;", raw.book.value_counts().to_dict())
    mk = json.load(open(D.RAW / "oddspapi" / "markets_darts.json"))
    meta = {o["outcomeId"]: (m["marketType"], float(m["handicap"]), i)
            for m in mk for i, o in enumerate(m["outcomes"])}
    raw["marketType"] = raw.outcomeId.map(lambda o: meta.get(o, ("", 0, 0))[0])
    raw["line"] = raw.outcomeId.map(lambda o: meta.get(o, ("", 0, 0))[1])
    raw["side_idx"] = raw.outcomeId.map(lambda o: meta.get(o, ("", 0, 0))[2])
    leg, rp, offsets, R = load_model()
    today = np.datetime64(dt.date.today())
    out, props, pp = [], [], load_params()
    for f in up.itertuples():
        g = raw[raw.fixtureId == f.fixtureId]
        if not len(g):
            continue
        fmt = f.fmt
        if fmt is None:
            print(f"skip {f.p1} v {f.p2}: {f.fmt_note}")
            continue
        base = {"fixtureId": f.fixtureId, "tournamentId": f.tournamentId, "tournament": f.tournament,
                "event": f.kind or a.event, "start": f.start, "p1": f.p1, "p2": f.p2,
                "format": fmt_label(fmt)}
        off = offsets.get(a.event or f.kind or "", 0.0)
        mu1, n1 = R.rating(full_key(f.p1), today)
        mu2, n2 = R.rating(full_key(f.p2), today)
        if n1 < 1 or n2 < 1:
            print(f"skip {f.p1} v {f.p2}: no rating ({n1:.1f}, {n2:.1f})")
            continue
        mu1 += off; mu2 += off
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (n1 + n2) + rp.n0))
        p_mod = win_prob(mu1, mu2, sd, sd, fmt, leg)
        ml = g[g.marketId == 191].pivot_table(index="book", columns="side_idx", values="price")
        if ml.shape[1] < 2:
            print(f"skip {f.p1} v {f.p2}: no two-way moneyline")
            continue
        p_mkt = float(np.median([devig_power(x, y)[0] for x, y in zip(ml[0], ml[1])]))
        p_pin = float(inv_logit(MARKET_WEIGHT * logit(p_mkt) + (1 - MARKET_WEIGHT) * logit(p_mod)))
        shift, dist = fit_to_market(p_pin, mu1, mu2, sd, fmt, leg)
        der = genuine_pairs(g[g.marketType.isin(["spreads", "totals"])])
        known = lines_fit(der, fmt)
        out.append({**base, "book": "model", "market": "moneyline", "line": 0, "side": f.p1,
                    "price": None, "fair_p": p_pin, "model_only_p": p_mod, "market_p": p_mkt,
                    "format_note": f.fmt_note if known else f"{f.fmt_note}; book lines exceed format"})
        for row in price_lines(der, fmt, dist, f.p1, f.p2):
            # recommended only where the backtest shows the pinned model beating the
            # books' closing prices: legs-format matches (handicaps, totals) in leg units
            out.append({**base, **row, "backtested": bool(known and row["unit"] == fmt.unit == "legs")})
        prows = fixture_rows(base, p_pin, mu1, mu2, n1, n2, sd, fmt, leg, pp, shift, dist)
        props += prows
        m180 = [x["fair_p"] for x in prows if x["market"] == "Most 180s"]        # player 1, tie, player 2
        for r in g[g.marketId == 193].itertuples():
            q = m180[r.side_idx]
            out.append({**base, "book": r.book, "marketId": 193, "outcomeId": r.outcomeId,
                        "market": "most_180s", "line": 0, "side": ["p1", "tie", "p2"][r.side_idx],
                        "price": r.price, "fair_p": q, "ev": q * r.price - 1, "unit": "",
                        "backtested": False})
    b = pd.DataFrame(out)
    if not len(b):
        print("nothing priced"); return
    ts = now.strftime("%Y%m%dT%H%MZ")
    b.to_csv(REP / f"board_{ts}.csv", index=False)
    n_new = 0 if a.no_log else log_picks(b, now)
    text = board_markdown(b, ts, n_new)
    (REP / "board_latest.md").write_text(text)
    write_props(pd.DataFrame(props), ts)
    print(text)


if __name__ == "__main__":
    main()
