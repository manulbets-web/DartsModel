"""Score combination specials seen at a book against the joint simulation (darts/specials.py).

logs/special_quotes.csv: one row per special seen, with its conditions as JSON (see darts/specials.py),
the match's blended win chance for player 1 and its format.  Fills fair_p and ev where empty and writes
reports/special_quotes.md.

    python scripts/specials_quotes.py
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import board as B  # noqa: E402
from darts.markets import fit_to_market  # noqa: E402
from darts.names import full_key  # noqa: E402
from darts.odds import pct  # noqa: E402
from darts.props import load_params  # noqa: E402
from darts.specials import prob, simulate  # noqa: E402
from props_sheet import _short, parse_format  # noqa: E402

LOG = ROOT / "logs" / "special_quotes.csv"


def main() -> None:
    q = pd.read_csv(LOG, dtype={"american": str})
    leg, rp, offsets, R = B.load_model()
    pp = load_params()
    today = np.datetime64(dt.date.today())
    for fid, g in q[q.fair_p.isna()].groupby("fixtureId"):
        h = g.iloc[0]
        fmt = parse_format(h.format)
        off = offsets.get(h.event, 0.0)
        mu1, n1 = R.rating(full_key(h.p1), today); mu2, n2 = R.rating(full_key(h.p2), today)
        mu1 += off; mu2 += off
        sd = np.sqrt(rp.form_sd ** 2 + 9.0 / (0.5 * (n1 + n2) + rp.n0))
        shift, _ = fit_to_market(h.win_p1, mu1, mu2, sd, fmt, leg)
        mid, gap = 0.5 * (mu1 + mu2), (mu1 - mu2) + shift
        S = simulate(mid + gap / 2, mid - gap / 2, sd, fmt, leg, pp, full_key(h.p1), full_key(h.p2), n=200_000, p_win=float(h.win_p1))
        for i in g.index:
            a = float(q.at[i, "american"])
            dec = 1 + (a / 100 if a > 0 else 100 / -a)
            p = prob(S, [tuple(c) for c in json.loads(q.at[i, "conds"])])
            q.at[i, "fair_p"], q.at[i, "ev"] = p, p * dec - 1
    q.to_csv(LOG, index=False)
    a = q.american.astype(float)
    d = pd.DataFrame({"Match": q.p1.map(_short) + " v " + q.p2.map(_short), "Special": q.text,
                      "Odds": [f"+{int(x)}" if x > 0 else str(int(x)) for x in a],
                      "Book %": ((100 / (a + 100)).where(a > 0, -a / (-a + 100))).map(pct), "Fair %": q.fair_p.map(pct),
                      "EV": q.ev.map(lambda v: pct(v, signed=True)), "Result": q.result.fillna("")})
    txt = ["# Combination specials seen at books\n",
           f"{len(q)} specials logged from screenshots and recordings, priced by simulating each match leg by leg "
           "(darts/specials.py). Nothing here is a pick: the simulation is untested, and a book prices each special alone "
           "with a wide margin. Rates are adapted from Darts Nightly (dartsnightly.com), CC BY 4.0.\n",
           d.to_markdown(index=False, disable_numparse=True)]
    (ROOT / "reports" / "special_quotes.md").write_text("\n".join(txt) + "\n")
    print(f"{len(q)} specials, {int(q.fair_p.notna().sum())} priced")


if __name__ == "__main__":
    main()
