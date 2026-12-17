# Derivative lines: significance (fixture-clustered bootstrap, 90% intervals)

## 1. Accuracy at the close: model (pinned to the closing moneyline) vs the book's own price

gain = Brier(book) - Brier(model); positive means the model was more accurate.

| book       | market   | unit   |   lines |   fixtures |   brier_book |   brier_model |    gain |   ci_lo |   ci_hi |   p_gain_le_0 |
|:-----------|:---------|:-------|--------:|-----------:|-------------:|--------------:|--------:|--------:|--------:|--------------:|
| all        |          |        |   11110 |        771 |       0.1802 |        0.1782 |  0.002  |  0.0007 |  0.0032 |        0.0047 |
| bet365     | spreads  | legs   |    4020 |        333 |       0.1545 |        0.1518 |  0.0028 |  0.0012 |  0.0045 |        0.0023 |
| bet365     | spreads  | sets   |     428 |         61 |       0.1727 |        0.1768 | -0.0041 | -0.0091 |  0.0005 |        0.9253 |
| bet365     | totals   | legs   |    3254 |        351 |       0.148  |        0.1465 |  0.0014 |  0.0005 |  0.0025 |        0.0043 |
| draftkings | spreads  | legs   |     654 |        276 |       0.2405 |        0.2345 |  0.006  |  0.0015 |  0.0103 |        0.0153 |
| draftkings | spreads  | sets   |     138 |         38 |       0.1814 |        0.1801 |  0.0013 | -0.005  |  0.0077 |        0.3663 |
| draftkings | totals   | legs   |    1256 |        602 |       0.2446 |        0.2446 | -0.0001 | -0.0017 |  0.0015 |        0.5237 |
| draftkings | totals   | sets   |      66 |         24 |       0.2406 |        0.2434 | -0.0029 | -0.012  |  0.005  |        0.7    |
| fanduel    | spreads  | legs   |    1136 |        455 |       0.2488 |        0.2437 |  0.0051 |  0.0006 |  0.0096 |        0.035  |
| fanduel    | spreads  | sets   |      32 |         12 |       0.2326 |        0.2686 | -0.036  | -0.1153 |  0.0518 |        0.7213 |
| fanduel    | totals   | legs   |     126 |         55 |       0.2336 |        0.2386 | -0.005  | -0.0099 | -0.0004 |        0.9647 |

## 2. Model picks: return per unit staked

Close: model pinned to the closing moneyline, bet at the closing price. Open: model pinned to the opening moneyline (no look-ahead), bet at the opening price.

| price   | subset                |   ev_min |   bets |   fixtures |     roi |   ci_lo |   ci_hi |   p_roi_le_0 |
|:--------|:----------------------|---------:|-------:|-----------:|--------:|--------:|--------:|-------------:|
| close   | all                   |     0.03 |    509 |        207 |  0.0747 | -0.0832 |  0.2376 |       0.2297 |
| close   | all                   |     0.06 |    343 |        153 |  0.0852 | -0.1094 |  0.2849 |       0.238  |
| close   | legs format           |     0.03 |    460 |        180 |  0.1111 | -0.0699 |  0.2855 |       0.156  |
| close   | legs format           |     0.06 |    302 |        127 |  0.135  | -0.0843 |  0.3477 |       0.1613 |
| close   | sets format           |     0.03 |     49 |         27 | -0.2669 | -0.5829 |  0.0911 |       0.897  |
| close   | sets format           |     0.06 |     41 |         26 | -0.2819 | -0.5769 |  0.0847 |       0.8993 |
| close   | legs, main lines      |     0.03 |    176 |        112 |  0.0091 | -0.1567 |  0.1667 |       0.4647 |
| close   | legs, main lines      |     0.06 |    122 |         76 |  0.0102 | -0.1835 |  0.196  |       0.4627 |
| close   | legs, alternate lines |     0.03 |    284 |        123 |  0.1742 | -0.0675 |  0.4409 |       0.1293 |
| close   | legs, alternate lines |     0.06 |    180 |         87 |  0.2197 | -0.0967 |  0.5462 |       0.1253 |
| open    | all                   |     0.03 |    268 |        116 | -0.1156 | -0.3139 |  0.0781 |       0.8397 |
| open    | all                   |     0.06 |    160 |         78 | -0.2236 | -0.454  |  0.0293 |       0.9273 |
| open    | legs format           |     0.03 |    218 |         90 | -0.0102 | -0.2424 |  0.2283 |       0.5327 |
| open    | legs format           |     0.06 |    125 |         57 | -0.0904 | -0.3704 |  0.1932 |       0.7073 |
| open    | sets format           |     0.03 |     50 |         26 | -0.5752 | -0.7483 | -0.3589 |       1      |
| open    | sets format           |     0.06 |     35 |         21 | -0.6991 | -0.874  | -0.4752 |       1      |
| open    | legs, main lines      |     0.03 |     89 |         60 | -0.0024 | -0.2585 |  0.2319 |       0.5093 |
| open    | legs, main lines      |     0.06 |     50 |         37 |  0.0757 | -0.2335 |  0.3536 |       0.347  |
| open    | legs, alternate lines |     0.03 |    129 |         56 | -0.0155 | -0.3169 |  0.2835 |       0.561  |
| open    | legs, alternate lines |     0.06 |     75 |         36 | -0.2011 | -0.589  |  0.2191 |       0.7953 |

## 3. Line movement: open-pinned model gap (>2 points) vs the open -> close move

| book       |   lines |   fixtures |   share_toward_model |   fixture_mean |   ci_lo |   ci_hi |
|:-----------|--------:|-----------:|---------------------:|---------------:|--------:|--------:|
| all        |    1876 |        383 |                0.487 |          0.521 |   0.484 |   0.558 |
| bet365     |    1038 |        211 |                0.536 |          0.614 |   0.559 |   0.665 |
| draftkings |     356 |        153 |                0.562 |          0.565 |   0.5   |   0.631 |
| fanduel    |     482 |        213 |                0.328 |          0.327 |   0.279 |   0.379 |

Correlation of gap with move over all 10650 lines: 0.026.
