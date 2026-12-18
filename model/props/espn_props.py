"""
Free player-prop lines from ESPN's odds API (DraftKings now, ESPN BET before Dec 2025).

Each line carries its opening and latest price and number, so past games give an open and a close
for one book. Writes one Parquet file per sport and season, as raw as possible (no matching or
cleaning here): model/props/data/{sport}_props_{season}.parquet

Usage:  python model/props/espn_props.py nba 2025        (ESPN season = the year the season ends)
        python model/props/espn_props.py nfl 2024
        python model/props/espn_props.py nba 2027 --since 2026-12-10   (refresh recent games only)
Read-only against ESPN; nothing is posted anywhere.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

SITE = "https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard"
CORE = "https://sports.core.api.espn.com/v2/sports/{path}/events/{eid}/competitions/{eid}/odds"
PATHS = {"nba": ("basketball/nba", "basketball/leagues/nba"), "nfl": ("football/nfl", "football/leagues/nfl")}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (CapNTheLines research)"


def get(url: str):
    for i in range(4):
        try:
            r = S.get(url, timeout=25)
            if r.status_code == 404:
                return None
            if r.ok:
                return r.json()
        except Exception:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def events(sport: str, season: int, since: dt.date | None):
    """Every game in the season: id, date (UTC), home/away abbreviations, completed flag."""
    site = PATHS[sport][0]
    out = []
    if sport == "nba":
        start, end = dt.date(season - 1, 10, 1), dt.date(season, 6, 30)
        if since:
            start = max(start, since)
        end = min(end, dt.date.today() + dt.timedelta(days=2))
        days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
        with ThreadPoolExecutor(4) as pool:
            for sb in pool.map(lambda d: get(f"{SITE.format(path=site)}?dates={d:%Y%m%d}") or {}, days):
                out += sb.get("events", [])
    else:
        for st, weeks in ((2, range(1, 19)), (3, range(1, 6))):
            for w in weeks:
                sb = get(f"{SITE.format(path=site)}?dates={season}&seasontype={st}&week={w}") or {}
                out += sb.get("events", [])
    rows = {}
    for ev in out:
        comp = ev["competitions"][0]
        teams = {c.get("homeAway"): (c.get("team") or {}).get("abbreviation") for c in comp.get("competitors", [])}
        day = ev["date"][:10]
        if since and dt.date.fromisoformat(day) < since:
            continue
        rows[ev["id"]] = {"event_id": ev["id"], "date": ev["date"], "home": teams.get("home"), "away": teams.get("away"),
                          "completed": comp.get("status", {}).get("type", {}).get("completed", False)}
    return list(rows.values())


def _id(ref: dict | None, kind: str):
    m = re.search(rf"/{kind}/(\d+)", (ref or {}).get("$ref", ""))
    return int(m.group(1)) if m else None


def props_for(sport: str, ev: dict):
    core = CORE.format(path=PATHS[sport][1], eid=ev["event_id"])
    od = get(core) or {}
    rows = []
    for item in od.get("items", []):
        pid = str(item.get("provider", {}).get("id"))
        pname = item.get("provider", {}).get("name")
        page, n = 1, 0
        while True:
            pb = get(f"{core}/{pid}/propBets?limit=1000&page={page}")
            if not pb:
                break
            for it in pb.get("items", []):
                o = it.get("odds") or {}
                am, tot = o.get("american") or {}, o.get("total") or {}
                known = {"competition", "athlete", "team", "provider", "type", "odds", "lastUpdated", "current", "open"}
                extra = {k: v for k, v in it.items() if k not in known}
                rows.append({
                    **ev, "provider_id": int(pid) if pid.isdigit() else None, "provider": pname, "seq": n,
                    "athlete_id": _id(it.get("athlete"), "athletes"), "team_id": _id(it.get("team"), "teams"),
                    "type_id": (it.get("type") or {}).get("id"), "type": (it.get("type") or {}).get("name"),
                    "price": am.get("value"), "price_open": am.get("open"),
                    "total": tot.get("value"), "total_open": tot.get("open"),
                    "target": ((it.get("current") or {}).get("target") or {}).get("value"),
                    "target_open": ((it.get("open") or {}).get("target") or {}).get("value"),
                    "last_updated": it.get("lastUpdated"),
                    "extra": json.dumps(extra) if extra else None,
                    # raw blocks, kept whole: their layout differs by book, sport and season
                    "odds_raw": json.dumps(o) if o else None,
                    "current_raw": json.dumps(it.get("current")) if it.get("current") else None,
                    "open_raw": json.dumps(it.get("open")) if it.get("open") else None,
                })
                n += 1
            if page >= pb.get("pageCount", 1):
                break
            page += 1
        if rows:   # first provider that has props is enough (ESPN lists one book per era)
            break
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sport", choices=["nba", "nfl"])
    ap.add_argument("season", type=int)
    ap.add_argument("--since", type=dt.date.fromisoformat, default=None)
    a = ap.parse_args()
    evs = events(a.sport, a.season, a.since)
    print(f"{a.sport} {a.season}: {len(evs)} games", flush=True)
    with ThreadPoolExecutor(4) as pool:
        chunks = list(pool.map(lambda e: props_for(a.sport, e), evs))
    rows = [r for c in chunks for r in c]
    df = pd.DataFrame(rows)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{a.sport}_props_{a.season}.parquet")
    if a.since and os.path.exists(path) and len(df):
        old = pd.read_parquet(path)
        df = pd.concat([old[~old.event_id.isin(df.event_id)], df], ignore_index=True)
    if len(df):
        df.to_parquet(path, index=False)
    with_props = df.event_id.nunique() if len(df) else 0
    print(f"{a.sport} {a.season}: {len(df):,} lines from {with_props} of {len(evs)} games -> {path}")
    if len(df):
        print(df.groupby("type").size().sort_values(ascending=False).head(15).to_string())


if __name__ == "__main__":
    main()
