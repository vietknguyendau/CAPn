"""
Soccer archive for CapNTheLines (runs on GitHub Actions, which can reach ESPN and football-data.co.uk).

  python build_archive.py espn eng.1 2019 2027 out_dir   results for seasons ending 2019..2027 (ESPN team ids,
                                                          the same across competitions); for eng.1 and
                                                          uefa.champions also ESPN's closing lines (3-way
                                                          moneyline, spread, total) from game summaries
  python build_archive.py fd E0 2019 2027 out_dir        football-data.co.uk results with closing odds
                                                          (Pinnacle, market average) for grading
Lines and odds are used only to grade predictions, never as model inputs.
"""
import concurrent.futures as cf
import datetime as dt
import io
import os
import sys
import time

import pandas as pd
import requests

MODE, LEAGUE, S0, S1, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
BOARD = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}&limit=200"
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/summary?event={}"
WITH_LINES = {"eng.1", "uefa.champions"}


def get(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(1 + i)
    return None


def espn_season(season):
    days = [dt.date(season - 1, 7, 1) + dt.timedelta(days=i) for i in range((dt.date(season, 6, 30) - dt.date(season - 1, 7, 1)).days + 1)]
    days = [d for d in days if d <= dt.date.today() + dt.timedelta(days=10)]
    rows = {}
    with cf.ThreadPoolExecutor(8) as ex:
        for j in ex.map(lambda d: get(BOARD.format(LEAGUE, d.strftime("%Y%m%d"))), days):
            for e in (j or {}).get("events", []):
                c = e["competitions"][0]
                t = {x.get("homeAway"): x for x in c.get("competitors", [])}
                h, a = t.get("home") or {}, t.get("away") or {}
                st = (c.get("status") or e.get("status") or {}).get("type", {})
                rows[e["id"]] = {"espn_id": e["id"], "league": LEAGUE, "season": season, "date": e.get("date"),
                                 "home_id": (h.get("team") or {}).get("id"), "away_id": (a.get("team") or {}).get("id"),
                                 "home": (h.get("team") or {}).get("displayName"), "away": (a.get("team") or {}).get("displayName"),
                                 "home_score": h.get("score"), "away_score": a.get("score"),
                                 "completed": bool(st.get("completed")), "state": st.get("name"),
                                 "neutral": bool(c.get("neutralSite"))}
    df = pd.DataFrame(rows.values())
    if len(df) and LEAGUE in WITH_LINES:
        done = df[df.completed].espn_id.tolist()
        with cf.ThreadPoolExecutor(8) as ex:
            lines = [x for x in ex.map(espn_line, done) if x]
        if lines:
            df = df.merge(pd.DataFrame(lines), on="espn_id", how="left")
    for c in ["home_score", "away_score", "ml_h", "ml_d", "ml_a", "spread", "total", "ov", "un", "sp_h", "sp_a"]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def espn_line(eid):
    j = get(SUMMARY.format(LEAGUE, eid))
    for p in sorted((j or {}).get("pickcenter") or [], key=lambda x: (x.get("provider") or {}).get("priority", 99)):
        h, a, d = p.get("homeTeamOdds") or {}, p.get("awayTeamOdds") or {}, p.get("drawOdds") or {}
        if h.get("moneyLine") is None and p.get("overUnder") is None:
            continue
        return {"espn_id": eid, "provider": (p.get("provider") or {}).get("name"), "ml_h": h.get("moneyLine"),
                "ml_d": d.get("moneyLine"), "ml_a": a.get("moneyLine"), "spread": p.get("spread"), "total": p.get("overUnder"),
                "sp_h": h.get("spreadOdds"), "sp_a": a.get("spreadOdds"), "ov": p.get("overOdds"), "un": p.get("underOdds")}
    return None


def fd(season):
    code = f"{str(season - 1)[2:]}{str(season)[2:]}"
    r = requests.get(f"https://www.football-data.co.uk/mmz4281/{code}/{LEAGUE}.csv", timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        return pd.DataFrame()
    df = pd.read_csv(io.StringIO(r.content.decode("latin-1")), on_bad_lines="skip")
    df = df.dropna(how="all", axis=1).dropna(subset=["HomeTeam"])
    df["season"] = season
    return df


os.makedirs(OUT, exist_ok=True)
for s in range(S0, S1 + 1):
    df = espn_season(s) if MODE == "espn" else fd(s)
    name = f"{'soccer_' + LEAGUE if MODE == 'espn' else 'fd_' + LEAGUE}_{s}.parquet"
    if len(df):
        df.astype({c: str for c in df.columns if df[c].dtype == object}).to_parquet(os.path.join(OUT, name), index=False)
    lines = int(df.ml_h.notna().sum()) if "ml_h" in df else (int(df["PSCH"].notna().sum()) if "PSCH" in df else 0)
    print(f"{MODE} {LEAGUE} {s}: {len(df)} matches, {int(df.completed.sum()) if 'completed' in df else len(df)} completed, {lines} with closing odds", flush=True)
