"""
Phase 2: NBA minutes forecast and role-change detector (research; nothing is uploaded).

Opportunity first: before efficiency or matchup, how many minutes will a player get tonight?
Every input is known before tip-off:
  * his own recent minutes (recency-weighted), starts, rest, return from absence;
  * teammates listed out on the official injury report published 60+ minutes before tip
    ("vacated minutes"), overall and at his position;
  * how much of his recent minutes came from teammates who were out at the time, so a boost that
    depended on an absence fades when the teammate returns (temporary vs lasting role change);
  (blowout risk from team margins was tested and dropped: no consistent gain.)
The test: walk-forward by season (train on earlier seasons only), against season average,
last-10 and last-5 minutes. Books void props when a player doesn't play, so the target is
minutes given that he played.

Usage: python model/props/minutes.py            (box scores and reports are downloaded or read
       from NBA_DATA_DIR if set; report written to model/backtest/reports/nba_minutes.json)
"""
from __future__ import annotations

import io
import json
import os
import sys

import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import nba_model as nm  # noqa: E402  (official_statuses, norm_name)

DATA_DIR = os.environ.get("NBA_DATA_DIR")
BOX_URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_player_boxscores/player_box_{}.parquet"
SEASONS = [2022, 2023, 2024, 2025, 2026, 2027]
TEST = [int(x) for x in os.environ.get("TEST_SEASONS", "2024,2025,2026,2027").split(",")]
QUICK = os.environ.get("QUICK", "0") == "1"   # predictions only: no ablation, report not overwritten
POS = {"G": "G", "PG": "G", "SG": "G", "F": "F", "SF": "F", "PF": "F", "C": "C"}
ROT_MIN = 10.0      # a teammate counts toward vacated minutes if his recent average is at least this
HALF = {"EW3": 3, "EW7": 7, "EW15": 15}

GROUPS = {
    "recent": ["MIN_EW3", "MIN_EW7", "MIN_EW15", "MIN_SZN", "MIN_L5", "MIN_L10", "MIN_LAST", "MIN_PREV"],
    "starts": ["GS_L10", "GS_LAST"],
    "rest": ["DAYS_OFF", "B2B", "MISSED_STREAK", "GP_SZN", "TEAM_GP"],
    "availability": ["VAC_PRE", "VAC_PRE_POS", "VAC_RECENT", "VAC_DELTA", "OWN_STATUS"],
}
# Dropped after the Dec 17 ablation (no consistent gain in held-out seasons): blowout risk from team
# point margins (MARGIN_GAP, HOME): +0.004, -0.000, -0.010, +0.007 minutes by season.


def read(name, url):
    if DATA_DIR and os.path.exists(os.path.join(DATA_DIR, name)):
        return pd.read_parquet(os.path.join(DATA_DIR, name))
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    return pd.read_parquet(io.BytesIO(r.content))


def load_box():
    frames = []
    for s in SEASONS:
        b = read(f"pbox_{s}.parquet", BOX_URL.format(s))
        b["season"] = s
        frames.append(b)
    b = pd.concat(frames, ignore_index=True)
    b = b[b.season_type.isin([2, 3])].copy()
    b["date"] = pd.to_datetime(b.game_date).dt.normalize()
    b["MIN"] = pd.to_numeric(b.minutes, errors="coerce")
    b["played"] = (~b.did_not_play.fillna(False)) & (b.MIN.fillna(0) > 0)
    b["pos"] = b.athlete_position_abbreviation.map(POS).fillna("F")
    b["GS"] = b.starter.fillna(False).astype(int)
    b["name"] = b.athlete_display_name.map(nm.norm_name)
    b = b.sort_values(["date", "game_id"]).drop_duplicates(["game_id", "athlete_id"])
    return b


