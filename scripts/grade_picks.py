"""Grade logged picks (logs/picks.csv) and write reports/paper_trading.md.

For each fixture with ungraded picks that started at least 3 hours ago:
  * /v4/scores (1 quota request): the final score in the match's unit and, for
    sets matches, the legs of each set. Each pick is settled from it in its own
    unit. (OddsPapi's /v4/settlements settles "Leg Handicap" and "Total Legs" in
    the match's unit, i.e. in sets at the World Championship, which is wrong for
    FanDuel's leg-unit lines there; it is only a fallback when no score comes
    back, and only for lines in the match's unit.) A score whose winner has not
    reached the target is treated as unfinished and retried on a later run.
  * /v4/historical-odds (free, 5 s apart): each book's last pre-start price, so a
    pick gets its closing-line value and its EV at the no-vig closing price

Fixtures with `log`-tier picks are graded first. `watch`-tier fixtures are graded
only while more than --reserve requests of the month's quota remain.

    python scripts/grade_picks.py                 # grade, then write the report
    python scripts/grade_picks.py --report-only
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts.odds import american, pct  # noqa: E402
from scrapers.oddspapi import Api, account_summary, reduce_history  # noqa: E402

LOG = ROOT / "logs" / "picks.csv"
REPORT = ROOT / "reports" / "paper_trading.md"
MARKETS = ROOT / "data" / "raw" / "oddspapi" / "markets_darts.json"
PNL = {"WIN": lambda p: p - 1, "LOSE": lambda p: -1.0, "HALFWIN": lambda p: (p - 1) / 2,
       "HALFLOSS": lambda p: -0.5, "PUSH": lambda p: 0.0, "CANCELLED": lambda p: 0.0}


def partner_map(path: pathlib.Path = MARKETS) -> dict[int, int]:
    """Other side of each two-way market's outcome."""
    out = {}
    for m in json.load(open(path)):
        o = [x["outcomeId"] for x in m["outcomes"]]
        if len(o) == 2:
            out[o[0]], out[o[1]] = o[1], o[0]
    return out


def parse_settlements(s: dict) -> dict[int, str]:
    res = {}
    for md in (s.get("markets") or {}).values():
        for oid, od in (md.get("outcomes") or {}).items():
            pl = (od.get("players") or {}).get("0") or {}
            if pl.get("result"):
                res[int(oid)] = pl["result"]
    return res


def parse_scores(s: dict) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    """(final score in the match's unit, legs summed over periods) from /v4/scores."""
    per = ((s.get("scores") or {}).get("periods") or {})
    res = per.get("result")
    if not res or res.get("participant1Score") is None:
        return None, None
    final = (int(res["participant1Score"]), int(res["participant2Score"]))
    sets = [v for k, v in per.items() if k != "result" and v.get("participant1Score") is not None]
    legs = (sum(int(v["participant1Score"]) for v in sets), sum(int(v["participant2Score"]) for v in sets)) \
        if sets else None
    return final, legs


def pick_side_line(r) -> tuple[str | None, float | None]:
    """(p1 | p2 | over | under, line from the backed side's view); parsed from the
    side text for picks logged before those columns existed."""
    if isinstance(r.get("pick_side"), str) and pd.notna(r.get("pick_line")):
        return r["pick_side"], float(r["pick_line"])
    m = re.match(r"^(over|under) ([\d.]+) ", str(r["side"]))
    if m:
        return m.group(1), float(m.group(2))
    m = re.match(r"^(.*) ([+-][\d.]+) (?:sets|legs)$", str(r["side"]))
    if m:
        who = "p1" if m.group(1) == r["p1"] else "p2" if m.group(1) == r["p2"] else None
        return who, float(m.group(2))
    return None, None


def result_from_score(r, final, legs) -> str | None:
    """WIN / LOSE / PUSH for one pick, or None when the score cannot settle it."""
    fm = re.match(r"first to (\d+) (sets|legs)", str(r["format"]))
    if final is None or not fm:
        return None
    first_to, match_unit = int(fm.group(1)), fm.group(2)
    if max(final) < first_to:
        return None                                       # not finished
    score = final if r["unit"] == match_unit else legs if r["unit"] == "legs" else None
    side, line = pick_side_line(r)
    if score is None or side is None:
        return None
    a, b = score
    v = {"p1": a - b + line, "p2": b - a + line, "over": a + b - line, "under": line - a - b}[side]
    return "WIN" if v > 0 else "LOSE" if v < 0 else "PUSH"


