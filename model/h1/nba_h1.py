"""
NBA first-half (1H) analysis, chronological.

Benchmarks for each game's 1H total and 1H home margin:
  MKT   the closing full-game line split into a first half (share fitted on earlier seasons)
  MOD   our own full-game projection split the same way
  MKT+T the market split plus each team's start-of-game tendency so far this season (fast/slow starters)
No free source has past 1H lines, so the bar is the market split, which is roughly how books seed 1H lines.

Usage: python nba_h1.py <data dir> <prices.json,...> <repo model dir> <out.json>
"""
import json
import os
import re
import sys

DATA, PRICES, REPO, OUT = sys.argv[1:5]
os.environ["NBA_DATA_DIR"] = DATA
sys.path[:0] = [os.path.join(REPO, "totals"), REPO]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import features as F  # noqa: E402
import totals_model as T  # noqa: E402

prices = {}
for p in PRICES.split(","):
    prices.update({k: v for k, v in json.load(open(p)).items() if v})

# ---- first-half scores from ESPN linescores
rows = []
for y in range(2022, 2028):
    s = pd.read_parquet(f"{DATA}/nba_schedule_{y}.parquet")
    s = s[(s.status_type_completed == True) & (s.season_type == 2)]  # noqa: E712
    for _, r in s.iterrows():
        hq = [float(v) for v in re.findall(r"'value': ([\d.]+)", str(r.home_linescores))]
        aq = [float(v) for v in re.findall(r"'value': ([\d.]+)", str(r.away_linescores))]
        if len(hq) < 4 or len(aq) < 4:
            continue
        rows.append({"GAME_ID": int(r.game_id), "H1_H": hq[0] + hq[1], "H1_A": aq[0] + aq[1],
                     "REG_H": sum(hq[:4]), "REG_A": sum(aq[:4]), "OT": len(hq) > 4})
h1 = pd.DataFrame(rows).set_index("GAME_ID")

g = F.build(list(range(2021, 2028)))
g = g[g.SEASON > 2021].join(h1, how="inner")
g["H1_TOT"] = g.H1_H + g.H1_A
g["H1_MAR"] = g.H1_H - g.H1_A
g["MAR"] = g.PTS_H - g.PTS_A
g["CL_TOT"] = [(prices.get(str(i)) or {}).get("total") for i in g.index]
g["CL_MAR"] = [-(prices.get(str(i)) or {}).get("spread") if (prices.get(str(i)) or {}).get("spread") is not None
               else np.nan for i in g.index]
g = g.sort_values("DATE")

# our full-game projection (Phase 2 production) and a matching margin projection
pj = T.project(g)
g["MOD_TOT"] = pj.total
b = T.baseline(g)
mar = b.poss * (b.ortg_h - b.ortg_a) / 100
hca = (g.MAR - mar).shift(1).rolling(400, min_periods=100).mean().fillna(2.0)   # home edge, past games only
g["MOD_MAR"] = mar + hca

# ---- team start-of-game tendencies, before each game (shrunk toward 0)
def tendencies(g, share_t, slope_m, K):
    """For each team: points it scores/allows in 1H beyond share x full game, and 1H margin beyond slope x full."""
    t = []
    for side, opp in (("H", "A"), ("A", "H")):
        sign = 1 if side == "H" else -1
        t.append(pd.DataFrame({
            "GAME_ID": g.index, "DATE": g.DATE, "SEASON": g.SEASON, "TEAM": g[f"TEAM_{side}"], "SIDE": side,
            "XS": g[f"H1_{side}"] - share_t * g[f"REG_{side}"],          # own scoring, 1H minus expected share
            "XA": g[f"H1_{opp}"] - share_t * g[f"REG_{opp}"],            # allowed
            "XM": sign * (g.H1_MAR - slope_m * (g.REG_H - g.REG_A)),     # margin
        }))
    t = pd.concat(t).sort_values("DATE")
    grp = t.groupby(["TEAM", "SEASON"])
    for c in ["XS", "XA", "XM"]:
        s = grp[c].transform(lambda x: x.shift(1).expanding().sum()).fillna(0)
        n = grp.cumcount()
        t[f"{c}_T"] = s / (n + K)
    out = {}
    for side in ("H", "A"):
        x = t[t.SIDE == side].set_index("GAME_ID")
        out[side] = x
    tot = out["H"].XS_T + out["H"].XA_T + out["A"].XS_T + out["A"].XA_T
    mar = out["H"].XM_T - out["A"].XM_T
    return tot.reindex(g.index), mar.reindex(g.index)


def split_params(train):
    """1H share of regulation points, and 1H margin vs full-game projection (intercept, slope)."""
    share = train.H1_TOT.sum() / (train.REG_H + train.REG_A).sum()
    share_close = np.polyfit(train.CL_TOT, train.H1_TOT, 1) if train.CL_TOT.notna().sum() > 200 else None
    return share, share_close


def mae(a, b):
    m = a.notna() & b.notna()
    return float((a[m] - b[m]).abs().mean()), int(m.sum())


report = {"shares": {}, "seasons": {}}
for S in sorted(g.SEASON.unique()):
    x = g[g.SEASON == S]
    report["shares"][int(S)] = {
        "h1_share_of_regulation_points": round(float(x.H1_TOT.sum() / (x.REG_H + x.REG_A).sum()), 4),
        "h1_margin_slope_on_full_margin": round(float(np.polyfit(x.MAR, x.H1_MAR, 1)[0]), 3),
        "h1_total_sd": round(float(x.H1_TOT.std()), 2), "h1_margin_sd": round(float(x.H1_MAR.std()), 2)}

