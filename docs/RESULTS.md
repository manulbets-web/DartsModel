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

## 6. Book derivative lines vs the model (OddsPapi, Mar-Dec 2026)

`scripts/derivatives_vs_books.py` and `scripts/derivatives_stats.py`;
tables in `reports/derivatives_vs_books.md` and `reports/derivatives_stats.md`.

Data: bet365, DraftKings and FanDuel opening and closing prices for every
handicap and total line on 922 PDC fixtures (TV events, European Tour, World
Series, World Championship), 771 of which join a graded Wikipedia result;
11,110 closing line-sides. Cleaning that mattered:

* OddsPapi files set and leg lines under the same "Leg Handicap" / "Total
  Legs" markets; FanDuel's lines in sets matches are legs, bet365's are sets.
  Leg lines in sets matches cannot be graded (Wikipedia has set scores) and
  are dropped.
* Some "pairs" are not complementary: bet365's two "win 6-0" bets appear as
  the two sides of a -5.5 handicap; FanDuel files something as "total legs
  4.0" in first-to-6 matches. Only genuine two-way pairs (implied sum 0.98 to
  1.30, both at open and at close) and lines inside the possible score range
  are kept. Before this, picks showed impossible returns (+80% to +300%).
* Opening prices are compared with the model pinned to the *opening*
  moneyline; pinning to the closing moneyline leaked information and made the
  model look like it predicted line moves (79%) when it does not (52%).

**Accuracy at the close** (model pinned to the closing moneyline, 80% market
/ 20% model, vs the book's own closing price on the same line; gain = Brier
book - Brier model, fixture-clustered bootstrap):

| book, market (legs format) | lines | gain | 90% CI | P(gain <= 0) |
|---|---|---|---|---|
| bet365 handicaps | 4,020 | +0.0028 | +0.0012 to +0.0045 | 0.002 |
| bet365 totals | 3,254 | +0.0014 | +0.0005 to +0.0025 | 0.004 |
| DraftKings handicaps | 654 | +0.0060 | +0.0015 to +0.0103 | 0.015 |
| FanDuel handicaps | 1,136 | +0.0051 | +0.0006 to +0.0096 | 0.035 |
| DraftKings totals | 1,256 | -0.0001 | -0.0017 to +0.0015 | 0.52 |
| bet365 handicaps, **sets** (World Ch.) | 428 | -0.0041 | -0.0091 to +0.0005 | 0.93 |

So in legs formats the model prices handicaps (and bet365 totals) more
accurately than the books do, by a small margin; in sets matches it does not.
Calibration: the model is within one standard error on every side and line
type; books slightly underprice the side receiving legs on alternate
handicaps (75.4% priced, 76.3% won, z = 1.8).

**Returns** (one unit per line-side with model EV above the threshold):

| bet at | subset | EV > | bets | fixtures | ROI | 90% CI | P(ROI <= 0) |
|---|---|---|---|---|---|---|---|
| close | legs format | 3% | 460 | 180 | +11.1% | -7.0% to +28.6% | 0.16 |
| close | legs, alternate lines | 3% | 284 | 123 | +17.4% | -6.8% to +44.1% | 0.13 |
| close | legs, main lines | 3% | 176 | 112 | +0.9% | -15.7% to +16.7% | 0.46 |
| close | sets format | 3% | 49 | 27 | -26.7% | -58.3% to +9.1% | 0.90 |
| open | legs format | 3% | 218 | 90 | -1.0% | -24.2% to +22.8% | 0.53 |
| open | sets format | 3% | 50 | 26 | -57.5% | -74.8% to -35.9% | 1.00 |

**Line movement** (open-pinned model gap of more than 2 points vs the open
to close move): no general signal (52% of fixtures towards the model, 90% CI
48-56%; correlation 0.03). bet365 lines did drift towards the model (61%, CI
56-67%), FanDuel's away from it (33%, CI 28-38%).

## 7. What this means for betting

1. The moneyline is efficient at the close; the model is a ruler check, not
   the edge. Use the market close as the parent price.
2. Derivatives in **legs formats** (European Tour, Premier League, Matchplay,
   Grand Slam, Players Championship Finals): the pinned model is measurably
   more accurate than bet365, DraftKings and FanDuel on handicaps. The best
   candidate is bet365 alternate handicaps near the start (+17% in the
   backtest, not yet significant). Paper-trade this forward before staking.
3. **Sets formats (World Championship, Grand Prix):** no edge; the model was
   less accurate than bet365 and its picks lost. Don't bet its World
   Championship handicap or total "edges", including large underdog +2.5
   sets prices against heavy favourites.
4. Opening derivative prices: no edge once stale or mismatched quotes are
   removed; large model-book gaps at the open are mostly model error.
5. Before staking on 180s markets, replace the 180-rate prior with player
   180 rates; OddsPapi has most-180s prices but not the 180 counts needed to
   grade them.
