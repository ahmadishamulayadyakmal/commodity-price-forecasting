"""Download the price and driver series used in this project.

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
- World Steel Association (worldsteel) monthly crude-steel production
  press releases, https://worldsteel.org/media/press-releases/ :
  China and world crude-steel production for each month — China from
  Table 2 ("Top 10 steel-producing countries", month column),
  cross-checked against the release prose; world from the prose
  sentence. The current worldsteel site serves releases back to
  January 2022 only; older releases live as PDFs under changing
  URLs, so the steel series starts Jan 2022 (58 months to Oct 2026).
- USGS Mineral Commodity Summaries (MCS), nickel chapter:
  Indonesia mined-nickel production (nickel content), ANNUAL only —
  no monthly series exists in the open. Values are transcribed from
  the MCS PDFs (one value per year, taken from the most recent
  edition that reports it as a completed year; see INDONESIA_NICKEL
  below and data/SOURCES.md). pubs.usgs.gov blocks automated
  downloads from this VM, so the script carries the transcribed
  table instead of fetching the PDFs; the PDFs remain the source of
  record and are linked in data/SOURCES.md.

NOT added, and why (see data/SOURCES.md for detail):
- LME nickel warehouse stocks: the LME publishes daily warehouse
  stock reports as Excel files behind bot protection (403 from this
  VM, no public API or bulk CSV); no open monthly series was found.
- Monthly Indonesia nickel output: BPS/USGS publish it annually
  only; the monthly figure sits behind CEIC/SMM paywalls.

IMPORTANT — what PLITH is: the IMF's lithium series is lithium METAL,
99% battery grade, assessed by Shanghai Metals Market (SMM). It is NOT
lithium carbonate. Lithium metal trades at a large multiple of the
carbonate price, so this series is used here for direction, volatility
and co-movement only — never as a carbonate contract reference. The
battery-grade lithium carbonate spot price in China was about
CNY 85,300/t in early December 2026 (Trading Economics), versus
USD 132,771/t for IMF lithium metal in October 2026.

Output: data/*.csv. Price window 2015-01 to 2026-10; steel window
2022-01 to 2026-10; Indonesia nickel annual 2019-2025.
Run: python -m src.download_data  (from the repo root)
"""

import io
import os
import re
import time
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

# --- worldsteel monthly crude steel -------------------------------------
# Release URL pattern: https://worldsteel.org/media/press-releases/
#   <year>/<month>-<year>-crude-steel-production/
# Current site serves Jan 2022 onward; Dec releases carry a longer
# title ("... and <year> global crude steel production totals") but
# the same prose sentence with the month's value.
WS_MONTHS = ["january", "february", "march", "april", "may", "june",
             "july", "august", "september", "october", "november",
             "december"]
WS_START = (2022, 1)
WS_END = (2026, 10)
# Published worldsteel annual China totals (Mt), for validation of the
# parsed monthly sums. 2022/2023: worldsteel December releases;
# 2024: 1005.1 and 2025: 960.8 per World Steel in Figures 2026.
WS_ANNUAL_CHINA_MT = {2022: 1013.0, 2023: 1019.1, 2024: 1005.1, 2025: 960.8}

# --- USGS Indonesia mined nickel, annual ---------------------------------
# (year, production metric tons Ni content, estimated?, MCS edition
# that is the source of record for the value). Each value is taken from
# the most recent MCS edition reporting that year as a completed year;
# USGS revises earlier estimates, e.g. 2024 was 2,200,000e in MCS 2025
# and 2,310,000 in MCS 2026. 2019-2025 only: pre-2021 MCS nickel PDFs
# are not served at the current pubs.usgs.gov chapter path, and no
# other open source gives a consistent mine-production (Ni content)
# series back to 2015, so the series starts in 2019 rather than
# carrying an unsourced backfill.
INDONESIA_NICKEL = [
    (2019, 853000, False, "MCS 2021"),
    (2020, 771000, False, "MCS 2022"),
    (2021, 1040000, False, "MCS 2023"),
    (2022, 1580000, False, "MCS 2024"),
    (2023, 2030000, False, "MCS 2025"),
    (2024, 2310000, False, "MCS 2026"),
    (2025, 2600000, True, "MCS 2026"),
]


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


