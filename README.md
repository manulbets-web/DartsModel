# DartsModel

Leg-level Markov pricing of PDC darts markets, with walk-forward backtesting
against closing lines and results, and a paper-trading log for live picks.

```
three-dart averages ─► player ratings ─► leg race (visits to finish)
                                        ─► exact set/match Markov chain
                                        ─► moneyline, handicaps, totals,
                                           correct score, 180s
```

**[Latest board](reports/board/board_latest.md)**: upcoming matches' book prices against the model, in
American odds with implied and fair chances. Rebuilt each time the board runs (Actions, then board,
then Run workflow). Picks record: [paper trading](reports/paper_trading.md).

**[Prop fair odds](reports/board/props_latest.md)**: the model's fair price for correct score, first set,
180s and checkout markets on the same matches, rebuilt with the board. How they are built and how far to
trust each: [docs/MARKETS.md](docs/MARKETS.md).

## Upcoming events

<!-- calendar:start -->
_Updated Sat 19 Dec 2026. Start times are the first match of each session; ET is US Eastern._

| Dates | Event | Where | Format | Starts (ET) | Starts (UK) | Board |
|---|---|---|---|---|---|---|
| **2026** | | | | | | |
| Thu 17 – Sat 19 Dec | World Championship: Round 1 | Alexandra Palace, London | bo5 sets | daily 7:30am, 2:00pm | daily 12:30pm, 7:00pm | Watch only (sets) |
| Sun 20 – Wed 23 Dec | World Championship: Round 2 | Alexandra Palace, London | bo5 sets | daily 7:30am, 2:00pm | daily 12:30pm, 7:00pm | Watch only (sets) |
| Sun 27 – Tue 29 Dec | World Championship: Round 3 | Alexandra Palace, London | bo7 sets | daily 7:30am, 2:00pm | daily 12:30pm, 7:00pm | Watch only (sets) |
| Tue 29 – Wed 30 Dec | World Championship: Round 4 | Alexandra Palace, London | bo7 sets | Tue 2:00pm · Wed 7:30am, 2:00pm | Tue 7:00pm · Wed 12:30pm, 7:00pm | Watch only (sets) |
| **2027** | | | | | | |
| Fri 1 Jan | World Championship: Quarter-finals | Alexandra Palace, London | bo9 sets | 7:30am, 2:00pm | 12:30pm, 7:00pm | Watch only (sets) |
| Sat 2 Jan | World Championship: Semi-finals | Alexandra Palace, London | bo11 sets | 2:30pm | 7:30pm | Watch only (sets) |
| Sun 3 Jan | World Championship: Final | Alexandra Palace, London | bo13 sets | 3:00pm | 8:00pm | Watch only (sets) |
| Thu 14 – Fri 15 Jan | Bahrain Darts Masters (World Series) | Bahrain | bo11-15 legs | TBC | TBC | Log picks (legs) |
| Fri 22 – Sat 23 Jan | Dubai Darts Masters (World Series) | Coca-Cola Arena, Dubai | bo11-15 legs | TBC | TBC | Log picks (legs) |
| Wed 27 – Sun 31 Jan | World Masters | Arena MK, Milton Keynes | sets of 3 legs | Wed 7:00am · Thu–Fri 2:00pm · Sat–Sun 8:00am, 2:00pm\* | Wed 12:00pm · Thu–Fri 7:00pm · Sat–Sun 1:00pm, 7:00pm\* | Not priced (sets) |
| Thu 4 Feb | Premier League Night 1 | OVO Hydro, Glasgow | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 11 Feb | Premier League Night 2 | Uber Arena, Berlin | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 12 – Sun 14 Feb | European Tour 1 | Kiel | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 18 Feb | Premier League Night 3 | Utilita Arena, Newcastle | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 19 – Sun 21 Feb | European Tour 2 | Krakow | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 25 Feb | Premier League Night 4 | The O2 Belfast, Belfast | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 26 – Sun 28 Feb | European Tour 3 | Riesa | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 4 Mar | Premier League Night 5 | Utilita Arena, Cardiff | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 5 – Sun 7 Mar | UK Open | Butlin's, Minehead | bo11-21 legs | TBC | TBC | Manual `--format` |
| Thu 11 Mar | Premier League Night 6 | Motorpoint Arena, Nottingham | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 18 Mar | Premier League Night 7 | 3Arena, Dublin | bo11 legs | 3:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 19 – Sun 21 Mar | European Tour 4 | Liévin, France | bo11-15 legs | Fri–Sat 8:00am, 2:00pm · Sun 7:00am, 1:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 25 Mar | Premier League Night 8 | AFAS Dome, Antwerp | bo11 legs | 3:00pm\* | 7:00pm\* | Log picks (legs) |
| Sat 27 – Mon 29 Mar | European Tour 5 | Munich | bo11-15 legs | Sat 8:00am, 2:00pm · Sun 7:00am, 1:00pm · Mon 6:00am, 12:00pm\* | Sat–Sun 12:00pm, 6:00pm · Mon 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 1 Apr | Premier League Night 9 | Brighton Centre, Brighton | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 2 – Sun 4 Apr | European Tour 6 | Sindelfingen | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 8 Apr | Premier League Night 10 | AO Arena, Manchester | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 15 Apr | Premier League Night 11 | Rotterdam Ahoy, Rotterdam | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 16 – Sun 18 Apr | European Tour 7 | Göttingen | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 22 Apr | Premier League Night 12 | M&S Bank Arena, Liverpool | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 29 Apr | Premier League Night 13 | Utilita Arena, Birmingham | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 6 May | Premier League Night 14 | First Direct Arena, Leeds | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 7 – Sun 9 May | European Tour 8 | Graz | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 13 May | Premier League Night 15 | P&J Live, Aberdeen | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 20 May | Premier League Night 16 | Utilita Arena, Sheffield | bo11 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Fri 21 – Sun 23 May | European Tour 9 | Prague | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 27 May | Premier League Finals Night | The O2, London | bo19-21 legs | 2:00pm\* | 7:00pm\* | Log picks (legs) |
| Thu 10 – Sun 13 Jun | World Cup of Darts | Frankfurt | pairs | TBC | TBC | Not modelled |
| Fri 18 – Sun 20 Jun | European Open (new) | Salzburg | TBC | TBC | TBC | Not modelled |
| Fri 9 – Sun 11 Jul | European Tour 10 | Leverkusen | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Sat 17 – Sun 25 Jul | World Matchplay | Winter Gardens, Blackpool | bo19-35 legs | TBC | TBC | Manual `--format` |
| Fri 27 – Sun 29 Aug | European Tour 11 | Bratislava | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Fri 3 – Sun 5 Sep | European Tour 12 | Ghent | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Fri 10 – Sun 12 Sep | European Tour 13 | Basel | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Thu 16 – Sun 19 Sep | World Series of Darts Finals | Amsterdam | legs | TBC | TBC | Manual `--format` |
| Mon 27 Sep – Sun 3 Oct | World Grand Prix | Mattioli Arena, Leicester | sets (double in) | TBC | TBC | Not priced (sets) |
| Fri 8 – Sun 10 Oct | European Tour 14 | Budapest | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Fri 15 – Sun 17 Oct | European Tour 15 | Maastricht | bo11-15 legs | Fri–Sat 7:00am, 1:00pm · Sun 6:00am, 12:00pm\* | Fri–Sat 12:00pm, 6:00pm · Sun 11:00am, 5:00pm\* | Log picks (legs) |
| Tue 26 – Sun 31 Oct | European Championship | Dortmund | legs | TBC | TBC | Manual `--format` |
| Sat 6 – Sun 14 Nov | Grand Slam of Darts | Wolverhampton | legs | TBC | TBC | Manual `--format` |
| Fri 26 – Sun 28 Nov | Players Championship Finals | Butlin's, Minehead | legs | TBC | TBC | Manual `--format` |