def grade_rows(rows: pd.DataFrame, results: dict, closes: dict[tuple[str, int], float],
               partner: dict[int, int], when: str) -> pd.DataFrame:
    """Fill result, pnl and closing-line columns for the picks of one fixture.
    `results` maps each row's index to WIN / LOSE / PUSH / ...; rows missing wait."""
    rows = rows.copy()
    for i, r in rows.iterrows():
        oid = int(r.outcomeId)
        res = results.get(i)
        if res is None or res not in PNL:
            continue
        price = float(r.price)
        close = closes.get((r.book, oid))
        other = closes.get((r.book, partner.get(oid, -1)))
        rows.at[i, "result"] = res
        rows.at[i, "pnl"] = round(PNL[res](price), 4)
        rows.at[i, "graded_at"] = when
        if close:
            rows.at[i, "close_price"] = close
            rows.at[i, "clv"] = round(price / close - 1, 4)
            if other:
                fair = (1 / close) / (1 / close + 1 / other)
                rows.at[i, "close_fair_p"] = round(fair, 4)
                rows.at[i, "ev_close"] = round(fair * price - 1, 4)
    return rows


def grade(api: Api, picks: pd.DataFrame, max_settle: int, reserve: int, grace_h: float) -> pd.DataFrame:
    now = pd.Timestamp.now(tz="UTC")
    start = pd.to_datetime(picks.start, utc=True)
    todo = picks[picks.graded_at.isna() & (start < now - pd.Timedelta(hours=grace_h))]
    if not len(todo):
        print("nothing to grade"); return picks
    acc = account_summary(api)
    left = int(acc.get("request_limit") or 0) - int(acc.get("request_count") or 0)
    order = (todo.assign(has_log=todo.tier.eq("log"), s=pd.to_datetime(todo.start, utc=True))
             .groupby("fixtureId").agg(has_log=("has_log", "max"), s=("s", "min"))
             .sort_values(["has_log", "s"], ascending=[False, True]))
    partner = partner_map()
    when = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    used = 0
    for fid, o in order.iterrows():
        if used >= max_settle:
            print("per-run request cap reached"); break
        if not o.has_log and left - used <= reserve:
            print(f"quota reserve: {left - used} left, watch-tier picks wait"); break
        rows = picks[picks.fixtureId == fid]
        try:
            final, legs = parse_scores(api.get("/scores", fixtureId=fid))
            used += 1
            results = {i: result_from_score(r, final, legs) for i, r in rows.iterrows()}
            if final is None:
                # no score: fall back to settlements, for lines in the match's own unit only
                st = parse_settlements(api.get("/settlements", fixtureId=fid))
                used += 1
                unit = rows["format"].str.extract(r"(sets|legs)$")[0]
                results = {i: st.get(int(r.outcomeId)) for i, r in rows.iterrows() if r["unit"] == unit[i]}
        except RuntimeError as e:
            print("scores error:", str(e)[:200])
            if "quota" in str(e):
                break
            continue
        if not any(v in PNL for v in results.values()):
            print(fid, "not finished yet"); continue
        closes = {}
        try:
            books = ",".join(sorted(rows.book.unique()))
            h = api.get("/historical-odds", cooldown=5.5, fixtureId=fid, bookmakers=books)
            cutoff = (pd.Timestamp(rows.start.iloc[0]) - pd.Timedelta(minutes=2)).isoformat()
            closes = {(x["book"], int(x["outcomeId"])): float(x["close_price"])
                      for x in reduce_history(h, cutoff)}
        except RuntimeError as e:
            print("history error:", str(e)[:200])
        g = grade_rows(rows, results, closes, partner, when)
        # the match is over but the score cannot settle these (e.g. no set breakdown
        # for a leg line): close them out instead of paying to retry every run
        stuck = g.result.isna()
        g.loc[stuck, ["result", "graded_at"]] = ["NO_SCORE", when]
        picks.loc[rows.index] = g
        print(fid, "graded", int((~stuck).sum()), "picks;", int(stuck.sum()), "without a usable score")
    print(used, "quota requests used for results;", left - used, "left this month")
    return picks


def _boot_roi(g: pd.DataFrame, n: int = 2000, seed: int = 7) -> tuple[float, float]:
    """90% interval for ROI, resampling fixtures (picks on one match are not independent)."""
    by = g.groupby("fixtureId").pnl.agg(["sum", "size"])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(by), size=(n, len(by)))
    roi = by["sum"].values[idx].sum(1) / by["size"].values[idx].sum(1)
    return float(np.quantile(roi, 0.05)), float(np.quantile(roi, 0.95))


def summary_row(label: str, g: pd.DataFrame) -> dict:
    d = g[g.graded_at.notna() & g.pnl.notna()]
    res = d.result.value_counts()
    row = {"": label, "picks": len(g), "graded": len(d), "pending": int(g.graded_at.isna().sum()),
           "W-L-P": f"{res.get('WIN', 0) + res.get('HALFWIN', 0)}-{res.get('LOSE', 0) + res.get('HALFLOSS', 0)}-"
                    f"{res.get('PUSH', 0) + res.get('CANCELLED', 0)}",
           "profit (u)": round(d.pnl.sum(), 2) if len(d) else 0.0,
           "ROI": f"{d.pnl.mean():+.1%}" if len(d) else "",
           "ROI 90% interval": "", "avg CLV": "", "beat close": "", "EV at no-vig close": ""}
    if d.fixtureId.nunique() >= 10:
        lo, hi = _boot_roi(d)
        row["ROI 90% interval"] = f"{lo:+.0%} to {hi:+.0%}"
    c = d.dropna(subset=["close_price"])
    if len(c):
        row["avg CLV"] = f"{c.clv.mean():+.1%}"
        row["beat close"] = f"{(c.price > c.close_price).mean():.0%}"
    e = d.dropna(subset=["ev_close"])
    if len(e):
        row["EV at no-vig close"] = f"{e.ev_close.mean():+.1%}"
    return row


