Moved to https://github.com/ahmadishamulayadyakmal/critical-minerals-market/tree/main/commodity-price-forecasting

# Commodity Price Forecasting — Nickel, Lithium, Iron Ore

Can monthly commodity prices be forecast 12 months ahead — and what
actually moves them: macro drivers, or their own momentum?

Monthly prices for three metals that sit at the centre of the steel and
battery industries, modelled side by side on the same windows, with the
same held-out tests, so the results are comparable. The honest answer is
mixed: one series is forecastable, one barely beats a flat line, and one
breaks every model in the test years. That is the finding, not a failure
to hide.

## Data

Monthly averages, **January 2015 – October 2026** (142 months), from the
IMF Primary Commodity Price System (PCPS), dataflow `IMF.RES:PCPS`.
Drivers: Brent crude and copper (IMF PCPS), the FRED Broad Dollar
Index, China and world crude-steel production (worldsteel, monthly
from Jan 2022), and Indonesia mined-nickel production (USGS, annual
2019–2025). LME nickel warehouse stocks could **not** be added: the
LME publishes them only as daily Excel reports behind bot protection,
with no public API or bulk download — see
[`data/SOURCES.md`](data/SOURCES.md). Full source table, URLs and
access date in [`data/SOURCES.md`](data/SOURCES.md);
`src/download_data.py` reproduces every file in `data/` from those
sources.

| Commodity | Series | Unit | Oct 2026 |
|---|---|---|---|
| Nickel | IMF `PNICK` — LME-based benchmark | USD / metric tonne | 15,436 |
| Lithium | IMF `PLITH` — lithium **metal**, 99%, Shanghai Metals Market assessment | USD / metric tonne | 132,771 |
| Iron ore | IMF `PIORECR` — 62% Fe, CFR China | USD / dry metric tonne | 94.31 |

**Read the lithium label carefully.** `PLITH` is lithium *metal*, not
lithium carbonate — some secondary sites mislabel it. Lithium metal is a
further refining step and trades at a large multiple of the carbonate
price: battery-grade lithium carbonate spot in China was about
CNY 85,300/t in early December 2026 (Trading Economics), roughly
USD 12,000/t, against USD 132,771/t for IMF lithium metal in October
2026. No open-access monthly carbonate series exists (IMF, World Bank
Pink Sheet and FRED carry none; the China benchmark sits behind
CEIC/SMM/Benchmark paywalls), so the metal series is used here for
**direction, volatility and co-movement only** — never as a carbonate
contract reference.

## Method

- **Backtest:** expanding window — four 12-month held-out tests
  (Nov 2022 – Oct 2023, Nov 2023 – Oct 2024, Nov 2024 – Oct 2025,
  Nov 2025 – Oct 2026). Each model is refit on all history up to the
  window start; ARIMA orders are picked by AIC on that window's train
  only. Results are reported per window and pooled over all 48 test
  months (36 for the driver model, see below).
- **Models (per commodity, per window):** naive flat forecast (last
  training value), ARIMA on log price, Holt exponential smoothing on
  log price, gradient boosting on log price with lag features (lags 1,
  2, 3, 6, 12, 3-month rolling mean, trend), forecasting the test
  window recursively; gradient boosting **with drivers** (the same lag
  features plus lag-1 log changes of copper, Brent, the dollar index
  and China crude-steel production; future driver levels held flat);
  and an **ensemble** (simple mean, in price levels, of the ARIMA, ETS
  and GBM forecasts).
- **Prediction intervals:** every forecast carries an 80% interval.
  ARIMA uses its analytic intervals; naive uses the train log-return
  standard deviation; ETS and the GBM models use a within-train
  recursive-validation scale (refit on the train window minus its
  last 24 and last 12 months, forecast 12 months from each origin,
  sigma = std of those log residuals) — in-sample residual sigmas
  were tried first and badly under-covered (GBM pooled coverage
  4–52%), because a recursive model's multi-step errors are far
  larger than its 1-step fit residuals. Ensemble bounds are the mean
  of the ARIMA, ETS and GBM bounds. Coverage is reported alongside
  MAPE; a well-calibrated 80% interval covers about 80% of actuals.
- **Metrics** are computed on held-out test months in price levels.
  No in-sample metric is reported as a forecast.

## Results — expanding-window backtest, pooled over all test months