def team_games(b):
    t = b.groupby(["team_id", "game_id"], as_index=False).agg(
        date=("date", "first"), season=("season", "first"), home=("home_away", "first"),
        pts=("team_score", "first"), opp=("opponent_team_score", "first"), opp_id=("opponent_team_id", "first"))
    t = t.sort_values(["team_id", "date"])
    t["tidx"] = t.groupby("team_id").cumcount()
    t["margin"] = pd.to_numeric(t.pts, errors="coerce") - pd.to_numeric(t.opp, errors="coerce")
    # prior average margin this season (blowout risk input), shrunk toward 0 early on
    g = t.groupby(["team_id", "season"]).margin
    t["MARG_PRIOR"] = (g.cumsum() - t.margin) / (g.cumcount() + 5)
    t["date_prev"] = t.groupby("team_id").date.shift(1)
    t["B2B"] = ((t.date - t.date_prev).dt.days == 1).astype(int)
    opp = t[["team_id", "game_id", "MARG_PRIOR"]].rename(columns={"team_id": "opp_id", "MARG_PRIOR": "OPP_MARG"})
    t = t.merge(opp, on=["opp_id", "game_id"], how="left")
    t["MARGIN_GAP"] = (t.MARG_PRIOR - t.OPP_MARG).abs()
    t["HOME"] = (t.home == "home").astype(int)
    return t


def player_history(b, t):
    """Per player-game, from his earlier games only."""
    p = b[b.played].merge(t[["team_id", "game_id", "tidx"]], on=["team_id", "game_id"]).sort_values(["athlete_id", "date"])
    num = lambda c: pd.to_numeric(p[c], errors="coerce").fillna(0)  # noqa: E731
    p["USG"] = num("field_goals_attempted") + 0.44 * num("free_throws_attempted") + num("turnovers")
    p["AST"], p["REB"] = num("assists"), num("rebounds")
    g = p.groupby("athlete_id")
    for c in ("USG", "AST", "REB"):   # per-game volume, used for what absent teammates leave behind (Phase 3)
        p[f"{c}_EW_after"] = g[c].transform(lambda s: s.ewm(halflife=7).mean())
    for k, h in HALF.items():
        p[f"MIN_{k}_after"] = g.MIN.transform(lambda s, h=h: s.ewm(halflife=h).mean())
        p[f"MIN_{k}"] = g[f"MIN_{k}_after"].shift(1)
    p["MIN_L5"] = g.MIN.transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    p["MIN_L10"] = g.MIN.transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    p["MIN_LAST"] = g.MIN.shift(1)
    gs = p.groupby(["athlete_id", "season"])
    p["GP_SZN"] = gs.cumcount()
    p["MIN_SZN_raw"] = (gs.MIN.cumsum() - p.MIN) / p.GP_SZN.replace(0, np.nan)
    # last season's average, to steady the first weeks of a season
    prev = p.groupby(["athlete_id", "season"]).MIN.mean().rename("MIN_PREV").reset_index()
    prev["season"] += 1
    p = p.merge(prev, on=["athlete_id", "season"], how="left")
    w = p.GP_SZN / (p.GP_SZN + 8)
    p["MIN_SZN"] = np.where(p.GP_SZN > 0, w * p.MIN_SZN_raw.fillna(0) + (1 - w) * p.MIN_PREV.fillna(p.MIN_SZN_raw),
                            p.MIN_PREV)
    g = p.groupby("athlete_id")
    p["GS_L10"] = g.GS.transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    p["GS_LAST"] = g.GS.shift(1)
    p["DAYS_OFF"] = (p.date - g.date.shift(1)).dt.days.clip(upper=30)
    # team games missed right before this one (same team)
    p["MISSED_STREAK"] = (p.tidx - g.tidx.shift(1) - 1).where(p.team_id == g.team_id.shift(1)).clip(lower=0, upper=40)
    p["TEAM_GP"] = p.groupby(["athlete_id", "team_id"]).cumcount()
    return p


