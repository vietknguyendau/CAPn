"""
College football model (ncaaf-1.0): opponent-adjusted efficiency ratings, re-fit every week.

Ratings (ridge regression, each team gets an offense and a defense number, plus home field):
  PTS    points scored per game
  EPA    expected points added per play (garbage time removed)
  SR     success rate (share of plays with positive EPA, garbage time removed)
  PLAYS  plays per game (pace)
Each week's ratings use only games already played that season, plus last season's games at reduced
weight. Before and early in the season, team talent (recruiting composite) and returning production
(both known before the season) can fill in. Which inputs the model uses is chosen out of sample
(model/backtest/select_sport.py) and recorded in model/config/ncaaf.json.

Run:  python model/ncaaf_model.py     (GitHub Actions uploads predictions for upcoming games)
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import requests
from scipy import sparse
from sklearn.linear_model import Ridge

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

CFG = config.load("ncaaf")
REL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
DATA_DIR = os.environ.get("CFB_DATA_DIR")
BOARD_URL = os.environ.get("BOARD_URL", "https://YOUR-PROJECT.vercel.app").rstrip("/")
MODEL_SECRET = os.environ.get("MODEL_SECRET", "")
STATS = ["PTS", "EPA", "SR", "PLAYS"]
PREV_WEIGHT = CFG["prev_season_weight"]      # last season's games count this much in this season's ratings
ALPHA = CFG["rating_alpha"]
FILES = {"sched": "cfb_schedules/cfb_schedules_{}", "pbp": "espn_cfb_model_pbp/model_pbp_{}",
         "talent": "cfb_team_talent/cfb_team_talent_{}", "ret": "cfb_returning_production/cfb_returning_production_{}",
         "betting": "espn_cfb_betting/betting_{}", "teams": "espn_cfb_teams/cfb_teams_{}"}


def current_season():
    t = date.today()
    return t.year if t.month >= 3 else t.year - 1     # a season runs August to January


def read(kind, season, columns=None):
    name = FILES[kind].format(season)
    if DATA_DIR:
        p = os.path.join(DATA_DIR, os.path.basename(name) + ".parquet")
        if os.path.exists(p):
            return pd.read_parquet(p, columns=columns)
    r = requests.get(f"{REL}/{name}.parquet", timeout=300)
    if r.status_code != 200:
        return pd.DataFrame()
    return pd.read_parquet(io.BytesIO(r.content), columns=columns)


def norm(name):
    """Team names in one form: no accents, punctuation or case ("Hawai'i" == "Hawaii")."""
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("&", " and ")).strip()


# ---------- games and per-game stats ----------
def games_for(season):
    s = read("sched", season)
    if s.empty:
        return s
    s = s[(s.fbs_game == True) | s.home_division.eq("fbs") | s.away_division.eq("fbs")].copy()  # noqa: E712
    s["date"] = pd.to_datetime(s.start_date, utc=True)
    s["season"] = season
    s["neutral"] = s.neutral_site.fillna(False).astype(bool)
    s["completed"] = s.completed.fillna(False).astype(bool)
    return s[["game_id", "season", "week", "season_type", "date", "neutral", "completed", "home_id", "away_id",
              "home_team", "away_team", "home_points", "away_points"]]


def garbage(period, diff):
    """Usual public garbage-time rule: lead over 38 (1st qtr), 28 (2nd), 22 (3rd), 16 (4th)."""
    lim = np.select([period == 1, period == 2, period == 3], [38, 28, 22], 16)
    return np.abs(diff) > lim


def pbp_stats(season):
    cols = ["game_id", "pos_team", "def_pos_team", "period", "pos_score_diff_start", "pass", "rush", "epa"]
    p = read("pbp", season, cols)
    if p.empty:
        return pd.DataFrame(columns=["game_id", "team_id", "EPA", "SR", "PLAYS"])
    p = p[(p["pass"] == True) | (p["rush"] == True)]  # noqa: E712
    p = p[p.epa.notna()]
    p["clean"] = ~garbage(p.period, p.pos_score_diff_start.fillna(0))
    allp = p.groupby(["game_id", "pos_team"]).size().rename("PLAYS")
    c = p[p.clean].groupby(["game_id", "pos_team"]).agg(EPA=("epa", "mean"), SR=("epa", lambda x: (x > 0).mean()))
    out = c.join(allp, how="outer").reset_index().rename(columns={"pos_team": "team_id"})
    out["game_id"] = out.game_id.astype("int64")
    out["team_id"] = pd.to_numeric(out.team_id, errors="coerce").astype("Int64")
    return out


def team_game_rows(g, st):
    """Long format: one row per team per completed game (offense team, defense opponent)."""
    rows = []
    for side, opp, sign in (("home", "away", 1), ("away", "home", -1)):
        r = pd.DataFrame({"game_id": g.game_id, "season": g.season, "date": g.date, "team_id": g[f"{side}_id"],
                          "opp_id": g[f"{opp}_id"], "loc": np.where(g.neutral, 0, sign), "PTS": g[f"{side}_points"]})
        rows.append(r)
    t = pd.concat(rows)
    t["team_id"] = pd.to_numeric(t.team_id, errors="coerce").astype("Int64")
    t["opp_id"] = pd.to_numeric(t.opp_id, errors="coerce").astype("Int64")
    t["game_id"] = t.game_id.astype("int64")
    return t.merge(st, on=["game_id", "team_id"], how="left")


# ---------- weekly opponent-adjusted ratings ----------
def fit_ratings(rows, weights):
    """Ridge on y = league + off[team] + def[opp] + home*loc, per stat. Returns {stat: (off, def, home)}."""
    teams = pd.Index(sorted(set(rows.team_id.dropna()) | set(rows.opp_id.dropna())))
    n, k = len(rows), len(teams)
    ti, oi = teams.get_indexer(rows.team_id), teams.get_indexer(rows.opp_id)
    X = sparse.hstack([sparse.csr_matrix((np.ones(n), (np.arange(n), ti)), shape=(n, k)),
                       sparse.csr_matrix((np.ones(n), (np.arange(n), oi)), shape=(n, k)),
                       sparse.csr_matrix(rows["loc"].to_numpy(float).reshape(-1, 1))]).tocsr()
    out = {}
    for s in STATS:
        y = rows[s].to_numpy(float)
        ok = ~np.isnan(y)
        if ok.sum() < 30:
            out[s] = (pd.Series(0.0, index=teams), pd.Series(0.0, index=teams), 0.0, float(np.nanmean(y)) if ok.any() else 0.0)
            continue
        m = Ridge(alpha=ALPHA).fit(X[ok], y[ok], sample_weight=weights[ok])
        out[s] = (pd.Series(m.coef_[:k], index=teams), pd.Series(m.coef_[k:2 * k], index=teams), float(m.coef_[-1]), float(m.intercept_))
    return out


def slate_key(g):
    """Games are predicted in slates: each regular-season week, then the whole postseason together."""
    return np.where(g.season_type.astype(str).str.startswith("post"), 99, g.week.astype(int))


def build_features(seasons):
    """Pre-game features for every FBS game in the given seasons (the first season only supplies priors)."""
    G = {s: games_for(s) for s in [seasons[0] - 1] + list(seasons)}
    ST = {s: pbp_stats(s) for s in G}
    TL = {s: read("talent", s) for s in seasons}
    RT = {s: read("ret", s) for s in seasons}
    feats = []
    for S in seasons:
        g = G[S].copy()
        if g.empty:
            continue
        g["slate"] = slate_key(g)
        done = g[g.completed & g.home_points.notna()]
        cur = team_game_rows(done, ST[S])
        prev = team_game_rows(G[S - 1][G[S - 1].completed], ST.get(S - 1, pd.DataFrame(columns=["game_id", "team_id"]))) \
            if not G[S - 1].empty else cur.iloc[:0]
        tal = TL[S].set_index("team_id").talent_composite if not TL[S].empty else pd.Series(dtype=float)
        tal = (tal - tal.mean()) / tal.std() if len(tal) else tal
        ret = RT[S].set_index("team_id").overall_returning if not RT[S].empty else pd.Series(dtype=float)
        games_played = {}
        for slate in sorted(g.slate.unique()):
            sl = g[g.slate == slate]
            first = sl.date.min()
            before = cur[cur.date < first]
            rows = pd.concat([prev, before])
            w = np.concatenate([np.full(len(prev), PREV_WEIGHT), np.ones(len(before))])
            R = fit_ratings(rows, w)
            gp = before.groupby("team_id").size()
            for r in sl.itertuples():
                h, a = int(r.home_id), int(r.away_id)
                f = {"game_id": int(r.game_id), "season": S, "slate": int(slate), "date": r.date, "completed": bool(r.completed),
                     "home_team": r.home_team, "away_team": r.away_team, "home_id": h, "away_id": a,
                     "HOME": 0 if r.neutral else 1,
                     "MARGIN": (r.home_points - r.away_points) if r.completed else np.nan,
                     "TOTAL": (r.home_points + r.away_points) if r.completed else np.nan}
                for s in STATS:
                    off, dfn, home_adv, lg = R[s]
                    ph = lg + off.get(h, 0.0) + dfn.get(a, 0.0) + (0 if r.neutral else home_adv)
                    pa = lg + off.get(a, 0.0) + dfn.get(h, 0.0) - (0 if r.neutral else home_adv)
                    f[f"D_{s}"], f[f"S_{s}"] = ph - pa, ph + pa
                early = max(0.0, 1 - min(gp.get(h, 0), gp.get(a, 0)) / 6)
                f["D_TALENT_EARLY"] = (tal.get(h, 0.0) - tal.get(a, 0.0)) * early if len(tal) else 0.0
                f["D_RET_EARLY"] = (ret.get(h, 0.5) - ret.get(a, 0.5)) * early if len(ret) else 0.0
                f["D_TALENT"] = tal.get(h, 0.0) - tal.get(a, 0.0) if len(tal) else 0.0
                feats.append(f)
    df = pd.DataFrame(feats).sort_values("date").reset_index(drop=True)
    # Rest: days since each team's previous game (byes), capped at 14.
    long = pd.concat([df[["date", "home_id"]].rename(columns={"home_id": "t"}), df[["date", "away_id"]].rename(columns={"away_id": "t"})])
    long = long.sort_values("date")
    long["rest"] = long.groupby("t").date.diff().dt.days.clip(upper=14).fillna(14)
    rest = long.drop_duplicates(["date", "t"]).set_index(["date", "t"]).rest
    df["D_REST"] = [rest.get((d, h), 14) - rest.get((d, a), 14) for d, h, a in zip(df.date, df.home_id, df.away_id)]
    return df


def closing_lines(seasons):
    """Closing spread/total (home perspective) from the free betting files, plus the ESPN archive with prices."""
    out = []
    for s in seasons:
        b = read("betting", s)
        if not b.empty:
            out.append(pd.DataFrame({"game_id": b.game_id.astype("int64"), "home_spread": pd.to_numeric(b.home_team_spread, errors="coerce"),
                                     "total_line": pd.to_numeric(b.over_under, errors="coerce")}))
    lines = pd.concat(out).drop_duplicates("game_id") if out else pd.DataFrame(columns=["game_id", "home_spread", "total_line"])
    arch = []
    for s in seasons:
        try:
            a = pd.read_parquet(io.BytesIO(requests.get(f"https://github.com/vietknguyendau/CAPn/releases/download/lines-archive/ncaaf_lines_{s}.parquet", timeout=120).content))
            arch.append(pd.DataFrame({"game_id": a.espn_id.astype("int64"), "a_spread": a.spread, "a_total": a.total,
                                      "price_home": a.sp_h, "price_away": a.sp_a, "price_over": a.ov, "price_under": a.un}))
        except Exception:
            pass
    if arch:
        A = pd.concat(arch).drop_duplicates("game_id")
        lines = lines.merge(A, on="game_id", how="outer")
        lines["home_spread"] = lines.home_spread.fillna(lines.a_spread)
        lines["total_line"] = lines.total_line.fillna(lines.a_total)
        lines = lines.drop(columns=["a_spread", "a_total"])
    return lines


def display_names(season):
    t = read("teams", season)
    if t.empty:
        return {}
    return dict(zip(t.team_id.astype(int), t.display_name))


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    return x


def main():
    season = current_season()
    seasons = list(range(season - CFG["n_seasons"], season + 1))
    print(f"Building college football ratings for {seasons[0]}-{season}...")
    df = build_features(seasons)
    train = df[df.completed & (df.season > seasons[0])].dropna(subset=["MARGIN"])
    names = display_names(season)
    payload = {"sport": "ncaaf", "config_version": CFG["version"], "trained_through": str(train.date.max().date()), "test": {}}
    up = df[(df.season == season) & ~df.completed]
    preds = pd.DataFrame({"game_id": up.game_id, "date": up.date.dt.strftime("%Y-%m-%d"),
                          "home": [names.get(h, n) for h, n in zip(up.home_id, up.home_team)],
                          "away": [names.get(a, n) for a, n in zip(up.away_id, up.away_team)],
                          "neutral": up.HOME == 0})
    for target, feats in (("MARGIN", CFG["margin_features"]), ("TOTAL", CFG["total_features"])):
        m = Ridge(alpha=CFG["ridge_alpha"]).fit(train[feats], train[target])
        payload[target.lower()] = {"features": feats, "coefs": list(m.coef_), "intercept": float(m.intercept_)}
        preds[target.lower()] = m.predict(up[feats]) if len(up) else []
    payload["predictions"] = [{"home": r.home, "away": r.away, "home_n": norm(r.home), "away_n": norm(r.away),
                               "gameday": r.date, "neutral": bool(r.neutral), "margin": r.margin, "total": r.total}
                              for r in preds.itertuples()]
    payload = clean(payload)
    print(f"{len(payload['predictions'])} upcoming games predicted.")
    if "YOUR-PROJECT" in BOARD_URL or not MODEL_SECRET:
        print("BOARD_URL or MODEL_SECRET not set, so nothing was uploaded.")
        json.dump(payload, open("model_ncaaf.json", "w"), indent=1)
        return
    headers = {"Authorization": f"Bearer {MODEL_SECRET}"}
    if os.environ.get("VERCEL_BYPASS", "").strip():
        headers["x-vercel-protection-bypass"] = os.environ["VERCEL_BYPASS"].strip()
    r = requests.post(f"{BOARD_URL}/api/model?sport=ncaaf", json=payload, headers=headers, timeout=60)
    print("Upload:", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    main()
