# Commodity Price Forecasting — Nickel, Lithium, Iron Ore

Can monthly commodity prices be forecast 12 months ahead — and what
actually moves them: macro drivers, or their own momentum?

Monthly prices for three metals that sit at the centre of the steel and
battery industries, modelled side by side on the same window, with the
same held-out test, so the results are comparable. The honest answer is
mixed: one series is forecastable, one barely beats a flat line, and one
breaks every model in the test year. That is the finding, not a failure
to hide.

## Data

Monthly averages, **January 2015 – October 2026** (142 months), from the
IMF Primary Commodity Price System (PCPS), dataflow `IMF.RES:PCPS`.
Drivers: Brent crude and copper (IMF PCPS) and the FRED Broad Dollar
Index. Full source table, URLs and access date in
[`data/SOURCES.md`](data/SOURCES.md); `src/download_data.py` reproduces
every file in `data/` from those URLs.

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

- **Split:** train Jan 2015 – Oct 2025 (130 months); held-out test
  Nov 2025 – Oct 2026 (12 months). Models are fit on train only;
  ARIMA orders are picked by AIC on train only.
- **Models (per commodity):** naive flat forecast (last training value),
  ARIMA on log price, Holt exponential smoothing on log price, and
  gradient boosting on log price with lag features (lags 1, 2, 3, 6, 12,
  3-month rolling mean, trend), forecasting the test window recursively.
- **Metrics** are computed on the held-out test in price levels. No
  in-sample metric is reported as a forecast.

## Results — held-out test, Nov 2025 – Oct 2026

Best model per commodity in **bold**. Full table in
[`outputs/metrics.csv`](outputs/metrics.csv); forecasts in
[`outputs/forecasts.csv`](outputs/forecasts.csv).

### Nickel — best: ETS, MAPE 10.0% (barely beats naive)

| Model | RMSE (USD/t) | MAE (USD/t) | MAPE |
|---|---:|---:|---:|
| Naive | 2,034.04 | 1,752.80 | 10.08% |
| ARIMA (0,1,1) | 2,053.88 | 1,769.09 | 10.18% |
| **ETS** | **2,023.51** | **1,741.40** | **10.02%** |
| Gradient boosting | 2,128.41 | 1,829.61 | 10.52% |

Nickel jumped from ~USD 15,000/t to USD 17,100–18,800/t in Jan–May 2026
and every model missed the level shift. At a 12-month horizon nickel is
essentially unforecastable with these models.

### Lithium metal — best: gradient boosting, MAPE 34.6% (all models poor)

| Model | RMSE (USD/t) | MAE (USD/t) | MAPE |
|---|---:|---:|---:|
| Naive | 64,183.11 | 58,737.31 | 38.82% |
| ARIMA (3,1,3) | 66,399.24 | 61,152.30 | 40.61% |
| ETS | 62,537.08 | 57,138.24 | 37.73% |
| **Gradient boosting** | **58,220.58** | **52,604.18** | **34.62%** |

The test year contains a rally no model trained through Oct 2025 could
foresee: lithium rose from USD 85,630/t (Nov 2025) to a test peak of
USD 174,127/t before closing Oct 2026 at USD 132,771/t. The 2022
boom-bust still dominates the series — annual mean USD 416,958/t in
2022 versus USD 85,305/t in 2025 (−80%), maximum drawdown −84.3%.

### Iron ore — best: ARIMA, MAPE 3.8%

| Model | RMSE (USD/dmt) | MAE (USD/dmt) | MAPE |
|---|---:|---:|---:|
| Naive | 5.43 | 4.20 | 4.17% |
| **ARIMA (2,1,1)** | **4.73** | **3.89** | **3.80%** |
| ETS | 7.58 | 5.46 | 5.47% |
| Gradient boosting | 5.02 | 4.23 | 4.15% |

Iron ore is the only series any model forecasts well — it is range-bound
in the test year (USD 94–112/dmt) after the 2021 peak of USD 215.82/dmt.

## What moves prices? Drivers

Monthly log-return correlations (full window, `outputs/driver_correlation.csv`):

- Nickel–copper **0.54**, iron ore–copper **0.44**, nickel–lithium **0.41** —
  the industrial metals move together.
- Dollar index is negatively correlated with copper (**−0.46**), nickel
  (**−0.31**) and iron ore (**−0.31**): the classic dollar effect,
  contemporaneous, not predictive.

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
- The test window is a single 12-month period that includes a lithium
  regime change; backtest rankings may not generalise.
- No supply, inventory or China steel-output series is included — the
  driver set is deliberately limited to openly downloadable series.
  Adding LME stocks, Indonesia nickel output or China crude-steel
  production would be the natural next step.
- Forecasts are point estimates with no prediction intervals.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m src.download_data   # re-download data/*.csv from IMF + FRED
python -m src.forecast        # fit models, write outputs/*.csv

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
  drivers_monthly.csv  SOURCES.md
src/
  download_data.py    # IMF PCPS (SDMX-CSV) + FRED -> data/*.csv
  forecast.py         # train/test backtest + driver analysis -> outputs/*.csv
notebooks/
  01_price_eda_forecast.ipynb   # executed: EDA, backtest, drivers
app/
  app.py              # Streamlit dashboard
outputs/
  metrics.csv  forecasts.csv  summary_stats.csv
  driver_correlation.csv  driver_lag_correlation.csv  driver_regression.csv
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