def vacated(b, t, p):
    """Minutes left open by rotation teammates: from pre-game reports (today) and actual absences (past)."""
    # each player's recency-weighted minutes after each played game, to read as of a later date
    ew = p[["athlete_id", "date", "MIN_EW7_after", "USG_EW_after", "AST_EW_after", "REB_EW_after", "pos", "name", "team_id", "season"]].rename(
        columns={"MIN_EW7_after": "EW", "team_id": "last_team", "season": "last_season"})
    # candidates: anyone who played for the team in its previous 10 games
    played = p[["athlete_id", "team_id", "tidx"]]
    cand = pd.concat([played.assign(tidx=played.tidx + k) for k in range(1, 11)]).drop_duplicates()
    cand = cand.merge(t[["team_id", "tidx", "game_id", "date", "season"]], on=["team_id", "tidx"])
    cand = cand.sort_values("date")
    ew = ew.sort_values("date")
    cand = pd.merge_asof(cand, ew, on="date", by="athlete_id", allow_exact_matches=False, direction="backward")
    # still on this team (last game was for it) and in the same season: traded or departed players don't count
    cand = cand[(cand.EW >= ROT_MIN) & (cand.last_team == cand.team_id) & (cand.last_season == cand.season)]
    today = b[b.played][["game_id", "athlete_id"]].assign(in_game=1)
    cand = cand.merge(today, on=["game_id", "athlete_id"], how="left")
    cand["out_actual"] = cand.in_game.isna().astype(float)
    st = nm.official_statuses(SEASONS)
    cand = cand.merge(st.rename(columns={"gdate": "date"}), on=["date", "name"], how="left")
    cand["w"] = cand.w.fillna(0.0)
    cand["vac_pre"] = cand.w * cand.EW
    cand["vac_act"] = cand.out_actual * cand.EW
    for c in ("USG", "AST", "REB"):
        cand[f"vac_{c.lower()}"] = cand.w * cand[f"{c}_EW_after"]
    return cand


def build(b=None):
    """b: box rows (load_box()); live use appends tonight's games as played rows with zero stats,
    whose features then come from earlier games only."""
    b = load_box() if b is None else b
    t = team_games(b)
    p = player_history(b, t)
    cand = vacated(b, t, p)
    # team and position totals, then remove the player's own share
    tot = cand.groupby(["game_id", "team_id"]).agg(V_PRE=("vac_pre", "sum"), V_ACT=("vac_act", "sum"), V_USG=("vac_usg", "sum"),
                                                     V_AST=("vac_ast", "sum"), V_REB=("vac_reb", "sum")).reset_index()
    pos = cand.groupby(["game_id", "team_id", "pos"]).agg(VP_PRE=("vac_pre", "sum")).reset_index()
    own = cand[["game_id", "athlete_id", "vac_pre", "vac_act", "w", "vac_usg", "vac_ast", "vac_reb"]]
    p = p.merge(tot, on=["game_id", "team_id"], how="left").merge(pos, on=["game_id", "team_id", "pos"], how="left")
    p = p.merge(own, on=["game_id", "athlete_id"], how="left")
    for c in ["V_PRE", "V_ACT", "VP_PRE", "vac_pre", "vac_act", "w", "V_USG", "V_AST", "V_REB", "vac_usg", "vac_ast", "vac_reb"]:
        p[c] = p[c].fillna(0.0)
    for c in ("USG", "AST", "REB"):   # teammates' expected volume missing tonight (report-weighted), excluding his own
        p[f"VAC_{c}"] = p[f"V_{c}"] - p[f"vac_{c.lower()}"]
    p["VAC_PRE"] = p.V_PRE - p.vac_pre
    p["VAC_PRE_POS"] = p.VP_PRE - p.vac_pre
    p["VAC_ACT"] = p.V_ACT - p.vac_act
    p["OWN_STATUS"] = p.w
    p = p.sort_values(["athlete_id", "date"])
    p["VAC_RECENT"] = p.groupby("athlete_id").VAC_ACT.transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    p["VAC_DELTA"] = p.VAC_PRE - p.VAC_RECENT
    p = p.merge(t[["team_id", "game_id", "B2B", "MARGIN_GAP", "HOME"]], on=["team_id", "game_id"], how="left")
    return p


def fit(train, feats):
    m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=0.05,
                                      max_leaf_nodes=31, min_samples_leaf=80, l2_regularization=1.0, random_state=7)
    m.fit(train[feats], train.MIN)
    return m


