# Model design

## 1. Framework: a structural, leg-level model

Darts is a sequence of races. Each leg, both players throw alternately from
501, and whoever finishes first (on a double) wins it. Throw order alternates
every leg (and the first throw of each set alternates in sets play). Every
market is then a function of three layers:

```
player skill  ->  leg race (who finishes first, in how many visits)
              ->  set/match Markov chain (format)
              ->  score distribution -> every market
```

Each layer is computed exactly rather than simulated:

* `darts/leg_model.py`: average -> distribution of visits to finish a leg ->
  P(win leg on throw) and P(win leg against throw).
* `darts/markov.py`: exact dynamic programme over (legs, sets, who throws)
  for every PDC format, including two-clear-legs rules and sudden death.
* `darts/markets.py`: moneyline, handicaps, totals, correct score, 180s.

## 2. Assumptions

| # | Assumption | Why it is reasonable | How it can fail |
|---|---|---|---|
| A1 | A player's level on the day is summarised by one three-dart average | the average is the dominant statistic; scoring and finishing are highly correlated | a strong scorer with poor doubles is mis-ranked (add checkout % as a second skill, v2) |
| A2 | Darts-to-finish ~ Gamma(mean = 3*501/avg + k, cv); visits = ceil(darts/3) | gives a realistic leg-length spread and a throw advantage that grows with standard | tails (very short legs) may be too thin; checked by the score-distribution calibration |
| A3 | Legs are independent given the two players' levels on the day | standard in tennis/darts Markov models | momentum and pressure effects; deciding legs (testable later) |
| A4 | Form on the day ~ Normal(rating, form_sd), independent between players | match averages scatter by about 4-6 points around a player's level | stage nerves, travel, illness; heavier tails |
| A5 | Ratings move slowly: exponentially weighted past averages, shrunk to a newcomer prior | averages are stable and observed every match, unlike leg wins | sudden changes (new darts, injury); half-life tuned on data |
| A6 | Who throws first is 50/50 pre-match | the bull-up is close to a coin flip between pros | the better player wins more bull-ups (small) |
| A7 | 180s per visit are Poisson-like with a player rate, overdispersed (negative binomial) | standard count model | rate prior is a placeholder until 180 data is added |

## 3. Data inputs

| Input | Source | Used for |
|---|---|---|
| Match result, format, both three-dart averages, seeds, round, date | Wikipedia event brackets (`scrapers/wikipedia.py`) | ratings, leg-model fit, outcomes |
| Average closing odds, result | OddsPortal season pages (`scrapers/oddsportal.py`) | market benchmark, bias study, model/market blend |
| Kalshi match markets, every trade, order-book snapshots | Kalshi public API (`scrapers/kalshi.py`) | exchange price history, liquidity, bias study |
| Per-book odds timelines incl. handicaps, totals, most 180s | OddsPapi (needs a free key as repo secret `ODDSPAPI_API_KEY`) | derivative bias tests, CLV (not yet wired) |
| Player 180s, checkout %, darts at doubles | Darts Orakel / DartsDatabase (behind bot protection; licence or manual export) | 180s and checkout markets (v2) |

## 4. Distributions and parameters

| Quantity | Distribution | Parameters (fitted in `scripts/backtest.py`) |
|---|---|---|
| Darts to finish a leg | Gamma(mean 3*501/avg + k, cv) | k (finishing penalty, darts), cv |
| Visits to finish | ceil(darts/3) | - |
| Leg won on / against throw | race between two visit distributions | - |
| Match score | exact Markov chain | format |
| Player average on the day | Normal(mu_rating, form_sd^2 + rating uncertainty) | form_sd |
| Rating | EW mean of past averages, half-life h, prior weight n0 at m0 | h, n0, m0 |
| 180s per player | NegBin(mean = rate x visits, size 12), mixed over match length | rate(avg) prior |

## 5. From model to bets

1. **Parent price.** Blend the model's match probability with the de-vigged
   sharp market on the logit scale (weight from the backtest). The sharp
   market is the ruler; the model adds what it can.
2. **Children.** `fit_to_market` moves the rating gap until the moneyline
   equals the blended parent, keeps the pair's average level (which sets leg
   length and the throw advantage), and reads handicaps, totals, correct
   score and 180s off that one distribution.
3. **Edges.** Compare each child to the book's line; act where the book's
   child is out of line with its own parent by more than the threshold.
4. **Grading.** Log every price; grade by closing-line value (where we have
   a timeline), by outcome, and by calibration.

## 6. Known limits / next versions

* Ratings ignore opponent strength (averages are mostly self-driven) and
  stage vs floor effects; v2: a state-space (Kalman) rating with an
  event-type offset.
* Only televised events are in Wikipedia; floor (Players Championship)
  results would need Flashscore or a data licence.
* Checkout skill is folded into k; v2 adds a per-player finishing skill
  (checkout %), which matters most in short formats and for checkout props.
* 180s use a prior rate; plug in player 180 rates when a source is licensed.
