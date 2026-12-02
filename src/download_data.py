"""Download the price series used in this project from public sources.

Sources (all free, no API key):
- IMF Primary Commodity Price System (PCPS), dataflow IMF.RES:PCPS,
  SDMX 2.1 API at https://api.imf.org/external/sdmx/2.1
  Key order: COUNTRY.INDICATOR.DATA_TRANSFORMATION.FREQUENCY
  (COUNTRY=G001 world, DATA_TRANSFORMATION=USD, FREQUENCY=M monthly).
  Indicators: PLITH (lithium, 99%), PNICK (nickel), PIORECR (iron ore),
  POILBRE (Brent crude), PCOPP (copper).
- FRED (Federal Reserve Bank of St. Louis), series DTWEXBGS
  (Nominal Broad U.S. Dollar Index, Jan 2006 = 100), daily values
  averaged to months. FRED also mirrors the IMF nickel and iron-ore
  series (PNICKUSDM, PIORECRUSDM); spot-checked to agree exactly.

IMPORTANT — what PLITH is: the IMF's lithium series is lithium METAL,
99% battery grade, assessed by Shanghai Metals Market (SMM). It is NOT
lithium carbonate. Lithium metal trades at a large multiple of the
carbonate price, so this series is used here for direction, volatility
and co-movement only — never as a carbonate contract reference. The
battery-grade lithium carbonate spot price in China was about
CNY 85,300/t in early December 2026 (Trading Economics), versus
USD 132,771/t for IMF lithium metal in October 2026.

Output: data/*.csv, monthly, common window 2015-01 to 2026-10.
Run: python -m src.download_data  (from the repo root)
"""

import io
import urllib.request

import pandas as pd

IMF_BASE = "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS"
FRED_DXY = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS"

# indicator -> (commodity, unit, file)
IMF_SERIES = {
    "PLITH": ("lithium_metal", "USD per metric tonne", "lithium_metal_monthly.csv"),
    "PNICK": ("nickel", "USD per metric tonne", "nickel_lme_monthly.csv"),
    "PIORECR": ("iron_ore", "USD per dry metric tonne", "iron_ore_monthly.csv"),
    "POILBRE": ("brent_crude", "USD per barrel", "brent_monthly.csv"),
    "PCOPP": ("copper", "USD per metric tonne", "copper_monthly.csv"),
}

START = "2015-01"
END = "2026-10"


def fetch_imf(indicator):
    """Fetch one IMF PCPS monthly USD series as a (date, price) frame."""
    url = f"{IMF_BASE}/G001.{indicator}.USD.M"
    req = urllib.request.Request(
        url, headers={"Accept": "text/csv", "User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    df = pd.read_csv(io.StringIO(raw), usecols=["TIME_PERIOD", "OBS_VALUE"])
    df["date"] = pd.to_datetime(df["TIME_PERIOD"].str.replace("-M", "-"))
    df = df.rename(columns={"OBS_VALUE": "price"}).drop(columns=["TIME_PERIOD"])
    return df.sort_values("date").reset_index(drop=True)


def fetch_dxy():
    """FRED Broad Dollar Index, daily -> monthly mean.

    NOTE: fetched with curl, not urllib — urllib reads from
    fred.stlouisfed.org timed out repeatedly from this VM while curl
    to the same URL returns in ~1 s.
    """
    import subprocess

    raw = subprocess.run(
        ["curl", "-sL", "--max-time", "110", FRED_DXY],
        capture_output=True, text=True, timeout=120, check=True,
    ).stdout
    df = pd.read_csv(io.StringIO(raw))
    df.columns = ["date", "dxy"]
    df["date"] = pd.to_datetime(df["date"])
    df = df[df["dxy"] != "."].copy()
    df["dxy"] = df["dxy"].astype(float)
    monthly = df.set_index("date")["dxy"].resample("MS").mean().reset_index()
    return monthly


def main():
    import os

    os.makedirs("data", exist_ok=True)
    start = pd.Timestamp(START)
    end = pd.Timestamp(END)

    for indicator, (name, unit, fname) in IMF_SERIES.items():
        df = fetch_imf(indicator)
        full_range = (df["date"].min().date(), df["date"].max().date())
        df = df[(df["date"] >= start) & (df["date"] <= end)].copy()
        df["commodity"] = name
        df["unit"] = unit
        df = df[["date", "price", "commodity", "unit"]]
        df.to_csv(f"data/{fname}", index=False)
        print(f"{name:14s} {fname:28s} n={len(df)} "
              f"full range {full_range[0]}..{full_range[1]} "
              f"window {df['date'].min().date()}..{df['date'].max().date()}")

    dxy = fetch_dxy()
    dxy = dxy[(dxy["date"] >= start) & (dxy["date"] <= end)].copy()
    dxy.to_csv("data/dollar_index_monthly.csv", index=False)
    print(f"{'dollar_index':14s} {'dollar_index_monthly.csv':28s} n={len(dxy)} "
          f"{dxy['date'].min().date()}..{dxy['date'].max().date()}")

    # combined drivers file: brent + copper + dollar index, monthly
    brent = pd.read_csv("data/brent_monthly.csv", parse_dates=["date"])
    copper = pd.read_csv("data/copper_monthly.csv", parse_dates=["date"])
    drivers = brent[["date", "price"]].rename(columns={"price": "brent_usd_per_bbl"})
    drivers = drivers.merge(
        copper[["date", "price"]].rename(columns={"price": "copper_usd_per_t"}),
        on="date",
    )
    drivers = drivers.merge(dxy.rename(columns={"dxy": "dollar_index"}), on="date")
    drivers.to_csv("data/drivers_monthly.csv", index=False)
    print(f"drivers_monthly.csv n={len(drivers)}")


if __name__ == "__main__":
    main()
