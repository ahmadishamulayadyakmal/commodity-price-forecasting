"""Forecast monthly commodity prices and analyse what moves them.

Design
------
- Monthly prices, Jan 2015 - Oct 2026 (142 months), from data/*.csv.
- Expanding-window backtest: four 12-month test windows, each preceded
  by all history up to its start (train ends Oct 2022, Oct 2023,
  Oct 2024, Oct 2025; tests Nov-Oct). Models are refit on each window's
  train only; ARIMA orders are picked by AIC on that window's train.
- Models (per commodity, per window):
    naive        - flat forecast = last training value (the bar to beat).
    arima        - ARIMA on log price, AIC-selected on train.
    ets          - Holt exponential smoothing on log price (additive trend).
    gbm          - GradientBoosting on log price with lag features
                   (lags 1, 2, 3, 6, 12, 3-month rolling mean, trend),
                   recursive 1-step-ahead forecasts over the test window.
    gbm_drivers  - same as gbm plus lag-1 log changes of copper, Brent,
                   the dollar index and China crude-steel production
                   (worldsteel, monthly from Jan 2022). Only run on
                   windows whose train ends Oct 2023 or later: before
                   that the steel series gives fewer than 12 usable
                   training rows, so the model would be degenerate.
                   Future driver levels are held at their last observed
                   value (driver log change = 0 beyond the train end).
    ensemble     - simple mean, in price levels, of the arima, ets and
                   gbm point forecasts for the same window.
- Prediction intervals: 80% intervals for every model and window.
  ARIMA uses its analytic forecast intervals (log scale, exponentiated).
  Naive uses the train log-return std: interval = forecast
  +/- 1.2816 * sigma * sqrt(h) for horizon h. ETS and both GBM models
  use a within-train recursive-validation sigma instead of an
  in-sample sigma: the model is refit on the train window minus its
  last 24 and last 12 months, recursive 12-month forecasts are made
  from each origin, and sigma is the std of those log residuals
  pooled over both origins and all 12 horizons; the interval is then
  forecast +/- 1.2816 * sigma * sqrt(h). In-sample residual sigmas
  were tried first and badly under-covered (GBM pooled coverage
  4-52%): a recursive model's multi-step errors are far larger than
  its 1-step fit residuals, so the validation sigma is the honest
  scale. Ensemble bounds are the mean of the arima, ets and gbm
  bounds. Coverage (share of test actuals inside the 80% interval)
  is reported per model and commodity; a well-calibrated 80%
  interval covers about 80% of actuals.
- Metrics are computed on held-out test months in price levels, per
  window and pooled over all windows a model ran on. No in-sample
  metric is reported as a forecast.
- Driver analysis (descriptive): log-return correlations, lag-1
  cross-correlations and OLS on lagged drivers, full window (macro
  drivers only) and on the Jan 2022+ subsample including China and
  world crude-steel production; plus an annual check of Indonesia
  mined-nickel production (USGS, 2019-2025) against the annual mean
  nickel price. R-squared values are low by construction for monthly
  commodity returns; they are reported as-is.

Outputs (outputs/): metrics.csv, metrics_pooled.csv, forecasts.csv,
interval_coverage.csv, driver_correlation.csv,
driver_lag_correlation.csv, driver_regression.csv,
driver_correlation_steel.csv, driver_regression_steel.csv,
indonesia_nickel_annual.csv, summary_stats.csv. Also prints the
pooled metrics table and interval coverage.

Run: python -m src.forecast  (from the repo root)
"""

import itertools
import os
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.ensemble import GradientBoostingRegressor
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing

warnings.filterwarnings("ignore")

# Expanding-window backtest: (train end, test start, test end).
WINDOWS = [
    ("2022-10", "2022-11", "2023-10"),
    ("2023-10", "2023-11", "2024-10"),
    ("2024-10", "2024-11", "2025-10"),
    ("2025-10", "2025-11", "2026-10"),
]
HORIZON = 12
Z80 = 1.2815515655446004  # 90th percentile of N(0, 1): 80% interval

