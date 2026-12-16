# Results (first build, 16 Dec 2026)

All numbers are reproducible from the repo: `scripts/backtest.py`,
`scripts/derivative_check.py`, `scripts/bias.py`, `scripts/consistency.py`.

## 1. Walk-forward backtest (match winner)

Parameters are fitted on matches before 1 Jan 2023; every match from then on
is predicted using only earlier results. 4,339 test matches (TV events and
European Tour, Jan 2023 to Dec 2026).

| run | change | k | cv | form sd | test log loss | test Brier |
|---|---|---|---|---|---|---|
| v1 | raw averages; leg model fitted on in-match averages; form sd = residual sd | 0.0 | 0.16 | 5.7 | 0.6161 | 0.2139 |
| v1b | + event offsets (Grand Prix double-in, stage events) | 0.0 | 0.16 | 5.4 | 0.6156 | 0.2137 |
| v2 | + wider leg-parameter grid | 1.0 | 0.11 | 5.4 | 0.6127 | 0.2126 |
| v3 | + form sd tuned for prediction (fixes underconfidence) | 1.0 | 0.11 | 4.0 | 0.6107 | 0.2120 |
| v4 | leg model and form sd fitted jointly on exact-score likelihood | 1.5 | 0.16 | 2.0 | 0.6115 | 0.2122 |
| **v5** | v4 on a finer grid (**canonical**) | 1.5 | 0.16 | 2.5 | **0.6119** | **0.2123** |

v3 is marginally better on the winner alone, but its score distribution is
wrong (matches too short, see §2); v5 gets the winner almost as well and the
length right, which is what the derivatives need.

Rating parameters (all runs): half-life 365 days, prior weight 1 match at a
newcomer level of 87.

**Calibration (v5):** in every favourite-probability bin from 50% to 100%,
actual win rates are within about one standard error of the prediction.

## 2. Is the whole score distribution right? (derivative check)

`scripts/derivative_check.py`, v5, 4,339 test matches:

| | legs matches (3,827) | sets matches (512) |
|---|---|---|
| mean total, predicted / actual | 10.18 / 10.13 legs | 4.14 / 4.06 sets |
| over at model's median line, predicted / actual | 47.8% / 46.5% (z = -1.7) | 49.2% / 45.7% (z = -1.6) |
| favourite -1.5, predicted / actual | 52.6% / 54.8% (z = +2.8) | 49.9% / 49.6% (z = -0.1) |
| favourite wins, predicted / actual | 63.9% / 66.1% | 68.3% / 65.2% |
| PIT spread (ideal 0.289) | 0.283 | 0.263 |

The v3 model (leg model fitted on in-match averages) had matches far too
short: overs landed 53.5% against 47.6% predicted in legs matches (z = 7.4)
and 58.6% against 48.6% in sets (z = 4.6). Fitting on the exact-score
likelihood fixed that.

Remaining miscalibration: favourites in legs formats win slightly more than
predicted and favourites in sets (World Championship, Grand Prix) slightly
less. Next fix: a separate form spread per format, or a stage-pressure term.
When pricing, the moneyline is pinned to the market blend anyway, which
removes most of this from the children.

## 3. Model vs the closing line (OddsPortal average close)

Test matches with a closing price and a score that agrees between the two
sources: **971** (Jan 2023 to Dec 2026; the latest ~50 matches of each
tournament-season, so mostly later rounds). `reports/odds_backtest_verified.json`.

| | log loss | Brier |
|---|---|---|
| book close (de-vigged) | **0.5952** | **0.2052** |
| model | 0.6073 | 0.2105 |
| blend, 20% model / 80% close | 0.5945 | |

* The close is clearly sharper than the model; a 10-30% model weight
  improves the close by a hair (0.0007 log loss), which is inside the noise.
* Predicting the closing line: correlation 0.886 on the logit scale, mean
  absolute gap 7.0 probability points.
