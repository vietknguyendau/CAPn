"""Probe (read-only): does ESPN's odds API expose player props for current and past games?"""
import json, sys, requests
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
def get(u):
    try:
        r = S.get(u, timeout=20); return r.status_code, (r.json() if r.ok else r.text[:200])
    except Exception as e: return None, str(e)[:200]
def probe(sport, league, dates):
    for d in dates:
        c, sb = get(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates={d}")
        evs = (sb or {}).get("events", []) if isinstance(sb, dict) else []
        print(f"\n== {league} {d}: {len(evs)} events")
        for ev in evs[:2]:
            eid = ev["id"]; base = f"https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{league}/events/{eid}/competitions/{eid}/odds"
            c, od = get(base); items = od.get("items", []) if isinstance(od, dict) else []
            print(" event", eid, ev.get("shortName"), "odds", c, "providers", [(i.get("provider", {}).get("id"), i.get("provider", {}).get("name")) for i in items])
            pids = {str(i.get("provider", {}).get("id")) for i in items} | {"58", "100", "200", "1002"}
            for pid in sorted(pids):
                c, pb = get(f"{base}/{pid}/propBets?limit=1000")
                if isinstance(pb, dict):
                    its = pb.get("items", []); print(f"   provider {pid} propBets: {c}, count {pb.get('count')}, items {len(its)}")
                    for it in its[:3]: print("    ", json.dumps(it)[:400])
                    types = {}
                    for it in its:
                        t = (it.get("type") or {}).get("name"); types[t] = types.get(t, 0) + 1
                    if types: print("     types:", dict(sorted(types.items(), key=lambda x: -x[1])[:25]))
                else: print(f"   provider {pid} propBets: {c} {str(pb)[:120]}")
probe("basketball", "nba", sys.argv[1].split(","))
probe("football", "nfl", sys.argv[2].split(","))
