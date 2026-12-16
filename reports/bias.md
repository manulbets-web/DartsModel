# Directional bias in darts closing lines

OddsPortal finished matches with closing odds: **4320** (2020-12-21 to 2026-12-16), median overround 5.3%. Probabilities are de-vigged with the power method; ROI uses the average closing odds.


## Favourite by implied probability

| fav_bin      |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:-------------|-----:|----------:|---------:|--------:|--------:|---------------:|
| (0.499, 0.6] | 1373 |    0.5541 |   0.5608 |  0.0067 |  0.4999 |        -0.0316 |
| (0.6, 0.7]   | 1422 |    0.6515 |   0.6336 | -0.0179 | -1.4204 |        -0.0579 |
| (0.7, 0.8]   |  864 |    0.7446 |   0.7535 |  0.0088 |  0.5956 |        -0.0117 |
| (0.8, 0.9]   |  565 |    0.8379 |   0.7965 | -0.0415 | -2.6836 |        -0.0685 |
| (0.9, 0.95]  |   69 |    0.9252 |   0.9275 |  0.0024 |  0.0744 |        -0.0086 |

## Favourites by event

| event       |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:------------|-----:|----------:|---------:|--------:|--------:|---------------:|
| euro_champ  |   31 |    0.647  |   0.6129 | -0.0341 | -0.4074 |        -0.0745 |
| floor_pc    | 2334 |    0.6622 |   0.6444 | -0.0178 | -1.8629 |        -0.0579 |
| grandprix   |  186 |    0.6544 |   0.6129 | -0.0415 | -1.2136 |        -0.0943 |
| grandslam   |  299 |    0.6913 |   0.7124 |  0.021  |  0.8138 |         0.0106 |
| masters     |  123 |    0.6457 |   0.6179 | -0.0278 | -0.6583 |        -0.0795 |
| matchplay   |  185 |    0.6606 |   0.7027 |  0.0421 |  1.2441 |         0.0211 |
| pcf         |  248 |    0.6789 |   0.6895 |  0.0106 |  0.3664 |        -0.0049 |
| premier     |  289 |    0.6257 |   0.6367 |  0.011  |  0.3918 |        -0.0193 |
| ukopen      |   50 |    0.6957 |   0.74   |  0.0443 |  0.7023 |         0.0286 |
| wc          |  332 |    0.7214 |   0.7108 | -0.0106 | -0.4474 |        -0.0343 |
| worldseries |  243 |    0.704  |   0.7284 |  0.0244 |  0.8683 |         0.0121 |

## Favourites by format

| unit   |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:-------|-----:|----------:|---------:|--------:|--------:|---------------:|
| legs   | 3802 |    0.6652 |   0.6604 | -0.0047 | -0.6365 |        -0.0375 |
| sets   |  518 |    0.6974 |   0.6757 | -0.0217 | -1.1121 |        -0.0558 |

## Favourites by year

|   year |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|-------:|-----:|----------:|---------:|--------:|--------:|---------------:|
|   2020 |   43 |    0.7062 |   0.7674 |  0.0613 |  0.9105 |         0.0756 |
|   2021 |  529 |    0.6658 |   0.6957 |  0.0299 |  1.4925 |         0.0135 |
|   2022 |  447 |    0.6689 |   0.6398 | -0.0291 | -1.3387 |        -0.0758 |
|   2023 |  646 |    0.6629 |   0.644  | -0.019  | -1.0463 |        -0.0548 |
|   2024 |  739 |    0.6714 |   0.6468 | -0.0245 | -1.458  |        -0.0697 |
|   2025 |  849 |    0.6715 |   0.6702 | -0.0013 | -0.0846 |        -0.0304 |
|   2026 | 1067 |    0.6694 |   0.6664 | -0.003  | -0.2148 |        -0.0332 |

## First-listed player

| all   |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:------|-----:|----------:|---------:|--------:|--------:|---------------:|
| all   | 4320 |    0.6015 |   0.5921 | -0.0094 | -1.3442 |        -0.0552 |