for S in (2026, 2027):
    tr = g[(g.SEASON < S) & g.CL_TOT.notna() & g.CL_MAR.notna()]
    share = g[g.SEASON < S]
    share = share.H1_TOT.sum() / (share.REG_H + share.REG_A).sum()
    b_t, a_t = np.polyfit(tr.CL_TOT, tr.H1_TOT, 1)            # market total -> 1H total
    b_m, a_m = np.polyfit(tr.CL_MAR, tr.H1_MAR, 1)            # market margin -> 1H margin
    bm_t, am_t = np.polyfit(g[g.SEASON < S].MOD_TOT, g[g.SEASON < S].H1_TOT, 1)
    bm_m, am_m = np.polyfit(g[g.SEASON < S].MOD_MAR, g[g.SEASON < S].H1_MAR, 1)
    te = g[(g.SEASON == S) & g.CL_TOT.notna() & g.CL_MAR.notna()].copy()
    te["MKT_T"] = a_t + b_t * te.CL_TOT
    te["MKT_M"] = a_m + b_m * te.CL_MAR
    te["NAIVE_T"] = te.CL_TOT / 2
    te["NAIVE_M"] = te.CL_MAR / 2
    te["MOD_T"] = am_t + bm_t * te.MOD_TOT
    te["MOD_M"] = am_m + bm_m * te.MOD_MAR

    # tendency strength chosen on training seasons only: shrink K and weight w
    best = None
    for K in (10, 20, 40, 80):
        tt, tm = tendencies(g, share, b_m, K)
        trn = tr.copy()
        trn["rt"] = trn.H1_TOT - (a_t + b_t * trn.CL_TOT)
        trn["rm"] = trn.H1_MAR - (a_m + b_m * trn.CL_MAR)
        for w in (0.0, 0.25, 0.5, 0.75, 1.0):
            e = (trn.rt - w * tt.loc[trn.index]).abs().mean() + (trn.rm - w * tm.loc[trn.index]).abs().mean()
            if best is None or e < best[0]:
                best = (e, K, w)
    _, K, w = best
    tt, tm = tendencies(g, share, b_m, K)
    te["TEN_T"] = te.MKT_T + w * tt.loc[te.index]
    te["TEN_M"] = te.MKT_M + w * tm.loc[te.index]
    # also the unfitted full-strength version, to show what raw "fast starter" trends do
    tt20, tm20 = tendencies(g, share, b_m, 20)
    te["RAW_T"] = te.MKT_T + tt20.loc[te.index]
    te["RAW_M"] = te.MKT_M + tm20.loc[te.index]

    label = f"{S - 1}-{S - 2000:02d}"
    res = {"games": len(te), "split": {"total": [round(a_t, 2), round(b_t, 4)], "margin": [round(a_m, 2), round(b_m, 4)]},
           "tendency_fit": {"K": K, "weight": w}}
    for k, (pt, pm) in {"Closing line split (fitted)": ("MKT_T", "MKT_M"), "Closing line / 2": ("NAIVE_T", "NAIVE_M"),
                        "Our model split": ("MOD_T", "MOD_M"), "Closing split + fitted team tendencies": ("TEN_T", "TEN_M"),
                        "Closing split + raw team tendencies": ("RAW_T", "RAW_M")}.items():
        res[k] = {"total_mae": round(mae(te[pt], te.H1_TOT)[0], 3), "margin_mae": round(mae(te[pm], te.H1_MAR)[0], 3)}
    # Would tendencies move a 1H line? share of games where the fitted adjustment is 1+ point
    res["games_moved_1pt_total"] = round(float((w * tt.loc[te.index]).abs().ge(1).mean()), 3)
    res["games_moved_1pt_margin"] = round(float((w * tm.loc[te.index]).abs().ge(1).mean()), 3)
    # residual spread around the market split (what a 1H simulator must reproduce)
    res["h1_total_resid_sd"] = round(float((te.H1_TOT - te.MKT_T).std()), 2)
    res["h1_margin_resid_sd"] = round(float((te.H1_MAR - te.MKT_M).std()), 2)
    # 1H tie rate (a 1H spread of 0 / moneyline draw matters)
    res["h1_tie_rate"] = round(float((te.H1_MAR == 0).mean()), 3)
    # side test: when the raw tendency disagrees with the split by 1.5+, does the 1H result follow it?
    for nm, adj, act, base in (("total", tt20, "H1_TOT", "MKT_T"), ("margin", tm20, "H1_MAR", "MKT_M")):
        a = adj.loc[te.index]
        pick = te[a.abs() >= 1.5]
        hit = ((pick[act] - pick[base]) * np.sign(a.loc[pick.index]) > 0).mean()
        res[f"raw_tendency_1.5pt_{nm}"] = {"games": len(pick), "followed_tendency": round(float(hit), 3)}
    report["seasons"][label] = res
    print(label, json.dumps(res, indent=1))

print(json.dumps(report["shares"], indent=1))
json.dump(report, open(OUT, "w"), indent=1)
g[["DATE", "SEASON", "TEAM_H", "TEAM_A", "H1_H", "H1_A", "REG_H", "REG_A", "PTS_H", "PTS_A", "CL_TOT", "CL_MAR",
   "MOD_TOT", "MOD_MAR"]].to_csv(OUT.replace(".json", "_rows.csv"))
