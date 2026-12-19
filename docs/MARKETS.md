# Darts markets, ordered parent to child

Every darts market is a function of the same few things: who wins each leg,
how long each leg lasts, and what is thrown along the way. So the markets form
a hierarchy. Price the parent well and every child follows from the same
distribution, which is what `darts/markets.py` does. A child priced
inconsistently with its own parent is the "derivative out of sync with the
main line" edge, as in the CBB and MLB engines.

| Level | Market | Driven by | Where it is offered | Modelled |
|---|---|---|---|---|
| 0 | Tournament winner, top-4, stage of elimination, "name the finalists" | match probabilities through the bracket | US books (futures), Kalshi `KXPDCDARTS` / `KXPREMDARTS`, Betfair, offshore | via bracket simulation (planned) |
| 1 | **Match winner** (2-way; 3-way only in formats with draws) | P(win a leg on/against throw), format | DraftKings, FanDuel, BetMGM, Caesars, bet365, Hard Rock, Kalshi `KXDARTSMATCH`, Betfair, Pinnacle, offshore | yes |
| 2 | Set handicap / leg handicap (incl. alternates) | full score distribution | US books, bet365, offshore | yes |
| 2 | Total sets / total legs (incl. alternates) | full score distribution | US books, bet365, offshore; OddsPapi IDs per line (e.g. 1930 = total legs 9.5) | yes |
| 2 | Correct score (sets or legs) | full score distribution | bet365, offshore, some US books | yes |
| 3 | Total legs in a sets match, legs handicap in a sets match | joint sets-and-legs distribution | bet365, offshore | yes |
| 3 | First leg / first set winner, race to N legs, leg *n* winner | leg probabilities + who throws first (bull-up) | bet365, offshore, live markets | first leg, first set winner and first-set score priced, 50/50 on who throws first; race to N and leg *n* not yet |
| 4 | Total 180s, player 180s, **most 180s** (3-way incl. tie) | visits thrown x per-visit 180 rate | US books, bet365 (most 180s quoted at ~150 books on OddsPapi) | yes: rate fitted to books' most-180s closes, level set to 180s per leg at this World Championship |
| 4 | Three-dart average over/under | player rating and form spread | FanDuel and some books | yes (rating + form_sd) |
| 5 | Highest checkout (who / over-under), 170 finish, 100+ checkouts | checkout distribution per leg won | bet365, offshore | rough: checkout curve from 2008-2014 tournament tables, untested |
| 5 | Nine-dart finish in match / tournament | per-leg 9-darter rate | bet365, offshore, specials | not yet (no data) |
| - | Same-game parlays / bet builders (winner + most 180s + highest checkout) | joint distribution (correlated) | bet365, BetMGM, FanDuel | not yet; needs the 180 and checkout parts tested first |

## Settlement rules that change prices

- **Retirements / unfinished matches.** FanDuel settles the match winner on
  the player who advances but voids set, correct-score, next-leg and handicap
  bets unless already decided; averages are void if the match is not
  completed. Check each book: rules differ, and they decide how much weight
  a retirement scenario gets.
- **Most 180s / highest checkout ties.** Usually a separate 3-way outcome
  (tie around 13% in a typical match). In stat parlays a tie loses the whole bet.
- **Format quirks.** World Championship: deciding set needs two clear legs
  with sudden death at 5-5. World Matchplay: every match needs two clear legs
  (sudden-death leg once both reach first-to + 2). Grand Prix is double-in,
  so averages there are not comparable with other events.
- **Throw order** is settled by a bull-up, so pre-match prices are the 50/50
  mixture of either player starting. Once the bull-up is done, first-leg and
  correct-score prices move.

## Where historical prices exist (as of Dec 2026)

| Market | Free history we can collect | Gap |
|---|---|---|
| Match winner | OddsPortal average closing odds (latest page of each tournament-season); Kalshi trades for `KXDARTSMATCH` | no per-book opening odds without an API |
| Handicaps, totals, correct score | none free | OddsPapi (free key) gives per-book timelines |
| Most / total 180s | none free | OddsPapi market 193; other 180 props only from screenshots (logs/prop_quotes.csv) |
| Checkout, 9-darter | none | screenshots only (logs/prop_quotes.csv) |

## Prop fair odds (added 19 Dec 2026)

`scripts/props_sheet.py` prices the props for every match on a board and writes
[reports/board/props_latest.md](../reports/board/props_latest.md); the board runs it each time. The pricing is in
`darts/props.py`. Three levels of trust:

| Part | Markets | Built from | Checked how |
|---|---|---|---|
| Match model | correct score, first set winner and score, first leg | the leg model pinned to the blended moneyline, as on the board | same engine as the backtested handicaps and totals; these exact markets have no price history |
| 180s | total, each player's, most (3-way), first 180 | rate per visit = a x exp(b x (rating - 100) + player effect), fitted to 698 matches of bet365, DraftKings and FanDuel most-180s closes (`scripts/fit_180s.py`, [reports/props_180.md](../reports/props_180.md)) | held out by date, the gap to the books' no-vig price falls from 6.1 to 4.5 points with player effects; the level is set to 0.45 180s per leg, the rate at this World Championship's first round |
| Checkouts | highest checkout, 170, 100+ checkouts, first-leg checkout | P(checkout above x) per leg won, from 659 player-tournament rows of 2008-2014 majors on Wikipedia (`scrapers/wikipedia_stats.py`, `scripts/fit_props.py`): a player's highest checkout over n legs won is the largest of n draws | nothing to test against; the 170 rate is raised to 11 in 2,028 legs (2025/26 World Championship), three times the old rate |

Things to know before reading a gap as an edge:

* The 180 model is fitted to book prices, so it cannot show the books are wrong about who hits more. What it adds is
  coherence: one rate per player prices the total, both player lines, most 180s and first 180 together.
* Two independent sources agree on how 180s rise with scoring: 5.5% per point of average from the book prices, 5.4%
  from single-match rows in the old tournament tables. Given the average a player actually throws, the count is
  Poisson; the spread used comes from form on the night.
* A player with fewer than four priced matches has no player effect and is rated on average alone.
* Books take about 6% on two-way props and 10% to 19% on three-way and correct-score markets.
* Not priced: nine-dart finish, first dart of the match, combination specials.

Prices seen at a book go in `logs/prop_quotes.csv` (from screenshots; no feed carries these markets) and
`python scripts/props_sheet.py --score` fills the model's fair chance and EV into
[reports/prop_quotes.md](../reports/prop_quotes.md). That file is the only forward test these markets have.

A screen recording works as well as screenshots: frames are pulled where the screen is still and read by eye
(19 Dec: a 2.5 minute recording of three matches gave 99 prices). A match the board skips because a player has no
rating can still be scored: `python scripts/props_sheet.py --manual ID P1 P2 WIN_P1 FORMAT EVENT START` prices it
from a win chance given by hand (the book's no-vig moneyline) into `reports/board/props_manual.csv`. Treat those
as rough: the unrated player is assumed average for their rating on 180s and checkouts.
