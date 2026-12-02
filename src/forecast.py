"""Forecast monthly commodity prices and analyse what moves them.

Design
------
- Monthly prices, Jan 2015 - Oct 2026 (142 months), from data/*.csv.
- Train: Jan 2015 - Oct 2025 (130 months). Test: Nov 2025 - Oct 2026
  (12 months, held out, never used for fitting or model selection).
- All models are fit on TRAIN ONLY and compared on the same held-out
  test, in price levels. No in-sample metrics are reported as forecasts.
- Models (per commodity):
    naive  - flat forecast = last training value (the bar to beat).
    arima  - ARIMA on log price, order picked by AIC on train only
             (grid p,q in 0..3, d in 0..1).
    ets    - Holt exponential smoothing on log price (additive trend).
    gbm    - GradientBoosting on log price with lag features
             (lags 1, 2, 3, 6, 12, 3-month rolling mean, trend),
             recursive 1-step-ahead forecasts over the test window.
- Driver analysis (descriptive, full window): log-return correlations,
  lag-1 cross-correlations, and an OLS of each commodity's monthly
  log return on lagged copper, Brent and dollar-index moves plus its
  own lagged return. R-squared values are low by construction for
  monthly commodity returns; they are reported as-is.

Outputs (outputs/): metrics.csv, forecasts.csv, driver_correlation.csv,
driver_regression.csv, summary_stats.csv. Also prints the metrics table.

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

TRAIN_END = "2025-10"
TEST_START = "2025-11"
COMMODITIES = {
    "nickel": ("data/nickel_lme_monthly.csv", "USD per metric tonne"),
    "lithium_metal": ("data/lithium_metal_monthly.csv", "USD per metric tonne"),
    "iron_ore": ("data/iron_ore_monthly.csv", "USD per dry metric tonne"),
}
HORIZON = 12


def load_series():
    series = {}
    for name, (path, _unit) in COMMODITIES.items():
        df = pd.read_csv(path, parse_dates=["date"]).set_index("date")["price"]
        df.index = pd.DatetimeIndex(df.index)
        series[name] = df.sort_index()
    return series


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


def gbm_features(log_series):
    """Lag features for the log-price series; returns X, y, index."""
    df = pd.DataFrame({"y": log_series})
    for lag in (1, 2, 3, 6, 12):
        df[f"lag{lag}"] = log_series.shift(lag)
    df["roll3"] = log_series.shift(1).rolling(3).mean()
    df["trend"] = np.arange(len(df))
    df = df.dropna()
    return df.drop(columns=["y"]), df["y"], df.index


def gbm_recursive_forecast(log_train, log_test_index):
    """Recursive 1-step GradientBoosting forecasts over the test index."""
    X, y, _ = gbm_features(log_train)
    model = GradientBoostingRegressor(
        n_estimators=300, learning_rate=0.05, max_depth=2,
        subsample=0.8, random_state=42,
    )
    model.fit(X, y)
    history = log_train.copy()
    preds = []
    for _ in log_test_index:
        row = pd.DataFrame({"y": [np.nan]}, index=[history.index[-1] + pd.DateOffset(months=1)])
        feats = pd.DataFrame({
            "lag1": [history.iloc[-1]],
            "lag2": [history.iloc[-2]],
            "lag3": [history.iloc[-3]],
            "lag6": [history.iloc[-6]],
            "lag12": [history.iloc[-12]],
            "roll3": [history.iloc[-3:].mean()],
            "trend": [len(history)],
        })
        pred = float(model.predict(feats)[0])
        preds.append(pred)
        history = pd.concat([history, pd.Series([pred], index=[row.index[0]])])
    return np.exp(np.array(preds))


def forecast_one(name, s):
    train = s[:TRAIN_END]
    test = s[TEST_START:]
    assert len(test) == HORIZON, (name, len(test))
    log_train = np.log(train)

    out = {"commodity": name, "actual": test.values}

    # Naive: flat at last training value.
    out["naive"] = np.full(HORIZON, train.iloc[-1])

    # ARIMA on log price, AIC-selected on train.
    aic, order, res = fit_arima(log_train)
    out["arima"] = np.exp(res.forecast(HORIZON).values)
    out["arima_order"] = str(order)

    # Holt ETS on log price.
    ets = ExponentialSmoothing(
        log_train, trend="add", seasonal=None, initialization_method="estimated"
    ).fit()
    out["ets"] = np.exp(ets.forecast(HORIZON).values)

    # Gradient boosting, recursive.
    out["gbm"] = gbm_recursive_forecast(log_train, test.index)

    metrics = {}
    for model in ("naive", "arima", "ets", "gbm"):
        metrics[model] = {
            "rmse": rmse(test.values, out[model]),
            "mae": mae(test.values, out[model]),
            "mape_pct": mape(test.values, out[model]),
        }
    return out, metrics


# ---------------------------------------------------------------- drivers
def driver_analysis(series):
    """Log-return correlations, lag-1 cross-correlations and OLS."""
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
    else:
        print("WARNING: dollar index file missing; driver analysis runs without it.")

    rets = pd.DataFrame({k: np.log(v).diff() for k, v in series.items()})
    for k, v in drivers.items():
        rets[k] = v.diff()
    rets = rets.dropna()

    corr = rets.corr()

    # Lag-1: does the driver's return last month predict this month's?
    lag_rows = []
    for commodity in series:
        for driver in drivers:
            lag_rows.append({
                "commodity": commodity,
                "driver_lag1": driver,
                "corr_with_next_month_return": float(
                    rets[driver].shift(1).corr(rets[commodity])
                ),
            })

    # OLS: commodity return ~ const + own lag + lagged copper + lagged brent
    # (+ lagged dollar-index change when available).
    reg_rows = []
    for commodity in series:
        y = rets[commodity]
        X = pd.DataFrame({"own_lag1": y.shift(1)})
        for driver in drivers:
            X[f"{driver}_lag1"] = rets[driver].shift(1)
        data = pd.concat([y.rename("y"), X], axis=1).dropna()
        model = sm.OLS(data["y"], sm.add_constant(data.drop(columns=["y"]))).fit()
        row = {"commodity": commodity, "r_squared": float(model.rsquared),
               "adj_r_squared": float(model.rsquared_adj), "n_obs": int(model.nobs)}
        for param in model.params.index:
            row[f"coef_{param}"] = float(model.params[param])
            row[f"p_{param}"] = float(model.pvalues[param])
        reg_rows.append(row)

    return corr, pd.DataFrame(lag_rows), pd.DataFrame(reg_rows), rets


def main():
    os.makedirs("outputs", exist_ok=True)
    series = load_series()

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
            "max_drawdown_pct": float(
                ((s / s.cummax()) - 1).min() * 100
            ),
        })
    pd.DataFrame(stats).to_csv("outputs/summary_stats.csv", index=False)

    # --- forecasts ------------------------------------------------------
    metric_rows, forecast_frames = [], []
    for name, s in series.items():
        out, metrics = forecast_one(name, s)
        print(f"\n{name}: ARIMA order {out['arima_order']}")
        for model, m in metrics.items():
            print(f"  {model:6s} RMSE={m['rmse']:10.2f}  MAE={m['mae']:10.2f}  "
                  f"MAPE={m['mape_pct']:6.2f}%")
            metric_rows.append({"commodity": name, "model": model, **m})
        test = s[TEST_START:]
        frame = pd.DataFrame({"date": test.index, "commodity": name,
                              "actual": test.values})
        for model in ("naive", "arima", "ets", "gbm"):
            frame[model] = out[model]
        forecast_frames.append(frame)

    metrics_df = pd.DataFrame(metric_rows)
    metrics_df.to_csv("outputs/metrics.csv", index=False)
    pd.concat(forecast_frames).to_csv("outputs/forecasts.csv", index=False)

    # --- drivers --------------------------------------------------------
    corr, lag_df, reg_df, _rets = driver_analysis(series)
    corr.to_csv("outputs/driver_correlation.csv")
    lag_df.to_csv("outputs/driver_lag_correlation.csv", index=False)
    reg_df.to_csv("outputs/driver_regression.csv", index=False)
    print("\nReturn correlation matrix (monthly log returns):")
    print(corr.round(2).to_string())
    print("\nDriver regression R^2:")
    print(reg_df[["commodity", "r_squared", "adj_r_squared"]].round(3).to_string(index=False))
    print("\nWrote outputs/metrics.csv, outputs/forecasts.csv, "
          "outputs/driver_correlation.csv, outputs/driver_lag_correlation.csv, "
          "outputs/driver_regression.csv, outputs/summary_stats.csv")


if __name__ == "__main__":
    main()