def fetch_worldsteel():
    """Monthly China + world crude-steel production from worldsteel.

    China: the month column of Table 2 ("Top 10 steel-producing
    countries") on each monthly release, cross-checked against the
    prose sentence ("China produced X Mt in <Month> <Year>") where
    the prose uses that wording. World: the prose sentence ("World
    crude steel production for the N countries ... was Y Mt in ...").
    Returns a DataFrame (date, china_crude_steel_mt,
    world_crude_steel_mt). Raises if any month in the window cannot
    be parsed — a partial series must never be written silently.

    Vintage note: these are the as-published monthly values. Later
    revisions lift the annual totals slightly: the parsed monthly
    sums run 0.3-1.4% below the revised annual China totals, which
    is expected and is the correct vintage for a backtest (using the
    revised annuals would leak later information into earlier months).
    """
    rows = []
    for year in range(WS_START[0], WS_END[0] + 1):
        for m, mon in enumerate(WS_MONTHS, 1):
            if (year, m) < WS_START or (year, m) > WS_END:
                continue
            url = ("https://worldsteel.org/media/press-releases/"
                   f"{year}/{mon}-{year}-crude-steel-production/")
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html = resp.read().decode("utf-8", "ignore")
            title = re.search(r"<title>([^<]*)</title>", html)
            if not title or "crude steel production" not in title.group(1).lower():
                raise RuntimeError(
                    f"worldsteel {year}-{m:02d}: unexpected page title "
                    f"({title.group(1) if title else 'none'}) at {url}")
            flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", html))
            flat = re.sub(r"\|+", "|", flat)
            table2 = re.search(
                r"Table 2\. Top 10 steel-producing countries.*?China"
                r"(?: \(e\))?\|([\d.]+)\|", flat)
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
            mc_prose = re.search(
                r"China(?: is estimated to have)? produced ([\d.]+) Mt in "
                + mon.capitalize() + r" " + str(year), text)
            mw = re.search(
                r"World crude steel production for the \d+ countries"
                r"[^.]{0,200}?was ([\d.]+) million tonnes \(Mt\) in "
                + mon.capitalize() + r" " + str(year), text)
            if not table2 and not mc_prose:
                raise RuntimeError(
                    f"worldsteel {year}-{m:02d}: could not parse the China "
                    f"value at {url}")
            if not mw:
                raise RuntimeError(
                    f"worldsteel {year}-{m:02d}: could not parse the world "
                    f"value at {url}")
            china = float(table2.group(1)) if table2 else float(
                mc_prose.group(1))
            if table2 and mc_prose and abs(
                    china - float(mc_prose.group(1))) > 0.15:
                print(f"NOTE worldsteel {year}-{m:02d}: Table 2 {china} Mt "
                      f"vs prose {mc_prose.group(1)} Mt — using Table 2")
            rows.append({"date": pd.Timestamp(year, m, 1),
                         "china_crude_steel_mt": china,
                         "world_crude_steel_mt": float(mw.group(1))})
            time.sleep(0.3)
    df = pd.DataFrame(rows)
    # Validation: parsed monthly sums vs published annual China totals.
    for year, annual in WS_ANNUAL_CHINA_MT.items():
        total = df[pd.to_datetime(df["date"]).dt.year == year][
            "china_crude_steel_mt"].sum()
        if abs(total - annual) / annual > 0.015:
            raise RuntimeError(
                f"worldsteel validation failed for {year}: parsed monthly "
                f"sum {total:.1f} Mt vs published annual {annual:.1f} Mt")
        print(f"worldsteel {year}: parsed monthly sum {total:.1f} Mt vs "
              f"published annual {annual:.1f} Mt — OK")
    return df


def write_indonesia_nickel():
    """Write the transcribed USGS annual Indonesia series (see header)."""
    df = pd.DataFrame(
        INDONESIA_NICKEL,
        columns=["year", "production_t", "estimated", "source_edition"])
    df.to_csv("data/indonesia_nickel_annual.csv", index=False)
    print(f"indonesia_nickel_annual.csv n={len(df)} "
          f"{df['year'].min()}..{df['year'].max()} (transcribed from USGS "
          f"MCS nickel chapters; 2025 estimated)")
    return df


def main():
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

    # worldsteel monthly crude steel (Jan 2022 - Oct 2026). On a fetch
    # failure keep the committed file and warn, so a transient
    # worldsteel outage does not destroy the series or block the
    # IMF/FRED refresh; a missing file with no fallback is an error.
    try:
        steel = fetch_worldsteel()
        steel.to_csv("data/china_steel_monthly.csv", index=False)
        print(f"china_steel_monthly.csv n={len(steel)} "
              f"{steel['date'].min().date()}..{steel['date'].max().date()}")
    except Exception as exc:  # noqa: BLE001 - keep committed file, warn loudly
        if os.path.exists("data/china_steel_monthly.csv"):
            print(f"WARNING: worldsteel fetch failed ({exc}); kept the "
                  f"committed data/china_steel_monthly.csv unchanged.")
            steel = pd.read_csv("data/china_steel_monthly.csv",
                                parse_dates=["date"])
        else:
            raise

    write_indonesia_nickel()

    # combined drivers file: brent + copper + dollar index + steel, monthly
    brent = pd.read_csv("data/brent_monthly.csv", parse_dates=["date"])
    copper = pd.read_csv("data/copper_monthly.csv", parse_dates=["date"])
    drivers = brent[["date", "price"]].rename(columns={"price": "brent_usd_per_bbl"})
    drivers = drivers.merge(
        copper[["date", "price"]].rename(columns={"price": "copper_usd_per_t"}),
        on="date",
    )
    drivers = drivers.merge(dxy.rename(columns={"dxy": "dollar_index"}), on="date")
    drivers = drivers.merge(steel, on="date", how="left")
    drivers.to_csv("data/drivers_monthly.csv", index=False)
    print(f"drivers_monthly.csv n={len(drivers)} "
          f"(steel columns populated from Jan 2022)")


if __name__ == "__main__":
    main()
