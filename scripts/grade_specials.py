"""Grade logs/special_quotes.csv, and the dart-by-dart markets in logs/prop_quotes.csv, from data/derived/sr_legs.csv.

    python scripts/fit_darts.py && python scripts/grade_specials.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts.names import full_key  # noqa: E402


def facts(g: pd.DataFrame, k1: str) -> dict:
    """What happened in one match, from player 1's side (index 0) and player 2's (index 1)."""
    g = g.sort_values("leg")
    s = ("h", "a") if g.k_h.iloc[0] == k1 else ("a", "h")
    n180 = [int(g[f"n180_{x}"].sum()) for x in s]
    legs_won = [int((g.winner == x).sum()) for x in s]
    hc = [int(g[g.winner == x].checkout.max()) if (g.winner == x).any() else 0 for x in s]
    n100 = [int(((g.winner == x) & (g.checkout >= 100)).sum()) for x in s]
    bull = [int(((g.winner == x) & (g.bull_finish == 1)).sum()) for x in s]
    sets = g.groupby("set").agg(w=("winner", lambda v: v.value_counts().idxmax()), h=("n180_h", "sum"), a=("n180_a", "sum"))
    set_wins = [int((sets.w == x).sum()) for x in s]
    win = 0 if (set_wins[0] > set_wins[1] if g.set.max() > 1 else legs_won[0] > legs_won[1]) else 1
    f = g[g.first180 != ""]
    first = -1 if not len(f) else (0 if f.first180.iloc[0] == s[0] else 1)
    every = [bool((sets[x] > 0).all()) for x in s]
    l1 = g.iloc[0]
    s1 = g[g.set == 1]
    return {"win": win, "n180": n180, "hc": hc, "n100": n100, "bull": bull, "first": first, "every": every,
            "first_leg_180": bool(l1.n180_h + l1.n180_a > 0), "first_leg_checkout": int(l1.checkout),
            "first_set_180s": int(s1.n180_h.sum() + s1.n180_a.sum()), "nine": bool(((g.winner == "h") & (g.darts_h == 9) | (g.winner == "a") & (g.darts_a == 9)).any()),
            "first_dart": "treble 20" if (l1.first_seg, l1.first_mult) == (20, 3) else ("single 20" if (l1.first_seg, l1.first_mult) == (20, 1) else "any other")}


def holds(F: dict, conds: list) -> bool:
    ok = True
    for c in conds:
        t = c[0]
        if t == "win": ok &= F["win"] == c[1]
        elif t == "first180": ok &= F["first"] == c[1]
        elif t == "most180": ok &= F["n180"][c[1]] > F["n180"][1 - c[1]]
        elif t == "hc": ok &= F["hc"][c[1]] > F["hc"][1 - c[1]]
        elif t == "n180": ok &= F["n180"][c[1]] >= c[2]
        elif t == "n100": ok &= F["n100"][c[1]] >= c[2]
        elif t == "bull": ok &= F["bull"][c[1]] >= c[2]
        elif t == "every": ok &= F["every"][c[1]]
        elif t == "tot180": ok &= sum(F["n180"]) >= c[1]
        elif t == "tot100": ok &= sum(F["n100"]) >= c[1]
    return bool(ok)


def single(q, F) -> bool | None:
    m, sel, line = q.market, q.selection, q.line
    who = 0 if sel.startswith(q.p1) else (1 if sel.startswith(q.p2) else -1)
    ou = lambda v: (v > line) if sel == "over" else (v < line)
    if m == "First 180": return None if F["first"] < 0 else who == F["first"]
    if m == "First leg 180": return F["first_leg_180"] == (sel == "yes")
    if m == "First set 180s": return ou(F["first_set_180s"])
    if m == "First leg checkout": return ou(F["first_leg_checkout"])
    if m == "Nine-dart finish": return F["nine"] == (sel == "yes")
    if m == "First dart of match": return sel == F["first_dart"]
    if m == "Match treble": return holds(F, [("win", who), ("hc", who), ("most180", who)])
    return None


def pay(american: float, won: bool) -> float:
    return (american / 100 if american > 0 else 100 / -american) if won else -1.0


def main() -> None:
    L = pd.read_csv(ROOT / "data" / "derived" / "sr_legs.csv")
    L["day"] = L.start.str[:10]
    by = {(frozenset((g.k_h.iloc[0], g.k_a.iloc[0])), g.day.iloc[0]): g for _, g in L.groupby("match")}
    for name, fn in (("special_quotes.csv", lambda q, F: holds(F, [tuple(c) for c in json.loads(q.conds)])), ("prop_quotes.csv", single)):
        q = pd.read_csv(ROOT / "logs" / name, dtype={"american": str})
        q["result"] = q.result.astype(object)
        if "pnl" not in q:
            q["pnl"] = None
        for i, r in q.iterrows():
            g = by.get((frozenset((full_key(r.p1), full_key(r.p2))), r.seen_utc[:10]))
            if g is None or (isinstance(r.result, str) and r.result):
                continue
            won = fn(r, facts(g, full_key(r.p1)))
            if won is None:
                continue
            q.at[i, "result"], q.at[i, "pnl"] = ("won" if won else "lost"), pay(float(r.american), won)
        q.to_csv(ROOT / "logs" / name, index=False)
        g = q[q.result.notna() & q.fair_p.notna()]
        print(f"{name}: {int(q.result.notna().sum())} of {len(q)} graded")
        for label, d in (("model EV above 0", g[g.ev > 0]), ("model EV below 0", g[g.ev <= 0])):
            if len(d):
                print(f"  {label}: {len(d)} quotes, {int((d.result == 'won').sum())} won, profit {d.pnl.astype(float).sum():+.2f} units")


if __name__ == "__main__":
    main()