\* Last season's session times for this event; the PDC confirms each schedule nearer the date. TBC: not yet published.

**Board** says what `scripts/board.py` does with the event: _Log picks_ prices handicaps and totals and logs bets above +3% EV for paper trading; _Watch only_ prices sets matches but logs them as a separate, unbacked tier; _Manual_ events change format by round, so they are priced only when run with `--format BEST_OF legs`.

<details><summary>Players Championship (floor) events</summary>

| Dates | Events | Where |
|---|---|---|
| Mon 8 – Tue 9 Feb | Players Championship 1-2 | Milton Keynes |
| Tue 16 – Wed 17 Feb | Players Championship 3-4 | Wigan |
| Tue 23 – Wed 24 Feb | Players Championship 5-6 | Wigan |
| Mon 15 – Tue 16 Mar | Players Championship 7-8 | Leicester |
| Mon 12 – Tue 13 Apr | Players Championship 9-10 | Wigan |
| Tue 20 – Wed 21 Apr | Players Championship 11-12 | Leicester |
| Mon 3 – Tue 4 May | Players Championship 13-14 | Hildesheim |
| Mon 17 – Tue 18 May | Players Championship 15-16 | Hildesheim |
| Mon 31 May – Tue 1 Jun | Players Championship 17-18 | Wigan |
| Tue 15 – Wed 16 Jun | Players Championship 19-20 | Hildesheim |
| Mon 5 – Tue 6 Jul | Players Championship 21-22 | Leicester |
| Tue 27 – Wed 28 Jul | Players Championship 23-24 | Hildesheim |
| Tue 24 – Wed 25 Aug | Players Championship 25-26 | Leicester |
| Tue 7 – Wed 8 Sep | Players Championship 27-28 | Leicester |
| Tue 21 – Wed 22 Sep | Players Championship 29-30 | Den Bosch |
| Tue 5 – Wed 6 Oct | Players Championship 31-32 | Wigan |
| Tue 19 – Wed 20 Oct | Players Championship 33-34 | Maastricht |