Best model per commodity in **bold**. Full per-window table in
[`outputs/metrics.csv`](outputs/metrics.csv); pooled table in
[`outputs/metrics_pooled.csv`](outputs/metrics_pooled.csv); forecasts
with 80% bounds in [`outputs/forecasts.csv`](outputs/forecasts.csv).
The last window (Nov 2025 – Oct 2026) reproduces the previous
version's single-window headline exactly (nickel ETS 10.02%, lithium
metal GBM 34.62%, iron ore ARIMA 3.80%).

### Nickel — best: ARIMA, MAPE 10.0% (does not beat naive)

| Model | RMSE (USD/t) | MAE (USD/t) | MAPE | 80% coverage |
|---|---:|---:|---:|---:|
| Naive | 2,316.27 | 1,882.60 | 10.05% | 91.7% |
| **ARIMA** | **2,354.18** | **1,885.11** | **10.03%** | 93.8% |
| ETS | 2,421.35 | 2,024.39 | 10.89% | 89.6% |
| Gradient boosting | 3,110.27 | 2,519.23 | 13.44% | 89.6% |
| Gradient boosting + drivers | 4,390.80 | 3,361.09 | 20.18% | 88.9% |
| Ensemble (ARIMA + ETS + GBM) | 2,464.37 | 2,051.38 | 11.06% | 93.8% |

Per window, nickel MAPE ranges 7.1–11.7% for ARIMA and 8.8–11.6% for
naive. At a 12-month horizon nickel is essentially unforecastable
with these models: nothing beats a flat line by more than 0.02 points
of MAPE pooled, and the 2022–23 window (MAPE ~11.6% for every model)
shows the same level-shift problem as the 2026 window (nickel jumped
from ~USD 15,000/t to USD 17,100–18,800/t in Jan–May 2026 and every
model missed it).

### Lithium metal — best: ensemble, MAPE 25.1% (all models poor)

| Model | RMSE (USD/t) | MAE (USD/t) | MAPE | 80% coverage |
|---|---:|---:|---:|---:|
| Naive | 79,788.40 | 59,131.63 | 37.75% | 41.7% |
| ARIMA | 75,757.21 | 50,518.02 | 29.20% | 70.8% |
| ETS | 52,822.21 | 40,779.42 | 25.54% | 100.0% |
| Gradient boosting | 82,243.43 | 60,625.69 | 39.06% | 89.6% |
| Gradient boosting + drivers | 94,051.63 | 75,265.14 | 63.14% | 97.2% |
| **Ensemble (ARIMA + ETS + GBM)** | **65,159.40** | **43,508.33** | **25.05%** | 100.0% |

Lithium is the hardest series in every window: pooled MAPE 25–39%
for the non-driver models, and the naive interval covers only 41.7%
of actuals — the 2026 rally (USD 85,630/t in Nov 2025 to a test peak
of USD 174,127/t) and the 2022–24 bust both sit outside anything the
train window implies. The 100% coverage of the ETS and ensemble
intervals is over-coverage, not accuracy: their validation sigmas are
huge because lithium's own history contains the 2022 boom-bust
(annual mean USD 416,958/t in 2022 versus USD 85,305/t in 2025,
−80%; maximum drawdown −84.3%). The ensemble's pooled win over ETS
is 0.5 points of MAPE — within noise.

### Iron ore — best: gradient boosting + drivers, MAPE 5.0% — with a caveat

| Model | RMSE (USD/dmt) | MAE (USD/dmt) | MAPE | 80% coverage |
|---|---:|---:|---:|---:|
| Naive | 13.56 | 10.11 | 8.92% | 95.8% |
| ARIMA | 14.34 | 11.43 | 10.12% | 100.0% |
| ETS | 14.15 | 11.23 | 10.09% | 100.0% |
| Gradient boosting | 12.65 | 10.04 | 9.01% | 100.0% |
| **Gradient boosting + drivers** | **8.57** | **5.70** | **4.96%** | 91.7% |
| Ensemble (ARIMA + ETS + GBM) | 13.42 | 10.76 | 9.62% | 100.0% |

Iron ore is the only series any model forecasts well, but the driver
win is fragile: it comes almost entirely from one window
(Nov 2024 – Oct 2025: driver-GBM MAPE 2.50% vs GBM 9.17%), while in
the other two driver windows the driver model is *worse* than plain
GBM (7.88% vs 6.49% in Nov 2023 – Oct 2024; 4.50% vs 4.15% in
Nov 2025 – Oct 2026). One good window out of three is not evidence
that the drivers work — see "Did the new drivers help?" below.

