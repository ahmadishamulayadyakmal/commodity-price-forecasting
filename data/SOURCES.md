# Data sources

All series are monthly averages, common window **January 2015 – October 2026**
(142 months), except the two new driver series: worldsteel crude steel
(monthly, January 2022 – October 2026, 58 months) and Indonesia mined
nickel (annual, 2019–2025). Downloaded 2026-12-02 with `src/download_data.py`, which
reproduces every file in this folder from the URLs below. No values were
invented or hand-edited. Re-downloaded 2026-12-03: every file reproduced
byte for byte, and the IMF still ends at October 2026 (see Refresh log).
Upgraded 2026-12-03: China/world crude steel and Indonesia nickel added
(see below); LME nickel warehouse stocks were attempted and could not
be added — see "Not added".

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
| `drivers_monthly.csv` | IMF PCPS + FRED + worldsteel | Brent + copper + dollar index + China/world crude steel, joined monthly (steel columns empty before Jan 2022) | — |

FRED URL:
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS`

## Driver series — crude steel (worldsteel, monthly from Jan 2022)

| File | Source | What it is | Unit |
|---|---|---|---|
| `china_steel_monthly.csv` | World Steel Association (worldsteel) monthly crude-steel production press releases | China crude-steel production (`china_crude_steel_mt`) and world crude-steel production for the reporting countries (`world_crude_steel_mt`), monthly, Jan 2022 – Oct 2026 (58 months) | Million tonnes per month |

Release URL pattern:
`https://worldsteel.org/media/press-releases/<year>/<month>-<year>-crude-steel-production/`
(December releases carry the longer title "... and `<year>` global crude
steel production totals"). China is taken from Table 2 ("Top 10
steel-producing countries", month column) and cross-checked against the
release prose ("China produced X Mt in `<Month>` `<Year>`"); world from
the prose ("World crude steel production for the N countries ... was
Y Mt in ..."). Accessed 2026-12-03; fetched by `src/download_data.py`
(`fetch_worldsteel`), which raises rather than writing a partial series.

**Coverage limit.** The current worldsteel site serves releases back to
January 2022 only; older releases live as PDFs under changing URLs, so
no consistent monthly series back to 2015 could be assembled from the
open site. The steel series therefore starts Jan 2022. The driver-GBM
in `src/forecast.py` runs only on backtest windows whose train ends
Oct 2023 or later, because earlier windows would leave it fewer than
12 usable training rows.

**Vintage note.** The values are the as-published monthly figures.
Later revisions lift the annual totals slightly: the parsed monthly
sums are 2022: 1009.6 Mt vs published annual 1013.0 Mt (−0.3%),
2023: 1011.0 vs 1019.1 (−0.8%), 2024: 991.3 vs 1005.1 (−1.4%),
2025: 950.1 vs 960.8 (−1.1%). That gap is expected — monthly
releases use estimates that are revised later — and the as-published
vintage is the correct one for a backtest (using revised annuals
would leak later information into earlier months). Spot checks:
Oct 2026 China 70.8 Mt, Sep 2026 73.6 Mt, Jan 2026 75.3 Mt.

## Driver series — Indonesia mined nickel (USGS, annual only)

| File | Source | What it is | Unit |
|---|---|---|---|
| `indonesia_nickel_annual.csv` | U.S. Geological Survey, Mineral Commodity Summaries (MCS), nickel chapter | Indonesia mined-nickel production, nickel content, annual, 2019–2025 (2025 estimated) | Metric tons per year |

No monthly series exists in the open: USGS publishes this annually,
and the monthly figure sits behind CEIC/SMM paywalls. The file is
therefore annual only and is used for an annual check (correlation of
annual log changes vs the annual mean nickel price), never as a
monthly model input. Values, each taken from the most recent MCS
edition reporting that year as a completed year (USGS revises earlier
estimates — e.g. 2024 was 2,200,000e in MCS 2025 and 2,310,000 in
MCS 2026):

| Year | Production (t) | Source edition |
|---|---|---:|
| 2019 | 853,000 | MCS 2021 |
| 2020 | 771,000 | MCS 2022 |
| 2021 | 1,040,000 | MCS 2023 |
| 2022 | 1,580,000 | MCS 2024 |
| 2023 | 2,030,000 | MCS 2025 |
| 2024 | 2,310,000 | MCS 2026 |
| 2025 | 2,600,000 (estimated) | MCS 2026 |

Chapter PDFs: `https://pubs.usgs.gov/periodicals/mcs2021/mcs2021-nickel.pdf`
(and `mcs2022` … `mcs2026` analogously). The series starts in 2019:
pre-2021 MCS nickel chapters are not served at the current
pubs.usgs.gov chapter path, and no other open source gives a
consistent mine-production (nickel content) series back to 2015, so
no backfill was invented. Values are transcribed in
`src/download_data.py` (`INDONESIA_NICKEL`) because pubs.usgs.gov
blocks automated downloads from this VM; the PDFs above remain the
source of record. Accessed 2026-12-03.

## Not added — attempted, not available openly

- **LME nickel warehouse stocks (monthly).** Attempted 2026-12-03.
  The LME publishes warehouse stocks as daily reports (Excel) at
  lme.com, behind Imperva bot protection: direct requests return
  403 from this VM, and there is no public LME API or bulk CSV for
  the history. Third-party mirrors (e.g. Westmetall) show only the
  current day, and commercial daily feeds are not an openly
  downloadable series. No LME stocks series is included; the README
  and app say so rather than substituting a proxy and calling it
  LME stocks. Spot context only (not a series): LME nickel warehouse
  stock was about 278,000 t on 2 Dec 2026 (LME daily warehouse
  report, via The Vault Report).
- **Monthly Indonesia nickel output.** Attempted 2026-12-03. BPS
  (Statistics Indonesia) and USGS publish nickel output annually
  only; the monthly series is a CEIC/SMM paywalled product. The
  annual USGS series above is what is included instead.

## Licence / terms

IMF PCPS data is published by the IMF free of charge; use follows the
IMF Copyright and Usage terms (Special Terms for Statistical Data).
FRED data is public. Worldsteel monthly press-release figures are
published free of charge by the World Steel Association (its full
20-year dataset is a paid subscription; the monthly releases used
here are the free part). USGS Mineral Commodity Summaries are a U.S.
government publication (public domain). Suggested IMF citation: "International Monetary
Fund. Primary Commodity Price System (PCPS),
https://data.imf.org/en/datasets/IMF.RES:PCPS. Accessed 2026-12-03."

## Refresh log

- **2026-12-03** — Upgrade: added worldsteel China/world crude steel
  (monthly, Jan 2022 – Oct 2026) and USGS Indonesia mined nickel
  (annual, 2019–2025); LME nickel warehouse stocks attempted and
  documented as not openly available (see "Not added"). Backtest
  replaced by an expanding-window backtest (four 12-month windows),
  prediction intervals and an ensemble added
  (`src/forecast.py`, `outputs/metrics_pooled.csv`,
  `outputs/interval_coverage.csv`). No price values changed: IMF
  PCPS still ends at October 2026 (see the 2026-12-03 check below).

- **2026-12-03** — Monthly check (`python src/refresh_data.py`,
  see `docs/REFRESH.md`): IMF PCPS dataset still version 9.0.0
  (updated 2026-11-10); latest published month still **October 2026**
  for all five indicators — no November 2026 values yet. FRED dollar
  index has daily values through 27 November 2026, but November is not
  a complete month yet and cannot be joined to the IMF window, so the
  window stays January 2015 – October 2026. Re-downloading reproduced
  every `data/*.csv` byte for byte (no revisions); re-running
  `src/forecast.py` reproduced every `outputs/*.csv` byte for byte.
