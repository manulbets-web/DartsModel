# 180 model fitted to the books' most-180s prices

698 matches, 2026-03-20 to 2026-12-19. rate per visit = 0.0645 x exp(0.0550 x (rating - 100) + player effect); NegBin size 160.1.

Mean absolute gap to the books' no-vig price, all matches (in sample): placeholder 6.3 points, fitted 6.1, with player effects 3.3.

Held out (fitted on the first 488 matches, scored on the 210 from 2026-09-18): placeholder 6.1, fitted 5.9, with player effects 4.5.

The level `a` is weakly identified from these prices (only the tie price carries it); scripts/fit_props.py rescales it to 180s per leg at this World Championship.

| most 180s for their average | effect | matches | | fewest 180s for their average | effect | matches |
|---|---|---|---|---|---|---|
| Niels Zonneveld | +0.27 | 28 | | Madars Razma | -0.53 | 10 |
| Jeffrey de Graaf | +0.27 | 11 | | Ryan Joyce | -0.39 | 33 |
| Kim Huybrechts | +0.26 | 22 | | Brendan Dolan | -0.35 | 5 |
| Joe Cullen | +0.24 | 19 | | Sebastian Bialecki | -0.29 | 4 |
| Bradley Brooks | +0.22 | 10 | | Stephen Burton | -0.26 | 5 |
| Tom Bissell | +0.22 | 4 | | Krzysztof Ratajski | -0.24 | 34 |
| Connor Scutt | +0.21 | 4 | | Mario Vandenbogaerde | -0.21 | 4 |
| Beau Greaves | +0.20 | 5 | | Ricardo Pietreczko | -0.21 | 4 |
| Dirk van Duijvenbode | +0.19 | 32 | | Mensur Suljović | -0.20 | 6 |
| Dave Chisnall | +0.19 | 18 | | James Wade | -0.20 | 37 |
| Cameron Menzies | +0.17 | 29 | | Mickey Mansell | -0.19 | 6 |
| Raymond Smith | +0.17 | 4 | | Ian White | -0.19 | 6 |
