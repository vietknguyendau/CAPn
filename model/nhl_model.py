"""
NHL model (nhl-1.0): expected goals, shot share, goaltending, special teams and rest.

Expected goals (xG): a logistic model of each unblocked shot's chance to score (distance, angle, shot type,
rebound, strength), fitted for each season only on earlier seasons. From it, per team and game:
  XGPCT  share of 5-on-5 expected goals (the best-known predictive team stat in hockey)
  CFPCT  share of 5-on-5 shot attempts (Corsi)
  GFPCT  share of actual goals
  GSAX   goaltending: expected goals against minus goals against (empty nets excluded)
  PPXG   power-play expected goals per game; PKXGA short-handed expected goals against per game
  XGF / XGA  5-on-5 expected goals for and against per game (for totals)
Season numbers start from last season's, pulled toward average, and fade as games are played; a
recency-weighted version is also built. Which inputs the model uses is chosen out of sample
(model/backtest/select_sport.py) and recorded in model/config/nhl.json.

Run:  python model/nhl_model.py     (GitHub Actions uploads predictions for upcoming games)
"""
from __future__ import annotations

import io
import json
import os
import sys
from datetime import date

import numpy as np
import pandas as pd
import requests
from sklearn.linear_model import LogisticRegression, Ridge

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

CFG = config.load("nhl")
REL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
DATA_DIR = os.environ.get("NHL_DATA_DIR")
BOARD_URL = os.environ.get("BOARD_URL", "https://YOUR-PROJECT.vercel.app").rstrip("/")
MODEL_SECRET = os.environ.get("MODEL_SECRET", "")
FILES = {"sched": "nhl_schedules/nhl_schedule_{}", "pbp": "nhl_pbp_lite/play_by_play_lite_{}",
         "goalie": "nhl_goalie_boxscores/goalie_box_{}"}
RATES = ["XGPCT", "CFPCT", "GFPCT", "GSAX", "PPXG", "PKXGA", "XGF", "XGA", "GF", "GA"]
PRIOR_GAMES = CFG["prior_games"]
REGRESS = CFG["regress_to_league"]
UNBLOCKED = ["SHOT", "MISSED_SHOT", "GOAL"]
SHOT_TYPES = ["wrist", "snap", "slap", "tip-in", "backhand", "deflected", "wrap-around"]


def current_season():
    t = date.today()
    return t.year + 1 if t.month >= 8 else t.year      # NHL seasons are labeled by the year they end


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


# ---------- expected goals ----------
PBP_COLS = ["game_id", "event_type", "secondary_type", "event_team_abbr", "event_team_type", "strength_state",
            "empty_net", "shot_distance", "shot_angle", "period", "game_seconds", "home_abbr", "away_abbr"]


def shots(season):
    p = read("pbp", season, PBP_COLS)
    if p.empty:
        return p
    p = p.sort_values(["game_id", "game_seconds"]).reset_index(drop=True)
    prev_t = p.groupby("game_id").game_seconds.shift(1)
    prev_e = p.groupby("game_id").event_type.shift(1)
    prev_team = p.groupby("game_id").event_team_abbr.shift(1)
    p["rebound"] = (prev_e.isin(UNBLOCKED + ["BLOCKED_SHOT"]) & (prev_team == p.event_team_abbr)
                    & ((p.game_seconds - prev_t) <= 3)).astype(int)
    s = p[p.event_type.isin(UNBLOCKED + ["BLOCKED_SHOT"]) & (p.period <= 4)].copy()
    s["goal"] = (s.event_type == "GOAL").astype(int)
    s["unblocked"] = s.event_type.isin(UNBLOCKED)
    s["en"] = s.empty_net.fillna(False).astype(bool)
    st = s.strength_state.astype(str)
    s["ev5"] = st.eq("5v5")
    s["pp"] = st.isin(["5v4", "5v3", "4v3", "6v4", "6v3"])
    s["sh"] = st.isin(["4v5", "3v5", "3v4"])
    return s


def xg_design(s):
    d = pd.DataFrame({"dist": s.shot_distance.clip(0, 100).fillna(35), "ang": s.shot_angle.abs().clip(0, 90).fillna(30)})
    d["dist2"] = d.dist ** 2 / 100
    d["dist_ang"] = d.dist * d.ang / 100
    for t in SHOT_TYPES:
        d[t] = (s.secondary_type == t).astype(int)
    d["rebound"] = s.rebound
    d["pp"] = s.pp.astype(int)
    d["sh"] = s.sh.astype(int)
    return d


