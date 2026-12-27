"""
Choose soccer model settings on validation seasons, then grade held-out seasons against closing odds.

  * Validation: seasons ending 2021-2023 (2020-21..2022-23). Grid over recency half-life and penalty,
    and the low-score correction rho; score = log loss of home/draw/away on EPL + UCL matches.
  * Held out: 2023-24 onward. EPL graded against Pinnacle's closing odds (football-data.co.uk), UCL against
    ESPN's closing lines where they exist. Model alone and a blend with the market
    (p = (1 - w) * market + w * model; w learned on validation EPL seasons) are compared with the market's
    no-vig odds; paper bets at the closing price when expected value >= 2%.
Writes model/config/soccer.json (settings, blend weights) and model/backtest/reports/soccer_selection.json.

Usage: SOCCER_DATA_DIR=<cache> python model/soccer/select_soccer.py
"""
from __future__ import annotations

import itertools
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import soccer_model as sm  # noqa: E402

VAL, HOLD = [2021, 2022, 2023], [2024, 2025, 2026, 2027]
GRID = {"half_life_days": [120, 240, 480], "alpha": [3e-4, 3e-3]}
RHOS = [-0.12, -0.08, -0.04, 0.0]
TARGET = {"eng.1", "uefa.champions"}
EV_MIN = 0.02
ALIAS = {"man city": "manchester city", "man united": "manchester united", "nott'm forest": "nottingham forest",
         "wolves": "wolverhampton wanderers", "spurs": "tottenham hotspur", "tottenham": "tottenham hotspur",
         "newcastle": "newcastle united", "west ham": "west ham united", "brighton": "brighton and hove albion",
         "leicester": "leicester city", "leeds": "leeds united", "sheffield united": "sheffield united",
         "luton": "luton town", "ipswich": "ipswich town", "norwich": "norwich city", "west brom": "west bromwich albion",
         "sheffield weds": "sheffield wednesday", "cardiff": "cardiff city", "huddersfield": "huddersfield town",
         "stoke": "stoke city", "swansea": "swansea city", "hull": "hull city"}


def nm(x):
    x = re.sub(r"[^a-z0-9' ]", " ", str(x).lower().replace("&", "and")).strip()
    x = " ".join(x.split())
    return ALIAS.get(x, x)


def logloss3(P, y):
    p = np.clip(P[np.arange(len(y)), y], 1e-9, 1)
    return float(-np.mean(np.log(p)))


def brier3(P, y):
    Y = np.zeros_like(P)
    Y[np.arange(len(y)), y] = 1
    return float(np.mean(np.sum((P - Y) ** 2, axis=1)))


def outcome(df):
    return np.where(df.home_score > df.away_score, 0, np.where(df.home_score == df.away_score, 1, 2))


def model_probs(df, rho):
    out = np.array([[mk["p_home"], mk["p_draw"], mk["p_away"], mk["p_over25"]] for mk in
                    (sm.markets(h, a, rho) for h, a in zip(df.xh, df.xa))])
    return out[:, :3], out[:, 3]


def american_to_p(x):
    x = pd.to_numeric(x, errors="coerce").to_numpy(float)
    return np.where(x > 0, 100 / (x + 100), np.where(x < 0, -x / (-x + 100), np.nan))


def epl_odds(seasons):
    fd = pd.concat([sm.read(f"fd_E0_{s}.parquet") for s in seasons], ignore_index=True)
    fd = fd.drop(columns=[c for c in fd.columns if c.startswith("Unnamed")]).copy()
    fd["day"] = pd.to_datetime(fd.Date, dayfirst=True, errors="coerce")
    fd["h"], fd["a"] = fd.HomeTeam.map(nm), fd.AwayTeam.map(nm)
    # closing benchmark: Pinnacle where available, else Betfair Exchange, else the market average
    def pick(*cols):
        out = pd.Series(np.nan, index=fd.index)
        for c in cols:
            if c in fd:
                out = out.fillna(pd.to_numeric(fd[c], errors="coerce"))
        return out
    fd["PSCH"], fd["PSCD"], fd["PSCA"] = pick("PSCH", "BFECH", "AvgCH"), pick("PSCD", "BFECD", "AvgCD"), pick("PSCA", "BFECA", "AvgCA")
    fd["PC>2.5"], fd["PC<2.5"] = pick("PC>2.5", "BFEC>2.5", "AvgC>2.5"), pick("PC<2.5", "BFEC<2.5", "AvgC<2.5")
    return fd[["day", "h", "a", "season", "PSCH", "PSCD", "PSCA", "PC>2.5", "PC<2.5"]]


