# Data sources

All series are monthly averages, common window **January 2015 – October 2026**
(142 months). Downloaded 2026-12-02 with `src/download_data.py`, which
reproduces every file in this folder from the URLs below. No values were
invented or hand-edited. Re-downloaded 2026-12-03: every file reproduced
byte for byte, and the IMF still ends at October 2026 (see Refresh log).

## Price series — IMF Primary Commodity Price System (PCPS)

Source: International Monetary Fund, Primary Commodity Price System,
dataflow `IMF.RES:PCPS` (version 9.0.0, dataset updated 2026-11-10),
SDMX 2.1 API at `https://api.imf.org/external/sdmx/2.1`.

Key order: `COUNTRY.INDICATOR.DATA_TRANSFORMATION.FREQUENCY`.
Example URL (nickel):
`https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/G001.PNICK.USD.M`
(no API key required; `Accept: text/csv` returns SDMX-CSV).

| File | IMF indicator | What it is | Unit |
|---|---|---|---|
| `nickel_lme_monthly.csv` | `PNICK` | Nickel, LME-based benchmark | USD per metric tonne |
| `lithium_metal_monthly.csv` | `PLITH` | Lithium **metal**, 99% battery grade, Shanghai Metals Market assessment | USD per metric tonne |
| `iron_ore_monthly.csv` | `PIORECR` | Iron ore, 62% Fe, CFR China | USD per dry metric tonne |
| `brent_monthly.csv` | `POILBRE` | Brent crude oil | USD per barrel |
| `copper_monthly.csv` | `PCOPP` | Copper, LME grade A | USD per metric tonne |

Full history available from the same API: nickel, iron ore, Brent and
copper from January 1992; lithium from June 2012. The analysis window
starts in 2015 so all three modelled commodities share one window that
covers the full 2021–2022 boom-bust cycle.

**Cross-check:** the IMF nickel and iron-ore values agree exactly with
the FRED mirrors of the World Bank Pink Sheet
(`PNICKUSDM`, `PIORECRUSDM`,
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=PNICKUSDM`),
October 2026 nickel USD 15,436.32/t in both.

## Lithium: read this before using the series

`PLITH` is **lithium metal, 99%**, not lithium carbonate. Some secondary
sites label the same IMF series as "lithium carbonate"; that is wrong —
see CellsDesk ("The lithium series is the IMF's lithium, 99% price from
Shanghai Metals Market. It is not the same product as lithium
carbonate") and CommodityOrigins ("The series is lithium metal, not the
carbonate or hydroxide that battery makers buy").

Lithium metal is a further refining step beyond the chemicals and trades
at a large multiple of their price. For scale, battery-grade lithium
carbonate spot in China was about CNY 85,300/t in early December 2026
(Trading Economics, `https://tradingeconomics.com/commodity/lithium`),
roughly USD 12,000/t — against USD 132,771/t for IMF lithium metal in
October 2026. A monthly carbonate series with open access could not be
found: the China carbonate benchmark is published by CEIC/SMM/Benchmark
Mineral Intelligence behind paywalls, and the IMF, World Bank Pink
Sheet and FRED carry no lithium carbonate series. The metal series is
therefore used here for **direction, volatility and co-movement only**,
never as a carbonate contract reference.

## Driver series — dollar index

| File | Source | What it is | Unit |
|---|---|---|---|
| `dollar_index_monthly.csv` | FRED, series `DTWEXBGS` | Nominal Broad U.S. Dollar Index (Jan 2006 = 100), daily values averaged to months | Index |
| `drivers_monthly.csv` | IMF PCPS + FRED | Brent + copper + dollar index, joined monthly | — |

FRED URL:
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS`

## Licence / terms

IMF PCPS data is published by the IMF free of charge; use follows the
IMF Copyright and Usage terms (Special Terms for Statistical Data).
FRED data is public. Suggested IMF citation: "International Monetary
Fund. Primary Commodity Price System (PCPS),
https://data.imf.org/en/datasets/IMF.RES:PCPS. Accessed 2026-12-03."

## Refresh log

- **2026-12-03** — Monthly check (`python src/refresh_data.py`,
  see `docs/REFRESH.md`): IMF PCPS dataset still version 9.0.0
  (updated 2026-11-10); latest published month still **October 2026**
  for all five indicators — no November 2026 values yet. FRED dollar
  index has daily values through 27 November 2026, but November is not
  a complete month yet and cannot be joined to the IMF window, so the
  window stays January 2015 – October 2026. Re-downloading reproduced
  every `data/*.csv` byte for byte (no revisions); re-running
  `src/forecast.py` reproduced every `outputs/*.csv` byte for byte.
