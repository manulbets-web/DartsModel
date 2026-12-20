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

## Prop fair odds (19 Dec 2026)

`scripts/props_sheet.py` prices the props for every match on a board and writes
[reports/board/props_latest.md](../reports/board/props_latest.md); the board runs it each time. Pricing is in
`darts/props.py`, rates in `darts/nightly.py`, combination specials in `darts/specials.py`.
180, checkout, bullseye and nine-dart rates are adapted from Darts Nightly (dartsnightly.com), CC BY 4.0.

| Part | Markets | Built from | Checked how |
|---|---|---|---|
| Match model | correct score, first set winner and score, first leg | the leg model pinned to the blended moneyline, as on the board | same engine as the backtested handicaps and totals; these exact markets have no price history |
| 180s | total, each player's, most (3-way), first 180, first leg, first set | each player's 180s per visit, 2024-26 with the latest season weighted most (2026 rate = 0.77 x 2025 + 0.16 x 2024 over 244 players), shrunk to the rate his rating implies; real visits per leg are 0.88 of the leg model's | independent of book prices. Against 698 matches of bet365, DraftKings and FanDuel most-180s closes the mean gap is 4.5 points (6.1 from ratings alone; 4.5 held out for effects fitted to the books themselves, `scripts/fit_180s.py`). Level: 0.437 180s a leg predicted for this World Championship against 0.45 seen |
| Checkouts | highest checkout, 100+ checkouts, first-leg checkout | league share of leg-winning checkouts at each value (590,015 legs since 2024), tilted 2.6% per point of average for finishes of 60 and up | the tilt comes from 659 player-tournament rows of 2008-2014 majors (`scripts/fit_props.py`) and the two sources agree at a 92 average (11.0% of legs won with 100+). No per-match history to test against |
| Rare events | 170 finish, nine-darter, bullseye finish | 0.77 170s and 0.117 nine-darters per 100 180s on television 2024-26; each player's share of winning doubles on the bull (league 3.5%) | none |
| Specials and derived markets | any combination of winner, first 180, most 180s, 180 counts, 100+ checkouts, highest checkout, bullseye finish, 180 in every set; also set spreads and total sets, 180 handicaps, three-way and "neither" versions, first-set markets (legs, leg handicap, most 180s, highest checkout, doubles and trebles), first and final leg, first 100+ checkout, checkouts of 40+ or 80+ in every set | 200,000 simulated matches played leg by leg from the same inputs (`darts/specials.py`) | the simulation reproduces the sheet's single-market prices to within half a point; the combinations themselves are untested |

**Tested against real match statistics (19 Dec, `scripts/validate_props.py`, [reports/props_validation.md](../reports/props_validation.md)).**
Over 537 matches priced from the closing moneyline: 3,050 180s thrown against 3,026 expected; total 180s went over the
model's even-money line 49.2% of the time; highest checkout over 120.5 happened in 43.9% against 43.8% predicted. On most
180s the model's log loss is 0.968 against 0.961 for the books' no-vig close: as good as the books within noise, not better.
The checkout curve for finishes of 60 and up is now fitted on those statistics (`scripts/fit_checkout_sr.py`); big finishes
rise faster with a player's level than small ones (4% per point of average at 120 to 150, 7% at 170, 2.4% at 100).
The World Grand Prix (double start) runs 23% below on 180s and is not modelled.

**Dart-by-dart data (19 Dec, `scripts/fit_darts.py`, reports/props_darts.json).** 214 matches with every dart recorded
(this World Championship, and the 2026 Matchplay, Grand Slam, European Championship and World Series Finals): 2,974 legs.

* First dart of a leg: single 20 57%, treble 20 33%, anything else 10%; per player where he has 20 or more legs. The match's
  first dart is priced as the average of the two players' (50/50 on who throws first).
