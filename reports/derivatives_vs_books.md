# Book derivative lines vs the leg model

Joined fixtures: 468; derivative prices (close): 9790 (bet365: 7250, draftkings: 1504, fanduel: 1036).

## Calibration by side, main vs alternate lines (close, pushes excluded)

|                         |    n |   book_p |   model_p |   win_rate |   z_book |   z_model |   roi_close |
|:------------------------|-----:|---------:|----------:|-----------:|---------:|----------:|------------:|
| ('handicap_dog', False) | 1912 |   0.7496 |    0.7598 |     0.7646 |   1.666  |    0.5459 |     -0.0428 |
| ('handicap_dog', True)  | 1040 |   0.5361 |    0.5515 |     0.5481 |   0.7796 |   -0.2225 |     -0.0711 |
| ('handicap_fav', False) | 1912 |   0.2504 |    0.2402 |     0.2354 |  -1.666  |   -0.5459 |     -0.177  |
| ('handicap_fav', True)  | 1040 |   0.4639 |    0.4485 |     0.4519 |  -0.7796 |    0.2225 |     -0.1153 |
| ('total_over', False)   | 1226 |   0.6695 |    0.6741 |     0.6737 |   0.3892 |   -0.0388 |     -0.0926 |
| ('total_over', True)    |  717 |   0.5045 |    0.5014 |     0.5021 |  -0.1317 |    0.0354 |     -0.0877 |
| ('total_under', False)  | 1226 |   0.3305 |    0.3259 |     0.3263 |  -0.3892 |    0.0388 |     -0.2062 |
| ('total_under', True)   |  717 |   0.4955 |    0.4986 |     0.4979 |   0.1317 |   -0.0354 |     -0.0788 |

## Book vs model accuracy on the same lines

|                                   |    n |   book_brier |   model_brier |   roi_close_all |
|:----------------------------------|-----:|-------------:|--------------:|----------------:|
| ('bet365', 'spreads', 'legs')     | 3790 |       0.1548 |        0.1517 |         -0.1123 |
| ('bet365', 'spreads', 'sets')     |  428 |       0.1727 |        0.1768 |         -0.0517 |
| ('bet365', 'totals', 'legs')      | 3032 |       0.147  |        0.1453 |         -0.1378 |
| ('draftkings', 'spreads', 'legs') |  638 |       0.2404 |        0.2345 |         -0.0863 |
| ('draftkings', 'spreads', 'sets') |  138 |       0.1814 |        0.1801 |         -0.1388 |
| ('draftkings', 'totals', 'legs')  |  662 |       0.2432 |        0.2428 |         -0.0825 |
| ('draftkings', 'totals', 'sets')  |   66 |       0.2406 |        0.2434 |         -0.0328 |
| ('fanduel', 'spreads', 'legs')    |  878 |       0.2463 |        0.2423 |         -0.1001 |
| ('fanduel', 'spreads', 'sets')    |   32 |       0.2326 |        0.2686 |         -0.1328 |
| ('fanduel', 'totals', 'legs')     |  126 |       0.2336 |        0.2386 |         -0.0897 |

## Model picks (one row per book line and side with EV above the threshold)

| price   |   ev_threshold |   bets |   fixtures |   mean_ev |     roi |   win_rate_ex_push |
|:--------|---------------:|-------:|-----------:|----------:|--------:|-------------------:|
| open    |           0    |    439 |        171 |    0.0584 |  0.0383 |             0.4806 |
| open    |           0.03 |    250 |        105 |    0.0935 | -0.0706 |             0.416  |
| open    |           0.06 |    149 |         70 |    0.1269 | -0.187  |             0.3557 |
| open    |           0.1  |     77 |         41 |    0.1749 | -0.3468 |             0.2857 |
| close   |           0    |    743 |        240 |    0.0863 |  0.0989 |             0.502  |
| close   |           0.03 |    463 |        170 |    0.1308 |  0.0974 |             0.4471 |
| close   |           0.06 |    310 |        123 |    0.1733 |  0.1049 |             0.4323 |
| close   |           0.1  |    204 |         88 |    0.2228 |  0.1472 |             0.4265 |

## Line movement on the model's +3% EV picks at the open

250 picks; the book's probability for the picked side rose by -0.011 on average from open to close; it moved towards the model on 22% and away on 39% (unchanged 39%).
