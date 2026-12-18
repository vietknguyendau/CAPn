"""Probe 2 (read-only): how far back do ESPN prop lines go, and what does one line hold?"""
import json, time, datetime as dt, requests
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
def get(u):
    for _ in range(3):
        try:
            r = S.get(u, timeout=20)
            return r.status_code, (r.json() if r.ok else None)
        except Exception: time.sleep(2)
    return None, None
SINGLE = {"Total Points", "Total Rebounds", "Total Assists", "Total 3-Point Field Goals", "Total Points, Rebounds, and Assists",
          "Total Receiving Yards (incl. overtime)", "Total Receptions (incl. overtime)", "Total Rushing Yards (incl. overtime)",
          "Total Passing Yards (incl. overtime)", "Total Rushing Attempts (incl. overtime)", "Total Passing Attempts (incl. overtime)"}
shown = False
def props(sport, league, eid):
    global shown
    base = f"https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{league}/events/{eid}/competitions/{eid}/odds"
    c, od = get(base); pids = [str(i["provider"]["id"]) for i in (od or {}).get("items", [])]
    for pid in pids:
        items, page = [], 1
        while True:
            c, pb = get(f"{base}/{pid}/propBets?limit=1000&page={page}")
            if not pb: break
            items += pb.get("items", [])
            if page >= pb.get("pageCount", 1): break
            page += 1
        if items:
            if not shown:
                for it in items:
                    if (it.get("type") or {}).get("name") in SINGLE:
                        print("SAMPLE LINE:", json.dumps(it)[:1500]); shown = True; break
            types = {}
            for it in items:
                t = (it.get("type") or {}).get("name")
                if t in SINGLE: types[t] = types.get(t, 0) + 1
            return pid, len(items), types
    return None, 0, {}
def nba(dates):
    for d in dates:
        c, sb = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d}")
        evs = (sb or {}).get("events", [])
        hit, tot, singles = 0, 0, {}
        for ev in evs:
            pid, n, types = props("basketball", "nba", ev["id"]); tot += 1
            if n: hit += 1
            for k, v in types.items(): singles[k] = singles.get(k, 0) + v
        print(f"NBA {d}: {hit}/{tot} games with props; single-stat lines {singles}", flush=True)
def nfl(season, weeks):
    for w in weeks:
        c, sb = get(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates={season}&seasontype=2&week={w}")
        evs = (sb or {}).get("events", [])[:4]
        hit, singles = 0, {}
        for ev in evs:
            pid, n, types = props("football", "nfl", ev["id"])
            if n: hit += 1
            for k, v in types.items(): singles[k] = singles.get(k, 0) + v
        print(f"NFL {season} wk{w}: {hit}/{len(evs)} sampled games with props; {singles}", flush=True)
cur = [ (dt.date(2026,10,21) + dt.timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 58, 6)]
nba(cur + ["20260415","20260301","20260201","20260105","20251201","20251105","20251022",
           "20250410","20250301","20250201","20250115","20241201","20241105","20240301","20240115","20231201"])
nfl(2026, [1,4,8,12,14,15]); nfl(2025, [1,8,15]); nfl(2024, [1,8,15]); nfl(2023, [8])
