# Book derivative lines vs the leg model

Joined fixtures: 771; derivative prices (close): 11110 (bet365: 7702, draftkings: 2114, fanduel: 1294).

## Calibration by side, main vs alternate lines (close, pushes excluded)

|                         |    n |   book_p |   model_p |   win_rate |   z_book |   z_model |   roi_close |
|:------------------------|-----:|---------:|----------:|-----------:|---------:|----------:|------------:|
| ('handicap_dog', False) | 2029 |   0.7477 |    0.7581 |     0.7634 |   1.7863 |    0.6203 |     -0.0405 |
| ('handicap_dog', True)  | 1175 |   0.5347 |    0.552  |     0.5481 |   0.9262 |   -0.2717 |     -0.0683 |
| ('handicap_fav', False) | 2029 |   0.2523 |    0.2419 |     0.2366 |  -1.7863 |   -0.6203 |     -0.1816 |
| ('handicap_fav', True)  | 1175 |   0.4653 |    0.448  |     0.4519 |  -0.9262 |    0.2717 |     -0.1178 |
| ('total_over', False)   | 1319 |   0.6658 |    0.6703 |     0.6694 |   0.3506 |   -0.087  |     -0.0885 |
| ('total_over', True)    | 1032 |   0.4974 |    0.4942 |     0.4884 |  -0.5878 |   -0.3815 |     -0.1    |
| ('total_under', False)  | 1319 |   0.3342 |    0.3297 |     0.3306 |  -0.3506 |    0.087  |     -0.2091 |
| ('total_under', True)   | 1032 |   0.5026 |    0.5058 |     0.5116 |   0.5878 |    0.3815 |     -0.0671 |

## Book vs model accuracy on the same lines

|                                   |    n |   book_brier |   model_brier |   roi_close_all |
|:----------------------------------|-----:|-------------:|--------------:|----------------:|
| ('bet365', 'spreads', 'legs')     | 4020 |       0.1545 |        0.1518 |         -0.1139 |
| ('bet365', 'spreads', 'sets')     |  428 |       0.1727 |        0.1768 |         -0.0517 |
| ('bet365', 'totals', 'legs')      | 3254 |       0.148  |        0.1465 |         -0.1378 |
| ('draftkings', 'spreads', 'legs') |  654 |       0.2405 |        0.2345 |         -0.0897 |
| ('draftkings', 'spreads', 'sets') |  138 |       0.1814 |        0.1801 |         -0.1388 |
| ('draftkings', 'totals', 'legs')  | 1256 |       0.2446 |        0.2446 |         -0.0821 |
| ('draftkings', 'totals', 'sets')  |   66 |       0.2406 |        0.2434 |         -0.0328 |
| ('fanduel', 'spreads', 'legs')    | 1136 |       0.2488 |        0.2437 |         -0.0944 |
| ('fanduel', 'spreads', 'sets')    |   32 |       0.2326 |        0.2686 |         -0.1328 |
| ('fanduel', 'totals', 'legs')     |  126 |       0.2336 |        0.2386 |         -0.0897 |

## Model picks (one row per book line and side with EV above the threshold)

| price   |   ev_threshold |   bets |   fixtures |   mean_ev |     roi |   win_rate_ex_push |
|:--------|---------------:|-------:|-----------:|----------:|--------:|-------------------:|
| open    |           0    |    476 |        194 |    0.0581 | -0.0063 |             0.4664 |
| open    |           0.03 |    268 |        116 |    0.0938 | -0.1156 |             0.3993 |
| open    |           0.06 |    160 |         78 |    0.1271 | -0.2236 |             0.3438 |
| open    |           0.1  |     81 |         44 |    0.1768 | -0.379  |             0.2716 |
| close   |           0    |    810 |        284 |    0.0905 |  0.0807 |             0.4951 |
| close   |           0.03 |    509 |        207 |    0.1365 |  0.0747 |             0.442  |
| close   |           0.06 |    343 |        153 |    0.181  |  0.0852 |             0.4286 |
| close   |           0.1  |    229 |        112 |    0.2323 |  0.1425 |             0.4323 |

## Line movement on the model's +3% EV picks at the open

268 picks; the book's probability for the picked side rose by -0.010 on average from open to close; it moved towards the model on 24% and away on 37% (unchanged 39%).
