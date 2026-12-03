"""Monthly refresh check for the commodity-price data (IMF PCPS + FRED).

What it does
------------
1. Queries the IMF Primary Commodity Price System (PCPS) SDMX API for
   each of the five price indicators and reports the latest month the
   IMF has published (no API key required).
2. Queries FRED for the Broad Dollar Index (DTWEXBGS) and reports the
   latest daily observation and the latest *complete* month.
3. Compares both against the window currently in ``data/`` and prints
   a verdict: UP TO DATE, or NEW DATA AVAILABLE with the months to add.

What it does NOT do: it never writes ``data/``. When new months are
available, run the real refresh (see ``docs/REFRESH.md``)::

    python -m src.download_data   # re-download data/*.csv
    python -m src.forecast        # refit models, rewrite outputs/*.csv

and then extend the window (``START``/``END`` in ``src/download_data.py``,
the train/test split in ``src/forecast.py``, the README and the notebook)
before re-executing the notebook.

IMPORTANT — lithium: IMF ``PLITH`` is lithium METAL, 99%, not lithium
carbonate. Keep that distinction everywhere; see ``data/SOURCES.md``.

Run from the repository root::

    python src/refresh_data.py

Exit code 0 = data is up to date; 3 = new months are available upstream.
Network errors exit non-zero with the error printed.
"""

import io
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.download_data import FRED_DXY, IMF_BASE, IMF_SERIES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# indicator -> data file in data/
FILES = {ind: fname for ind, (_name, _unit, fname) in IMF_SERIES.items()}