def fit_xg(train_shots):
    u = train_shots[train_shots.unblocked & ~train_shots.en]
    return LogisticRegression(max_iter=2000, C=1.0).fit(xg_design(u), u.goal)


# ---------- per team-game stats ----------
def team_game_stats(season, xg_model):
    s = shots(season)
    sched = read("sched", season)
    if s.empty or sched.empty:
        return pd.DataFrame()
    s["xg"] = 0.0
    m = s.unblocked & ~s.en
    s.loc[m, "xg"] = xg_model.predict_proba(xg_design(s[m]))[:, 1]
    rows = []
    for (gid, team), t in s.groupby(["game_id", "event_team_abbr"]):
        rows.append({"game_id": gid, "team": team,
                     "xgf5": t[t.ev5].xg.sum(), "cf5": int(t.ev5.sum()), "ppxg": t[t.pp].xg.sum(),
                     "xgf_all": t[~t.en].xg.sum(), "gf_noen": int(t[~t.en & (t.goal == 1)].shape[0])})
    a = pd.DataFrame(rows)
    sc = sched[sched.game_type.astype(str).isin(["R", "2"])][["game_id", "game_date", "home_team_abbr", "away_team_abbr", "home_score", "away_score", "game_state"]]
    long = []
    for side, opp in (("home", "away"), ("away", "home")):
        long.append(pd.DataFrame({"game_id": sc.game_id, "date": pd.to_datetime(sc.game_date), "team": sc[f"{side}_team_abbr"],
                                  "opp": sc[f"{opp}_team_abbr"], "HOMEG": int(side == "home"), "GF": sc[f"{side}_score"],
                                  "GA": sc[f"{opp}_score"], "state": sc.game_state}))
    L = pd.concat(long)
    L = L.merge(a, on=["game_id", "team"], how="left")
    o = a.rename(columns={"team": "opp", "xgf5": "xga5", "cf5": "ca5", "ppxg": "opp_ppxg", "xgf_all": "xga_all", "gf_noen": "ga_noen"})
    L = L.merge(o, on=["game_id", "opp"], how="left")
    L["season"] = season
    L["XGPCT"] = L.xgf5 / (L.xgf5 + L.xga5)
    L["CFPCT"] = L.cf5 / (L.cf5 + L.ca5)
    L["GFPCT"] = L.GF / (L.GF + L.GA)
    L["GSAX"] = L.xga_all - L.ga_noen
    L["PPXG"] = L.ppxg
    L["PKXGA"] = L.opp_ppxg
    L["XGF"], L["XGA"] = L.xgf5, L.xga5
    return L


def pregame(L_all):
    """Season-to-date (prior-blended) and recency-weighted values before each game, plus rest."""
    L = L_all.sort_values(["team", "date"]).reset_index(drop=True)
    done = L.state.isin(["OFF", "FINAL"]) & L.GF.notna()
    for c in RATES:
        L[c] = L[c].where(done)
    seasons = sorted(L.season.unique())
    team_szn = L.groupby(["team", "season"])[RATES].mean()
    league = L.groupby("season")[RATES].mean()
    pri = {}
    for (t, s) in team_szn.index:
        i = seasons.index(s)
        base = league.loc[s] if i == 0 else league.loc[seasons[i - 1]]
        if i > 0 and (t, seasons[i - 1]) in team_szn.index:
            base = (1 - REGRESS) * team_szn.loc[(t, seasons[i - 1])] + REGRESS * league.loc[seasons[i - 1]]
        pri[(t, s)] = base
    P = pd.DataFrame.from_dict(pri, orient="index")
    P.index = pd.MultiIndex.from_tuples(P.index, names=["team", "season"])
    L = L.join(P.add_prefix("PRI_"), on=["team", "season"])
    g = L.groupby(["team", "season"])
    for c in RATES:
        cnt = g[c].transform(lambda x: x.shift(1).notna().cumsum()).fillna(0)
        tot = g[c].transform(lambda x: x.shift(1).fillna(0).cumsum()).fillna(0)
        k = PRIOR_GAMES * (2 if c == "GSAX" else 1)          # goaltending is noisier: lean on the prior longer
        L[f"{c}_SZN"] = (tot + k * L[f"PRI_{c}"].fillna(0)) / (cnt + k)
        ew = g[c].transform(lambda x: x.shift(1).ewm(halflife=CFG["ew_halflife"], ignore_na=True).mean())
        w = cnt / (cnt + k)
        L[f"{c}_EW"] = w * ew.fillna(L[f"PRI_{c}"]) + (1 - w) * L[f"PRI_{c}"].fillna(0)
    L["REST"] = g.date.diff().dt.days.clip(upper=4).fillna(4)
    L["B2B"] = (L.REST == 1).astype(int)
    return L


