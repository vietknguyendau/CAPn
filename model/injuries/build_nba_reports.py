"""
Builds an archive of the NBA's official pre-game injury reports for one season (runs on GitHub Actions,
which can reach the league's servers). For every date with games it reads the 11 AM, 1 PM and 5 PM ET
reports. The backtest then uses, for each game, only the latest report published before prediction time,
so history never sees who actually sat out.

Usage: python build_nba_reports.py <season end year, e.g. 2026> <out.parquet>
Needs: pip install nbainjuries pandas pyarrow requests, and Java (for the PDF table reader).
"""
import io
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from nbainjuries import injury

SEASON, OUT = int(sys.argv[1]), sys.argv[2]
ET = ZoneInfo("America/New_York")
SCHED = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
         "espn_nba_schedules/nba_schedule_{}.parquet")
TIMES = [(11, 0), (13, 0), (17, 0)]

s = pd.read_parquet(io.BytesIO(requests.get(SCHED.format(SEASON), timeout=120).content))
s = s[s.season_type == 2]
tips = pd.to_datetime(s.date, utc=True).dt.tz_convert(ET)
dates = sorted({t.date() for t in tips if t.to_pydatetime() < datetime.now(ET) + timedelta(days=1)})
print(f"{SEASON}: {len(dates)} game dates", flush=True)

frames, missing = [], []
for d in dates:
    for h, m in TIMES:
        ts = datetime(d.year, d.month, d.day, h, m)
        df = None
        for attempt in range(2):
            try:
                df = injury.get_reportdata(ts, return_df=True)
                break
            except Exception as e:  # report not posted at that time, or a parse failure
                err = f"{type(e).__name__}: {str(e)[:120]}"
                time.sleep(1)
        if df is None or not len(df):
            missing.append({"report_et": ts.isoformat(), "error": err if df is None else "empty"})
            continue
        df = df.copy()
        df["report_et"] = ts.isoformat()
        frames.append(df)
    print(d, sum(len(f) for f in frames), "rows so far", flush=True)

out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
out = out.astype(str)
out.to_parquet(OUT, index=False)
pd.DataFrame(missing).to_csv(OUT.replace(".parquet", "_missing.csv"), index=False)
print(f"done: {len(out)} rows, {len(missing)} reports missing or unreadable")