* Information beyond the close (logistic regression of the result on the
  close and on model minus close): coefficient on the close 0.99 (se 0.11),
  on model minus close +0.19 (se 0.20). Positive but not significant.

**Derivatives with the moneyline pinned to the close** (what the pricer
actually does), same 971 matches:

| | legs (670) | sets (301) |
|---|---|---|
| total, predicted / actual | 13.63 / 13.74 legs | 4.45 / 4.38 sets |
| over at the middle line | 49.5% / 51.2% (z = +0.9) | 48.6% / 45.5% (z = -1.1) |
| favourite -1.5 | 59.7% / 60.9% (z = +0.6) | 52.1% / 49.5% (z = -0.9) |

So given the right moneyline, the leg model gets handicaps and totals right
to within sampling error. That is the piece to test against book derivative
lines once OddsPapi history is connected.

## 4. Kalshi

* Darts match markets since 28 Sep 2026: 1,025 matches. Pre-match volume:
  MODUS Super Series 45%, World Championship 41% (already, mid-event), Grand
  Slam 7%, Players Championship Finals 6%. Floor Players Championship
  events are listed but trade essentially nothing before the start.
* Kalshi close vs book close (103 matches with both): mean gap 2.1
  probability points, correlation 0.991.
* Calibration of the Kalshi close (426 liquid settled matches, all
  competitions): favourites priced 73.5% won 74.2%; every price bin within
  about one standard error.
* The **opening** price underrated favourites by 2.5 points on average (z =
  1.2, not yet significant); the close was sharper than the open (Brier 0.1655
  vs 0.1706).
* Model vs Kalshi on the 120 liquid PDC matches it can price: model log loss
  0.659 vs close 0.643 vs open 0.637. The model's gap to the opening price
  correlates 0.41 with the open-to-close move, and on the 96 matches with a
  gap of more than 0.1 in logit the price moved towards the model 58% of the
  time. Suggestive of closing-line value, but a small sample.

## 5. Directional bias in book closing lines

4,320 finished OddsPortal matches with closing odds (Dec 2020 to Dec 2026),
median overround 5.3%. Full tables: `reports/bias.md`.

* **Big favourites are overpriced.** Favourites priced 80-90% (power
  de-vig) won 79.7% against 83.8% implied (n = 565, z = -2.7), in both
  halves of the sample (2020 to mid-2024: z = -1.7; mid-2024 to 2026: z =
  -2.1). Backing the underdog in those matches returned +1.9% at *average*
  closing odds; at the best available price it would be a few points better.
  About 40 slices were tested, so treat this as a lead to confirm forward,
  not a proven edge.
* **No general favourite-longshot bias.** The overall slope is 0.88 with
  power de-vig but 1.00 (se 0.08) with proportional de-vig, so it depends on
  the margin-removal method rather than on the market.
* Floor Players Championship favourites slightly overpriced (-1.8 points, z
  = -1.9); World Matchplay favourites slightly underpriced (+4.2, z = 1.2);
  Grand Prix favourites overpriced (-4.2, z = -1.2). None significant alone.
* Popular players (Littler, van Gerwen, Humphries, Price and others): no
  measurable bias as favourites or as underdogs.
* First-listed player: -0.9 points (z = -1.3), nothing.

## 6. What this means for betting

1. The moneyline is efficient at the close; the model is a ruler check, not
   the edge. Use the sharp close (or Kalshi when liquid) as the parent price.
2. The edge candidates are (a) derivatives (handicaps, totals, correct score,
   180s) that books price off their own heuristics, which the pinned model
   now prices coherently, and (b) the 80-90% favourite zone and early Kalshi
   prices. Both need forward collection: OddsPapi for book derivative
   history, the Kalshi order-book schedule for opening liquidity.
3. Before staking on 180s markets, replace the 180-rate prior with player
   180 rates (Darts Orakel licence or OddsPapi most-180s history).