def build_features(seasons):
    """One row per game: home features _H, away _A, differences D_ and sums S_. First season = priors only."""
    S_all, L = {}, []
    for s in [seasons[0] - 1] + list(seasons):
        S_all[s] = shots(s)
    for s in seasons:
        train = pd.concat([S_all[x] for x in S_all if x < s and not S_all[x].empty]) if s > min(S_all) else S_all[s]
        if train.empty:
            train = S_all[s]
        L.append(team_game_stats(s, fit_xg(train)))
    L = pregame(pd.concat(L, ignore_index=True))
    cols = [f"{c}_{w}" for c in RATES for w in ("SZN", "EW")] + ["REST", "B2B"]
    h = L[L.HOMEG == 1].set_index("game_id")[cols + ["team", "date", "season", "GF", "GA", "state"]]
    a = L[L.HOMEG == 0].set_index("game_id")[cols + ["team"]]
    g = h.add_suffix("_H").join(a.add_suffix("_A"), how="inner")
    g = g.rename(columns={"date_H": "date", "season_H": "season", "state_H": "state", "team_H": "home", "team_A": "away"})
    for c in cols:
        g[f"D_{c}"] = g[f"{c}_H"] - g[f"{c}_A"]
        g[f"S_{c}"] = g[f"{c}_H"] + g[f"{c}_A"]
    g["completed"] = g.state.isin(["OFF", "FINAL"]) & g.GF_H.notna()
    g["MARGIN"] = (g.GF_H - g.GA_H).where(g.completed)
    g["TOTAL"] = (g.GF_H + g.GA_H).where(g.completed)
    return g.reset_index().sort_values("date").reset_index(drop=True)


def closing_lines(seasons):
    out = []
    for s in seasons:
        try:
            a = pd.read_parquet(io.BytesIO(requests.get(f"https://github.com/vietknguyendau/CAPn/releases/download/lines-archive/nhl_lines_{s}.parquet", timeout=120).content))
        except Exception:
            continue
        a["date"] = pd.to_datetime(a.date, utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
        out.append(a)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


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
    print(f"Building NHL features for {seasons[0]}-{season}...")
    df = build_features(seasons)
    train = df[df.completed & (df.season > seasons[0])]
    payload = {"sport": "nhl", "config_version": CFG["version"], "trained_through": str(train.date.max().date()), "test": {}}
    up = df[(df.season == season) & ~df.completed]
    preds = up[["home", "away"]].copy()
    preds["gameday"] = up.date.dt.strftime("%Y-%m-%d")
    for target, feats in (("MARGIN", CFG["margin_features"]), ("TOTAL", CFG["total_features"])):
        m = Ridge(alpha=CFG["ridge_alpha"]).fit(train[feats], train[target])
        payload[target.lower()] = {"features": feats, "coefs": list(m.coef_), "intercept": float(m.intercept_)}
        preds[target.lower()] = m.predict(up[feats]) if len(up) else []
    payload["predictions"] = preds.to_dict("records")
    payload = clean(payload)
    print(f"{len(payload['predictions'])} upcoming games predicted.")
    if "YOUR-PROJECT" in BOARD_URL or not MODEL_SECRET:
        print("BOARD_URL or MODEL_SECRET not set, so nothing was uploaded.")
        json.dump(payload, open("model_nhl.json", "w"), indent=1)
        return
    headers = {"Authorization": f"Bearer {MODEL_SECRET}"}
    if os.environ.get("VERCEL_BYPASS", "").strip():
        headers["x-vercel-protection-bypass"] = os.environ["VERCEL_BYPASS"].strip()
    r = requests.post(f"{BOARD_URL}/api/model?sport=nhl", json=payload, headers=headers, timeout=60)
    print("Upload:", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    main()
