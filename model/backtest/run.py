"""
Walk-forward backtest for NBA and NFL. Every model is retrained each week on games played before that
week, predicts the week, and is graded against closing lines it never saw.

Usage:
  python model/backtest/run.py nba [--out report.json] [--injuries box_score|official_report] [--mode weekly|season]
  python model/backtest/run.py nfl [--out report.json]
Writes a JSON report and a Markdown summary next to it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import data as D  # noqa: E402
import metrics as X  # noqa: E402
import models as Mod  # noqa: E402

EV_THRESHOLDS = (0.0, 0.03)
EDGE_RULE = {"nba": 2.5, "nfl": 2.0}      # the board's old "edge" rule, to reproduce today's replay numbers


def recenter_shift(df, pred_total, window):
    """Before each game: the average total miss over the previous `window` games from earlier dates."""
    d = df.assign(err=df.TOTAL.to_numpy() - pred_total).sort_values("date")
    errs, dates = d.err.to_numpy(), d.date.to_numpy()
    first = np.searchsorted(dates, dates, side="left")           # index of the first game on each date
    out = np.zeros(len(d))
    for i, j in enumerate(first):
        lo = max(0, j - window)
        if j - lo >= 30:
            out[i] = errs[lo:j].mean()
    return pd.Series(out, index=d.index).reindex(df.index).to_numpy()


def walk_forward(df, meta, make_models, test_seasons, mode="weekly"):
    """Returns {model name: DataFrame of test rows with pred_margin, pred_total, sd_margin, sd_total}."""
    out = {}
    for S in test_seasons:
        season = df[df.season == S]
        steps = [season] if mode == "season" else [g for _, g in season.groupby("period", sort=True)]
        for step in steps:
            start = step.date.min()
            train = df[(df.date < start) if mode == "weekly" else (df.season < S)]
            if len(train) < 300:
                continue
            for m in make_models():
                m.fit(train)
                p = m.predict(step)
                total = p["TOTAL"]
                if getattr(m, "recenter", False):
                    allp = m.predict(df)["TOTAL"]
                    total = total + recenter_shift(df, allp, meta["total_recenter"])[step.index.map(df.index.get_loc)]
                rows = step[["id", "date", "season", "MARGIN", "TOTAL", "home_spread", "total_line",
                             "price_home", "price_away", "price_over", "price_under"]].copy()
                rows["pred_margin"], rows["pred_total"] = p["MARGIN"], total
                rows["sd_margin"], rows["sd_total"] = m.sd["MARGIN"], m.sd["TOTAL"]
                out.setdefault(m.name, []).append(rows)
        print(f"  {meta['sport']} {S}: done", flush=True)
    return {k: pd.concat(v) for k, v in out.items()}


def grade_market(r, market, sport):
    """Per-game probabilities, outcomes and best-side bets for one market ('spread' or 'total')."""
    r = r.copy()
    if market == "spread":
        r = r[r.home_spread.notna()]
        r["p_model"] = X.norm_cdf((r.pred_margin + r.home_spread) / r.sd_margin)        # home covers
        cov = r.MARGIN + r.home_spread
        r["y"] = np.where(cov > 0, 1.0, np.where(cov < 0, 0.0, 0.5))
        pa, pb = r.price_home, r.price_away
        r["edge_pts"] = r.pred_margin + r.home_spread
    else:
        r = r[r.total_line.notna()]
        r["p_model"] = X.norm_cdf((r.pred_total - r.total_line) / r.sd_total)            # over
        d = r.TOTAL - r.total_line
        r["y"] = np.where(d > 0, 1.0, np.where(d < 0, 0.0, 0.5))
        pa, pb = r.price_over, r.price_under
        r["edge_pts"] = r.pred_total - r.total_line
    pa = pd.to_numeric(pa, errors="coerce").fillna(-110)
    pb = pd.to_numeric(pb, errors="coerce").fillna(-110)
    r["price_a"], r["price_b"] = pa.to_numpy(), pb.to_numpy()
    r["p_market"] = [X.no_vig(a, b) for a, b in zip(r.price_a, r.price_b)]
    return r


def summarize(r, sport, model_name):
    """Error, probability and betting metrics for graded rows of one market."""
    decided = r[r.y != 0.5]
    res = {"games": int(len(r)), "decided": int(len(decided))}
    if not len(decided):
        return res
    res["brier"] = round(X.brier(decided.p_model, decided.y), 4)
    res["log_loss"] = round(X.log_loss(decided.p_model, decided.y), 4)
    res["brier_market"] = round(X.brier(decided.p_market, decided.y), 4)
    res["log_loss_market"] = round(X.log_loss(decided.p_market, decided.y), 4)
    gain = (decided.p_market - decided.y) ** 2 - (decided.p_model - decided.y) ** 2   # > 0 = model better
    res["brier_gain_vs_market_ci"] = X.bootstrap_ci(gain.to_numpy())
    res["calibration"] = X.calibration(decided.p_model, decided.y)
    # Edge rule from the old board (bet the model's side when 2.5+ points off the close), for reference.
    m = r[r.edge_pts.abs() >= EDGE_RULE[sport]]
    side = np.sign(m.edge_pts)
    win = np.where(m.y == 0.5, np.nan, np.where(side > 0, m.y, 1 - m.y))
    w = win[~np.isnan(win)]
    res["edge_rule"] = {"min_edge": EDGE_RULE[sport], "bets": int(len(w)), "win_rate": round(float(w.mean()), 4) if len(w) else None}
    # EV betting at the actual closing prices
    bets = {}
    for thr in EV_THRESHOLDS:
        ev_a = r.p_model * (r.price_a.map(X.american_to_decimal) - 1) - (1 - r.p_model)
        ev_b = (1 - r.p_model) * (r.price_b.map(X.american_to_decimal) - 1) - r.p_model
        pick_a = (ev_a >= ev_b) & (ev_a > thr)
        pick_b = (ev_b > ev_a) & (ev_b > thr)
        bet = r[pick_a | pick_b].sort_values("date")
        a_side = pick_a[pick_a | pick_b].loc[bet.index]
        outcome = np.where(bet.y == 0.5, 0.5, np.where(a_side, bet.y, 1 - bet.y))
        price = np.where(a_side, bet.price_a, bet.price_b)
        prof = X.bet_results(None, price, outcome)
        bets[f"ev>{thr:.0%}"] = {
            "bets": int(len(prof)), "win_rate": round(float((outcome[outcome != 0.5] == 1).mean()), 4) if (outcome != 0.5).any() else None,
            "roi": round(float(prof.mean()), 4) if len(prof) else None,
            "roi_ci": X.bootstrap_ci(prof) if len(prof) > 1 else [None, None],
            "units": round(float(prof.sum()), 2), "max_drawdown": round(X.max_drawdown(prof), 2)}
    res["bets"] = bets
    return res


def report(preds, sport):
    out = {}
    for name, r in preds.items():
        out[name] = {}
        for S, rs in list(r.groupby("season")) + [("all", r)]:
            key = str(S)
            point = {"margin": {"mae": round(X.mae(rs.pred_margin, rs.MARGIN), 3), "rmse": round(X.rmse(rs.pred_margin, rs.MARGIN), 3),
                                "bias": round(X.bias(rs.pred_margin, rs.MARGIN), 3)},
                     "total": {"mae": round(X.mae(rs.pred_total, rs.TOTAL), 3), "rmse": round(X.rmse(rs.pred_total, rs.TOTAL), 3),
                               "bias": round(X.bias(rs.pred_total, rs.TOTAL), 3)}, "games": int(len(rs))}
            lines = rs[rs.home_spread.notna()]
            if len(lines):
                point["closing_line"] = {
                    "games": int(len(lines)),
                    "margin_mae": round(X.mae(-lines.home_spread, lines.MARGIN), 3),
                    "total_mae": round(X.mae(lines.total_line, lines.TOTAL), 3),
                    "model_margin_mae_same_games": round(X.mae(lines.pred_margin, lines.MARGIN), 3),
                    "model_total_mae_same_games": round(X.mae(lines.pred_total, lines.TOTAL), 3)}
            point["spread"] = summarize(grade_market(rs, "spread", sport), sport, name)
            point["total_market"] = summarize(grade_market(rs, "total", sport), sport, name)
            out[name][key] = point
    return out


def ablation(df, meta, test_seasons):
    """Drop each feature group from the tuned ridge (trained on earlier seasons); keep a group only if
    removing it hurts in most test seasons."""
    res = {}
    full = walk_forward(df, meta, lambda: [Mod.RidgeCV(meta)], test_seasons, mode="season")["ridge (tuned)"]
    for target, groups in meta["groups"].items():
        col = "pred_margin" if target == "margin" else "pred_total"
        act = "MARGIN" if target == "margin" else "TOTAL"
        for gname, cols in groups.items():
            r = walk_forward(df, meta, lambda c=cols: [Mod.RidgeCV(meta, drop=c)], test_seasons, mode="season")["ridge (tuned)"]
            per = {}
            for S in test_seasons:
                a, b = full[full.season == S], r[r.season == S]
                if len(a):
                    per[str(S)] = round(X.mae(b[col], b[act]) - X.mae(a[col], a[act]), 3)   # > 0: removing hurts
            hurts = sum(v > 0 for v in per.values())
            res[f"{target}:{gname}"] = {"features": cols, "mae_change_when_removed": per,
                                        "keep": hurts > len(per) / 2}
    return res


def markdown(rep, meta, seasons):
    L = [f"# {meta['sport'].upper()} backtest", "",
         f"Config {meta['config_version']}, injuries from: {meta['injury_source']}. Walk-forward, retrained weekly on earlier games only.", ""]
    for S in [str(s) for s in seasons] + ["all"]:
        L += [f"## {S}", "", "| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for name, r in rep["models"].items():
            x = r.get(S)
            if not x:
                continue
            sp, tt = x["spread"], x["total_market"]
            fmt = lambda v: "–" if v is None else f"{v:+.1%}"  # noqa: E731
            L.append(f"| {name} | {x['margin']['mae']:.2f} | {x['total']['mae']:.2f} | "
                     f"{sp.get('brier', '–')} ({sp.get('brier_market', '–')}) | {tt.get('brier', '–')} ({tt.get('brier_market', '–')}) | "
                     f"{fmt(sp.get('bets', {}).get('ev>0%', {}).get('roi'))} | {fmt(tt.get('bets', {}).get('ev>0%', {}).get('roi'))} |")
        cl = next((r[S].get("closing_line") for r in rep["models"].values() if S in r and r[S].get("closing_line")), None)
        if cl:
            L += ["", f"Closing line on the same {cl['games']} games: margin MAE {cl['margin_mae']:.2f}, total MAE {cl['total_mae']:.2f}."]
        L.append("")
    if rep.get("ablation"):
        L += ["## Feature ablation (tuned ridge; MAE change when the group is removed, + means it helps)", "",
              "| Group | Per season | Keep |", "| --- | --- | --- |"]
        for g, v in rep["ablation"].items():
            L.append(f"| {g} | {', '.join(f'{k}: {d:+.3f}' for k, d in v['mae_change_when_removed'].items())} | {'yes' if v['keep'] else 'no'} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sport", choices=["nba", "nfl"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--injuries", default=None, help="nba only: box_score or official_report")
    ap.add_argument("--mode", default="weekly", choices=["weekly", "season"])
    ap.add_argument("--no-ablation", action="store_true")
    ap.add_argument("--fetch-prices", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    if a.sport == "nba":
        seasons = list(range(2021, 2028))
        df, meta = D.nba_data(seasons, injury_source=a.injuries, fetch_prices=a.fetch_prices)
        tests = [2023, 2024, 2025, 2026, 2027]
        import nba_model as M
        alpha = M.CFG["ridge_alpha"]
    else:
        import nfl_model as N
        seasons = list(range(2015, N.current_season() + 1))
        df, meta = D.nfl_data(seasons)
        tests = [s for s in seasons if s >= 2019]
        alpha = N.CFG["ridge_alpha"]
    df = df.reset_index(drop=True)
    preds = walk_forward(df, meta, lambda: Mod.lineup(meta, alpha), tests, mode=a.mode)
    # The market itself, as a baseline: closing line as the point prediction, no-vig prices as probabilities.
    mk = []
    for S in tests:
        r = df[df.season == S][["id", "date", "season", "MARGIN", "TOTAL", "home_spread", "total_line",
                                "price_home", "price_away", "price_over", "price_under"]].copy()
        r = r[r.home_spread.notna() & r.total_line.notna()]
        r["pred_margin"], r["pred_total"] = -r.home_spread, r.total_line
        r["sd_margin"], r["sd_total"] = 1e9, 1e9      # probability 0.5 before no-vig, replaced below
        mk.append(r)
    rep = {"sport": a.sport, "mode": a.mode, "config_version": meta["config_version"],
           "injury_source": meta["injury_source"], "test_seasons": tests,
           "models": report(preds, a.sport)}
    market = report({"closing line (market)": pd.concat(mk)}, a.sport)["closing line (market)"]
    for S, v in market.items():          # the market's own probabilities are its no-vig prices: no bets, Brier = market
        for k in ("spread", "total_market"):
            v[k] = {kk: v[k].get(kk) for kk in ("games", "decided", "brier_market", "log_loss_market")}
            v[k]["brier"], v[k]["log_loss"] = v[k]["brier_market"], v[k]["log_loss_market"]
    rep["models"] = {"closing line (market)": market, **rep["models"]}
    if not a.no_ablation:
        rep["ablation"] = ablation(df, meta, tests)
    rep["runtime_sec"] = round(time.time() - t0)
    out = a.out or os.path.join(HERE, "reports", f"{a.sport}_{meta['injury_source']}_{a.mode}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(rep, open(out, "w"), indent=1, default=str)
    open(out.replace(".json", ".md"), "w").write(markdown(rep, meta, tests))
    print(f"wrote {out} in {rep['runtime_sec']}s")


if __name__ == "__main__":
    main()
