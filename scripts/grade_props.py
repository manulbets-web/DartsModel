"""Fill results into logs/prop_quotes.csv from Sportradar match statistics (data/raw/sportradar/matches.csv).

Graded from the match summary: correct score, first set winner and score, total and player 180s, most 180s,
highest checkout, 170, total 100+ checkouts.  Markets that need the dart-by-dart timeline (first 180, first leg,
first set 180s, nine-darter, first dart) are left blank.  Profit is per 1 unit staked at the logged price.

    python scripts/grade_props.py
"""
from __future__ import annotations

import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts.names import full_key  # noqa: E402


def outcome(q, r, flip) -> bool | None:
    h, a = ("away", "home") if flip else ("home", "away")           # h = the quote's player 1
    g = lambda side, k: getattr(r, f"{side}_{k}")
    s1, s2 = int(g(h, "score")), int(g(a, "score"))
    first = [int(x) for x in str(r.periods).split(";")[0].split("-")]
    f1, f2 = (first[1], first[0]) if flip else (first[0], first[1])
    x1, x2 = g(h, "scores_180s"), g(a, "scores_180s")
    hc = max(g(h, "highest_checkout"), g(a, "highest_checkout"))
    c100 = g(h, "checkouts_100s_plus") + g(a, "checkouts_100s_plus")
    m, sel, line = q.market, q.selection, q.line
    who = 1 if sel.startswith(q.p1) else (2 if sel.startswith(q.p2) else 0)
    ou = lambda v: (v > line) if sel == "over" else (v < line)
    if m == "Correct score (sets)":
        return sel.endswith(f"{max(s1, s2)}-{min(s1, s2)}") and who == (1 if s1 > s2 else 2)
    if m == "First set winner":
        return who == (1 if f1 > f2 else 2)
    if m == "First set correct score (legs)":
        return sel.endswith(f"{max(f1, f2)}-{min(f1, f2)}") and who == (1 if f1 > f2 else 2)
    if m == "Total 180s":
        return ou(x1 + x2)
    if m == f"{q.p1} 180s":
        return ou(x1)
    if m == f"{q.p2} 180s":
        return ou(x2)
    if m == "Most 180s":
        return (sel == "tie" and x1 == x2) or (who == 1 and x1 > x2) or (who == 2 and x2 > x1)
    if m == "Highest checkout in match":
        return ou(hc)
    if m == "170 checkout in match":
        return (hc == 170) == (sel == "yes")
    if m == "Total 100+ checkouts":
        return ou(c100)
    return None


def main() -> None:
    q = pd.read_csv(ROOT / "logs" / "prop_quotes.csv", dtype={"american": str})
    q["result"] = q.result.astype(object)
    m = pd.read_csv(ROOT / "data" / "raw" / "sportradar" / "matches.csv")
    m = m[m.status == "closed"].dropna(subset=["home_scores_180s"])
    m["k"] = [frozenset((full_key(a), full_key(b))) for a, b in zip(m.home_name, m.away_name)]
    for i, r_ in q.iterrows():
        c = m[(m.k == frozenset((full_key(r_.p1), full_key(r_.p2)))) & (m.start.str[:10] == r_.seen_utc[:10])]
        if len(c) != 1:
            continue
        r = c.iloc[0]
        r = type("R", (), {**r.to_dict(), "home_score": r.home_score, "away_score": r.away_score})
        won = outcome(r_, r, full_key(r.home_name) != full_key(r_.p1))
        if won is None:
            continue
        a = float(r_.american)
        q.at[i, "result"] = "won" if won else "lost"
        q.at[i, "pnl"] = (a / 100 if a > 0 else 100 / -a) if won else -1.0
    q.to_csv(ROOT / "logs" / "prop_quotes.csv", index=False)
    g = q[q.result.notna() & q.fair_p.notna()]
    print(f"{len(g)} of {len(q)} quotes graded")
    for name, d in (("model EV above 0", g[g.ev > 0]), ("model EV above +5%", g[g.ev > 0.05]), ("model EV below 0", g[g.ev <= 0])):
        if len(d):
            print(f"{name}: {len(d)} quotes, {int((d.result == 'won').sum())} won, profit {d.pnl.sum():+.2f} units ({d.pnl.mean():+.1%} a quote)")


if __name__ == "__main__":
    main()
