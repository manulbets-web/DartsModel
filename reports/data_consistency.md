# Data consistency

## Wikipedia

- raw bracket rows: 8971 from 200 pages; usable: 6356
- rows with both averages: 5870
- winner's score inconsistent with format: 1
- dropped for missing round dates: 2453 (mostly Players Championship series pages)

Mean three-dart average by event (player listed first):

| event       |   matches |   mean_avg |
|:------------|----------:|-----------:|
| euro_champ  |       186 |       96.3 |
| eurotour    |      3417 |       94.1 |
| grandprix   |       186 |       87.8 |
| grandslam   |        90 |       97.6 |
| masters     |       215 |       95.1 |
| matchplay   |       216 |       97.6 |
| pcf         |       378 |       94.5 |
| premier     |        95 |       97.2 |
| protour     |        62 |       87.8 |
| ukopen      |         2 |      nan   |
| wc          |       776 |       93.1 |
| worldseries |       733 |       95.3 |

## OddsPortal

- rows: 4450 (4428 finished), tournaments: 50, seasons: 242, dates 2020-12-21 to 2026-12-17
- finished rows with both odds: 4328
- overround (average odds): median 5.33%, 90th pct 5.81%
- Wikipedia matches in OddsPortal's date range: 5818; joined to odds: 1474 (25%)
- score agreement on joined matches: 95.0%
- date gap (days) median 0, 90th pct 2

## Kalshi

- match events: 1025; settled: 904; with pre-match trades: 657; with >=50 contracts pre-match: 481; flagged in-play leakage: 53
- joined to Wikipedia results: 136
- matches with both a Kalshi close and an OddsPortal close: 103; mean |Kalshi - book| = 0.021, corr = 0.991