</details>

Sources: PDC 2027 calendar as reported by Sky Sports (25 Sep 2026 and Dec 2026), Premier League schedule (Flashscore, Sky Sports), World Championship daily schedule (bet365 News, 30 Nov 2026), Bahrain Darts Masters (News of Bahrain), Dubai Darts Masters (Platinumlist). Other 2027 World Series events are not announced yet. Edit `data/calendar.csv` to change anything here.
<!-- calendar:end -->

## Paper trading

Every board run logs its picks to `logs/picks.csv` and grades earlier ones;
the running record is in [`reports/paper_trading.md`](reports/paper_trading.md).

* **Run it:** Actions → `board` → _Run workflow_ (leave the inputs blank), or
  change `jobs/board.trigger` and push. Run it close to a session's start: the
  edge in the backtest was at closing prices, not opening ones. Nothing runs on
  a schedule.
* **What it finds:** every PDC fixture in the next 48 hours that is in the
  calendar above, with its format worked out from the event and the round.
* **What it logs:** each book line with model EV above +3%, once per line, at
  the first price the board saw (flat 1-unit stakes). Tier `log` holds
  legs-format handicaps and totals, the line types where the market-pinned
  model beat the books' closes in the 2026 backtest. Tier `watch` holds the
  rest (sets matches, rounds whose format could not be told) and is reported
  separately.
* **How it grades:** after a match, OddsPapi's final score settles each pick
  in its own unit (set lines and leg lines alike), and its odds history gives
  the book's closing price, so each pick gets its profit and its closing-line
  value. Scores cost one quota request per fixture: `log` picks are graded
  first, and `watch` picks only while more than 60 requests of the month's 250
  remain.
* **Cost per run:** 4 quota requests for the board plus one per newly finished
  fixture with picks.

The backtest's +11% at the close had a 90% interval of −7% to +29%, so a few
hundred graded `log` picks are needed before the record says much. Closing-line
value builds up faster and is the earlier signal.

## Layout

