"""
Backtest datasets: one row per game with pre-game features, the result, and the closing line and prices.
Closing lines are used only to grade predictions, never as model inputs.

Standard columns: id, date, season, period (retraining step), home, away, MARGIN, TOTAL,
home_spread (home team's line, negative = favored), total_line, and American prices
price_home, price_away, price_over, price_under (NaN when unknown).
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import sys

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.dirname(HERE)
sys.path.insert(0, MODEL_DIR)

NBA_PRICES = os.path.join(MODEL_DIR, "data", "nba_prices.json")
GAME_JSON = "https://raw.githubusercontent.com/sportsdataverse/hoopR-nba-raw/main/nba/json/final/{}.json"


def _fetch_price(gid):
    """DraftKings closing line and prices from ESPN's game file (None if missing)."""
    try:
        r = requests.get(GAME_JSON.format(gid), timeout=60)
        if r.status_code != 200:
            return gid, None
        for p in sorted(r.json().get("pickcenter") or [], key=lambda x: (x.get("provider") or {}).get("priority", 99)):
            if p.get("spread") is None and p.get("overUnder") is None:
                continue
            h, a = p.get("homeTeamOdds") or {}, p.get("awayTeamOdds") or {}
            return gid, {"spread": p.get("spread"), "total": p.get("overUnder"), "sp_h": h.get("spreadOdds"),
                         "sp_a": a.get("spreadOdds"), "ov": p.get("overOdds"), "un": p.get("underOdds"),
                         "ml_h": h.get("moneyLine"), "ml_a": a.get("moneyLine")}
    except Exception:
        pass
    return gid, None


def nba_prices(game_ids, fetch_missing_since=None):
    """Saved closing lines; optionally fetch games on or after a date that aren't saved yet."""
    saved = json.load(open(NBA_PRICES)) if os.path.exists(NBA_PRICES) else {}
    if fetch_missing_since is not None:
        todo = [str(g) for g in game_ids if str(g) not in saved]
        if todo:
            with cf.ThreadPoolExecutor(16) as ex:
                for g, v in ex.map(_fetch_price, todo):
                    if v:
                        saved[g] = v
            json.dump(saved, open(NBA_PRICES, "w"), separators=(",", ":"))
    return saved


def nba_data(seasons, injury_source=None, fetch_prices=False, extra=(), with_pbp=None):
    """extra: additional feature columns to carry (candidates being tested)."""
    import nba_model as M
    if injury_source:
        M.CFG["injury_source"] = injury_source
    M.CFG["replacement_level"] = "prior_season"      # no season sees its own or later seasons' minutes
    tg, p, games, repl = M.build(seasons, with_pbp=with_pbp)
    first = min(seasons)
    g = games[games.SEASON_H > first].copy()
    recent = g[g.SEASON_H >= max(seasons)].index if fetch_prices else []
    prices = nba_prices(list(recent), fetch_missing_since=True if fetch_prices else None)
    pr = pd.DataFrame.from_dict({int(k): v for k, v in prices.items()}, orient="index")
    g = g.join(pr, how="left")
    out = pd.DataFrame({
        "id": g.index.astype(str), "date": pd.to_datetime(g.GAME_DATE_H), "season": g.SEASON_H.astype(int),
        "home": g.TEAM_H, "away": g.TEAM_A, "MARGIN": g.MARGIN.astype(float), "TOTAL": g.TOTAL.astype(float),
        "home_spread": g.get("spread"), "total_line": g.get("total"),
        "price_home": g.get("sp_h"), "price_away": g.get("sp_a"), "price_over": g.get("ov"), "price_under": g.get("un"),
    }, index=g.index)
    for c in ["home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["period"] = out.date.dt.strftime("%G-%V")      # retrain weekly
    feats = sorted(set(M.MARGIN_FEATS + M.TOTAL_FEATS) | set(extra))
    out = pd.concat([out, g[feats]], axis=1).sort_values("date").reset_index(drop=True)
    meta = {"sport": "nba", "margin_feats": M.MARGIN_FEATS, "total_feats": M.TOTAL_FEATS,
            "groups": {"margin": {"base": M.BASE_MARGIN, "travel": M.TRAVEL_MARGIN, "players": M.PLAYER_MARGIN},
                       "total": {"base": M.BASE_TOTAL, "travel": M.TRAVEL_TOTAL, "players": M.PLAYER_TOTAL}},
            "season_avg": {"margin": ["D_NET_SZN"], "total": ["ORTG_SZN_H", "DRTG_SZN_H", "ORTG_SZN_A", "DRTG_SZN_A"]},
            "efficiency": {"margin": ["D_NET_SZN", f"D_NET_L{M.ROLL}"],
                           "total": ["PACE_SZN_H", "PACE_SZN_A", "ORTG_SZN_H", "DRTG_SZN_H", "ORTG_SZN_A", "DRTG_SZN_A"]},
            "total_recenter": M.TOTAL_RECENTER, "injury_source": M.CFG["injury_source"],
            "replacement_level": M.CFG["replacement_level"],
            "config_version": M.CFG["version"]}
    return out, meta


def nfl_data(seasons):
    import nfl_model as N
    sched, pbp = N.load(seasons)
    tg = N.team_games(sched, pbp)
    rows = N.training_rows(sched, tg)
    odds = sched[["game_id", "home_spread_odds", "away_spread_odds", "over_odds", "under_odds"]]
    rows = rows.merge(odds, on="game_id", how="left")
    first = min(seasons)
    rows = rows[rows.season > first]
    out = pd.DataFrame({
        "id": rows.game_id, "date": pd.to_datetime(rows.gameday), "season": rows.season.astype(int),
        "home": rows.home, "away": rows.away, "MARGIN": rows.MARGIN.astype(float), "TOTAL": rows.TOTAL.astype(float),
        "home_spread": -rows.spread_line.astype(float), "total_line": rows.total_line.astype(float),
        "price_home": rows.home_spread_odds, "price_away": rows.away_spread_odds,
        "price_over": rows.over_odds, "price_under": rows.under_odds,
        "period": rows.season.astype(str) + "-" + rows.week.astype(int).map("{:02d}".format),
    })
    feats = sorted(set(N.MARGIN_FEATS + N.TOTAL_FEATS))
    out = pd.concat([out, rows[feats]], axis=1).sort_values("date").reset_index(drop=True)
    meta = {"sport": "nfl", "margin_feats": N.MARGIN_FEATS, "total_feats": N.TOTAL_FEATS,
            "groups": {"margin": {"epa": ["D_NET_EPA"], "success": ["D_NET_SR"], "points": ["D_PD"],
                                  "home_rest": ["HOME", "D_REST"]},
                       "total": {"epa": ["S_OFF_EPA", "S_DEF_EPA"], "pace": ["S_PLAYS"], "points": ["S_PF", "S_PA"],
                                 "dome": ["DOME"]}},
            "season_avg": {"margin": ["D_PD"], "total": ["S_PF", "S_PA"]},
            "efficiency": {"margin": ["D_NET_EPA", "D_NET_SR", "HOME"], "total": ["S_OFF_EPA", "S_DEF_EPA", "S_PLAYS"]},
            "total_recenter": None, "injury_source": "none", "config_version": N.CFG["version"]}
    return out, meta