COMMODITIES = {
    "nickel": ("data/nickel_lme_monthly.csv", "USD per metric tonne"),
    "lithium_metal": ("data/lithium_metal_monthly.csv", "USD per metric tonne"),
    "iron_ore": ("data/iron_ore_monthly.csv", "USD per dry metric tonne"),
}
MODELS = ("naive", "arima", "ets", "gbm", "gbm_drivers", "ensemble")


def load_series():
    series = {}
    for name, (path, _unit) in COMMODITIES.items():
        df = pd.read_csv(path, parse_dates=["date"]).set_index("date")["price"]
        df.index = pd.DatetimeIndex(df.index)
        series[name] = df.sort_index()
    return series


def load_drivers():
    """Monthly driver levels (log levels keyed by name), plus steel frame.

    Returns (drivers, steel): drivers maps name -> log-level series for
    brent, copper, dollar_index (full window); steel is the worldsteel
    frame (china/world crude steel, Jan 2022 - Oct 2026) or None.
    """
    drivers = {}
    for path, col in [
        ("data/brent_monthly.csv", "brent"),
        ("data/copper_monthly.csv", "copper"),
    ]:
        df = pd.read_csv(path, parse_dates=["date"]).set_index("date")["price"]
        drivers[col] = np.log(df.sort_index())
    dxy_path = "data/dollar_index_monthly.csv"
    if os.path.exists(dxy_path):
        df = pd.read_csv(dxy_path, parse_dates=["date"]).set_index("date")["dxy"]
        drivers["dollar_index"] = np.log(df.sort_index())
    steel = None
    steel_path = "data/china_steel_monthly.csv"
    if os.path.exists(steel_path):
        steel = pd.read_csv(steel_path, parse_dates=["date"]).set_index("date")
        drivers["china_steel"] = np.log(steel["china_crude_steel_mt"].sort_index())
        drivers["world_steel"] = np.log(steel["world_crude_steel_mt"].sort_index())
    return drivers, steel


def rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def mae(a, b):
    return float(np.mean(np.abs(np.asarray(a) - np.asarray(b))))


