# Prop prices against real match statistics

572 matches with a closing moneyline, a most-180s close and Sportradar statistics, 2026-03-20 to 2026-12-19. Each is priced as on the board from the closing moneyline. The 180 test is partly in sample (season rates include these matches) and the checkout curve was fitted on the same statistics, so read both as consistency checks.

## 180s

- Legs: 6289 played, 6341 expected.
- 180s: 3322 thrown, 3373 expected (ratio 0.985).
- Total 180s at the model's own even-money line: over predicted 50.0%, happened 47.0%.
- Most 180s, log loss if a favourite's rate is raised for winning more legs than usual: 0.9671 (not used).
- Most 180s, log loss: model 0.9637, books' no-vig close 0.9550 (difference +0.0088, standard error 0.0064; lower is better).

## Checkouts

- 100+ checkouts: 729 hit, 739 expected.

| Highest checkout over | predicted | happened |
|---|---|---|
| 100.5 | 70.0% | 67.1% |
| 120.5 | 44.3% | 45.5% |
| 140.5 | 22.2% | 22.9% |
| 169.5 | 4.2% | 4.2% |

By format (the sets matches here are the World Grand Prix, which is double-start and not modelled: far fewer 180s a leg):

| unit   |   matches |   legs_played_over_expected |   ratio_180 |   per_leg_180_actual |   per_leg_180_expected |   ll_model |   ll_book |
|:-------|----------:|----------------------------:|------------:|---------------------:|-----------------------:|-----------:|----------:|
| legs   |       507 |                       0.998 |       1     |                0.536 |                  0.535 |      0.965 |     0.962 |
| sets   |        65 |                       0.96  |       0.903 |                0.484 |                  0.515 |      0.952 |     0.903 |