* 3.7% of legs are won on the bullseye; per player where he has enough legs, else halfway to Darts Nightly's figure.
* The first leg of a match has fewer 180s (a 180 in 36% of first legs against 44% of all legs): first-leg 180 uses 0.76 of the rate.
* A leg's winner throws 1.80 times the 180s per visit of its loser. The simulator uses this inside a match (so "to win and
  over 3.5 180s" moves together). Raising a favourite's match total for it was tested on 537 matches and made most-180s
  prices slightly worse, so the sheet's single-market 180 prices do not use it.
* Who threw first in the match gets the first 180 in 51% of matches: no edge to the first thrower.
* Nine-darters: 4 in these 2,974 legs, too few to replace the televised rate per 180.

**Is the model low on 180s? (19 Dec, after it leaned under on every 180 line DraftKings posted for two lopsided matches.)**
Yes, a little. With this World Championship's matches added to the test (572 matches; 542 without the double-start
Grand Prix) the model's 180s were 3.5% low and, in the 68 matches with an 80%+ favourite, totals went over its
even-money line 60% of the time. Rates are now raised 3% (`STAGE_180`), after which overs land 48.7% overall and 51.5%
in those lopsided matches against 50% predicted. A further 25% boost for big underdogs was tested and rejected: their
average is pulled up by a few high-count matches, and the boost made overs land only 43%. What remains is a model that is
calibrated within about six points on 68 lopsided matches, which is not tight enough to call a 5 to 8 point disagreement
with a book's line an edge.

Things to know before reading a gap as an edge:

* The quote logs are graded by `scripts/grade_props.py` from match statistics; first-180, first-leg and bullseye markets need the dart-by-dart timelines. The quote logs are the only test, and they need final match stats to grade.
* Books take about 6% on two-way props, 10% to 19% on three-way and correct-score markets, and on the 72 specials
  logged on 19 Dec DraftKings' prices summed to 1.15 to 1.41 times the model's.
* A player with few tracked visits is priced mostly from his rating; the sheet flags thin history.
* Simplifications in the simulation: 50/50 on who throws first, visits per leg independent of who wins it, deciding-set
  rules ignored.

**Match average** (added 20 Dec): each player's match average is priced as a normal around 0.919 x his pinned average
+ 7.07 with a spread of 5.2, the fit of posted averages to pinned ones over 1,144 player-matches. Rough: one spread for
every format, and a thinly rated player's pinned average can be well off (Brooks: 14.6 rated matches).

**Several books on one match** (20 Dec, Humphries v Brooks: FanDuel, DraftKings, bet365 and a fourth book, 470 prices).
`python scripts/book_compare.py FIXTURE_ID` puts the model's fair price beside every book's for the same selection and
writes `reports/books/<date>_<players>.md`: prices above fair, where the books disagree with each other, then every
market. What that match showed:

* The four books are two price sources. DraftKings and bet365 carry the same correct scores and near-identical 180
  lines; FanDuel and the fourth book share another. Agreement among them is two opinions, not four.
* The model sat under every book on the underdog's 180s (4.15 expected against lines of 4.5 at even money) and so on
  the total. Checked against results (`reports/props_validation.md`): in 68 matches with an 80%+ favourite the underdog
  threw 209 180s against 167 expected and beat the model's own line 60% of the time, and low totals the model gave 10.6%
  happened 4.4%. A flat boost and a favourite-to-underdog transfer were both tested and both broke something else, so
  the model is unchanged and its underdog-180 unders and low-total ladder prices are not to be read as value.
* Away from 180s the model and the books agree on Humphries-side prices (median EV at the best of the four prices
  -3% over 28 selections) and the books charge heavily on Brooks-side ones (median -24% over 26).

Prices seen at a book go in `logs/prop_quotes.csv` and `logs/special_quotes.csv` (from screenshots or a screen
recording; no feed carries these markets). `python scripts/props_sheet.py --score` and
`python scripts/specials_quotes.py` fill the model's fair chance and EV into
[reports/prop_quotes.md](../reports/prop_quotes.md) and [reports/special_quotes.md](../reports/special_quotes.md).
A match the board skips because a player has no rating can still be scored:
`python scripts/props_sheet.py --manual ID P1 P2 WIN_P1 FORMAT EVENT START` prices it from a win chance given by hand.