def evaluate(p, props_keys=None):
    p = p[p.MIN_EW7.notna()].copy()
    feats_all = [f for g in GROUPS.values() for f in g]
    out = {"seasons": {}, "ablation": {}, "role_change": {}}
    preds = []
    for s in TEST:
        tr, te = p[p.season < s], p[p.season == s].copy()
        te = te[te.MIN_SZN.notna()]
        te["pred"] = fit(tr, feats_all).predict(te[feats_all])
        preds.append(te)
    allp = pd.concat(preds)
    allp["has_prop"] = False
    if props_keys is not None:
        allp["has_prop"] = allp.set_index(["game_id", "athlete_id"]).index.isin(props_keys)

    def mae(df, col):
        return float((df[col] - df.MIN).abs().mean())

    subsets = {"rotation (recent avg 15+ min)": allp[allp.MIN_EW7 >= 15], "players with a prop line": allp[allp.has_prop]}
    for name, df in subsets.items():
        if not len(df):
            continue
        rows = {}
        for s, x in df.groupby("season"):
            rows[f"{s - 1}-{str(s)[2:]}"] = {"n": int(len(x)), "model": round(mae(x, "pred"), 3),
                                              "season_avg": round(mae(x, "MIN_SZN"), 3),
                                              "last_10": round(mae(x, "MIN_L10"), 3), "last_5": round(mae(x, "MIN_L5"), 3)}
        rows["all"] = {"n": int(len(df)), "model": round(mae(df, "pred"), 3), "season_avg": round(mae(df, "MIN_SZN"), 3),
                       "last_10": round(mae(df, "MIN_L10"), 3), "last_5": round(mae(df, "MIN_L5"), 3)}
        out["seasons"][name] = rows

    # ablation: drop one group at a time (on the rotation subset, all test seasons)
    rot_mask = lambda df: df[df.MIN_EW7 >= 15]  # noqa: E731
    base = mae(rot_mask(allp), "pred")
    for gname, gf in ([] if QUICK else GROUPS.items()):
        if gname == "recent":
            continue
        feats = [f for f in feats_all if f not in gf]
        errs = []
        for s in TEST:
            tr, te = p[p.season < s], p[(p.season == s) & p.MIN_SZN.notna()].copy()
            te["pred2"] = fit(tr, feats).predict(te[feats])
            errs.append(rot_mask(te))
        e = pd.concat(errs)
        full = rot_mask(allp)
        per = {}
        for ss in TEST:
            a_, f_ = e[e.season == ss], full[full.season == ss]
            per[f"{ss - 1}-{str(ss)[2:]}"] = round(mae(a_, "pred2") - mae(f_, "pred"), 3)
        out["ablation"][f"without {gname}"] = {"mae": round(mae(e, "pred2"), 3), "change_vs_full": round(mae(e, "pred2") - base, 3),
                                               "change_by_season": per}
    out["ablation"]["full model"] = {"mae": round(base, 3)}

    # role-change situations
    r = rot_mask(allp)
    cases = {
        "teammate out tonight (5+ vacated min)": r[r.VAC_PRE >= 5],
        "boost ending (recent minutes came from absences, teammate back)": r[(r.VAC_RECENT >= 8) & (r.VAC_PRE < 2)],
        "first game back from 3+ missed games": r[r.MISSED_STREAK >= 3],
        "lasting change (recent minutes 5+ above season, not from absences)": r[((r.MIN_EW3 - r.MIN_SZN) >= 5) & (r.VAC_RECENT < 5) & (r.VAC_PRE < 5)],
    }
    for name, x in cases.items():
        out["role_change"][name] = {"n": int(len(x)), "model": round(mae(x, "pred"), 3), "season_avg": round(mae(x, "MIN_SZN"), 3),
                                    "last_5": round(mae(x, "MIN_L5"), 3),
                                    "actual_minus_season_avg": round(float((x.MIN - x.MIN_SZN).mean()), 2),
                                    "model_minus_season_avg": round(float((x.pred - x.MIN_SZN).mean()), 2)}
    return out, allp


def prop_keys():
    keys = set()
    for s in TEST:
        f = os.path.join(DATA_DIR or "", f"nba_props_{s}.parquet")
        if DATA_DIR and os.path.exists(f):
            d = pd.read_parquet(f, columns=["event_id", "athlete_id", "type"])
            d = d[d.type.isin(["Total Points", "Total Rebounds", "Total Assists"]) & d.athlete_id.notna()]
            keys |= set(zip(d.event_id.astype(int), d.athlete_id.astype(int)))
    return keys or None


def main():
    p = build()
    p["game_id"] = p.game_id.astype(int)
    p["athlete_id"] = p.athlete_id.astype(int)
    out, allp = evaluate(p, prop_keys())
    if not QUICK:
        path = os.path.join(os.path.dirname(HERE), "backtest", "reports", "nba_minutes.json")
        with open(path, "w") as f:
            json.dump(out, f, indent=2)
    print(json.dumps(out["seasons"], indent=1))
    if DATA_DIR:
        allp.to_parquet(os.path.join(DATA_DIR, "minutes_preds.parquet"), index=False)


if __name__ == "__main__":
    main()
