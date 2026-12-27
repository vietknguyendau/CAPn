"""
Soccer model for CapNTheLines: Premier League (EPL) and Champions League (UCL).

Goals model (Dixon-Coles style): goals for each side ~ Poisson(exp(league + attack(team) + defense(opponent)
+ home advantage + new-to-league)), fit by L2-penalized Poisson regression on matches before each date
(refit weekly), recent matches weighted more (half-life in days). Ratings use ESPN results from the major
European leagues plus the Champions and Europa Leagues: ESPN team ids are shared across competitions, so
European games put every league on one scale. Home advantage is fitted separately for domestic and
European games; neutral venues get none. A low-score correction (rho) fixes the 0-0/1-0/0-1/1-1 cells.

From the two expected-goal numbers the model gives the full score grid, so any market follows:
3-way moneyline (home/draw/away), total goals at any line, handicap (spread) at any line.

  python model/soccer_model.py            -> uploads upcoming EPL and UCL predictions to /api/model?sport=epl|ucl
                                              (or writes model_soccer.json without BOARD_URL / MODEL_SECRET)
Data: the soccer-archive release (model/soccer/build_archive.py), cache SOCCER_DATA_DIR.
Hyperparameters (half-life, penalty, rho) are chosen on validation seasons by model/soccer/select_soccer.py.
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
from scipy.stats import poisson
from sklearn.linear_model import PoissonRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402

CFG = config.load("soccer")
DATA_DIR = os.environ.get("SOCCER_DATA_DIR")
REL = "https://github.com/vietknguyendau/CAPn/releases/download/soccer-archive/{}"
LEAGUES = ["eng.1", "esp.1", "ger.1", "ita.1", "fra.1", "por.1", "ned.1", "uefa.champions", "uefa.europa"]
EUROPE = {"uefa.champions", "uefa.europa"}
TARGETS = {"epl": "eng.1", "ucl": "uefa.champions"}
MAXG = 10
BOARD_URL = os.environ.get("BOARD_URL", "").rstrip("/")
MODEL_SECRET = os.environ.get("MODEL_SECRET", "").strip()


def current_season(today=None):
    t = today or dt.date.today()
    return t.year + (t.month >= 7)


def read(name):
    if DATA_DIR and os.path.exists(os.path.join(DATA_DIR, name)):
        return pd.read_parquet(os.path.join(DATA_DIR, name))
    r = requests.get(REL.format(name), timeout=120)
    if r.status_code != 200:
        return pd.DataFrame()
    df = pd.read_parquet(io.BytesIO(r.content))
    if DATA_DIR:
        os.makedirs(DATA_DIR, exist_ok=True)
        df.to_parquet(os.path.join(DATA_DIR, name), index=False)
    return df


def load(seasons):
    frames = [read(f"soccer_{lg}_{s}.parquet") for lg in LEAGUES for s in seasons]
    m = pd.concat([f for f in frames if len(f)], ignore_index=True)
    m["tip"] = pd.to_datetime(m.date, utc=True, errors="coerce")
    m["day"] = m.tip.dt.tz_convert("Europe/London").dt.tz_localize(None).dt.normalize()
    for c in ("home_score", "away_score"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m["completed"] = m.completed.astype(str).str.lower().eq("true")
    m["neutral"] = m.neutral.astype(str).str.lower().eq("true")
    m = m.dropna(subset=["tip", "home_id", "away_id"]).drop_duplicates("espn_id")
    m = m[~m.state.astype(str).isin(["STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED"])]
    # first season a team appears in a domestic league (no prior season there): shared "new to league" term
    dom = m[~m.league.isin(EUROPE)]
    seen = pd.concat([dom[["league", "season", "home_id"]].rename(columns={"home_id": "t"}),
                      dom[["league", "season", "away_id"]].rename(columns={"away_id": "t"})]).drop_duplicates()
    prev = seen.assign(season=seen.season + 1)
    first = seen.merge(prev, on=["league", "season", "t"], how="left", indicator=True)
    newset = set(map(tuple, first[(first._merge == "left_only") & (first.season > first.season.min())][["league", "season", "t"]].to_numpy()))
    m["home_new"] = [(lg, s, t) in newset for lg, s, t in zip(m.league, m.season, m.home_id)]
    m["away_new"] = [(lg, s, t) in newset for lg, s, t in zip(m.league, m.season, m.away_id)]
    return m.sort_values("tip").reset_index(drop=True)


def design(m, idx):
    """Two rows per match (home goals, away goals). Columns: attack(N) | defense(N) | home_dom | home_eur | new_att | new_def."""
    n, N = len(m), len(idx)
    hi, ai = m.home_id.map(idx).to_numpy(), m.away_id.map(idx).to_numpy()
    eur = m.league.isin(EUROPE).to_numpy()
    home = (~m.neutral.to_numpy()).astype(float)
    r = np.arange(2 * n)
    att = np.concatenate([hi, ai])
    de = N + np.concatenate([ai, hi])
    hcol = np.concatenate([np.where(eur, 2 * N + 1, 2 * N), np.full(n, 2 * N)])
    hval = np.concatenate([home, np.zeros(n)])
    newa = np.concatenate([m.home_new.to_numpy(float), m.away_new.to_numpy(float)])     # attacker is new
    newd = np.concatenate([m.away_new.to_numpy(float), m.home_new.to_numpy(float)])     # defender is new
    rows = np.concatenate([r, r, r, r, r])
    cols = np.concatenate([att, de, hcol, np.full(2 * n, 2 * N + 2), np.full(2 * n, 2 * N + 3)])
    vals = np.concatenate([np.ones(2 * n), np.ones(2 * n), hval, newa, newd])
    return sp.csr_matrix((vals, (rows, cols)), shape=(2 * n, 2 * N + 4))


def fit(past, asof, P):
    teams = sorted(set(past.home_id) | set(past.away_id))
    idx = {t: i for i, t in enumerate(teams)}
    X = design(past, idx)
    y = np.concatenate([past.home_score.to_numpy(float), past.away_score.to_numpy(float)])
    age = (asof - past.tip).dt.days.to_numpy(float)
    w = np.tile(0.5 ** (age / P["half_life_days"]), 2)
    keep = w > 1e-3
    mdl = PoissonRegressor(alpha=P["alpha"], max_iter=300).fit(X[keep], y[keep], sample_weight=w[keep])
    return {"m": mdl, "idx": idx, "N": len(teams)}


def expected(f, games):
    """Expected goals (home, away) for games; teams the fit hasn't seen get average ratings."""
    N, idx, c = f["N"], f["idx"], f["m"].coef_
    def a(t): return c[idx[t]] if t in idx else 0.0
    def d(t): return c[N + idx[t]] if t in idx else 0.0
    eur = games.league.isin(EUROPE).to_numpy()
    home = (~games.neutral.to_numpy()).astype(float)
    hadv = np.where(eur, c[2 * N + 1], c[2 * N]) * home
    lh = np.exp(f["m"].intercept_ + np.array([a(t) for t in games.home_id]) + np.array([d(t) for t in games.away_id])
                + hadv + c[2 * N + 2] * games.home_new.to_numpy(float) + c[2 * N + 3] * games.away_new.to_numpy(float))
    la = np.exp(f["m"].intercept_ + np.array([a(t) for t in games.away_id]) + np.array([d(t) for t in games.home_id])
                + c[2 * N + 2] * games.away_new.to_numpy(float) + c[2 * N + 3] * games.home_new.to_numpy(float))
    return lh, la


