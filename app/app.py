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
MODELS = ["naive", "arima", "ets", "gbm", "gbm_drivers", "ensemble"]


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
    "System). Expanding-window backtest: four 12-month test windows "
    "(Nov–Oct, from Nov 2022), each model refit on all history up to "
    "the window start. Forecasts carry 80% prediction intervals. "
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
pooled = load_csv("outputs/metrics_pooled.csv")
forecasts = load_csv("outputs/forecasts.csv")
summary = load_csv("outputs/summary_stats.csv")
corr = pd.read_csv(os.path.join(ROOT, "outputs/driver_correlation.csv"),
                   index_col=0)
steel = load_csv("data/china_steel_monthly.csv")
indo = load_csv("outputs/indonesia_nickel_annual.csv")

st.header(label)
st.markdown(f"Unit: **{unit}** &nbsp;|&nbsp; Last price (Oct 2026): "
            f"**{price['price'].iloc[-1]:,.0f}**")

st.subheader("Price history")
st.line_chart(price.set_index("date")["price"])

st.subheader("Backtest: ensemble forecast vs actual (last window, Nov 2025 – Oct 2026)")
fc = forecasts[(forecasts["commodity"] == choice)
               & (forecasts["window"] == "2025-11..2026-10")].set_index("date")
st.line_chart(fc[["actual", "ensemble", "arima", "ets", "gbm"]])
st.markdown(
    "Shaded band is not drawn here — the 80% interval bounds are in "
    "`outputs/forecasts.csv` (`ensemble_lo80` / `ensemble_hi80`). "
    "Pooled coverage of those intervals is in the table below.")

st.subheader("Pooled backtest metrics (all test months, price levels)")
st.dataframe(
    pooled[pooled["commodity"] == choice]
    .assign(rmse=lambda d: d["rmse"].round(2),
            mae=lambda d: d["mae"].round(2),
            mape_pct=lambda d: d["mape_pct"].round(2),
            coverage80_pct=lambda d: d["coverage80_pct"].round(1))
    .rename(columns={"model": "Model", "rmse": "RMSE", "mae": "MAE",
                     "mape_pct": "MAPE (%)", "n_test_months": "Test months",
                     "coverage80_pct": "80% interval coverage (%)"})
    .drop(columns=["commodity", "n_windows"]),
    hide_index=True,
)
st.markdown(
    "The driver-GBM ran on 36 test months (windows from Nov 2023); the "
    "other models on 48. The honest headline is in the README: iron ore "
    "is forecastable, nickel barely beats naive, lithium misses the "
    "2026 rally — and the new drivers do not change that.")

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
    "significant). The Jan 2022+ steel correlations are in "
    "`outputs/driver_correlation_steel.csv`.")

st.subheader("New drivers")
st.markdown("**China crude-steel production** (worldsteel, monthly, Jan 2022 – Oct 2026)")
st.line_chart(steel.set_index("date")[["china_crude_steel_mt",
                                        "world_crude_steel_mt"]])
st.markdown(
    "**Indonesia mined-nickel production** (USGS Mineral Commodity "
    "Summaries, annual, nickel content) — no monthly series exists in "
    "the open, so this is an annual check only, not a monthly model input.")
st.bar_chart(indo.set_index("year")["indonesia_mine_production_t"])
st.markdown(
    "**LME nickel warehouse stocks: not included.** The LME publishes "
    "daily warehouse stock reports as Excel files behind bot protection "
    "(no public API or bulk download); no open monthly series was found. "
    "See `data/SOURCES.md`.")
