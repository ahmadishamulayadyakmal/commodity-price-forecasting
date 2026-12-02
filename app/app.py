"""Streamlit dashboard: commodity price history, backtest forecasts, drivers.

Run from the repo root:
    streamlit run app/app.py

Reads only local files (data/*.csv, outputs/*.csv). No network access.
"""

import os

import pandas as pd
import streamlit as st

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

COMMODITIES = {
    "nickel": ("Nickel (LME benchmark)", "data/nickel_lme_monthly.csv",
               "USD per metric tonne"),
    "lithium_metal": ("Lithium metal, 99% (SMM via IMF)", "data/lithium_metal_monthly.csv",
                      "USD per metric tonne"),
    "iron_ore": ("Iron ore, 62% Fe CFR China", "data/iron_ore_monthly.csv",
                 "USD per dry metric tonne"),
}


@st.cache_data
def load_csv(path):
    df = pd.read_csv(os.path.join(ROOT, path))
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


st.set_page_config(page_title="Commodity Price Forecasting", layout="wide")
st.title("Commodity Price Forecasting — Nickel, Lithium, Iron Ore")
st.markdown(
    "Monthly prices, Jan 2015 – Oct 2026 (IMF Primary Commodity Price "
    "System). Train Jan 2015 – Oct 2025, held-out test Nov 2025 – Oct 2026. "
    "See the README and `data/SOURCES.md` for methods and sources."
)

st.warning(
    "Lithium here is **lithium metal, 99%** (Shanghai Metals Market "
    "assessment via the IMF), **not lithium carbonate**. The metal trades at "
    "a large multiple of the carbonate price — use this series for direction "
    "and volatility only, never as a carbonate contract reference."
)

choice = st.sidebar.selectbox(
    "Commodity", list(COMMODITIES.keys()),
    format_func=lambda k: COMMODITIES[k][0],
)
label, path, unit = COMMODITIES[choice]
price = load_csv(path)
metrics = load_csv("outputs/metrics.csv")
forecasts = load_csv("outputs/forecasts.csv")
summary = load_csv("outputs/summary_stats.csv")
corr = pd.read_csv(os.path.join(ROOT, "outputs/driver_correlation.csv"),
                   index_col=0)

st.header(label)
st.markdown(f"Unit: **{unit}** &nbsp;|&nbsp; Last price (Oct 2026): "
            f"**{price['price'].iloc[-1]:,.0f}**")

st.subheader("Price history")
st.line_chart(price.set_index("date")["price"])

st.subheader("Backtest: forecast vs actual on the held-out test (Nov 2025 – Oct 2026)")
fc = forecasts[forecasts["commodity"] == choice].set_index("date")
st.line_chart(fc[["actual", "naive", "arima", "ets", "gbm"]])
st.markdown(
    "All models were fit on train only (through Oct 2025). "
    "The vertical story is in the README: iron ore is forecastable, "
    "nickel barely beats naive, lithium misses the 2026 rally.")

st.subheader("Backtest metrics (held-out test, price levels)")
st.dataframe(
    metrics[metrics["commodity"] == choice]
    .assign(rmse=lambda d: d["rmse"].round(2),
            mae=lambda d: d["mae"].round(2),
            mape_pct=lambda d: d["mape_pct"].round(2))
    .rename(columns={"model": "Model", "rmse": "RMSE", "mae": "MAE",
                     "mape_pct": "MAPE (%)"})
    .drop(columns=["commodity"]),
    hide_index=True,
)

st.subheader("Volatility and drawdown (full window, Jan 2015 – Oct 2026)")
st.dataframe(
    summary.set_index("commodity")
    [["mean_price", "min_price", "max_price",
      "monthly_volatility_pct", "annualised_volatility_pct",
      "max_drawdown_pct"]].round(2),
    width="stretch",
)

st.subheader("Drivers: monthly log-return correlations")
st.dataframe(corr.round(2), width="stretch")
st.markdown(
    "Contemporaneous co-movement is real — nickel–copper 0.54, dollar index "
    "negatively correlated with copper (−0.46), nickel (−0.31) and iron ore "
    "(−0.31) — but lagged drivers do not predict next month's return "
    "(see `outputs/driver_regression.csv`: only own-momentum terms are "
    "significant).")
