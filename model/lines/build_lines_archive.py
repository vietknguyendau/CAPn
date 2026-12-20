"""
Archive of past closing lines with prices (DraftKings / ESPN BET via ESPN's game summaries) for sports whose
free datasets don't carry them. Runs on GitHub Actions, which can reach ESPN.

  python build_lines_archive.py nhl 2026 out.parquet      # NHL season ending in 2026 (2025-26)
  python build_lines_archive.py ncaaf 2025 out.parquet    # college football 2025 season
  python build_lines_archive.py ncaab 2026 out.parquet    # men's college basketball season ending in 2026

Lines are used only to grade predictions, never as model inputs.
"""
import concurrent.futures as cf
import io
import sys
import time

import pandas as pd
import requests

SPORT, SEASON, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
REL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
PATH = {"nhl": "hockey/nhl", "ncaaf": "football/college-football", "ncaab": "basketball/mens-college-basketball"}[SPORT]
SUMMARY = f"https://site.api.espn.com/apis/site/v2/sports/{PATH}/summary?event={{}}"
BOARD = f"https://site.api.espn.com/apis/site/v2/sports/{PATH}/scoreboard?dates={{}}&limit=300"


def get(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(1 + i)
    return None


def event_ids():
    if SPORT == "ncaab":
        s = pd.read_parquet(io.BytesIO(requests.get(f"{REL}/espn_mens_college_basketball_schedules/mbb_schedule_{SEASON}.parquet", timeout=120).content))
        s = s[(s.status_type_completed == True) & s.season_type.isin([2, 3])]  # noqa: E712
        return [str(x) for x in s.game_id]
    if SPORT == "ncaaf":
        s = pd.read_parquet(io.BytesIO(requests.get(f"{REL}/cfb_schedules/cfb_schedules_{SEASON}.parquet", timeout=120).content))
        s = s[(s.completed == True) & (s.fbs_game == True)]  # noqa: E712
        return [str(x) for x in s.game_id]
    s = pd.read_parquet(io.BytesIO(requests.get(f"{REL}/nhl_schedules/nhl_schedule_{SEASON}.parquet", timeout=120).content))
    s = s[s.game_type.astype(str).isin(["2", "R"])]
    dates = sorted({str(d)[:10].replace("-", "") for d in s.game_date})
    ids = []
    with cf.ThreadPoolExecutor(8) as ex:
        for j in ex.map(lambda d: get(BOARD.format(d)), dates):
            for e in (j or {}).get("events", []):
                if (e.get("status", {}).get("type", {}) or {}).get("completed"):
                    ids.append(str(e["id"]))
    return sorted(set(ids))


def line(eid):
    j = get(SUMMARY.format(eid))
    if not j:
        return None
    comp = ((j.get("header") or {}).get("competitions") or [{}])[0]
    teams = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    row = {"espn_id": eid, "date": comp.get("date"),
           "home": ((teams.get("home") or {}).get("team") or {}).get("displayName"),
           "away": ((teams.get("away") or {}).get("team") or {}).get("displayName"),
           "home_abbr": ((teams.get("home") or {}).get("team") or {}).get("abbreviation"),
           "away_abbr": ((teams.get("away") or {}).get("team") or {}).get("abbreviation"),
           "home_score": (teams.get("home") or {}).get("score"), "away_score": (teams.get("away") or {}).get("score"),
           "neutral": comp.get("neutralSite")}
    for p in sorted(j.get("pickcenter") or [], key=lambda x: (x.get("provider") or {}).get("priority", 99)):
        if p.get("spread") is None and p.get("overUnder") is None:
            continue
        h, a = p.get("homeTeamOdds") or {}, p.get("awayTeamOdds") or {}
        row.update({"provider": (p.get("provider") or {}).get("name"), "spread": p.get("spread"), "total": p.get("overUnder"),
                    "sp_h": h.get("spreadOdds"), "sp_a": a.get("spreadOdds"), "ov": p.get("overOdds"), "un": p.get("underOdds"),
                    "ml_h": h.get("moneyLine"), "ml_a": a.get("moneyLine")})
        break
    return row


ids = event_ids()
print(f"{SPORT} {SEASON}: {len(ids)} games", flush=True)
with cf.ThreadPoolExecutor(8) as ex:
    rows = [r for r in ex.map(line, ids) if r]
df = pd.DataFrame(rows)
for c in ["home_score", "away_score", "spread", "total", "sp_h", "sp_a", "ov", "un", "ml_h", "ml_a"]:
    if c in df:
        df[c] = pd.to_numeric(df[c], errors="coerce")
df.to_parquet(OUT, index=False)
print(f"saved {len(df)} games, {int(df.spread.notna().sum()) if 'spread' in df else 0} with lines")