def _start_et(start: pd.Series) -> pd.Series:
    return pd.to_datetime(start, utc=True).dt.tz_convert("America/New_York").dt.strftime("%a %d %b %H:%M")


def _units(v) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if x != x else f"{x:+.2f}"


def _pending_table(t: pd.DataFrame) -> str:
    return pd.DataFrame({
        "Start (ET)": _start_et(t.start), "Player 1": t.p1, "Player 2": t.p2, "Book": t.book, "Bet": t.side,
        "Odds": t.price.map(american), "Book %": (1 / t.price).map(pct), "Fair %": t.fair_p.map(pct),
        "EV": t.ev.map(lambda v: pct(v, signed=True)), "Tier": t.tier,
    }).to_markdown(index=False, disable_numparse=True, colalign=["left"] * 5 + ["right"] * 4 + ["left"])


def _graded_table(t: pd.DataFrame) -> str:
    return pd.DataFrame({
        "Start (ET)": _start_et(t.start), "Player 1": t.p1, "Player 2": t.p2, "Book": t.book, "Bet": t.side,
        "Odds": t.price.map(american), "Fair %": t.fair_p.map(pct), "Close": t.close_price.map(american),
        "CLV": t.clv.map(lambda v: pct(v, signed=True)), "EV at close": t.ev_close.map(lambda v: pct(v, signed=True)),
        "Tier": t.tier, "Result": t.result.fillna(""), "Profit (u)": t.pnl.map(_units),
    }).to_markdown(index=False, disable_numparse=True, colalign=["left"] * 5 + ["right"] * 5 + ["left"] * 2 + ["right"])


def report(picks: pd.DataFrame) -> str:
    now = pd.Timestamp.now(tz="America/New_York")
    lines = ["# Paper trading", "",
             f"_Updated {now:%a %d %b %Y %H:%M} ET. Generated by `scripts/grade_picks.py` from `logs/picks.csv`._", "",
             "Policy: every handicap or total with model EV above +3% when `scripts/board.py` runs, "
             "logged once at the first price seen, 1 unit flat. Tier **log** is the backtested angle "
             "(legs-format lines with a known format); tier **watch** is everything else (sets matches, "
             "rounds whose format could not be told). Results are OddsPapi's settlements; the closing price "
             "is the book's last quote before the scheduled start.", "",
             "Odds are American. Book % is the chance the price implies, with the book's margin left in; "
             "Fair % is the model's chance when the pick was logged. CLV = price taken / closing price − 1, "
             "in decimal-odds terms. EV at close = closing probability (two-way, margin removed proportionally) "
             "× price − 1: the expected return if the close is right. Profit is in units of 1 staked.", ""]
    if not len(picks):
        return "\n".join(lines + ["_No picks logged yet: run the `board` workflow during an event._", ""])
    rows = [summary_row(t, picks[picks.tier == t]) for t in ("log", "watch") if (picks.tier == t).any()]
    lines += ["## Record", "", pd.DataFrame(rows).to_markdown(index=False), ""]
    lg = picks[picks.tier == "log"]
    if len(lg):
        for col, title in (("book", "book"), ("market", "market"), ("event", "event")):
            t = [summary_row(str(k), g) for k, g in lg.groupby(col)]
            lines += [f"### Log tier by {title}", "", pd.DataFrame(t).to_markdown(index=False), ""]
    pend = picks[picks.graded_at.isna()].sort_values("start")
    if len(pend):
        lines += [f"## Pending ({len(pend)})", "", _pending_table(pend.head(30)), ""]
    done = picks[picks.graded_at.notna()].sort_values("start", ascending=False)
    if len(done):
        lines += ["## Latest graded", "", _graded_table(done.head(30)), ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--max-settle", type=int, default=40, help="result requests per run")
    ap.add_argument("--reserve", type=int, default=60, help="quota kept back from watch-tier grading")
    ap.add_argument("--grace-hours", type=float, default=3.0)
    a = ap.parse_args()
    picks = pd.read_csv(LOG, dtype={"pick_id": str, "fixtureId": str, "result": object, "graded_at": object}) \
        if LOG.exists() else pd.DataFrame()
    if len(picks) and not a.report_only:
        picks = grade(Api(), picks, a.max_settle, a.reserve, a.grace_hours)
        picks.to_csv(LOG, index=False)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report(picks) + "\n")
    print("report written:", REPORT.relative_to(ROOT))


if __name__ == "__main__":
    main()
