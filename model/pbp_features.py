"""
Per team-game stats from ESPN play-by-play (sportsdataverse), cached as parquet.

  CLEAN   scoring margin per 48 minutes with garbage time removed (4th quarter: lead of 25+ with 12-9 min
          left, 20+ with 9-6, 10+ with 6-0; the usual public definition)
  GT_MIN  minutes of garbage time in the game
  PAR3    share of field-goal attempts that are threes
  RIM     share of field-goal attempts within 4 feet of the basket
  TRANS   share of field-goal attempts within 8 seconds of a defensive rebound or steal (transition)

Nothing here looks at games after the one being described; season-to-date averages are built later in
nba_model.team_games with the same shift-by-one rule as every other rating.
"""
from __future__ import annotations

import io
import os

import numpy as np
import pandas as pd
import requests

URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_pbp/play_by_play_{}.parquet"
COLS = ["game_id", "season_type", "period_number", "end_game_seconds_remaining", "start_game_seconds_remaining",
        "home_score", "away_score", "home_team_id", "away_team_id", "team_id", "type_text", "shooting_play",
        "points_attempted", "text", "coordinate_x_raw", "coordinate_y_raw", "sequence_number", "scoring_play", "score_value",
        "home_team_abbrev", "away_team_abbrev"]
STATS = ["CLEAN", "GT_MIN", "PAR3", "RIM", "TRANS"]


def read_pbp(season, data_dir=None):
    if data_dir:
        path = os.path.join(data_dir, f"pbp_{season}.parquet")
        if os.path.exists(path):
            return pd.read_parquet(path, columns=COLS)
    r = requests.get(URL.format(season), timeout=300)
    r.raise_for_status()
    return pd.read_parquet(io.BytesIO(r.content), columns=COLS)


def garbage(period, secs_left_game, margin):
    """Garbage time in the 4th quarter by lead and clock (overtime is never garbage time)."""
    q4 = (period == 4)
    left = secs_left_game                     # seconds left in regulation during the 4th
    lead = np.abs(margin)
    return q4 & (((left > 540) & (lead >= 25)) | ((left > 360) & (left <= 540) & (lead >= 20)) |
                 ((left <= 360) & (lead >= 10)))


def game_stats(d: pd.DataFrame) -> pd.DataFrame:
    """One row per (game, team)."""
    d = d[d.season_type == 2].sort_values(["game_id", "sequence_number"]).copy()
    d["sequence_number"] = pd.to_numeric(d.sequence_number, errors="coerce")
    d = d.sort_values(["game_id", "sequence_number"])
    for c in ["end_game_seconds_remaining", "start_game_seconds_remaining", "home_score", "away_score", "points_attempted"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["margin"] = d.home_score - d.away_score
    # Garbage state is judged on the score before each play.
    prev_margin = d.groupby("game_id").margin.shift(1).fillna(0)
    d["garb"] = garbage(d.period_number, d.start_game_seconds_remaining.fillna(d.end_game_seconds_remaining), prev_margin)
    d["dt"] = (d.start_game_seconds_remaining - d.end_game_seconds_remaining).clip(lower=0).fillna(0)
    d["dm"] = d.groupby("game_id").margin.diff().fillna(d.margin)          # home margin change on this play

    # Transition: a shot within 8 seconds of a defensive rebound or steal by the shooting team.
    ev = d.type_text.astype(str).str.lower()
    starts = ev.str.contains("defensive rebound") | ev.str.contains("steal")
    d["start_team"] = np.where(starts, d.team_id, np.nan)
    d["start_t"] = np.where(starts, d.end_game_seconds_remaining, np.nan)
    d["start_team"] = d.groupby("game_id").start_team.ffill()
    d["start_t"] = d.groupby("game_id").start_t.ffill()
    shot = d.shooting_play.astype(bool) & ~ev.str.contains("free throw")
    trans = shot & (d.start_team == d.team_id) & ((d.start_t - d.end_game_seconds_remaining) <= 8)
    # Raw coordinates are feet on a half court with the basket at (25, 0).
    x, y = pd.to_numeric(d.coordinate_x_raw, errors="coerce"), pd.to_numeric(d.coordinate_y_raw, errors="coerce")
    ok = x.between(0, 50) & y.between(-6, 94)
    dist = np.sqrt((x - 25) ** 2 + y ** 2)
    d["fga"] = shot.astype(int)
    # Older seasons leave points_attempted empty: also use the play text and the shot distance (22+ ft).
    three = (d.points_attempted == 3) | d.text.astype(str).str.contains("three point|3-pt", case=False, regex=True) \
        | (ok & (dist >= 22))
    d["fg3a"] = (shot & three).astype(int)
    d["rim"] = (shot & ok & (dist <= 4)).astype(int)
    d["trans"] = trans.astype(int)

    rows = []
    for gid, g in d.groupby("game_id"):
        clean = g[~g["garb"]]
        mins = clean.dt.sum() / 60
        gt_min = g[g["garb"]].dt.sum() / 60
        hm = clean.dm.sum() / mins * 48 if mins > 20 else np.nan
        h_id, a_id = g.home_team_id.iloc[0], g.away_team_id.iloc[0]
        for tid, ab, sign in ((h_id, g.home_team_abbrev.iloc[0], 1), (a_id, g.away_team_abbrev.iloc[0], -1)):
            t = g[g.team_id == tid]
            fga = t.fga.sum()
            rows.append({"GAME_ID": int(gid), "ESPN_ABBR": ab, "CLEAN": sign * hm if hm == hm else np.nan,
                         "GT_MIN": gt_min, "PAR3": t.fg3a.sum() / fga if fga else np.nan,
                         "RIM": t.rim.sum() / fga if fga else np.nan, "TRANS": t.trans.sum() / fga if fga else np.nan})
    return pd.DataFrame(rows)


def load_stats(seasons, data_dir=None, cache_dir=None):
    """Per (GAME_ID, ESPN_ABBR) stats for the given seasons; cached per season when cache_dir is set."""
    out = []
    for s in seasons:
        cache = os.path.join(cache_dir, f"pbp_stats_{s}.parquet") if cache_dir else None
        if cache and os.path.exists(cache) and s < max(seasons):
            out.append(pd.read_parquet(cache))
            continue
        try:
            st = game_stats(read_pbp(s, data_dir))
        except Exception as e:  # play-by-play missing for a season: features fall back to priors
            print(f"  play-by-play {s} unavailable: {e}")
            continue
        if cache:
            os.makedirs(cache_dir, exist_ok=True)
            st.to_parquet(cache, index=False)
        out.append(st)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["GAME_ID", "ESPN_ABBR"] + STATS)