## Did the new drivers help? No — with one fragile exception

Three independent checks, all on the same data, point the same way:

1. **Out-of-sample (expanding window).** Adding macro + China-steel
   drivers to gradient boosting makes nickel much worse (pooled MAPE
   20.18% vs 13.44% without drivers) and lithium much worse (63.14%
   vs 39.06%). The worst window is Nov 2023 – Oct 2024 — nickel
   39.13% vs 11.75%, lithium 120.68% vs 55.24% — where the driver
   model trains on only 20 rows (China steel starts Jan 2022), so
   part of that gap is thin training, not the drivers themselves.
   But even in the last window, with 44 training rows, the driver
   model does not beat plain GBM for nickel (10.42% vs 10.52%, a
   tie) or lithium (38.60% vs 34.62%, worse). Only iron ore improves
   pooled (4.96% vs 9.01%), and that rests on a single window
   (see above).
2. **OLS on lagged drivers (Jan 2022+ subsample, n = 56).** The
   lag-1 China-steel coefficient is insignificant for every
   commodity (nickel p = 0.267, lithium metal p = 0.489, iron ore
   p = 0.121), as is world steel (p = 0.32–0.76). Adding steel to the
   regression does not raise adjusted R² (nickel 0.047 vs 0.069 for
   the macro-only full-window regression; iron ore −0.015).
   (`outputs/driver_regression_steel.csv`.)
3. **Contemporaneous correlation is not prediction.** China steel
   correlates 0.36 with nickel's monthly return and 0.12 with iron
   ore's (Jan 2022+), but those are same-month co-movements; lagged
   a month, the signal vanishes (see check 2).

**Indonesia nickel output** tells the same story at annual frequency:
mined production rose every year from 771,000 t (2020) to 2,600,000 t
(2025e) while the annual mean nickel price fell from 2022 onward.
The correlation of annual log changes is 0.56, but on n = 6 annual
changes it is driven by 2021–22, when price and output rose
together; from 2023 the two move in opposite directions. Six points
cannot support a claim either way.
(`outputs/indonesia_nickel_annual.csv`.)

**Bottom line:** the new drivers do not help forecast nickel or
lithium metal at a 12-month horizon, and the iron-ore improvement is
one window, not a pattern. The README's earlier conclusion stands
and is now stronger for being tested on four windows instead of one:
monthly commodity returns are mostly noise around their own momentum,
and no openly available driver series in this repo predicts next
year's level.

## What moves prices? Drivers

Monthly log-return correlations (full window, `outputs/driver_correlation.csv`):

- Nickel–copper **0.54**, iron ore–copper **0.44**, nickel–lithium **0.41** —
  the industrial metals move together.
- Dollar index is negatively correlated with copper (**−0.46**), nickel
  (**−0.31**) and iron ore (**−0.31**): the classic dollar effect,
  contemporaneous, not predictive.
- China crude steel (Jan 2022+, `outputs/driver_correlation_steel.csv`):
  nickel **0.36**, lithium metal 0.20, iron ore 0.12 — and China and
  world steel correlate 0.94 with each other, so they are effectively
  one series.

An OLS of each commodity's monthly log return on its own lag plus lagged
copper, Brent and dollar-index moves (`outputs/driver_regression.csv`):

- **Momentum beats macro.** Lithium's own lag-1 coefficient is 0.61
  (p < 1e-13, R² = 0.37); nickel's is 0.27 (p = 0.007); iron ore's 0.20
  (p = 0.033). Every lagged macro driver is insignificant (p > 0.24).
  Lag-1 cross-correlations of drivers with next month's return are all
  weak (−0.18 to +0.17).
- R²: lithium 0.37, nickel 0.10, iron ore 0.06 — monthly commodity
  returns are mostly noise around their own momentum.

## Volatility (Jan 2015 – Oct 2026)

| Commodity | Monthly vol. | Annualised vol. | Max drawdown |
|---|---:|---:|---:|
| Nickel | 7.1% | 24.7% | −56.8% |
| Lithium metal | 8.5% | 29.3% | −84.3% |
| Iron ore | 9.5% | 33.0% | −58.2% |

