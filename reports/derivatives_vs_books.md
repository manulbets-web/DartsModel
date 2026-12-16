# Book derivative lines vs the leg model

Joined fixtures: 26; derivative prices (close): 190 (bet365: 188, fanduel: 2).

## Calibration by side (close, pushes excluded)

| kind         |   n |   book_p |   model_p |   win_rate |   z_book |   z_model |   roi_close |
|:-------------|----:|---------:|----------:|-----------:|---------:|----------:|------------:|
| handicap_dog |  95 |   0.6618 |    0.6942 |        0.6 |  -1.4662 |   -2.2699 |     -0.1735 |
| handicap_fav |  95 |   0.3382 |    0.3058 |        0.4 |   1.4662 |    2.2699 |      0.293  |

## Book vs model accuracy on the same lines

|                        |   n |   book_brier |   model_brier |   roi_close_all |
|:-----------------------|----:|-------------:|--------------:|----------------:|
| ('bet365', 'spreads')  | 188 |       0.1885 |        0.1974 |          0.0616 |
| ('fanduel', 'spreads') |   2 |       0.2458 |        0.5957 |         -0.115  |

## Model picks (one row per book line and side with EV above the threshold)

| price   |   ev_threshold |   bets |   fixtures |   mean_ev |     roi |   win_rate_ex_push |
|:--------|---------------:|-------:|-----------:|----------:|--------:|-------------------:|
| open    |           0    |     26 |         13 |    0.0886 |  0.0383 |             0.6538 |
| open    |           0.03 |      9 |          6 |    0.2398 | -0.0956 |             0.3333 |
| open    |           0.06 |      5 |          3 |    0.3972 | -1      |             0      |
| open    |           0.1  |      5 |          3 |    0.3972 | -1      |             0      |
| close   |           0    |     32 |         17 |    0.1361 | -0.3559 |             0.3125 |
| close   |           0.03 |     26 |         14 |    0.1664 | -0.3335 |             0.2692 |
| close   |           0.06 |     21 |         13 |    0.1953 | -0.3286 |             0.2381 |
| close   |           0.1  |     16 |         10 |    0.2339 | -0.5406 |             0.1875 |

## Line movement on the model's +3% EV picks at the open

9 picks; the book's probability for the picked side rose by +0.013 on average from open to close; it moved towards the model on 33% and away on 0% (unchanged 67%).