| Path | What it is |
|---|---|
| `darts/leg_model.py` | average -> visits-to-finish distribution -> P(win leg on / against throw) |
| `darts/markov.py` | exact score distribution for every PDC format (sets, legs, two clear, sudden death) |
| `darts/ratings.py` | walk-forward player ratings and form-integrated win probability |
| `darts/markets.py` | market hierarchy pricers; `fit_to_market` pins children to a parent price |
| `darts/odds.py` | de-vig (proportional, power, Shin), logit helpers |
| `darts/data.py` | loads and joins the sources, name matching, event formats |
| `darts/calendar.py` | event calendar: dates, session times, format by event and round |
| `data/calendar.csv` | the calendar itself (edit this; the README table is generated from it) |
| `scrapers/` | Wikipedia brackets, OddsPortal closing odds, Kalshi markets/trades/order books |
| `scrapers/oddspapi.py` | OddsPapi: darts fixtures and per-book odds history (bet365, FanDuel, DraftKings), reduced to open/close per line |
| `scripts/backtest.py` | fits parameters before a cut-off, predicts every later match, scores vs close and result |
| `scripts/bias.py` | directional-bias study of closing lines (favourite-longshot, event, format, popular players, Kalshi) |
| `scripts/derivative_check.py` | are totals and handicaps calibrated, not just the winner? |
| `scripts/consistency.py` | cross-source consistency report |
| `scripts/price_match.py` | price the full market board for one match (optionally blended with market odds) |
| `scripts/derivatives_vs_books.py`, `scripts/derivatives_stats.py` | book handicap/total lines vs the pinned model vs results, with clustered significance tests |
| `scripts/board.py` | live board: upcoming matches' book lines vs the model; logs picks |
| `scripts/grade_picks.py` | grades logged picks (settlement and closing price) -> `reports/paper_trading.md` |
| `scripts/render_calendar.py` | writes the calendar table above |
| `docs/` | data sources, market hierarchy, model design, results |
| `reports/` | generated backtest, bias, board and paper-trading output |
| `.github/workflows/` | `scrape.yml` (data), `oddspapi.yml` (odds history), `board.yml` (board, grading, calendar), `probe.yml` (source reachability) |

## Running

```bash
pip install -r requirements.txt
python -m pytest -q                 # engine, parser, calendar and grading tests
python scripts/backtest.py          # -> reports/backtest_summary.json, csvs
python scripts/bias.py              # -> reports/bias.md
python scripts/price_match.py "Luke Littler" "Gian van Veen" --unit sets --best-of 7 --event wc --odds 1.30 3.60
python scripts/render_calendar.py   # refresh the calendar table in this README
```

Data is collected on GitHub's runners: change `jobs/scrape.trigger` (list
the sources to run: `wikipedia oddsportal kalshi`) and push, or run the
`scrape-data` workflow by hand. Results are committed to `data/raw/`.

To snapshot Kalshi order books through an event, uncomment the `schedule`
block in `.github/workflows/scrape.yml` (it costs Actions minutes).

## Results

See `docs/RESULTS.md`. In short: calibrated out of sample (log loss 0.612 on
4,339 matches since 2023); the book close is sharper on the winner (0.595 vs
0.607); with the moneyline pinned to the close, handicaps and totals are
calibrated to within sampling error; big favourites (80-90%) look overpriced
in closing lines. Against bet365, DraftKings and FanDuel closing handicap
lines (2026), the market-pinned model is significantly more accurate in
legs formats but not in sets formats; picks are positive but not yet
significant (section 6 of RESULTS).

## OddsPapi

The key lives in the repository secret `ODDSPAPI_API_KEY` and is only passed
to workflows by environment. Free plan: 250 quota requests a month;
historical odds are free but 5 s apart. Workflows:

* `oddspapi.yml`: line 1 of `jobs/oddspapi.trigger` is the command
  (`fixtures`, `history --no-floor --only-gradable`, `results-probe`), line 2
  the minute budget. History resumes where it stopped
  (`data/raw/oddspapi/history_done.csv`).
* `board.yml`: grades logged picks, prices upcoming matches, logs new picks and
  refreshes the calendar table. Inputs: `mode` (`board` or `grade`) and `args`
  for `scripts/board.py` (e.g. `--format 19 legs` for a manual-format event).