def grid(lh, la, rho):
    """Score grid P[i, j] (home i, away j) with the Dixon-Coles low-score correction."""
    g = np.outer(poisson.pmf(np.arange(MAXG + 1), lh), poisson.pmf(np.arange(MAXG + 1), la))
    g[0, 0] *= 1 - lh * la * rho
    g[0, 1] *= 1 + lh * rho
    g[1, 0] *= 1 + la * rho
    g[1, 1] *= 1 - rho
    g = np.clip(g, 0, None)
    return g / g.sum()


def markets(lh, la, rho):
    g = grid(lh, la, rho)
    i, j = np.indices(g.shape)
    return {"p_home": float(g[i > j].sum()), "p_draw": float(np.trace(g)), "p_away": float(g[i < j].sum()),
            "p_over25": float(g[(i + j) > 2.5].sum()), "xg_home": float(lh), "xg_away": float(la)}


def walk(m, seasons, P, refit_days=7):
    """Expected goals for every match in `seasons`, each from a fit on matches before its week."""
    out = []
    for s in seasons:
        ms = m[m.season == s]
        if ms.empty:
            continue
        start, end = ms.day.min(), ms.day.max() + pd.Timedelta(days=1)
        for d in pd.date_range(start, end, freq=f"{refit_days}D"):
            todo = ms[(ms.day >= d) & (ms.day < d + pd.Timedelta(days=refit_days))]
            if todo.empty:
                continue
            past = m[(m.tip < pd.Timestamp(d, tz="UTC")) & m.completed & m.home_score.notna()]
            past = past[past.tip > pd.Timestamp(d, tz="UTC") - pd.Timedelta(days=int(P["half_life_days"] * 6))]
            f = fit(past, pd.Timestamp(d, tz="UTC"), P)
            lh, la = expected(f, todo)
            out.append(todo.assign(xh=lh, xa=la))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def main():
    S = current_season()
    m = load(range(S - 3, S + 1))
    P = {k: CFG[k] for k in ("half_life_days", "alpha", "rho")}
    now = pd.Timestamp.now(tz="UTC")
    past = m[(m.tip < now) & m.completed & m.home_score.notna()]
    past = past[past.tip > now - pd.Timedelta(days=int(P["half_life_days"] * 6))]
    f = fit(past, now, P)
    payload = {"version": CFG["version"], "trained_through": str(past.tip.max().date()),
               "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rho": P["rho"]}
    for sport, lg in TARGETS.items():
        up = m[(m.league == lg) & (~m.completed) & (m.tip > now - pd.Timedelta(hours=2)) & (m.tip < now + pd.Timedelta(days=8))]
        preds = []
        if len(up):
            lh, la = expected(f, up)
            for r, h, a in zip(up.itertuples(), lh, la):
                mk = markets(h, a, P["rho"])
                preds.append({"home": r.home, "away": r.away, "gameday": r.tip.strftime("%Y-%m-%d"), "neutral": bool(r.neutral),
                              "xg_home": round(h, 3), "xg_away": round(a, 3), "margin": round(h - a, 3), "total": round(h + a, 3),
                              "p_home": round(mk["p_home"], 4), "p_draw": round(mk["p_draw"], 4), "p_away": round(mk["p_away"], 4)})
        body = {"sport": sport, **payload, "predictions": preds, "margin": {"features": ["xg"]}, "total": {"features": ["xg"]}}
        print(f"{sport}: {len(preds)} upcoming matches predicted (trained through {payload['trained_through']})")
        if not (BOARD_URL and MODEL_SECRET):
            json.dump(body, open(f"model_{sport}.json", "w"), indent=1)
            continue
        h = {"Authorization": f"Bearer {MODEL_SECRET}"}
        if os.environ.get("VERCEL_BYPASS", "").strip():
            h["x-vercel-protection-bypass"] = os.environ["VERCEL_BYPASS"].strip()
        r = requests.post(f"{BOARD_URL}/api/model?sport={sport}", json=body, headers=h, timeout=60)
        print("Upload:", r.status_code, r.text[:200])
        r.raise_for_status()


if __name__ == "__main__":
    main()
