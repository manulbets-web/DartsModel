"""Significance tests on reports/derivatives_vs_books.csv (fixture-clustered bootstrap).

  1. Accuracy: Brier(book close) - Brier(model) per book/market/unit
  2. Returns: model picks above an EV threshold at closing and opening prices
  3. Line movement: does the open-pinned model's gap to the opening price
     predict the open -> close move?

    python scripts/derivatives_stats.py -> reports/derivatives_stats.md
"""
from __future__ import annotations

import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
REP = ROOT / "reports"
rng = np.random.default_rng(0)
B = 3000


def cluster_boot(g: pd.DataFrame, col: str) -> tuple[float, float, float]:
    f = g.groupby("fixtureId")[col].agg(["sum", "size"])
    s, n = f["sum"].values, f["size"].values
    if len(s) < 5:
        return np.nan, np.nan, np.nan
    r = np.array([s[i].sum() / n[i].sum() for i in (rng.integers(0, len(s), len(s)) for _ in range(B))])
    return np.percentile(r, 5), np.percentile(r, 95), float(np.mean(r <= 0))


def main() -> None:
    d = pd.read_csv(REP / "derivatives_vs_books.csv")
    out = ["# Derivative lines: significance (fixture-clustered bootstrap, 90% intervals)\n"]

    c = d[(d.when == "close") & (d.result != 0)].dropna(subset=["p_book", "p_model_cond"]).copy()
    c["y"] = (c.result == 1).astype(float)
    c["gain"] = (c.y - c.p_book) ** 2 - (c.y - c.p_model_cond) ** 2
    rows = []
    for key, g in [(("all", "", ""), c)] + list(c.groupby(["book", "marketType", "unit"])):
        lo, hi, p0 = cluster_boot(g, "gain")
        rows.append({"book": key[0], "market": key[1], "unit": key[2], "lines": len(g),
                     "fixtures": g.fixtureId.nunique(), "brier_book": ((g.y - g.p_book) ** 2).mean(),
                     "brier_model": ((g.y - g.p_model_cond) ** 2).mean(), "gain": g.gain.mean(),
                     "ci_lo": lo, "ci_hi": hi, "p_gain_le_0": p0})
    out.append("## 1. Accuracy at the close: model (pinned to the closing moneyline) vs the book's own price\n")
    out.append("gain = Brier(book) - Brier(model); positive means the model was more accurate.\n")
    out.append(pd.DataFrame(rows).round(4).to_markdown(index=False))

    rows = []
    for when in ("close", "open"):
        x = d[d.when == when]
        for label, sel in [("all", x), ("legs format", x[x.unit == "legs"]), ("sets format", x[x.unit == "sets"]),
                           ("legs, main lines", x[(x.unit == "legs") & x.is_main]),
                           ("legs, alternate lines", x[(x.unit == "legs") & ~x.is_main])]:
            for thr in (0.03, 0.06):
                p = sel[sel.ev > thr]
                if len(p) < 10:
                    continue
                lo, hi, p0 = cluster_boot(p, "ret")
                rows.append({"price": when, "subset": label, "ev_min": thr, "bets": len(p),
                             "fixtures": p.fixtureId.nunique(), "roi": p.ret.mean(), "ci_lo": lo,
                             "ci_hi": hi, "p_roi_le_0": p0})
    out.append("\n## 2. Model picks: return per unit staked\n")
    out.append("Close: model pinned to the closing moneyline, bet at the closing price. Open: model "
               "pinned to the opening moneyline (no look-ahead), bet at the opening price.\n")
    out.append(pd.DataFrame(rows).round(4).to_markdown(index=False))

    o = d[d.when == "open"].set_index(["fixtureId", "book", "kind", "line"])
    cc = d[d.when == "close"].set_index(["fixtureId", "book", "kind", "line"])
    m = o.join(cc[["p_book"]], rsuffix="_close").dropna(subset=["p_book", "p_book_close"]).reset_index()
    m["gap"] = m.p_model_cond - m.p_book
    m["mv"] = m.p_book_close - m.p_book
    x = m[(m.gap.abs() > 0.02) & (m.mv != 0)].copy()
    x["agree"] = (np.sign(x.gap) == np.sign(x.mv)).astype(float)
    rows = []
    for key, g in [("all", x)] + list(x.groupby("book")):
        f = g.groupby("fixtureId").agree.mean().values
        bs = [f[rng.integers(0, len(f), len(f))].mean() for _ in range(B)]
        rows.append({"book": key, "lines": len(g), "fixtures": len(f), "share_toward_model": g.agree.mean(),
                     "fixture_mean": f.mean(), "ci_lo": np.percentile(bs, 5), "ci_hi": np.percentile(bs, 95)})
    out.append("\n## 3. Line movement: open-pinned model gap (>2 points) vs the open -> close move\n")
    out.append(pd.DataFrame(rows).round(3).to_markdown(index=False))
    out.append(f"\nCorrelation of gap with move over all {len(m)} lines: {np.corrcoef(m.gap, m.mv)[0, 1]:.3f}.")
    (REP / "derivatives_stats.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
