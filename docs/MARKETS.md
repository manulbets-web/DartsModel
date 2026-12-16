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
| 3 | First leg / first set winner, race to N legs, leg *n* winner | leg probabilities + who throws first (bull-up) | bet365, offshore, live markets | partly (needs throw order) |
| 4 | Total 180s, player 180s, **most 180s** (3-way incl. tie) | visits thrown x per-visit 180 rate | US books, bet365 (most 180s quoted at ~150 books on OddsPapi) | yes, with a placeholder 180-rate prior |
| 4 | Three-dart average over/under | player rating and form spread | FanDuel and some books | yes (rating + form_sd) |
| 5 | Highest checkout (who / over-under), 170 finish, 100+ checkouts | checkout distribution per leg won | bet365, offshore | not yet |
| 5 | Nine-dart finish in match / tournament | per-leg 9-darter rate | bet365, offshore, specials | not yet |
| - | Same-game parlays / bet builders (winner + most 180s + highest checkout) | joint distribution (correlated) | bet365, BetMGM, FanDuel | possible from the joint model |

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
| Most / total 180s | none free | OddsPapi market 193 |
| Checkout, 9-darter | none | collect forward |
