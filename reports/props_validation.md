# Prop prices against real match statistics

537 matches with a closing moneyline, a most-180s close and Sportradar statistics, 2026-03-20 to 2026-11-22. Each is priced as on the board from the closing moneyline. The 180 test is partly in sample (season rates include these matches) and the checkout curve was fitted on the same statistics, so read both as consistency checks.

## 180s

- Legs: 5762 played, 5774 expected.
- 180s: 3050 thrown, 3026 expected (ratio 1.008).
- Total 180s at the model's own even-money line: over predicted 49.9%, happened 49.2%.
- Most 180s, log loss if a favourite's rate is raised for winning more legs than usual: 0.9694 (not used).
- Most 180s, log loss: model 0.9679, books' no-vig close 0.9608 (difference +0.0071, standard error 0.0063; lower is better).

## Checkouts

- 100+ checkouts: 671 hit, 680 expected.

| Highest checkout over | predicted | happened |
|---|---|---|
| 100.5 | 69.3% | 66.1% |
| 120.5 | 43.8% | 43.9% |
| 140.5 | 21.9% | 21.8% |
| 169.5 | 4.2% | 3.9% |

By format (the sets matches here are the World Grand Prix, which is double-start and not modelled: far fewer 180s a leg):

| unit   |   matches |   legs_played_over_expected |   ratio_180 |   per_leg_180_actual |   per_leg_180_expected |   ll_model |   ll_book |
|:-------|----------:|----------------------------:|------------:|---------------------:|-----------------------:|-----------:|----------:|
| legs   |       507 |                       0.998 |       1.03  |                0.536 |                  0.52  |      0.965 |     0.962 |
| sets   |        30 |                       1     |       0.772 |                0.446 |                  0.578 |      1.009 |     0.948 |