def mape(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float(np.mean(np.abs((a - b) / a)) * 100)


# ---------------------------------------------------------------- models
def fit_arima(log_train):
    best = None
    for p, d, q in itertools.product(range(4), range(2), range(4)):
        if p == 0 and d == 0 and q == 0:
            continue
        try:
            res = ARIMA(log_train, order=(p, d, q)).fit()
            if best is None or res.aic < best[0]:
                best = (res.aic, (p, d, q), res)
        except Exception:
            continue
    return best  # (aic, order, fitted result)


def gbm_features(log_series, drivers=None):
    """Lag features for log price (+ lag-1 driver log changes if given).

    drivers: dict name -> log-level series aligned to log_series index.
    Returns X, y, index. Rows need 12 price lags, so the first usable
    row is 12 months in; driver rows additionally need the driver
    observed one month earlier.
    """
    df = pd.DataFrame({"y": log_series})
    for lag in (1, 2, 3, 6, 12):
        df[f"lag{lag}"] = log_series.shift(lag)
    df["roll3"] = log_series.shift(1).rolling(3).mean()
    df["trend"] = np.arange(len(df))
    if drivers:
        for name, dlog in drivers.items():
            # log change of the driver, lagged 1 month vs the target.
            df[f"d_{name}_lag1"] = dlog.diff().shift(1).reindex(df.index)
    df = df.dropna()
    return df.drop(columns=["y"]), df["y"], df.index


def _gbm_model(n_rows):
    # Smaller leaf size guard: thin driver training sets (21-45 rows)
    # must not grow deep trees on a handful of points.
    return GradientBoostingRegressor(
        n_estimators=300, learning_rate=0.05, max_depth=2,
        subsample=0.8, random_state=42,
        min_samples_leaf=5 if n_rows < 60 else 1,
    )


def _gbm_recursive_log(log_train, drivers=None):
    """Recursive 12-step GBM forecasts on the log scale.

    Returns (preds_log, sigma_insample). drivers are log-level series
    truncated to the train end; future driver levels are held flat.
    """
    X, y, _ = gbm_features(log_train, drivers)
    model = _gbm_model(len(X))
    model.fit(X, y)
    sigma = float(np.std(y.values - model.predict(X)))
    history = log_train.copy()
    drv_hist = {}
    if drivers:
        for name, dlog in drivers.items():
            drv_hist[name] = dlog.copy()
    preds = []
    for step in range(HORIZON):
        feats = {
            "lag1": history.iloc[-1],
            "lag2": history.iloc[-2],
            "lag3": history.iloc[-3],
            "lag6": history.iloc[-6],
            "lag12": history.iloc[-12],
            "roll3": history.iloc[-3:].mean(),
            "trend": len(history),
        }
        if drivers:
            for name, dlog in drv_hist.items():
                # Lag-1 driver log change as of the month being forecast:
                # for step 0 it is the last observed change; later steps
                # the driver is held flat, so the change is 0.
                feats[f"d_{name}_lag1"] = (
                    float(dlog.diff().iloc[-1]) if step == 0 else 0.0
                )
        pred = float(model.predict(pd.DataFrame([feats]))[0])
        preds.append(pred)
        nxt = history.index[-1] + pd.DateOffset(months=1)
        history = pd.concat([history, pd.Series([pred], index=[nxt])])
        if drivers:
            for name in drv_hist:
                drv_hist[name] = pd.concat(
                    [drv_hist[name],
                     pd.Series([drv_hist[name].iloc[-1]], index=[nxt])]
                )
    return np.array(preds), sigma


def gbm_recursive_forecast(log_train, log_test_index, drivers=None):
    """Recursive 1-step GradientBoosting forecasts + interval sigma.

    Returns (point forecasts in levels, sigma) where sigma comes from
    within-train recursive validation (see recursive_validation_sigma),
    falling back to the 1-step in-sample residual std if validation
    is unavailable.
    """
    preds_log, sigma_in = _gbm_recursive_log(log_train, drivers)
    sigma = recursive_validation_sigma(
        log_train,
        lambda prefix, drv: _gbm_recursive_log(prefix, drv)[0],
        drivers=drivers)
    return np.exp(preds_log), (sigma if sigma is not None else sigma_in)


def recursive_validation_sigma(log_train, forecast_fn, drivers=None):
    """Std of within-train recursive 12-month forecast log residuals.

    Refit the model on the train window minus its last 24 and last 12
    months, forecast 12 months recursively from each origin, and pool
    the log residuals over both origins and all horizons. This is the
    interval scale for ETS and the GBM models: their in-sample
    residuals understate multi-step forecast error by a wide margin.
    forecast_fn(prefix_log_series, truncated_drivers) -> 12 log preds.
    Returns None if fewer than 4 residuals are available.
    """
    residuals = []
    n = len(log_train)
    for back in (24, 12):
        if n - back < 36:  # need a usable prefix to fit on
            continue
        origin = n - back
        prefix = log_train.iloc[:origin]
        actual = log_train.iloc[origin:origin + HORIZON]
        if len(actual) < HORIZON:
            continue
        drv = None
        if drivers:
            end = prefix.index[-1]
            drv = {k: v[v.index <= end] for k, v in drivers.items()}
        try:
            preds = forecast_fn(prefix, drv)
        except Exception:
            continue
        residuals.extend((actual.values - np.asarray(preds)).tolist())
    if len(residuals) < 4:
        return None
    return float(np.std(residuals, ddof=1))


def _ets_forecast_log(log_train):
    ets = ExponentialSmoothing(
        log_train, trend="add", seasonal=None, initialization_method="estimated"
    ).fit()
    return ets.forecast(HORIZON).values


def interval_from_sigma(point_levels, sigma):
    """80% interval from log-scale point forecasts and residual sigma."""
    h = np.arange(1, len(point_levels) + 1)
    half = Z80 * sigma * np.sqrt(h)
    logp = np.log(np.asarray(point_levels, dtype=float))
    return np.exp(logp - half), np.exp(logp + half)


def forecast_window(name, s, drivers, train_end, test_start, test_end):
    """Fit all models on one expanding window; return forecasts + info.

    Returns dict with point forecasts (levels), lo80/hi80 (levels) per
    model, the ARIMA order, and which models ran. gbm_drivers is
    skipped when the steel series leaves fewer than 12 usable
    training rows (train ends before Oct 2023).
    """
    train = s[:train_end]
    test = s[test_start:test_end]
    assert len(test) == HORIZON, (name, train_end, len(test))
    log_train = np.log(train)
    idx = test.index

    out = {"commodity": name, "window": f"{test_start[:7]}..{test_end[:7]}",
           "actual": test.values, "arima_order": None,
           "gbm_drivers_ran": False}

    # Naive: flat at last training value; sigma = train log-return std.
    naive = np.full(HORIZON, train.iloc[-1])
    out["naive"] = naive
    sig_naive = float(np.log(train).diff().dropna().std())
    out["naive_lo80"], out["naive_hi80"] = interval_from_sigma(naive, sig_naive)

    # ARIMA on log price, AIC-selected on train; analytic intervals.
    _aic, order, res = fit_arima(log_train)
    out["arima_order"] = str(order)
    fc = res.get_forecast(HORIZON)
    out["arima"] = np.exp(fc.predicted_mean.values)
    ci = fc.conf_int(alpha=0.20)
    out["arima_lo80"] = np.exp(ci.iloc[:, 0].values)
    out["arima_hi80"] = np.exp(ci.iloc[:, 1].values)

    # Holt ETS on log price; recursive-validation-sigma intervals.
    ets = ExponentialSmoothing(
        log_train, trend="add", seasonal=None, initialization_method="estimated"
    ).fit()
    ets_fc = np.exp(ets.forecast(HORIZON).values)
    out["ets"] = ets_fc
    sig_ets = recursive_validation_sigma(
        log_train, lambda prefix, _drv: _ets_forecast_log(prefix))
    if sig_ets is None:
        sig_ets = float(np.std(log_train.values - ets.fittedvalues.values))
    out["ets_lo80"], out["ets_hi80"] = interval_from_sigma(ets_fc, sig_ets)

    # Gradient boosting, price lags only.
    gbm_fc, sig_gbm = gbm_recursive_forecast(log_train, idx)
    out["gbm"] = gbm_fc
    out["gbm_lo80"], out["gbm_hi80"] = interval_from_sigma(gbm_fc, sig_gbm)

    # Gradient boosting with drivers (macro + China steel), if enough rows.
    macro = {k: v for k, v in drivers.items() if k != "china_steel"
             and k != "world_steel"}
    drv = dict(macro)
    if "china_steel" in drivers:
        drv["china_steel"] = drivers["china_steel"]
    Xd, _yd, _ = gbm_features(log_train, drv)
    if len(Xd) >= 12:
        gbm_d_fc, sig_d = gbm_recursive_forecast(log_train, idx, drivers=drv)
        out["gbm_drivers"] = gbm_d_fc
        out["gbm_drivers_lo80"], out["gbm_drivers_hi80"] = \
            interval_from_sigma(gbm_d_fc, sig_d)
        out["gbm_drivers_ran"] = True
        out["gbm_drivers_n_train"] = int(len(Xd))

    # Ensemble: mean of arima, ets, gbm point forecasts (levels);
    # bounds are the mean of the three models' bounds.
    out["ensemble"] = np.mean(
        [out["arima"], out["ets"], out["gbm"]], axis=0)
    out["ensemble_lo80"] = np.mean(
        [out["arima_lo80"], out["ets_lo80"], out["gbm_lo80"]], axis=0)
    out["ensemble_hi80"] = np.mean(
        [out["arima_hi80"], out["ets_hi80"], out["gbm_hi80"]], axis=0)

    metrics = {}
    for model in MODELS:
        if model == "gbm_drivers" and not out["gbm_drivers_ran"]:
            continue
        metrics[model] = {
            "rmse": rmse(test.values, out[model]),
            "mae": mae(test.values, out[model]),
            "mape_pct": mape(test.values, out[model]),
            "coverage80_pct": float(
                np.mean((test.values >= out[f"{model}_lo80"])
                        & (test.values <= out[f"{model}_hi80"])) * 100),
        }
    return out, metrics


def run_backtest(series, drivers):
    """Expanding-window backtest for every commodity.

    Returns (metric_rows, forecast_frames, coverage_rows). metric_rows
    has one row per commodity/model/window; forecasts have one row per
    commodity/window/test-month with point forecasts and 80% bounds.
    """
    metric_rows, forecast_frames, coverage_rows = [], [], []
    for name, s in series.items():
        pooled = {m: {"actual": [], "pred": [], "lo": [], "hi": []}
                  for m in MODELS}
        for train_end, test_start, test_end in WINDOWS:
            out, metrics = forecast_window(
                name, s, drivers, train_end, test_start, test_end)
            print(f"\n{name} window {out['window']}: "
                  f"ARIMA order {out['arima_order']}"
                  + ("  [gbm_drivers n_train="
                     f"{out.get('gbm_drivers_n_train')}]"
                     if out["gbm_drivers_ran"] else "  [gbm_drivers skipped]"))
            for model, m in metrics.items():
                print(f"  {model:11s} RMSE={m['rmse']:10.2f}  "
                      f"MAE={m['mae']:10.2f}  MAPE={m['mape_pct']:6.2f}%  "
                      f"cov80={m['coverage80_pct']:5.1f}%")
                metric_rows.append({
                    "commodity": name, "model": model,
                    "window": out["window"], **m})
                pooled[model]["actual"].extend(out["actual"].tolist())
                pooled[model]["pred"].extend(out[model].tolist())
                pooled[model]["lo"].extend(out[f"{model}_lo80"].tolist())
                pooled[model]["hi"].extend(out[f"{model}_hi80"].tolist())
            test = s[test_start:test_end]
            frame = pd.DataFrame({
                "date": test.index, "commodity": name,
                "window": out["window"], "actual": test.values})
            for model in MODELS:
                if model == "gbm_drivers" and not out["gbm_drivers_ran"]:
                    frame[model] = np.nan
                    frame[f"{model}_lo80"] = np.nan
                    frame[f"{model}_hi80"] = np.nan
                else:
                    frame[model] = out[model]
                    frame[f"{model}_lo80"] = out[f"{model}_lo80"]
                    frame[f"{model}_hi80"] = out[f"{model}_hi80"]
            forecast_frames.append(frame)
        for model in MODELS:
            p = pooled[model]
            if not p["actual"]:
                continue
            coverage_rows.append({
                "commodity": name, "model": model,
                "n_test_months": len(p["actual"]),
                "n_windows": len(p["actual"]) // HORIZON,
                "rmse": rmse(p["actual"], p["pred"]),
                "mae": mae(p["actual"], p["pred"]),
                "mape_pct": mape(p["actual"], p["pred"]),
                "coverage80_pct": float(
                    np.mean((np.asarray(p["actual"]) >= np.asarray(p["lo"]))
                            & (np.asarray(p["actual"]) <= np.asarray(p["hi"])))
                    * 100),
            })
    return metric_rows, forecast_frames, coverage_rows


# ---------------------------------------------------------------- drivers
def driver_analysis(series, drivers):
    """Log-return correlations, lag-1 cross-correlations and OLS.

    Full window uses the macro drivers (brent, copper, dollar index).
    Returns (corr, lag_df, reg_df, rets) as before.
    """
    macro = {k: v for k, v in drivers.items()
             if k in ("brent", "copper", "dollar_index")}
    rets = pd.DataFrame({k: np.log(v).diff() for k, v in series.items()})
    for k, v in macro.items():
        rets[k] = v.diff()
    rets = rets.dropna()
    corr = rets.corr()
    lag_rows = []
    for commodity in series:
        for driver in macro:
            lag_rows.append({
                "commodity": commodity,
                "driver_lag1": driver,
                "corr_with_next_month_return": float(
                    rets[driver].shift(1).corr(rets[commodity])),
            })
    reg_rows = []
    for commodity in series:
        y = rets[commodity]
        X = pd.DataFrame({"own_lag1": y.shift(1)})
        for driver in macro:
            X[f"{driver}_lag1"] = rets[driver].shift(1)
        data = pd.concat([y.rename("y"), X], axis=1).dropna()
        model = sm.OLS(data["y"], sm.add_constant(data.drop(columns=["y"]))).fit()
        row = {"commodity": commodity, "r_squared": float(model.rsquared),
               "adj_r_squared": float(model.rsquared_adj),
               "n_obs": int(model.nobs)}
        for param in model.params.index:
            row[f"coef_{param}"] = float(model.params[param])
            row[f"p_{param}"] = float(model.pvalues[param])
        reg_rows.append(row)
    return corr, pd.DataFrame(lag_rows), pd.DataFrame(reg_rows), rets


def steel_driver_analysis(series, drivers):
    """Same driver analysis on the Jan 2022+ subsample, adding steel.

    China and world crude-steel production start Jan 2022, so this
    uses only months from Feb 2022 (first log change) onward.
    Returns (corr, reg_df) or (None, None) if no steel series is present.
    """
    if "china_steel" not in drivers:
        print("WARNING: china_steel series missing; steel driver "
              "analysis skipped.")
        return None, None
    keep = ["brent", "copper", "dollar_index", "china_steel", "world_steel"]
    rets = pd.DataFrame({k: np.log(v).diff() for k, v in series.items()})
    for k in keep:
        rets[k] = drivers[k].diff()
    rets = rets.dropna()
    corr = rets.corr()
    reg_rows = []
    for commodity in series:
        y = rets[commodity]
        X = pd.DataFrame({"own_lag1": y.shift(1)})
        for driver in keep:
            X[f"{driver}_lag1"] = rets[driver].shift(1)
        data = pd.concat([y.rename("y"), X], axis=1).dropna()
        model = sm.OLS(data["y"], sm.add_constant(data.drop(columns=["y"]))).fit()
        row = {"commodity": commodity, "r_squared": float(model.rsquared),
               "adj_r_squared": float(model.rsquared_adj),
               "n_obs": int(model.nobs)}
        for param in model.params.index:
            row[f"coef_{param}"] = float(model.params[param])
            row[f"p_{param}"] = float(model.pvalues[param])
        reg_rows.append(row)
    return corr, pd.DataFrame(reg_rows)


def indonesia_annual_analysis(series):
    """Annual Indonesia mined-nickel production vs annual mean price.

    Annual only (USGS publishes no monthly series): 2019-2025, seven
    points, six annual log changes. Reported with the small-n caveat;
    a correlation on six changes cannot support a strong claim.
    Returns a DataFrame or None if the file is missing.
    """
    path = "data/indonesia_nickel_annual.csv"
    if not os.path.exists(path):
        print("WARNING: indonesia_nickel_annual.csv missing; annual "
              "Indonesia analysis skipped.")
        return None
    indo = pd.read_csv(path)
    nickel = series["nickel"]
    annual_price = nickel.resample("YE").mean()
    annual_price.index = annual_price.index.year
    rows = []
    for _, r in indo.iterrows():
        yr = int(r["year"])
        if yr in annual_price.index:
            rows.append({
                "year": yr,
                "indonesia_mine_production_t": float(r["production_t"]),
                "production_estimated": bool(r.get("estimated", False)),
                "nickel_annual_mean_price_usd_per_t": float(annual_price.loc[yr]),
            })
    df = pd.DataFrame(rows).sort_values("year")
    df["log_change_production"] = np.log(
        df["indonesia_mine_production_t"]).diff()
    df["log_change_price"] = np.log(
        df["nickel_annual_mean_price_usd_per_t"]).diff()
    return df


def main():
    os.makedirs("outputs", exist_ok=True)
    series = load_series()
    drivers, _steel = load_drivers()

    # --- summary stats -------------------------------------------------
    stats = []
    for name, s in series.items():
        logret = np.log(s).diff().dropna()
        stats.append({
            "commodity": name,
            "n_months": len(s),
            "first": str(s.index[0].date()),
            "last": str(s.index[-1].date()),
            "mean_price": float(s.mean()),
            "min_price": float(s.min()),
            "max_price": float(s.max()),
            "last_price": float(s.iloc[-1]),
            "mean_monthly_log_return_pct": float(logret.mean() * 100),
            "monthly_volatility_pct": float(logret.std() * 100),
            "annualised_volatility_pct": float(logret.std() * np.sqrt(12) * 100),
            "max_drawdown_pct": float(((s / s.cummax()) - 1).min() * 100),
        })
    pd.DataFrame(stats).to_csv("outputs/summary_stats.csv", index=False)

    # --- expanding-window backtest --------------------------------------
    metric_rows, forecast_frames, coverage_rows = run_backtest(series, drivers)
    metrics_df = pd.DataFrame(metric_rows)
    metrics_df.to_csv("outputs/metrics.csv", index=False)
    pd.concat(forecast_frames).to_csv("outputs/forecasts.csv", index=False)
    pooled_df = pd.DataFrame(coverage_rows)
    pooled_df.to_csv("outputs/metrics_pooled.csv", index=False)
    pooled_df.to_csv("outputs/interval_coverage.csv", index=False)
    print("\nPooled expanding-window metrics (all test months):")
    print(pooled_df.round(2).to_string(index=False))

    # --- drivers --------------------------------------------------------
    corr, lag_df, reg_df, _rets = driver_analysis(series, drivers)
    corr.to_csv("outputs/driver_correlation.csv")
    lag_df.to_csv("outputs/driver_lag_correlation.csv", index=False)
    reg_df.to_csv("outputs/driver_regression.csv", index=False)
    print("\nReturn correlation matrix (monthly log returns, full window):")
    print(corr.round(2).to_string())
    print("\nDriver regression R^2 (full window):")
    print(reg_df[["commodity", "r_squared", "adj_r_squared"]].round(3)
          .to_string(index=False))

    corr_s, reg_s = steel_driver_analysis(series, drivers)
    if corr_s is not None:
        corr_s.to_csv("outputs/driver_correlation_steel.csv")
        reg_s.to_csv("outputs/driver_regression_steel.csv", index=False)
        print("\nReturn correlations Jan 2022+ (with crude steel):")
        print(corr_s.round(2).to_string())
        print("\nSteel-subsample driver regression R^2:")
        print(reg_s[["commodity", "r_squared", "adj_r_squared"]].round(3)
              .to_string(index=False))

    indo_df = indonesia_annual_analysis(series)
    if indo_df is not None:
        indo_df.to_csv("outputs/indonesia_nickel_annual.csv", index=False)
        sub = indo_df.dropna()
        corr_annual = float(sub["log_change_production"].corr(
            sub["log_change_price"]))
        print(f"\nIndonesia annual: corr(annual log change in mined "
              f"production, annual log change in mean nickel price) = "
              f"{corr_annual:.2f} on n={len(sub)} annual changes "
              f"(2019-2025).")
    print("\nWrote outputs/metrics.csv, outputs/metrics_pooled.csv, "
          "outputs/forecasts.csv, outputs/interval_coverage.csv, "
          "outputs/driver_correlation.csv, outputs/driver_lag_correlation.csv, "
          "outputs/driver_regression.csv, outputs/driver_correlation_steel.csv, "
          "outputs/driver_regression_steel.csv, "
          "outputs/indonesia_nickel_annual.csv, outputs/summary_stats.csv")


if __name__ == "__main__":
    main()