Iron ore has the highest month-to-month volatility; lithium's drama is
in long trends (its returns are the most autocorrelated), not in
single-month jumps.

## Limitations

- Monthly averages hide within-month spikes — the March 2022 nickel
  short squeeze (monthly average USD 33,924/t) is visible only as a
  monthly peak.
- The lithium series is lithium metal, not carbonate (see above);
  conclusions about the battery market are directional only.
- The backtest is four 12-month windows (48 test months); rankings
  still move window to window — e.g. ETS is lithium's best model in
  Nov 2022 – Oct 2023 (MAPE 24.86%) but only mid-pack in
  Nov 2025 – Oct 2026 (37.73%, behind GBM's 34.62%), and ARIMA is
  iron ore's best in the last window (3.80%) but its worst in
  Nov 2022 – Oct 2023 (18.09%).
- No LME warehouse-stocks series is included — it is not openly
  downloadable (see `data/SOURCES.md`). Indonesia nickel output is
  annual only. China crude steel starts Jan 2022, so the driver model
  trains on 20–44 rows; its poor windows partly reflect thin training.
- Prediction intervals are 80% by construction and roughly calibrated
  pooled (nickel 89–94%, iron ore 92–100%), but lithium's naive
  interval covers only 41.7% — no interval built from history can
  cover a rally of that size, and the ETS/ensemble intervals cover
  100% only by being very wide.
- Forecasts are 12-month point estimates with intervals, not
  trading signals.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m src.download_data   # re-download data/*.csv from IMF + FRED + worldsteel
python -m src.forecast        # expanding-window backtest, write outputs/*.csv

streamlit run app/app.py      # dashboard: history, backtest, drivers
```

Execute the notebook (needs the `cpf` kernel or any kernel with the
requirements installed):

```bash
python -m ipykernel install --user --name cpf --display-name "commodity-price-forecasting"
jupyter nbconvert --to notebook --execute --inplace \
  --ExecutePreprocessor.kernel_name=cpf \
  notebooks/01_price_eda_forecast.ipynb
```

## Repository layout

```
README.md
requirements.txt
data/
  nickel_lme_monthly.csv  lithium_metal_monthly.csv  iron_ore_monthly.csv
  brent_monthly.csv  copper_monthly.csv  dollar_index_monthly.csv
  china_steel_monthly.csv  indonesia_nickel_annual.csv
  drivers_monthly.csv  SOURCES.md
src/
  download_data.py    # IMF PCPS (SDMX-CSV) + FRED + worldsteel -> data/*.csv
  forecast.py         # expanding-window backtest + driver analysis -> outputs/*.csv
  refresh_data.py     # monthly check: is there a new month upstream?
notebooks/
  01_price_eda_forecast.ipynb   # executed: EDA, backtest, drivers
app/
  app.py              # Streamlit dashboard
outputs/
  metrics.csv  metrics_pooled.csv  interval_coverage.csv  forecasts.csv
  summary_stats.csv
  driver_correlation.csv  driver_lag_correlation.csv  driver_regression.csv
  driver_correlation_steel.csv  driver_regression_steel.csv
  indonesia_nickel_annual.csv
```

## Sources

- IMF Primary Commodity Price System (PCPS),
  https://data.imf.org/en/datasets/IMF.RES:PCPS — nickel, lithium metal,
  iron ore, Brent, copper. Accessed 2026-12-03; monthly check script
  `src/refresh_data.py`, schedule in `docs/REFRESH.md`.
- FRED, Federal Reserve Bank of St. Louis, series DTWEXBGS (Nominal
  Broad U.S. Dollar Index),
  https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS.
  FRED mirrors of the World Bank Pink Sheet (PNICKUSDM, PIORECRUSDM)
  were spot-checked to agree exactly with the IMF values.
- World Steel Association (worldsteel) monthly crude-steel production
  press releases, https://worldsteel.org/media/press-releases/ —
  China and world crude steel, monthly from Jan 2022. Accessed
  2026-12-03. See `data/SOURCES.md` for the parsing method, the
  coverage limit and the annual-total validation.
- U.S. Geological Survey, Mineral Commodity Summaries, nickel chapter
  (MCS 2021–2026) — Indonesia mined-nickel production, annual
  2019–2025. Accessed 2026-12-03. See `data/SOURCES.md` for the
  per-year source editions.