## Popular player as favourite

| fav_popular   |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:--------------|-----:|----------:|---------:|--------:|--------:|---------------:|
| False         | 2896 |    0.648  |   0.6412 | -0.0068 | -0.7839 |        -0.0425 |
| True          | 1424 |    0.7118 |   0.7051 | -0.0067 | -0.5783 |        -0.0342 |

## Popular player as underdog (underdog side shown)

| dog_popular   |    n |   implied |   actual |    edge |       z |   roi_avg_odds |
|:--------------|-----:|----------:|---------:|--------:|--------:|---------------:|
| False         | 3785 |    0.3257 |   0.3345 |  0.0087 |  1.1787 |        -0.0616 |
| True          |  535 |    0.3678 |   0.3607 | -0.0071 | -0.3446 |        -0.1102 |

## Favourite-longshot slope

Logistic fit of favourite wins on logit(implied): slope **0.883** (se 0.068, n=4320). A slope above 1 means favourites win more often than the price says (longshots overpriced); below 1 the reverse.


## Kalshi

Kalshi darts match markets since 2026-09-28: 1025 matches. Where the pre-match volume is:

| competition                  |   matches |   median_prematch_contracts |   prematch_contracts |   share |
|:-----------------------------|----------:|----------------------------:|---------------------:|--------:|
| MODUS Super Series           |       649 |                      46.01  |            307983    |   0.451 |
| PDC World Championship       |        77 |                     130.05  |            279186    |   0.408 |
| Grand Slam                   |        62 |                     237.34  |             50607.1  |   0.074 |
| Players Championship Finals  |        52 |                     408.42  |             38096.6  |   0.056 |
| European Championship        |        31 |                     145.48  |              6179.27 |   0.009 |
| other                        |        32 |                       1.005 |              1450.21 |   0.002 |
| Players Championship (floor) |       122 |                       0     |                 0    |   0     |

Settled matches with >=50 contracts traded before the session start (in-play leakage removed): **426** (all competitions).

Favourite win rate vs price (ROI ignores Kalshi fees):

| price   | favourite_bin   |   n |   price_mean |   actual |    edge |       z |   roi_fav_at_price |
|:--------|:----------------|----:|-------------:|---------:|--------:|--------:|-------------------:|
| open    | (0.499, 0.6]    | 125 |       0.5563 |   0.6    |  0.0437 |  0.9848 |             0.0789 |
| open    | (0.6, 0.7]      |  97 |       0.6514 |   0.6598 |  0.0084 |  0.173  |             0.0135 |
| open    | (0.7, 0.8]      |  76 |       0.7571 |   0.8289 |  0.0718 |  1.4641 |             0.097  |
| open    | (0.8, 0.9]      |  51 |       0.8547 |   0.8431 | -0.0116 | -0.2352 |            -0.0135 |
| open    | (0.9, 1.0]      |  77 |       0.9665 |   0.961  | -0.0055 | -0.2684 |            -0.0057 |
| open    | all             | 426 |       0.7237 |   0.7488 |  0.0252 |  1.2352 |             0.0409 |
| close   | (0.499, 0.6]    | 106 |       0.5492 |   0.5566 |  0.0074 |  0.154  |             0.0005 |
| close   | (0.6, 0.7]      | 104 |       0.6512 |   0.6538 |  0.0027 |  0.0576 |             0.0083 |
| close   | (0.7, 0.8]      |  67 |       0.7483 |   0.7463 | -0.002  | -0.038  |            -0.0027 |
| close   | (0.8, 0.9]      |  60 |       0.8425 |   0.85   |  0.0075 |  0.1602 |             0.0107 |
| close   | (0.9, 1.0]      |  89 |       0.9708 |   0.9888 |  0.018  |  1.0187 |             0.0193 |
| close   | all             | 426 |       0.7348 |   0.7418 |  0.007  |  0.3502 |             0.0073 |

Open to close: mean absolute move 0.053; Brier open 0.1706 vs close 0.1655.
