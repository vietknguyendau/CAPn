"""
Men's college basketball (NCAAB) spread and total model, from free ESPN box scores (sportsdataverse).

Ratings: opponent-adjusted offense and defense per 100 possessions (plus the four factors: effective
shooting, turnover rate, offensive rebounding, free-throw rate) and tempo, fit by ridge regression on
games before each date, refit every few days. Last season's games count at a reduced weight that fades
as this season's games accumulate; a second fit weights recent games more. Home court is a fitted term
(zero at neutral sites).

Game features (home minus away unless noted), all from games before tip-off:
  XM        expected margin per game from the ratings and expected possessions (no home court)
  HOME      1 for a true home game, 0 at a neutral site
  XM_EW     the same from the recency-weighted fit
  D_EFG, D_TOV, D_ORB, D_FTR   adjusted four-factor edges
  D_REST    rest days (capped)
  XT, XT_EW expected total points; POSS expected possessions
Which of these the model uses is chosen out of sample (model/backtest/select_sport.py ncaab) and set in
model/config/ncaab.json.

  python model/ncaab_model.py      -> uploads predictions for upcoming games to /api/model?sport=ncaab
                                       (or writes model_ncaab.json if BOARD_URL / MODEL_SECRET are unset)
Data cache: NCAAB_DATA_DIR (mbb_tb_{season}.parquet, mbb_sched_{season}.parquet).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import sys

import numpy as np
import pandas as pd
import requests
import scipy.sparse as sp
from sklearn.linear_model import Ridge

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402

CFG = config.load("ncaab")
REL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
URL = {"tb": REL + "/espn_mens_college_basketball_team_boxscores/team_box_{}.parquet",
       "sched": REL + "/espn_mens_college_basketball_schedules/mbb_schedule_{}.parquet"}
DATA_DIR = os.environ.get("NCAAB_DATA_DIR")
BOARD_URL = os.environ.get("BOARD_URL", "").rstrip("/")
MODEL_SECRET = os.environ.get("MODEL_SECRET", "").strip()
METRICS = ["PPP", "EFG", "TOVR", "ORBR", "FTR"]
REFIT_DAYS = 3


def current_season(today=None):
    t = today or dt.date.today()
    return t.year + (t.month >= 8)


def read(kind, season):
    name = f"mbb_{kind}_{season}.parquet"
    if DATA_DIR and os.path.exists(os.path.join(DATA_DIR, name)):
        return pd.read_parquet(os.path.join(DATA_DIR, name))
    r = requests.get(URL[kind].format(season), timeout=180)
    if r.status_code != 200:
        return pd.DataFrame()
    df = pd.read_parquet(io.BytesIO(r.content))
    if DATA_DIR:
        os.makedirs(DATA_DIR, exist_ok=True)
        df.to_parquet(os.path.join(DATA_DIR, name), index=False)
    return df


def norm(name):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return " ".join("".join(c if c.isalnum() or c == " " else "" for c in s).split())


def games(season):
    s = read("sched", season)
    if s.empty:
        return s
    s = s[s.season_type.isin([2, 3])].copy()
    g = pd.DataFrame({
        "game_id": s.game_id.astype("int64"), "season": season,
        "tip": pd.to_datetime(s.date, utc=True, errors="coerce"),
        "neutral": s.neutral_site.fillna(False).astype(bool),
        "home_id": pd.to_numeric(s.home_id, errors="coerce"), "away_id": pd.to_numeric(s.away_id, errors="coerce"),
        "home": s.home_display_name, "away": s.away_display_name,
        "home_score": pd.to_numeric(s.home_score, errors="coerce"), "away_score": pd.to_numeric(s.away_score, errors="coerce"),
        "completed": s.status_type_completed.fillna(False).astype(bool),
    })
    g["date"] = g.tip.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    return g.dropna(subset=["home_id", "away_id", "tip"]).drop_duplicates("game_id")


def team_games(season):
    """One row per team per game: points, possessions and four factors on offense."""
    b = read("tb", season)
    if b.empty:
        return b
    n = lambda c: pd.to_numeric(b[c], errors="coerce")  # noqa: E731
    t = pd.DataFrame({"game_id": b.game_id.astype("int64"), "team_id": n("team_id"), "opp_id": n("opponent_team_id"),
                      "pts": n("team_score"), "fga": n("field_goals_attempted"), "fgm": n("field_goals_made"),
                      "fg3a": n("three_point_field_goals_attempted"), "fg3m": n("three_point_field_goals_made"),
                      "fta": n("free_throws_attempted"), "oreb": n("offensive_rebounds"), "dreb": n("defensive_rebounds"),
                      "tov": n("total_turnovers").fillna(n("turnovers")), "poss_sc": n("sc_poss")})
    est = t.fga - t.oreb + t.tov + 0.475 * t.fta
    t["poss"] = t.poss_sc.where(t.poss_sc.between(40, 110), est)
    o = t[["game_id", "team_id", "dreb", "poss"]].rename(columns={"team_id": "opp_id", "dreb": "opp_dreb", "poss": "opp_poss"})
    t = t.merge(o, on=["game_id", "opp_id"], how="left")
    t["poss"] = (t.poss + t.opp_poss.fillna(t.poss)) / 2          # both teams get the same possessions
    t["PPP"] = 100 * t.pts / t.poss
    t["EFG"] = (t.fgm + 0.5 * t.fg3m) / t.fga
    t["TOVR"] = t.tov / t.poss
    t["ORBR"] = t.oreb / (t.oreb + t.opp_dreb)
    t["FTR"] = t.fta / t.fga
    t["R3PA"] = t.fg3a / t.fga
    return t.replace([np.inf, -np.inf], np.nan).dropna(subset=["PPP", "poss"])


def fit(rows, w, teams):
    """Ridge on team-game rows: metric = league + offense(team) + defense(opponent) + home (+1 home, -1 away, 0 neutral).
    Tempo: possessions = league + tempo(team) + tempo(opponent)."""
    idx = {t: i for i, t in enumerate(teams)}
    n, N = len(rows), len(teams)
    r = np.arange(n)
    ti, oi = rows.team_id.map(idx).to_numpy(), rows.opp_id.map(idx).to_numpy()
    X = sp.csr_matrix((np.concatenate([np.ones(n), np.ones(n), rows.side.to_numpy(float)]),
                       (np.concatenate([r, r, r]), np.concatenate([ti, N + oi, np.full(n, 2 * N)]))), shape=(n, 2 * N + 1))
    Y = rows[METRICS].to_numpy(float)
    m = Ridge(alpha=CFG.get("rating_alpha", 3.0), solver="sparse_cg").fit(X, Y, sample_weight=w)
    T = sp.csr_matrix((np.ones(2 * n), (np.concatenate([r, r]), np.concatenate([ti, oi]))), shape=(n, N))
    mt = Ridge(alpha=CFG.get("rating_alpha", 3.0), solver="sparse_cg").fit(T, rows.poss.to_numpy(float), sample_weight=w)
    c = m.coef_                       # (metrics, 2N+1)
    return {"mu": m.intercept_, "off": c[:, :N], "def": c[:, N:2 * N], "home": c[:, 2 * N],
            "tmu": mt.intercept_, "tempo": mt.coef_, "idx": idx}


MIN_GAMES = 10   # a team needs this many games in a season to count as Division I (non-D1 opponents are dropped)


def d1_teams(T):
    n = T.groupby(["season", "team_id"]).game_id.nunique()
    return set(n[n >= MIN_GAMES].index)


def rating_rows(G, T):
    rows = T.merge(G[["game_id", "date", "season", "home_id", "away_id", "neutral"]], on="game_id")
    rows["side"] = np.where(rows.neutral, 0.0, np.where(rows.team_id == rows.home_id, 1.0, -1.0))
    return rows.dropna(subset=METRICS)


def build_features(seasons):
    """Features for every game in `seasons` (completed and upcoming), from ratings fit on earlier games only."""
    allS = sorted(set(seasons) | {min(seasons) - 1})
    G = pd.concat([games(s) for s in allS], ignore_index=True)
    T = pd.concat([team_games(s).assign(season=s) for s in allS], ignore_index=True)
    d1 = d1_teams(T)
    # current season: a team that will reach 10 games counts already (schedule includes upcoming games)
    sched_n = pd.concat([G[["season", "game_id", "home_id"]].rename(columns={"home_id": "t"}),
                         G[["season", "game_id", "away_id"]].rename(columns={"away_id": "t"})]).groupby(["season", "t"]).game_id.nunique()
    d1 |= set(sched_n[sched_n >= MIN_GAMES].index)
    is_d1 = lambda season, team: (season, team) in d1  # noqa: E731
    G = G[[is_d1(s, h) and is_d1(s, a) for s, h, a in zip(G.season, G.home_id, G.away_id)]]
    R = rating_rows(G, T.drop(columns=["season"]))
    prev_w, half = CFG.get("prev_season_weight", 0.5), CFG.get("ew_halflife_days", 25)
    out = []
    for s in seasons:
        gs = G[G.season == s].sort_values("tip")
        if gs.empty:
            continue
        start = gs.date.min()
        days = pd.date_range(start, gs.date.max() + pd.Timedelta(days=1), freq=f"{REFIT_DAYS}D")
        cur_all, prev = R[R.season == s], R[R.season == s - 1]
        rest = rest_days(G[G.season == s])
        for i, d in enumerate(days):
            nxt = days[i + 1] if i + 1 < len(days) else d + pd.Timedelta(days=REFIT_DAYS)
            todo = gs[(gs.date >= d) & (gs.date < nxt)]
            if todo.empty:
                continue
            cur = cur_all[cur_all.date < d]
            fade = max(0.1, 1 - (d - start).days / CFG.get("prev_fade_days", 60))
            rows = pd.concat([prev, cur], ignore_index=True)
            if rows.empty:
                continue
            w_base = np.concatenate([np.full(len(prev), prev_w * fade), np.ones(len(cur))])
            age = (d - rows.date).dt.days.to_numpy(float)
            w_ew = w_base * np.where(np.arange(len(rows)) >= len(prev), 0.5 ** (age / half), 0.5 ** (age / half) * 0.5)
            teams = sorted(set(rows.team_id) | set(rows.opp_id) | set(todo.home_id) | set(todo.away_id))
            f0, f1 = fit(rows, w_base, teams), fit(rows, w_ew, teams)
            gp = cur.team_id.value_counts()
            out.append(features(todo, f0, f1, gp, rest))
    F = pd.concat(out, ignore_index=True)
    F["MARGIN"] = F.home_score - F.away_score
    F["TOTAL"] = F.home_score + F.away_score
    return F


def rest_days(g):
    long = pd.concat([g[["game_id", "date", "home_id"]].rename(columns={"home_id": "team"}),
                      g[["game_id", "date", "away_id"]].rename(columns={"away_id": "team"})]).sort_values("date")
    long["rest"] = long.groupby("team").date.diff().dt.days.clip(upper=7).fillna(7)
    return long.set_index(["game_id", "team"]).rest


def features(todo, f0, f1, gp, rest):
    def get(f, team):
        i = f["idx"][team]
        return f["off"][:, i], f["def"][:, i], f["tempo"][i]
    rows = []
    for g in todo.itertuples():
        r = {"game_id": g.game_id, "season": g.season, "date": g.date, "tip": g.tip, "home": g.home, "away": g.away,
             "home_id": g.home_id, "away_id": g.away_id, "neutral": g.neutral, "completed": g.completed,
             "home_score": g.home_score, "away_score": g.away_score, "HOME": 0.0 if g.neutral else 1.0}
        for tag, f in (("", f0), ("_EW", f1)):
            oh, dh, th = get(f, g.home_id)
            oa, da, ta = get(f, g.away_id)
            poss = f["tmu"] + th + ta
            ph = f["mu"][0] + oh[0] + da[0]           # points per 100, neutral floor
            pa = f["mu"][0] + oa[0] + dh[0]
            r[f"XM{tag}"] = (ph - pa) * poss / 100
            r[f"XT{tag}"] = (ph + pa) * poss / 100
            if not tag:
                r["POSS"] = poss
                for j, k in enumerate(METRICS[1:], start=1):
                    edge = (oh[j] + da[j]) - (oa[j] + dh[j])
                    r[f"D_{k[:3] if k != 'TOVR' else 'TOV'}"] = edge
                r["HOME_PTS"] = 2 * f["home"][0] * poss / 100
        r["D_REST"] = rest.get((g.game_id, g.home_id), 7) - rest.get((g.game_id, g.away_id), 7)
        r["GP_MIN"] = min(gp.get(g.home_id, 0), gp.get(g.away_id, 0))
        rows.append(r)
    return pd.DataFrame(rows)


def closing_lines(seasons):
    """Closing spread/total with prices from the ESPN archive (lines-archive release); used only to grade."""
    arch = []
    for s in seasons:
        try:
            r = requests.get(f"https://github.com/vietknguyendau/CAPn/releases/download/lines-archive/ncaab_lines_{s}.parquet", timeout=120)
            if r.status_code != 200:
                continue
            a = pd.read_parquet(io.BytesIO(r.content))
            arch.append(pd.DataFrame({"game_id": a.espn_id.astype("int64"), "home_spread": a.spread, "total_line": a.total,
                                      "price_home": a.sp_h, "price_away": a.sp_a, "price_over": a.ov, "price_under": a.un}))
        except Exception:
            pass
    if not arch:
        return pd.DataFrame(columns=["game_id", "home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"])
    return pd.concat(arch).drop_duplicates("game_id")


def clean(x):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else x


def main():
    S = current_season()
    seasons = list(range(max(2022, S - 4), S + 1))
    F = build_features(seasons)
    mf, tf = CFG["margin_features"], CFG["total_features"]
    hist = F[F.completed].dropna(subset=["MARGIN"])
    mm = Ridge(alpha=CFG.get("ridge_alpha", 1.0)).fit(hist[mf], hist.MARGIN)
    mt = Ridge(alpha=CFG.get("ridge_alpha", 1.0)).fit(hist[tf], hist.TOTAL)
    now = pd.Timestamp.now(tz="UTC")
    up = F[(~F.completed) & (F.tip > now - pd.Timedelta(hours=3)) & (F.tip < now + pd.Timedelta(days=4))].copy()
    up = up.dropna(subset=mf + tf)
    up["margin"], up["total"] = mm.predict(up[mf]), mt.predict(up[tf])
    preds = [{"home": r.home, "away": r.away, "home_n": norm(r.home), "away_n": norm(r.away),
              "gameday": r.date.strftime("%Y-%m-%d"), "neutral": bool(r.neutral),
              "margin": round(float(r.margin), 2), "total": round(float(r.total), 2)} for r in up.itertuples()]
    payload = {"sport": "ncaab", "version": CFG["version"], "trained_through": str(hist.date.max().date()),
               "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "predictions": preds, "margin": {"features": mf, "coef": [round(float(c), 4) for c in mm.coef_]},
               "total": {"features": tf, "coef": [round(float(c), 4) for c in mt.coef_]}}
    print(f"{len(preds)} upcoming games predicted; trained on {len(hist)} games through {payload['trained_through']}")
    if not (BOARD_URL and MODEL_SECRET):
        json.dump(payload, open("model_ncaab.json", "w"), indent=1)
        print("BOARD_URL or MODEL_SECRET not set: wrote model_ncaab.json")
        return
    h = {"Authorization": f"Bearer {MODEL_SECRET}"}
    if os.environ.get("VERCEL_BYPASS", "").strip():
        h["x-vercel-protection-bypass"] = os.environ["VERCEL_BYPASS"].strip()
    r = requests.post(f"{BOARD_URL}/api/model?sport=ncaab", json=payload, headers=h, timeout=60)
    print("Upload:", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    main()
