# Refreshing the data — monthly check

Check once a month (first week of the month, after the IMF publishes the
previous month — the IMF Primary Commodity Price System typically posts a
new month in the first days of the following month, and the dataset
version bumps with it).

## 1. Check what is new

```bash
python src/refresh_data.py
```

It queries the IMF PCPS API for all five price indicators and FRED for
the dollar index, and compares the latest published month with the window
in `data/`. It also probes worldsteel for a monthly crude-steel release
newer than the stored one (worldsteel publishes with a ~3-week lag).
Exit code 0 means up to date; exit code 3 means new months
are available upstream.

- **2026-12-03 check:** IMF PCPS still ends at **October 2026** for all
  five indicators (dataset version 9.0.0, updated 2026-11-10); no
  November 2026 values have been published yet. FRED has daily dollar
  index values through 27 November 2026, but a November monthly average
  cannot be joined to a window whose IMF leg ends in October, so the
  window stays **January 2015 – October 2026**. No values were revised:
  re-downloading on 2026-12-03 reproduced every `data/*.csv` byte for
  byte, and re-running the forecast reproduced every `outputs/*.csv`
  byte for byte. The same day the repo was upgraded (expanding-window
  backtest, intervals, ensemble, worldsteel steel + USGS Indonesia
  nickel drivers); the upgrade changed no price values, and the
  refresh check above was re-run after the upgrade with the same
  verdict (UP TO DATE, exit 0).

## 2. When a new month is available

1. In `src/download_data.py`, extend `END` to the new last month
   (e.g. `"2026-11"`).
2. Re-download and re-forecast:

   ```bash
   python -m src.download_data
   python -m src.forecast
   ```

   `download_data` also re-fetches worldsteel (58+ monthly releases,
   ~2 minutes) and rewrites the transcribed USGS Indonesia annual file
   from its table in the script — no network fetch for Indonesia.
   If worldsteel is unreachable, it keeps the committed steel file
   and warns loudly instead of failing; re-run it when worldsteel
   is back rather than hand-editing the steel CSV.

3. Decide the test window in `src/forecast.py` (`WINDOWS`: train ends
   and test starts). The honest default is to extend the held-out test
   by the new months and re-run — do **not** silently fold new months
   into training without saying so, and do not report a 12-month test
   on a 13-month window. A new month also extends the worldsteel
   window automatically (the downloader fetches through `WS_END` —
   extend that too) and may add a fifth backtest window.
4. Update the README (data window, last-price table, results tables,
   volatility table), `data/SOURCES.md` (access date, dataset version,
   revision log), and the notebook header, then re-execute the notebook
   and re-run the app smoke test (`streamlit run app/app.py`).
5. Commit with a message naming the new month and the dataset version.

## 3. What never changes without a source

- **Lithium is lithium metal, 99% (`PLITH`), not lithium carbonate.**
  Keep that label prominent in the README, `data/SOURCES.md`, the
  notebook and the app. Never substitute a carbonate series.
- No invented values: if the IMF has not published a month, the window
  ends at the last published month. No 2026 full-year figure exists
  until December 2026 is published (January 2027).
- If the IMF revises a past value, log it in `data/SOURCES.md`
  (revision log) and let the re-downloaded file carry the revised
  value — never hand-edit a price.