def attach_epl(pred):
    e = pred[pred.league == "eng.1"].copy()
    e["h"], e["a"] = e.home.map(nm), e.away.map(nm)
    fd = epl_odds(sorted(e.season.unique()))
    out = e.merge(fd.drop(columns=["season"]), on=["day", "h", "a"], how="left")
    miss = out.PSCH.isna()
    if miss.any():   # kickoff dates can differ by a day between sources
        alt = e[miss.to_numpy()].assign(day=e.day[miss.to_numpy()] - pd.Timedelta(days=1)).merge(fd.drop(columns=["season"]), on=["day", "h", "a"], how="left")
        out.loc[miss, alt.columns] = alt.to_numpy()
    for c in ["PSCH", "PSCD", "PSCA", "PC>2.5", "PC<2.5"]:
        if c in out:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def no_vig3(h, d, a):
    q = np.column_stack([1 / h, 1 / d, 1 / a])
    return q / q.sum(axis=1, keepdims=True)


def roi(P, y, dec):
    """Paper bets at the given decimal prices when expected value >= 2% (best outcome per match)."""
    ev = P * dec - 1
    k = np.nanargmax(np.where(np.isfinite(ev), ev, -9), axis=1)
    best = ev[np.arange(len(k)), k]
    sel = best >= EV_MIN
    if not sel.any():
        return {"bets": 0}
    won = (k == y)[sel]
    prof = np.where(won, dec[np.arange(len(k)), k][sel] - 1, -1.0)
    rng = np.random.default_rng(3)
    boots = [prof[rng.integers(0, len(prof), len(prof))].mean() for _ in range(2000)]
    return {"bets": int(sel.sum()), "roi": round(float(prof.mean()), 4),
            "roi_90pct": [round(float(np.percentile(boots, 5)), 4), round(float(np.percentile(boots, 95)), 4)],
            "draw_share": round(float((k[sel] == 1).mean()), 2)}


