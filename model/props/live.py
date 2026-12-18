"""
Live NBA player props (paper tracking only; never places bets).

Each run (GitHub Actions, after each official injury report):
  1. Pulls today's DraftKings player props from ESPN's free odds API (points, rebounds, assists,
     threes, PRA): current and opening price and number.
  2. Adds tonight's games to the box-score history and builds the same pre-game inputs as the
     backtest (Phases 2-3), using the newest official injury report.
  3. Trains the minutes and per-minute rate models on all past games, projects tonight, runs the
     seeded simulation (1,000 draws) and blends with the book as frozen in model/config/props_nba.json.
  4. Labels: "lean" when the blended edge is >= 2% (Yellow, NOT VALIDATED: no stat beat the closing
     line in Phase 4), otherwise "gray". Nothing is Green until a stat is validated.
  5. Uploads the slate to /api/props; new leans are appended to the paper ledger (first sighting,
     at that moment's price) and earlier leans are graded from ESPN box scores, with closing line value.

Usage: NBA_DATA_DIR=<cache> BOARD_URL=... MODEL_SECRET=... [VERCEL_BYPASS=...] python model/props/live.py
Without BOARD_URL/MODEL_SECRET it writes props_live.json and uploads nothing.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn_props as ep  # noqa: E402
import minutes as mm  # noqa: E402
import projections as pj  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = dt.datetime.now(dt.timezone.utc)
TODAY_ET = NOW.astimezone(ET).date()
SEASON = TODAY_ET.year + (TODAY_ET.month >= 8)
CFG = json.load(open(os.path.join(os.path.dirname(HERE), "config", "props_nba.json")))
DATA_DIR = os.environ.get("NBA_DATA_DIR") or "."
BOARD_URL = os.environ.get("BOARD_URL", "").rstrip("/")
SECRET = os.environ.get("MODEL_SECRET", "").strip()
DK = {"DraftKings", "Draft Kings"}
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"
POS_NAME = {"G": "guards", "F": "forwards", "C": "centers"}

mm.SEASONS = list(range(SEASON - 4, SEASON + 1))   # four past seasons + this one


def headers(secret=True):
    h = {}
    if secret and SECRET:
        h["Authorization"] = f"Bearer {SECRET}"
    if os.environ.get("VERCEL_BYPASS", "").strip():
        h["x-vercel-protection-bypass"] = os.environ["VERCEL_BYPASS"].strip()
    return h


def implied(x):
    return mt_implied(x)


def mt_implied(x):
    x = pd.to_numeric(pd.Series(x).astype(str).str.upper().replace({"EVEN": "+100"}).str.replace("+", "", regex=False),
                      errors="coerce").to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(x > 0, 100 / (x + 100), np.where(x < 0, -x / (-x + 100), np.nan))


def decimal(x):
    x = pd.to_numeric(pd.Series(x).astype(str).str.upper().replace({"EVEN": "+100"}).str.replace("+", "", regex=False),
                      errors="coerce").to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(x > 0, 1 + x / 100, np.where(x < 0, 1 + 100 / -x, np.nan))


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


# ---------- 1. today's lines ----------
def pair_lines(raw):
    """DraftKings rows list the over first; pair the two rows of each line, keep the main line (closest to even)."""
    d = raw[raw.type.isin(pj.PROP_TYPES) & raw.price.notna() & raw.athlete_id.notna() & raw.provider.isin(DK)].copy()
    key = ["event_id", "athlete_id", "type", "target"]
    d = d[d.groupby(key).seq.transform("size") == 2].sort_values("seq")
    o, u = d.groupby(key).head(1), d.groupby(key).tail(1)
    m = o.merge(u[key + ["price", "price_open"]], on=key, suffixes=("", "_u"))
    po, pu = mt_implied(m.price), mt_implied(m.price_u)
    m["p_book"] = po / (po + pu)
    qo, qu = mt_implied(m.price_open), mt_implied(m.price_open_u)
    m["p_book_open"] = np.where(m.target_open == m.target, qo / (qo + qu), np.nan)
    m = m[np.isfinite(m.p_book)]
    m = m.assign(dist=(m.p_book - 0.5).abs()).sort_values("dist").drop_duplicates(["event_id", "athlete_id", "type"])
    m["stat"] = m.type.map(pj.PROP_TYPES)
    m["game_id"], m["athlete_id"] = m.event_id.astype(int), m.athlete_id.astype(int)
    return m.rename(columns={"target": "line", "target_open": "line_open"})


def todays_lines():
    evs = ep.events("nba", SEASON, TODAY_ET - dt.timedelta(days=0))
    upcoming = [e for e in evs if not e["completed"]
                and NOW - dt.timedelta(minutes=5) < pd.Timestamp(e["date"]).to_pydatetime() < NOW + dt.timedelta(hours=36)]
    with ThreadPoolExecutor(4) as pool:
        rows = [r for c in pool.map(lambda e: ep.props_for("nba", e), upcoming) for r in c]
    if not rows:
        return upcoming, pd.DataFrame()
    return upcoming, pair_lines(pd.DataFrame(rows))


# ---------- 2. injury reports ----------
def refresh_reports():
    """Adds today's official reports (11 AM, 1 PM, 5 PM ET, as published so far) to this season's file."""
    path = os.path.join(DATA_DIR, f"nba_injury_reports_{SEASON}.parquet")
    try:
        from nbainjuries import injury
    except Exception:
        print("nbainjuries not installed: using the published reports file")
        return None
    old = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame()
    frames, latest = [old], None
    for h, mnt in ((11, 0), (13, 0), (17, 0)):
        ts = dt.datetime(TODAY_ET.year, TODAY_ET.month, TODAY_ET.day, h, mnt)
        if ts.replace(tzinfo=ET) > NOW.astimezone(ET):
            continue
        if len(old) and (old.report_et == ts.isoformat()).any():
            latest = ts.isoformat()
            continue
        try:
            df = injury.get_reportdata(ts, return_df=True)
            if df is not None and len(df):
                df = df.copy()
                df["report_et"] = ts.isoformat()
                frames.append(df.astype(str))
                latest = ts.isoformat()
        except Exception as e:
            print("report", ts, "not available:", str(e)[:100])
    out = pd.concat(frames, ignore_index=True).astype(str) if len(frames) > 1 or len(old) else old
    if len(out):
        out.to_parquet(path, index=False)
    return latest


# ---------- 3. features for tonight ----------
def add_tonight(b, lines, games):
    last = b[b.played].sort_values("date").groupby("athlete_id").tail(1).set_index("athlete_id")
    abbr = b.sort_values("date").groupby("team_abbreviation").team_id.last().to_dict()
    gi = {int(g["event_id"]): g for g in games}
    rows, skipped = [], []
    for (gid, aid), _ in lines.groupby(["game_id", "athlete_id"]):
        g = gi.get(int(gid))
        if g is None or aid not in last.index:
            skipped.append(int(aid))
            continue
        r = last.loc[aid].copy()
        side = "home" if r.team_abbreviation == g["home"] else "away" if r.team_abbreviation == g["away"] else None
        if side is None:      # changed teams since his last game: skip rather than guess
            skipped.append(int(aid))
            continue
        opp = g["away"] if side == "home" else g["home"]
        tip_et = pd.Timestamp(g["date"]).tz_convert(ET)
        r["game_id"], r["athlete_id"], r["season"], r["season_type"] = int(gid), int(aid), SEASON, 2
        r["game_date"], r["date"] = tip_et.strftime("%Y-%m-%d"), pd.Timestamp(tip_et.date())
        r["home_away"], r["opponent_team_id"], r["opponent_team_abbreviation"] = side, abbr.get(opp), opp
        r["MIN"], r["minutes"], r["played"], r["GS"], r["starter"], r["did_not_play"] = 0.0, 0.0, True, 0, False, False
        for c in list(pj.STATS.values()) + list(pj.RAW.values()) + ["team_score", "opponent_team_score"]:
            r[c] = 0.0 if c in list(pj.STATS.values()) + list(pj.RAW.values()) else np.nan
        r["LIVE"] = 1
        rows.append(r)
    live = pd.DataFrame(rows).reset_index(drop=True)
    b = b.assign(LIVE=0)
    return pd.concat([b, live], ignore_index=True), skipped


def project(b):
    p = mm.build(b)
    p["game_id"], p["athlete_id"] = p.game_id.astype(int), p.athlete_id.astype(int)
    p, rate_feats = pj.rates(p)
    p, ctx_feats = pj.context(p)
    hist, live = p[p.LIVE != 1], p[p.LIVE == 1].copy()
    mfeats = [f for g in mm.GROUPS.values() for f in g]
    live["pred_min"] = mm.fit(hist[hist.MIN_EW7.notna()], mfeats).predict(live[mfeats])
    rfeats = rate_feats + ctx_feats + pj.GROUP_EXTRA["vacated"]
    for k in pj.STATS:
        live[f"rate_{k}"] = pj.fit_rate(hist, rfeats, k).predict(live[rfeats])
    live["league_pace"] = float(hist[hist.season == hist.season.max()].PACE_TEAM.mean())
    return live


# ---------- 4. simulate, blend, explain ----------
def simulate(live):
    resid = {int(b): np.array(q, dtype=np.float32) for b, q in CFG["minutes_error_quantiles"].items()}
    disp = {k: tuple(v) for k, v in CFG["dispersion"].items()}
    seed = int(TODAY_ET.strftime("%Y%m%d"))
    return pj.simulate(live.reset_index(drop=True), disp, resid, n=CFG["sims"], seed=seed)


def dist(d):
    lo, hi = np.percentile(d, [1, 99])
    lo, hi = int(np.floor(lo)), int(np.ceil(hi))
    w = 1 if hi - lo <= 30 else 2
    edges = np.arange(lo, hi + w + 1, w)
    c, _ = np.histogram(d, bins=edges)
    return {"start": lo, "width": w, "p": [round(float(x) / len(d), 4) for x in c]}


def evidence(r, k, side, line, line_open, p_book, p_book_open):
    sup, opp = [], []
    good = (lambda up: (up and side == "over") or (not up and side == "under"))
    name = CFG["stats"][k]["name"]
    s = CFG["stats"][k]
    held = s["held_out"]
    rng = held.get("roi_90pct") or [None, None]
    if held.get("roi") is not None:
        opp.append(f"{name.capitalize()} props are not validated: held-out paper ROI {held['roi']:+.1%} "
                   f"({rng[0]:+.1%} to {rng[1]:+.1%}, {held['bets']} bets)" + (", best candidate so far" if s.get("candidate") else ""))
    (sup if good(r["mean"] > line) else opp).append(f"Projection {r['mean']:.1f} vs line {line:g}")
    if line_open is not None and line_open != line:
        (sup if good(line > line_open) else opp).append(f"Line moved {line_open:g} to {line:g} since open")
    elif p_book_open is not None and np.isfinite(p_book_open) and abs(p_book - p_book_open) >= 0.02:
        (sup if good(p_book > p_book_open) else opp).append(f"Price moved toward the {'over' if p_book > p_book_open else 'under'} since open")
    if r["VAC_PRE"] >= 5:
        (sup if good(True) else opp).append(f"Teammates listed out leave about {r['VAC_PRE']:.0f} minutes and {r['VAC_USG']:.0f} shot attempts")
    if r["OWN_STATUS"] >= 0.5:
        opp.append("He is listed questionable or worse: minutes may be limited, and the bet voids if he sits")
    if r["MISSED_STREAK"] >= 3:
        (sup if good(False) else opp).append(f"First game back after {int(r['MISSED_STREAK'])} missed games: minutes usually run about 4 below normal")
    of = r.get(f"OPP_{k}") if k != "PRA" else np.nanmean([r.get("OPP_PTS"), r.get("OPP_REB"), r.get("OPP_AST")])
    if of is not None and np.isfinite(of) and abs(of - 1) >= 0.08:
        (sup if good(of > 1) else opp).append(f"Opponent allows {abs(of - 1):.0%} {'more' if of > 1 else 'fewer'} {name} to {POS_NAME.get(r['pos'], 'players')} than average")
    pace = (r["PACE_TEAM"] + r["PACE_OPP"]) / 2 - r["league_pace"]
    if np.isfinite(pace) and abs(pace) >= 2:
        (sup if good(pace > 0) else opp).append(f"Game pace about {abs(pace):.0f} possessions {'above' if pace > 0 else 'below'} average")
    if r["GP_SZN"] < 8:
        opp.append(f"Only {int(r['GP_SZN'])} games played this season")
    return sup, opp


def role(r):
    if r["MISSED_STREAK"] >= 3:
        return {"type": "returning", "label": f"Back after {int(r['MISSED_STREAK'])} missed games", "lasting": False}
    if r["VAC_PRE"] >= 5:
        return {"type": "boost", "label": f"Teammates out: +{r['VAC_PRE']:.0f} open minutes", "lasting": False}
    if r["VAC_RECENT"] >= 8 and r["VAC_PRE"] < 2:
        return {"type": "boost_ending", "label": "Recent minutes came from absences; teammates back", "lasting": False}
    if (r["MIN_EW3"] - r["MIN_SZN"]) >= 5 and r["VAC_RECENT"] < 5:
        return {"type": "rising", "label": "Minutes rising without absences (possible lasting change)", "lasting": True}
    if (r["MIN_SZN"] - r["MIN_EW3"]) >= 5 and r["VAC_PRE"] < 2:
        return {"type": "falling", "label": "Minutes falling lately", "lasting": True}
    return None


def num(x, nd=2):
    try:
        x = float(x)
        return None if not np.isfinite(x) else round(x, nd)
    except Exception:
        return None


def slate(live, lines, games, report_at):
    live = live.reset_index(drop=True)
    draws = simulate(live)
    idx = {(int(g), int(a)): i for i, (g, a) in enumerate(zip(live.game_id, live.athlete_id))}
    gi = {int(g["event_id"]): g for g in games}
    out = []
    for _, ln in lines.iterrows():
        i = idx.get((int(ln.game_id), int(ln.athlete_id)))
        if i is None:
            continue
        r, k = live.iloc[i], ln.stat
        d = draws[k][i]
        line = float(ln.line)
        nonpush = max(float((d != line).mean()), 1e-9)
        p_model = float((d > line).mean()) / nonpush
        st = CFG["stats"][k]
        p_book = float(ln.p_book)
        p = 1 / (1 + np.exp(-(logit(p_book) + st["shift_a"] + st["model_weight"] * (logit(p_model) - logit(p_book)))))
        do, du = float(decimal([ln.price])[0]), float(decimal([ln.price_u])[0])
        ev_o, ev_u = p * do - 1, (1 - p) * du - 1
        side = "over" if ev_o >= ev_u else "under"
        ev = max(ev_o, ev_u)
        lean = st["model_weight"] > 0 and ev >= CFG["ev_min"]
        q = np.percentile(d, [10, 25, 50, 75, 90])
        mins = np.clip(r.pred_min + 0, 0, 48)
        g = gi[int(ln.game_id)]
        rr = dict(r)
        rr["mean"] = float(d.mean())
        lo = None if pd.isna(ln.line_open) else float(ln.line_open)
        sup, opp = evidence(rr, k, side, line, lo, p_book, ln.p_book_open)
        avg = {"PTS": "PTS", "REB": "REB", "AST": "AST", "FG3": "FG3"}.get(k)
        season_avg = num(r[f"{avg}_AVG_SZN"], 1) if avg else num(r["PTS_AVG_SZN"] + r["REB_AVG_SZN"] + r["AST_AVG_SZN"], 1)
        last5 = num(r[f"{avg}_L5"], 1) if avg else num(r["PTS_L5"] + r["REB_L5"] + r["AST_L5"], 1)
        out.append({
            "id": f"{int(ln.game_id)}-{int(ln.athlete_id)}-{k}", "game_id": int(ln.game_id), "tip": g["date"],
            "home": g["home"], "away": g["away"], "athlete_id": int(ln.athlete_id), "player": r.athlete_display_name,
            "team": r.team_abbreviation, "opp": r.opponent_team_abbreviation, "pos": r.pos, "stat": k, "stat_name": st["name"],
            "line": line, "line_open": lo, "price_over": str(ln.price), "price_under": str(ln.price_u),
            "price_over_open": None if pd.isna(ln.price_open) else str(ln.price_open),
            "price_under_open": None if pd.isna(ln.price_open_u) else str(ln.price_open_u),
            "p_book": round(p_book, 4), "p_model": round(p_model, 4), "p_blend": round(float(p), 4),
            "side": side, "ev": round(float(ev), 4), "label": "lean" if lean else "gray", "validated": bool(st["validated"]),
            "proj": {"mean": round(float(d.mean()), 2), "p10": float(q[0]), "p25": float(q[1]), "median": float(q[2]),
                     "p75": float(q[3]), "p90": float(q[4])},
            "dist": dist(d),
            "minutes": {"proj": num(mins, 1), "season": num(r.MIN_SZN, 1), "last5": num(r.MIN_L5, 1)},
            "history": {"season_avg": season_avg, "last5": last5, "games": int(r.GP_SZN)},
            "role": role(r), "status": num(r.OWN_STATUS, 2),
            "teammates_out": {"minutes": num(r.VAC_PRE, 1), "shots": num(r.VAC_USG, 1), "assists": num(r.VAC_AST, 1), "rebounds": num(r.VAC_REB, 1)},
            "matchup": {"opp_factor": num(r.get(f"OPP_{k}") if k != "PRA" else None, 3),
                        "pace": num((r.PACE_TEAM + r.PACE_OPP) / 2, 1), "league_pace": num(r.league_pace, 1)},
            "evidence": {"for": sup, "against": opp},
            "updated": ln.last_updated,
        })
    stats = {k: {"name": v["name"], "validated": v["validated"], "candidate": v.get("candidate", False),
                 "model_weight": v["model_weight"], "held_out": v["held_out"]} for k, v in CFG["stats"].items()}
    return {
        "version": CFG["version"], "generated_at": NOW.isoformat(timespec="seconds"), "game_date": TODAY_ET.isoformat(),
        "injury_report_et": report_at, "lines_updated": max((x["updated"] or "" for x in out), default=None),
        "box_through": None, "ev_min": CFG["ev_min"], "stats": stats,
        "games": [{"id": int(g["event_id"]), "tip": g["date"], "home": g["home"], "away": g["away"]} for g in games],
        "rows": out,
    }


# ---------- 5. paper ledger ----------
def box_result(event_id):
    j = requests.get(SUMMARY.format(event_id), timeout=25).json()
    if not j.get("header", {}).get("competitions", [{}])[0].get("status", {}).get("type", {}).get("completed"):
        return None
    out = {}
    for team in j.get("boxscore", {}).get("players", []):
        for block in team.get("statistics", []):
            keys = block.get("keys") or []
            for a in block.get("athletes", []):
                aid = int(a["athlete"]["id"])
                if a.get("didNotPlay") or not a.get("stats"):
                    out[aid] = None
                    continue
                v = dict(zip(keys, a["stats"]))
                three = next((v[x] for x in keys if x.startswith("threePointFieldGoalsMade")), "0-0")
                try:
                    pts, reb, ast = float(v.get("points", 0)), float(v.get("rebounds", 0)), float(v.get("assists", 0))
                    fg3 = float(str(three).split("-")[0])
                    mins = float(v.get("minutes", 0) or 0)
                except ValueError:
                    out[aid] = None
                    continue
                out[aid] = None if mins <= 0 else {"PTS": pts, "REB": reb, "AST": ast, "FG3": fg3, "PRA": pts + reb + ast}
    return out


def grade(entries):
    """Grades leans whose games have finished: result, profit at the logged price, closing line value."""
    todo = [e for e in entries if not e.get("grade") and pd.Timestamp(e["tip"]) < pd.Timestamp(NOW) - pd.Timedelta(hours=3)]
    grades = []
    for gid in sorted({e["game_id"] for e in todo}):
        try:
            res = box_result(gid)
        except Exception as ex:
            print("box score unavailable for", gid, str(ex)[:80])
            continue
        if res is None:
            continue
        try:
            close = pair_lines(pd.DataFrame(ep.props_for("nba", {"event_id": str(gid), "date": None, "home": None, "away": None, "completed": True})))
        except Exception:
            close = pd.DataFrame()
        for e in (x for x in todo if x["game_id"] == gid):
            v = res.get(e["athlete_id"])
            g = {"id": e["id"], "graded_at": NOW.isoformat(timespec="seconds")}
            if v is None:
                g.update(result="void", profit=0.0)
            else:
                y = v[e["stat"]]
                g["actual"] = y
                if y == e["line"]:
                    g.update(result="push", profit=0.0)
                else:
                    won = (y > e["line"]) if e["side"] == "over" else (y < e["line"])
                    dec = float(decimal([e["price"]])[0])
                    g.update(result="win" if won else "loss", profit=round(dec - 1 if won else -1.0, 4))
            if len(close):
                c = close[(close.athlete_id == e["athlete_id"]) & (close.stat == e["stat"])]
                if len(c):
                    c = c.iloc[0]
                    g["close_line"] = float(c.line)
                    if float(c.line) == e["line"]:
                        pc = float(c.p_book) if e["side"] == "over" else 1 - float(c.p_book)
                        pb = e["p_book"] if e["side"] == "over" else 1 - e["p_book"]
                        g["clv"] = round(pc - pb, 4)      # + means the market moved our way by the close
                    else:
                        g["clv_points"] = round((float(c.line) - e["line"]) * (1 if e["side"] == "over" else -1), 1)
            grades.append(g)
    return grades


def report_covers(report_at, tip):
    """Log a lean only once that game day's official injury report exists (a night-before run shows
    leans on the page but doesn't log them: who sits isn't known yet)."""
    if not report_at:
        return False
    return report_at[:10] == pd.Timestamp(tip).tz_convert(ET).strftime("%Y-%m-%d")


def post(path, payload):
    r = requests.post(f"{BOARD_URL}{path}", json=payload, headers=headers(), timeout=90)
    print("POST", path, r.status_code, r.text[:300])
    r.raise_for_status()
    return r.json()


def main():
    games, lines = todays_lines()
    print(f"{TODAY_ET}: {len(games)} upcoming games, {len(lines)} DraftKings main lines")
    report_at = refresh_reports()
    payload = {"version": CFG["version"], "generated_at": NOW.isoformat(timespec="seconds"), "game_date": TODAY_ET.isoformat(),
               "games": [], "rows": [], "stats": {k: {"name": v["name"], "validated": v["validated"], "candidate": v.get("candidate", False),
                                                      "model_weight": v["model_weight"], "held_out": v["held_out"]} for k, v in CFG["stats"].items()},
               "ev_min": CFG["ev_min"], "injury_report_et": report_at}
    if len(lines):
        b = mm.load_box()
        box_through = str(b.date.max().date())
        b, skipped = add_tonight(b, lines, games)
        print(f"projecting {int((b.LIVE == 1).sum())} players; skipped {len(skipped)} (no history or changed teams)")
        live = project(b)
        payload = slate(live, lines, games, report_at)
        payload["box_through"] = box_through
        payload["skipped_players"] = len(skipped)
    leans = [{k: r[k] for k in ("id", "game_id", "tip", "home", "away", "athlete_id", "player", "team", "opp", "stat", "stat_name",
                                "line", "side", "p_book", "p_model", "p_blend", "ev")} |
             {"price": r["price_over"] if r["side"] == "over" else r["price_under"], "proj_mean": r["proj"]["mean"],
              "logged_at": payload["generated_at"], "version": payload["version"], "validated": r["validated"]}
             for r in payload["rows"] if r["label"] == "lean" and report_covers(report_at, r["tip"])]
    print(f"{len(payload['rows'])} lines projected, {len(leans)} leans (not validated)")
    if not (BOARD_URL and SECRET):
        json.dump(payload, open("props_live.json", "w"), indent=1)
        print("BOARD_URL or MODEL_SECRET not set: wrote props_live.json, uploaded nothing")
        return
    post("/api/props", {"slate": payload, "leans": leans})
    led = requests.get(f"{BOARD_URL}/api/props?ledger=1", headers=headers(False), timeout=60).json()
    grades = grade(led.get("entries", []))
    if grades:
        post("/api/props?grades=1", {"grades": grades})
    print(f"graded {len(grades)} earlier leans")


if __name__ == "__main__":
    main()
