"""
Phase 4: do NBA prop projections beat the closing line? (research; paper only)

Rules, fixed before looking at results (Dec 17):
  * Lines: the book's main line per player, game and stat (closest to even money) from the free
    ESPN archive. Only books whose rows list the over first (Caesars 2023-24, DraftKings since
    Oct 2025); ESPN BET rows have no side order and are excluded.
  * Model odds: the Phase 3 simulation at the closing line (pushes removed), noise settings
    fitted on earlier seasons only.
  * Blend: logit(p) = logit(p_book) + a + w * (logit(p_model) - logit(p_book)), with a and w per stat
    fitted (log loss) on earlier market seasons only. 2023-24 is the first market season: it only
    trains (its numbers are shown as in-sample). Held out: Oct-Nov 2025 and 2026-27 (DraftKings).
  * Paper bet: at the CLOSING price, the side with the higher expected value, when that value is
    at least 2% (the Green Zone bar). Flat 1 unit. Pushes refund; a player who doesn't play voids.
  * Gate: a stat qualifies only if its held-out 90% range for ROI (bootstrap by game) stays above 0.
Also reported: calibration, log loss vs the book, max drawdown, sample size, always-under, and
whether the model leaned the way the line later moved (open -> close; caveat: the model uses
injury reports up to an hour before tip, which may postdate the open).

Usage: NBA_DATA_DIR=<cache> python model/props/market_test.py
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import projections as pj  # noqa: E402

DATA_DIR = os.environ.get("NBA_DATA_DIR")
MARKET_SEASONS = [2024, 2026, 2027]          # 2024-25 excluded (ESPN BET rows have no side order)
HELD_OUT = [2026, 2027]
GOOD_BOOKS = {"Caesars Sportsbook (New Jersey)", "DraftKings", "Draft Kings"}
EV_MIN = 0.02
STAT_NAMES = {"PTS": "points", "REB": "rebounds", "AST": "assists", "FG3": "threes", "PRA": "PRA"}


def implied(x):
    x = pd.to_numeric(pd.Series(x).astype(str).str.upper().replace({"EVEN": "+100"}).str.replace("+", "", regex=False),
                      errors="coerce").to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(x > 0, 100 / (x + 100), np.where(x < 0, -x / (-x + 100), np.nan))


def decimal(x):
    x = pd.to_numeric(pd.Series(x).astype(str).str.upper().replace({"EVEN": "+100"}).str.replace("+", "", regex=False),
                      errors="coerce").to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(x > 0, 1 + x / 100, np.where(x < 0, 1 + 100 / -x, np.nan))


def lines(season):
    d = pd.read_parquet(os.path.join(DATA_DIR, f"nba_props_{season}.parquet"),
                        columns=["event_id", "athlete_id", "type", "seq", "price", "price_open", "target", "target_open", "provider"])
    d = d[d.type.isin(pj.PROP_TYPES) & d.price.notna() & d.athlete_id.notna() & d.provider.isin(GOOD_BOOKS)]
    key = ["event_id", "athlete_id", "type", "target"]
    d = d[d.groupby(key).seq.transform("size") == 2].sort_values("seq")
    o, u = d.groupby(key).head(1), d.groupby(key).tail(1)
    m = o.merge(u[key + ["price", "price_open", "target_open"]], on=key, suffixes=("", "_u"))
    po, pu = implied(m.price), implied(m.price_u)
    m["p_book"] = po / (po + pu)
    qo, qu = implied(m.price_open), implied(m.price_open_u)
    m["p_book_open"] = np.where(m.target_open == m.target, qo / (qo + qu), np.nan)
    m = m[np.isfinite(m.p_book)]
    m = m.assign(dist=(m.p_book - 0.5).abs()).sort_values("dist").drop_duplicates(["event_id", "athlete_id", "type"])
    m["stat"] = m.type.map(pj.PROP_TYPES)
    m["game_id"], m["athlete_id"] = m.event_id.astype(int), m.athlete_id.astype(int)
    m["season"] = season
    return m.rename(columns={"target": "line"})[["game_id", "athlete_id", "stat", "season", "line", "price", "price_u",
                                                  "p_book", "p_book_open", "provider"]]


def noise(past):
    resid = {}
    bins = np.digitize(past.pred_min.to_numpy(), [20, 28, 34])
    for b in range(4):
        resid[b] = (past.MIN - past.pred_min).to_numpy()[bins == b].astype(np.float32)
    disp = {}
    for k in pj.STATS:
        mu, y = (past[f"rate_{k}"] * past.MIN).to_numpy(), past[k].to_numpy()
        if k == "PTS":
            (c, b), *_ = np.linalg.lstsq(np.column_stack([mu, mu ** 2]), (y - mu) ** 2, rcond=None)
            disp[k] = (float(np.clip(c, 1.0, 4.0)), float(np.clip(1 / max(b, 1e-4), 0.5, 500)))
        else:
            excess = np.mean((y - mu) ** 2) - np.mean(mu)
            disp[k] = (1.0, float(np.clip(np.mean(mu ** 2) / max(excess, 1e-6), 0.5, 500)))
    return disp, resid


def model_odds(t, L):
    out = []
    for s in MARKET_SEASONS:
        past, cur = t[t.season < s], t[t.season == s]
        # 2023-24 has no earlier projected season: its noise is fitted on itself. It only trains the blend
        # (never judged); held-out seasons use earlier seasons only.
        disp, resid = noise(past if len(past) else cur)
        x = cur.merge(L[L.season == s], on=["game_id", "athlete_id", "season"])
        for k in list(pj.STATS) + ["PRA"]:
            xk = x[x.stat == k]
            ps = []
            for i in range(0, len(xk), 4000):
                ch = xk.iloc[i:i + 4000]
                d = pj.simulate(ch, disp, resid, seed=pj.SEED + s * 1000 + i + 7919 * {"PTS": 1, "REB": 2, "AST": 3, "FG3": 4, "PRA": 5}[k])[k]
                ln = ch.line.to_numpy()[:, None]
                ps.append((d > ln).mean(axis=1) / np.maximum((d != ln).mean(axis=1), 1e-9))
            if len(xk):
                xk = xk.assign(p_model=np.concatenate(ps), y=xk[k].to_numpy())
                out.append(xk[["game_id", "athlete_id", "season", "date", "stat", "line", "price", "price_u", "p_book",
                               "p_book_open", "p_model", "y"]])
    return pd.concat(out, ignore_index=True)


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def blend(df, a, w):
    return 1 / (1 + np.exp(-(logit(df.p_book) + a + w * (logit(df.p_model) - logit(df.p_book)))))


def fit_blend(df):
    df = df[df.y != df.line]
    over = (df.y > df.line).to_numpy()
    best = (0.0, 0.0, 1e9)
    for a in np.arange(-0.3, 0.301, 0.02):
        for w in np.arange(0, 1.001, 0.05):
            p = blend(df, a, w)
            ll = -np.mean(np.where(over, np.log(p), np.log(1 - p)))
            if ll < best[2]:
                best = (round(float(a), 2), round(float(w), 2), ll)
    return best[0], best[1]


def bets(df):
    do, du = decimal(df.price), decimal(df.price_u)
    ev_o, ev_u = df.p * do - 1, (1 - df.p) * du - 1
    side_over = ev_o >= ev_u
    ev = np.where(side_over, ev_o, ev_u)
    b = df[ev >= EV_MIN].copy()
    so = side_over[ev >= EV_MIN]
    dec = np.where(so, do[ev >= EV_MIN], du[ev >= EV_MIN])
    push = b.y.to_numpy() == b.line.to_numpy()
    win = np.where(so, b.y > b.line, b.y < b.line)
    b["profit"] = np.where(push, 0.0, np.where(win, dec - 1, -1.0))
    b["side"] = np.where(so, "over", "under")
    b["ev"] = ev[ev >= EV_MIN]
    return b


def summarize(b, seed=7):
    if not len(b):
        return {"bets": 0}
    b = b.sort_values("date")
    rng = np.random.default_rng(seed)
    g = b.groupby("game_id").profit.agg(["sum", "size"])
    sums, sizes = g["sum"].to_numpy(), g["size"].to_numpy()
    boots = []
    for _ in range(2000):
        i = rng.integers(0, len(g), len(g))
        boots.append(sums[i].sum() / sizes[i].sum())
    cum = b.profit.cumsum().to_numpy()
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0], cum]))[1:] - cum)) if len(cum) else 0.0
    return {"bets": int(len(b)), "win_rate": round(float((b.profit > 0).mean()), 3),
            "roi": round(float(b.profit.mean()), 4), "roi_90pct": [round(float(np.percentile(boots, 5)), 4), round(float(np.percentile(boots, 95)), 4)],
            "units": round(float(b.profit.sum()), 1), "max_drawdown_units": round(dd, 1),
            "overs_share": round(float((b.side == "over").mean()), 2), "avg_edge": round(float(b.ev.mean()), 3)}


def scores(df, col):
    d = df[df.y != df.line]
    over = (d.y > d.line).to_numpy()
    p = np.clip(d[col].to_numpy(), 1e-4, 1 - 1e-4)
    return {"brier": round(float(np.mean((p - over) ** 2)), 4), "log_loss": round(float(-np.mean(np.where(over, np.log(p), np.log(1 - p)))), 4)}


def calibration(df):
    d = df[df.y != df.line]
    bins = pd.cut(d.p, [0, .35, .42, .47, .53, .58, .65, 1])
    return {str(k): {"n": int(len(x)), "predicted": round(float(x.p.mean()), 3), "actual": round(float((x.y > x.line).mean()), 3)}
            for k, x in d.groupby(bins, observed=True) if len(x) >= 50}


def main():
    t = pd.read_parquet(os.path.join(DATA_DIR, "projection_preds.parquet"))
    L = pd.concat([lines(s) for s in MARKET_SEASONS], ignore_index=True)
    df = model_odds(t, L)
    rep = {"rules": __doc__.split("Usage:")[0].strip(), "per_stat": {}, "pooled_held_out": {}}
    held = []
    for k in list(pj.STATS) + ["PRA"]:
        dk = df[df.stat == k]
        r = {}
        for s in MARKET_SEASONS:
            train = dk[dk.season < s] if s in HELD_OUT else dk[dk.season == s]
            if not len(train):
                continue
            a, w = fit_blend(train)
            cur = dk[dk.season == s].copy()
            cur["p"] = blend(cur, a, w)
            lab = f"{s - 1}-{str(s)[2:]}" + ("" if s in HELD_OUT else " (in-sample, trains later seasons)")
            under = cur[cur.y != cur.line]
            du = decimal(under.price_u)
            always_under = float(np.mean(np.where(under.y < under.line, du - 1, -1.0)))
            move = cur[cur.p_book_open.notna() & ((cur.p_book - cur.p_book_open).abs() > 0.01)]
            agree = float(np.mean(np.sign(move.p_model - move.p_book_open) == np.sign(move.p_book - move.p_book_open))) if len(move) else None
            r[lab] = {"lines": int(len(cur)), "blend": {"shift_a": a, "model_weight_w": w},
                      "book": scores(cur, "p_book"), "model_alone": scores(cur, "p_model"), "blended": scores(cur, "p"),
                      "paper_bets_at_close": summarize(bets(cur)), "always_under_roi": round(always_under, 4),
                      "model_lean_matched_line_move": {"lines_that_moved": int(len(move)), "share": None if agree is None else round(agree, 3)}}
            if s in HELD_OUT:
                held.append(cur)
        rep["per_stat"][STAT_NAMES[k]] = r
    H = pd.concat(held)
    for k in list(pj.STATS) + ["PRA"]:
        h = H[H.stat == k]
        sm = summarize(bets(h))
        sm["qualifies"] = bool(sm.get("bets", 0) >= 100 and sm["roi_90pct"][0] > 0)
        rep["pooled_held_out"][STAT_NAMES[k]] = {"lines": int(len(h)), "book": scores(h, "p_book"), "blended": scores(h, "p"),
                                                 "paper_bets_at_close": sm, "calibration_blended": calibration(h)}
    allb = bets(H)
    rep["pooled_held_out"]["all stats"] = summarize(allb)
    path = os.path.join(os.path.dirname(HERE), "backtest", "reports", "nba_props_market.json")
    with open(path, "w") as f:
        json.dump(rep, f, indent=2)
    print(json.dumps({k: v for k, v in rep.items() if k != "rules"}, indent=1))
    H.to_parquet(os.path.join(DATA_DIR, "market_held_out.parquet"), index=False)


if __name__ == "__main__":
    main()