def latest_imf_month(indicator):
    """Latest TIME_PERIOD published for one IMF PCPS indicator."""
    url = f"{IMF_BASE}/G001.{indicator}.USD.M"
    req = urllib.request.Request(
        url, headers={"Accept": "text/csv", "User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    df = pd.read_csv(io.StringIO(raw), usecols=["TIME_PERIOD"])
    periods = pd.to_datetime(df["TIME_PERIOD"].str.replace("-M", "-"))
    version = raw.split("\n")[1].split(",")[0] if "\n" in raw else "?"
    return periods.max(), version


def latest_fred():
    """(latest daily observation, latest complete month) for DTWEXBGS.

    A month counts as complete only once daily values exist through its
    last weekday (Mon-Fri): FRED publishes with a lag, so a month that
    merely has *most* of its trading days is not yet final.
    """
    raw = subprocess.run(
        ["curl", "-sL", "--max-time", "110", FRED_DXY],
        capture_output=True, text=True, timeout=120, check=True,
    ).stdout
    df = pd.read_csv(io.StringIO(raw))
    df.columns = ["date", "dxy"]
    df["date"] = pd.to_datetime(df["date"])
    df = df[df["dxy"] != "."].copy()
    df["dxy"] = df["dxy"].astype(float)
    monthly = df.set_index("date")["dxy"].resample("MS").mean()
    last_daily = df["date"].max()
    # Last weekday of the month containing the latest daily observation.
    month_end = last_daily + pd.offsets.MonthEnd(0)
    last_weekday = month_end
    while last_weekday.weekday() >= 5:  # Sat/Sun -> step back
        last_weekday -= pd.Timedelta(days=1)
    if last_daily >= last_weekday:
        complete = last_daily.replace(day=1)
    else:
        complete = (last_daily.replace(day=1) - pd.DateOffset(months=1))
    return last_daily, complete, monthly


def latest_worldsteel():
    """Latest worldsteel monthly release available (China steel).

    Probes release pages for the months after the stored steel month
    up to the current month. worldsteel publishes with a ~3-week lag
    (the October release appeared 24 Nov 2026), so a missing page
    usually means "not published yet", not an error. Returns the
    latest month found, or None if the probe itself failed.
    """
    from src.download_data import WS_MONTHS  # noqa: E402

    stored = pd.read_csv(ROOT / "data" / "china_steel_monthly.csv",
                         parse_dates=["date"])
    last = stored["date"].max()
    probe = last + pd.DateOffset(months=1)
    now = pd.Timestamp.today().normalize()
    latest = None
    try:
        while probe <= now:
            url = ("https://worldsteel.org/media/press-releases/"
                   f"{probe.year}/{WS_MONTHS[probe.month - 1]}-{probe.year}-"
                   "crude-steel-production/")
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html = resp.read().decode("utf-8", "ignore")
            title = re.search(r"<title>([^<]*)</title>", html)
            if title and "crude steel production" in title.group(1).lower():
                latest = probe
            probe += pd.DateOffset(months=1)
    except Exception as exc:  # noqa: BLE001 - probe failure is a warning
        print(f"WARNING: worldsteel probe failed ({exc}); steel check "
              f"inconclusive.")
        return None
    return latest


def repo_window():
    """Latest month currently stored in data/*.csv (all files agree)."""
    latest = {}
    for indicator, fname in FILES.items():
        df = pd.read_csv(ROOT / "data" / fname, parse_dates=["date"])
        latest[indicator] = df["date"].max()
    dxy = pd.read_csv(ROOT / "data" / "dollar_index_monthly.csv",
                      parse_dates=["date"])
    latest["DTWEXBGS"] = dxy["date"].max()
    return latest


def main():
    stored = repo_window()
    stored_month = max(stored.values())
    print(f"in-repo window ends: {stored_month.strftime('%Y-%m')} "
          f"(all files agree: {len(set(stored.values())) == 1})")

    new_available = []
    imf_latest = {}
    for indicator in IMF_SERIES:
        latest, version = latest_imf_month(indicator)
        imf_latest[indicator] = latest
        flag = "" if latest <= stored[indicator] else "  <-- NEW"
        print(f"IMF {indicator:8s} latest published: "
              f"{latest.strftime('%Y-%m')}  ({version}){flag}")
        if latest > stored[indicator]:
            new_available.append((indicator, latest))

    fred_latest, fred_complete, _ = latest_fred()
    print(f"FRED DTWEXBGS latest daily: {fred_latest.date()}, "
          f"latest complete month: {fred_complete.strftime('%Y-%m')}")

    steel_stored = pd.read_csv(
        ROOT / "data" / "china_steel_monthly.csv",
        parse_dates=["date"])["date"].max()
    steel_latest = latest_worldsteel()
    if steel_latest is not None:
        flag = "" if steel_latest <= steel_stored else "  <-- NEW"
        print(f"worldsteel China steel latest release: "
              f"{steel_latest.strftime('%Y-%m')} "
              f"(stored through {steel_stored.strftime('%Y-%m')}){flag}")
        if steel_latest > steel_stored:
            print("NOTE: worldsteel has newer months than the repo; "
                  "re-running src/download_data.py extends the steel "
                  "series (the price window is still IMF-bound).")
    else:
        print(f"worldsteel China steel: no release newer than stored "
              f"({steel_stored.strftime('%Y-%m')}) found.")

    # The repo window is a *common* window: a new month is usable only
    # once every series has published it. A FRED month on its own (or
    # a single IMF indicator) cannot extend the window.
    usable = min(list(imf_latest.values()) + [fred_complete])
    if usable <= stored_month:
        print("\nVERDICT: UP TO DATE — no new *common* month published "
              "upstream.")
        return 0
    new_available = [(ind, imf_latest[ind]) for ind in IMF_SERIES
                     if imf_latest[ind] > stored[ind]]
    if fred_complete > stored["DTWEXBGS"]:
        new_available.append(("DTWEXBGS", fred_complete))
    print("\nVERDICT: NEW DATA AVAILABLE — "
          + ", ".join(f"{k} through {v.strftime('%Y-%m')}"
                      for k, v in new_available))
    print("Run the refresh in docs/REFRESH.md (extend the window, "
          "re-download, re-forecast, re-execute the notebook).")
    return 3


if __name__ == "__main__":
    sys.exit(main())
