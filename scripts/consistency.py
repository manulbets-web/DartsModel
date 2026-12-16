"""Cross-source consistency report -> reports/data_consistency.md"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from darts import data as D  # noqa: E402
from darts import kalshi as K  # noqa: E402
from darts.odds import devig_power  # noqa: E402


def main() -> None:
    out = ["# Data consistency\n"]
    raw = pd.read_csv(D.RAW / "wikipedia_matches.csv")
    w = D.load_wikipedia()
    out.append("## Wikipedia\n")
    out.append(f"- raw bracket rows: {len(raw)} from {raw.page.nunique()} pages; usable: {len(w)}")
    out.append(f"- rows with both averages: {w[['p1_avg', 'p2_avg']].notna().all(axis=1).sum()}")
    out.append(f"- winner's score inconsistent with format: {(~w.score_consistent).sum()}")
    out.append(f"- dropped for missing round dates: {raw.date.isna().sum()} "
               "(mostly Players Championship series pages)")
    ev = w.groupby("event").agg(matches=("y", "size"),
                                mean_avg=("p1_avg", "mean")).round(1)
    out.append("\nMean three-dart average by event (player listed first):\n")
    out.append(ev.to_markdown())

    op_path = D.RAW / "oddsportal_matches.csv"
    o = D.load_oddsportal() if op_path.exists() else pd.DataFrame()
    if len(o):
        out.append("\n## OddsPortal\n")
        fin = o[o.status == "finished"]
        out.append(f"- rows: {len(o)} ({len(fin)} finished), tournaments: {o.tournament.nunique()}, "
                   f"seasons: {o.season.nunique()}, dates {o.date.min().date()} to {o.date.max().date()}")
        out.append(f"- finished rows with both odds: {fin[['o1', 'o2']].notna().all(axis=1).sum()}")
        ov = (1 / fin.o1 + 1 / fin.o2 - 1).dropna()
        out.append(f"- overround (average odds): median {ov.median():.2%}, 90th pct {ov.quantile(.9):.2%}")
        j = D.join_odds(w[w.date >= o.date.min()], o)
        m = j.close_o1.notna()
        out.append(f"- Wikipedia matches in OddsPortal's date range: {len(j)}; joined to odds: {m.sum()} "
                   f"({m.mean():.0%})")
        out.append(f"- score agreement on joined matches: {j.loc[m, 'op_score_agrees'].mean():.1%}")
        out.append(f"- date gap (days) median {j.loc[m, 'odds_date_gap'].median():.0f}, "
                   f"90th pct {j.loc[m, 'odds_date_gap'].quantile(.9):.0f}")

    if (D.RAW / "kalshi" / "trades.csv").exists():
        k = K.load_matches()
        out.append("\n## Kalshi\n")
        out.append(f"- match events: {len(k)}; settled: {k.y.notna().sum()}; with pre-match trades: "
                   f"{k.close_p.notna().sum()}; with >=50 contracts pre-match: {k.liquid.sum()}; "
                   f"flagged in-play leakage: {int(k.suspect.sum())}")
        jk = K.join_to_wikipedia(w, k)
        mk = jk.k_close.notna()
        out.append(f"- joined to Wikipedia results: {mk.sum()}")
        if len(o):
            both = D.join_odds(jk[mk], o)
            bb = both.dropna(subset=["close_o1", "close_o2", "k_close"])
            bb = bb[(bb.k_suspect == 0) & (bb.k_pre_vol >= 50)]
            if len(bb):
                pc = np.array([devig_power(a, b)[0] for a, b in zip(bb.close_o1, bb.close_o2)])
                out.append(f"- matches with both a Kalshi close and an OddsPortal close: {len(bb)}; "
                           f"mean |Kalshi - book| = {np.mean(np.abs(bb.k_close - pc)):.3f}, "
                           f"corr = {np.corrcoef(bb.k_close, pc)[0, 1]:.3f}")
    (ROOT / "reports" / "data_consistency.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