def main():
    m = sm.load(range(2019, 2028))
    tgt = m.league.isin(TARGET)
    rep = {"grid": [], "chosen": None, "held_out": {}}
    best = None
    for hl, al in itertools.product(GRID["half_life_days"], GRID["alpha"]):
        P = {"half_life_days": hl, "alpha": al}
        pr = walk_target(m, VAL, P)
        y = outcome(pr)
        for rho in RHOS:
            ll = logloss3(model_probs(pr, rho)[0], y)
            rep["grid"].append({"half_life_days": hl, "alpha": al, "rho": rho, "val_log_loss": round(ll, 5), "matches": len(pr)})
            print(rep["grid"][-1], flush=True)
            if best is None or ll < best[0]:
                best = (ll, hl, al, rho, pr)
    _, hl, al, rho, val_pred = best
    rep["chosen"] = {"half_life_days": hl, "alpha": al, "rho": rho}
    # blend weight on validation EPL seasons (closing Pinnacle odds)
    ve = attach_epl(val_pred).dropna(subset=["PSCH", "PSCD", "PSCA"])
    Pm, po = model_probs(ve, rho)
    Pk = no_vig3(ve.PSCH.to_numpy(), ve.PSCD.to_numpy(), ve.PSCA.to_numpy())
    yv = outcome(ve)
    ws = np.arange(0, 1.0001, 0.05)
    w1 = float(ws[np.argmin([logloss3((1 - w) * Pk + w * Pm, yv) for w in ws])])
    ov = ve.dropna(subset=["PC>2.5", "PC<2.5"])
    w2 = 0.0
    if len(ov):
        pko = (1 / ov["PC>2.5"]) / (1 / ov["PC>2.5"] + 1 / ov["PC<2.5"])
        pmo = model_probs(ov, rho)[1]
        yo = (ov.home_score + ov.away_score > 2.5).to_numpy(float)
        lls = [-np.mean(yo * np.log(np.clip((1 - w) * pko + w * pmo, 1e-9, 1)) + (1 - yo) * np.log(np.clip(1 - ((1 - w) * pko + w * pmo), 1e-9, 1))) for w in ws]
        w2 = float(ws[int(np.argmin(lls))])
    rep["chosen"].update({"blend_1x2": w1, "blend_total": w2, "val_epl_matches_with_odds": int(len(ve))})
    # held out
    P = {"half_life_days": hl, "alpha": al}
    ho = walk_target(m, HOLD, P)
    he = attach_epl(ho).dropna(subset=["PSCH", "PSCD", "PSCA"])
    y = outcome(he)
    Pm, po = model_probs(he, rho)
    Pk = no_vig3(he.PSCH.to_numpy(), he.PSCD.to_numpy(), he.PSCA.to_numpy())
    Pb = (1 - w1) * Pk + w1 * Pm
    dec = he[["PSCH", "PSCD", "PSCA"]].to_numpy(float)
    rep["held_out"]["epl_1x2"] = {"matches": int(len(he)),
                                 "log_loss": {"model": round(logloss3(Pm, y), 4), "pinnacle_close": round(logloss3(Pk, y), 4), "blend": round(logloss3(Pb, y), 4)},
                                 "brier": {"model": round(brier3(Pm, y), 4), "pinnacle_close": round(brier3(Pk, y), 4), "blend": round(brier3(Pb, y), 4)},
                                 "bets_model_at_pinnacle_close": roi(Pm, y, dec), "bets_blend_at_pinnacle_close": roi(Pb, y, dec)}
    for s in HOLD:
        x = he[he.season == s]
        if len(x):
            yy = outcome(x)
            pm_, _ = model_probs(x, rho)
            pk_ = no_vig3(x.PSCH.to_numpy(), x.PSCD.to_numpy(), x.PSCA.to_numpy())
            rep["held_out"][f"epl_1x2_{s - 1}-{str(s)[2:]}"] = {"matches": int(len(x)), "log_loss_model": round(logloss3(pm_, yy), 4),
                                                              "log_loss_pinnacle": round(logloss3(pk_, yy), 4)}
    ot = he.dropna(subset=["PC>2.5", "PC<2.5"])
    if len(ot):
        pko = ((1 / ot["PC>2.5"]) / (1 / ot["PC>2.5"] + 1 / ot["PC<2.5"])).to_numpy()
        pmo = model_probs(ot, rho)[1]
        yo = (ot.home_score + ot.away_score > 2.5).to_numpy(float)
        P2 = np.column_stack([pmo, 1 - pmo])
        rep["held_out"]["epl_over_under_2_5"] = {"matches": int(len(ot)),
                                                  "brier_model": round(float(np.mean((pmo - yo) ** 2)), 4),
                                                  "brier_pinnacle_close": round(float(np.mean((pko - yo) ** 2)), 4),
                                                  "bets_model_at_pinnacle_close": roi(P2, (1 - yo).astype(int), ot[["PC>2.5", "PC<2.5"]].to_numpy(float))}
    # UCL against ESPN closing lines where present
    hu = ho[(ho.league == "uefa.champions")].copy()
    if "ml_h" in hu:
        hu = hu.dropna(subset=["ml_h", "ml_d", "ml_a"])
        if len(hu):
            yu = outcome(hu)
            pmu, _ = model_probs(hu, rho)
            ph, pd_, pa = american_to_p(hu.ml_h), american_to_p(hu.ml_d), american_to_p(hu.ml_a)
            pku = np.column_stack([ph, pd_, pa]); pku = pku / pku.sum(axis=1, keepdims=True)
            decu = 1 / np.column_stack([ph, pd_, pa])
            rep["held_out"]["ucl_1x2"] = {"matches": int(len(hu)), "log_loss": {"model": round(logloss3(pmu, yu), 4), "espn_close": round(logloss3(pku, yu), 4)},
                                          "bets_model_at_espn_close": roi(pmu, yu, decu)}
    rep["held_out"]["ucl_all_matches_log_loss_model"] = round(logloss3(model_probs(ho[ho.league == "uefa.champions"], rho)[0], outcome(ho[ho.league == "uefa.champions"])), 4)
    cfgp = os.path.join(os.path.dirname(HERE), "config", "soccer.json")
    cfg = json.load(open(cfgp))
    cfg.update({"half_life_days": hl, "alpha": al, "rho": rho, "blend_1x2": w1, "blend_total": w2})
    json.dump(cfg, open(cfgp, "w"), indent=2)
    json.dump(rep, open(os.path.join(os.path.dirname(HERE), "backtest", "reports", "soccer_selection.json"), "w"), indent=2)
    print(json.dumps({"chosen": rep["chosen"], "held_out": rep["held_out"]}, indent=1))


def walk_target(m, seasons, P):
    """Like soccer_model.walk, but only predicts EPL and UCL matches (fits still use every league)."""
    out = []
    for s in seasons:
        ms = m[(m.season == s) & m.league.isin(TARGET) & m.completed & m.home_score.notna()]
        if ms.empty:
            continue
        for d in sorted(ms.day.dt.to_period("W").unique()):
            start = d.start_time
            todo = ms[ms.day.dt.to_period("W") == d]
            asof = pd.Timestamp(start, tz="UTC")
            past = m[(m.tip < asof) & m.completed & m.home_score.notna() & (m.tip > asof - pd.Timedelta(days=int(P["half_life_days"] * 6)))]
            f = sm.fit(past, asof, P)
            lh, la = sm.expected(f, todo)
            out.append(todo.assign(xh=lh, xa=la))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    main()
