# DartsModel

Leg-level Markov pricing of PDC darts markets, with walk-forward backtesting
against closing lines and results.

```
three-dart averages ─► player ratings ─► leg race (visits to finish)
                                        ─► exact set/match Markov chain
                                        ─► moneyline, handicaps, totals,
                                           correct score, 180s
```

## Layout

| Path | What it is |
|---|---|
| `darts/leg_model.py` | average -> visits-to-finish distribution -> P(win leg on / against throw) |
| `darts/markov.py` | exact score distribution for every PDC format (sets, legs, two clear, sudden death) |
| `darts/ratings.py` | walk-forward player ratings and form-integrated win probability |
| `darts/markets.py` | market hierarchy pricers; `fit_to_market` pins children to a parent price |
| `darts/odds.py` | de-vig (proportional, power, Shin), logit helpers |
| `darts/data.py` | loads and joins the sources, name matching, event formats |
| `scrapers/` | Wikipedia brackets, OddsPortal closing odds, Kalshi markets/trades/order books |
| `scripts/backtest.py` | fits parameters before a cut-off, predicts every later match, scores vs close and result |
| `scripts/bias.py` | directional-bias study of closing lines (favourite-longshot, event, format, popular players, Kalshi) |
| `scripts/derivative_check.py` | are totals and handicaps calibrated, not just the winner? |
| `scripts/consistency.py` | cross-source consistency report |
| `scripts/price_match.py` | price the full market board for one match (optionally blended with market odds) |
| `docs/` | data sources, market hierarchy, model design, results |
| `reports/` | generated backtest and bias output |
| `.github/workflows/` | `scrape.yml` (data), `probe.yml` (source reachability) |

## Running

```bash
pip install -r requirements.txt
python -m pytest -q                 # engine + parser tests
python scripts/backtest.py          # -> reports/backtest_summary.json, csvs
python scripts/bias.py              # -> reports/bias.md
python scripts/price_match.py "Luke Littler" "Gian van Veen" --unit sets --best-of 7 --event wc --odds 1.30 3.60
```

Data is collected on GitHub's runners: change `jobs/scrape.trigger` (list
the sources to run: `wikipedia oddsportal kalshi`) and push, or run the
`scrape-data` workflow by hand. Results are committed to `data/raw/`.

To snapshot Kalshi order books through an event, uncomment the `schedule`
block in `.github/workflows/scrape.yml` (it costs Actions minutes).

## Results

See `docs/RESULTS.md`. In short: calibrated out of sample (log loss 0.612 on
4,339 matches since 2023); the book close is sharper on the winner (0.595 vs
0.607); with the moneyline pinned to the close, handicaps and totals are
calibrated to within sampling error; big favourites (80-90%) look overpriced
in closing lines.

## Optional: OddsPapi

Per-book odds timelines (opening to closing, including handicaps, total legs
and most 180s) need a free OddsPapi key. Add it as the repository secret
`ODDSPAPI_API_KEY`; the scraper for it is the next piece to add.
