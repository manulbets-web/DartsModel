"""One match, several books: the model's fair price beside every book's price for the same selection.

    python scripts/book_compare.py FIXTURE_ID [SEEN_UTC]

Reads the two quote logs (logs/prop_quotes.csv for markets on the props sheet, logs/special_quotes.csv for those priced by
simulating the match) after both have been scored, and writes reports/books/<date>_<players>.md and .csv. Nothing in it
is a pick: it shows where a book's price and the model's differ, and where the books differ from each other.
"""
from __future__ import annotations

import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from darts.odds import pct  # noqa: E402
from props_sheet import _short, fair_american  # noqa: E402

OUT = ROOT / "reports" / "books"
NAMES = {"fanduel": "FanDuel", "draftkings": "DraftKings", "bet365": "bet365", "book_c": "Book C"}


def dec(a) -> float:
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def am(a) -> str:
    a = float(a)
    return f"+{a:.0f}" if a > 0 else f"{a:.0f}"


def load(fid: str, seen: str | None) -> tuple[pd.DataFrame, str]:
    q = pd.read_csv(ROOT / "logs" / "prop_quotes.csv"); s = pd.read_csv(ROOT / "logs" / "special_quotes.csv")
    q, s = q[q.fixtureId == fid], s[s.fixtureId == fid]
    seen = seen or max(list(q.seen_utc) + list(s.seen_utc))
    q, s = q[q.seen_utc == seen].copy(), s[s.seen_utc == seen].copy()
    q["sel"] = q.selection + q.line.map(lambda v: "" if pd.isna(v) else f" {v:g}")
    s["market"] = s.text.str.split(": ", n=1).str[0]; s["sel"] = s.text.str.split(": ", n=1).str[1]
    s["grade"] = "simulation"
    cols = ["p1", "p2", "book", "market", "sel", "american", "fair_p", "grade"]
    return pd.concat([q[cols], s[cols]], ignore_index=True), seen


def table(d: pd.DataFrame) -> pd.DataFrame:
    books = [b for b in NAMES if b in set(d.book)] + sorted(set(d.book) - set(NAMES))
    rows = []
    for (m, sel), g in d.groupby(["market", "sel"], sort=False):
        fair = float(g.fair_p.mean())
        r = {"market": m, "selection": sel, "fair_p": fair, "grade": g.grade.iloc[0]}
        best = None
        for b in books:
            x = g[g.book == b]
            r[b] = float(x.american.iloc[0]) if len(x) else None
            if len(x) and (best is None or dec(r[b]) > dec(r[best])):
                best = b
        r["best"], r["ev"] = best, fair * dec(r[best]) - 1
        r["n_books"] = int(g.book.nunique())
        prices = [dec(r[b]) for b in books if r[b] is not None]
        r["spread"] = (1 / min(prices) - 1 / max(prices)) if len(prices) > 1 else 0.0   # widest gap in implied chance
        rows.append(r)
    return pd.DataFrame(rows), books


def main() -> None:
    fid = sys.argv[1]
    d, seen = load(fid, sys.argv[2] if len(sys.argv) > 2 else None)
    t, books = table(d)
    p1, p2 = _short(d.p1.iloc[0]), _short(d.p2.iloc[0])
    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"{seen[:10]}_{p1}_v_{p2}".lower().replace(" ", "_")
    t.to_csv(OUT / f"{stem}.csv", index=False)
    name = lambda b: NAMES.get(b, b)

    def fmt(x: pd.DataFrame, extra=(), market=True) -> str:
        o = pd.DataFrame({"Market": x.market, "Selection": x.selection, "Fair %": x.fair_p.map(pct), "Fair odds": x.fair_p.map(fair_american)})
        if not market:
            o = o.drop(columns="Market")
        for b in books:
            o[name(b)] = x[b].map(lambda v: "" if pd.isna(v) else am(v))
        o["Best"] = x.best.map(name); o["EV at best"] = x.ev.map(lambda v: pct(v, signed=True))
        for c in extra:
            o[c] = x[c]
        return o.to_markdown(index=False, disable_numparse=True)

    plus = t[t.ev > 0.05].sort_values("ev", ascending=False)
    shop = t[(t.n_books >= 2)].sort_values("spread", ascending=False).head(15)
    txt = [f"# {p1} v {p2}: the model beside {len(books)} books\n",
           f"Prices read from screen recordings at {seen}. {len(d)} prices on {len(t)} selections; "
           f"{int((t.ev > 0).sum())} selections have a book price above the model's fair price, {len(plus)} by more than 5%.\n",
           "Nothing here is a pick. A price above fair says the model and the book disagree, and on 180 totals and long-odds "
           "specials the model has so far been the one that was wrong more often (see reports/prop_quotes.md and "
           "reports/special_quotes.md). Trust: \"model\" rows come from the leg model pinned to the market's win chance; "
           "\"player data\" rows from each player's own 180 rate; \"rough\" and \"simulation\" rows rest on thinner fits.\n",
           "## Book price above the model's fair price by more than 5%\n",
           fmt(plus.assign(Trust=plus.grade), extra=("Trust",)) if len(plus) else "None.",
           "\n## Where the books disagree with each other most\n",
           "The same selection, ranked by the gap between the highest and lowest chance the books' prices imply. "
           "This is line shopping and needs no model.\n", fmt(shop),
           "\n## Every selection\n"]
    for m, g in t.groupby("market", sort=False):
        txt += [f"### {m}\n", fmt(g, market=False), ""]
    (OUT / f"{stem}.md").write_text("\n".join(txt) + "\n")
    print(f"{len(d)} prices, {len(t)} selections -> {OUT / (stem + '.md')}")


if __name__ == "__main__":
    main()
