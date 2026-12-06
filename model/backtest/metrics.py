"""Scoring used by every backtest, so every model is graded the same way."""
from __future__ import annotations

import math

import numpy as np


def american_to_decimal(price):
    price = float(price)
    return 1 + price / 100 if price > 0 else 1 + 100 / abs(price)


def implied(price):
    return 1 / american_to_decimal(price)


def no_vig(price_a, price_b):
    """Two-way no-vig probability of side A (0.5 when a price is missing)."""
    if price_a is None or price_b is None or (isinstance(price_a, float) and math.isnan(price_a)) \
            or (isinstance(price_b, float) and math.isnan(price_b)):
        return 0.5
    a, b = implied(price_a), implied(price_b)
    return a / (a + b)


def norm_cdf(x):
    from scipy.special import ndtr
    return ndtr(np.asarray(x, float))


def mae(pred, actual):
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(pred))))


def rmse(pred, actual):
    return float(np.sqrt(np.mean((np.asarray(actual) - np.asarray(pred)) ** 2)))


def bias(pred, actual):
    return float(np.mean(np.asarray(pred) - np.asarray(actual)))


def brier(p, y):
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2))


def log_loss(p, y, eps=1e-6):
    p = np.clip(np.asarray(p, float), eps, 1 - eps)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def calibration(p, y, bins=10):
    """Predicted vs. actual hit rate in equal-width probability bins (only bins with games)."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi) if hi < 1 else (p >= lo) & (p <= hi)
        if m.sum():
            out.append({"bin": [round(lo, 2), round(hi, 2)], "n": int(m.sum()),
                        "predicted": round(float(p[m].mean()), 4), "actual": round(float(y[m].mean()), 4)})
    return out


def bet_results(prob, price, outcome):
    """Flat 1-unit bets. outcome: 1 win, 0 loss, 0.5 push. Returns profit per bet in units."""
    dec = np.array([american_to_decimal(x) for x in price])
    o = np.asarray(outcome, float)
    return np.where(o == 0.5, 0.0, np.where(o == 1, dec - 1, -1.0))


def max_drawdown(profits):
    """Largest peak-to-trough drop in cumulative units, in betting order."""
    if len(profits) == 0:
        return 0.0
    c = np.cumsum(profits)
    peak = np.maximum.accumulate(np.concatenate([[0.0], c]))[1:]
    return float(np.max(peak - c))


def bootstrap_ci(values, stat=np.mean, n=2000, seed=7, alpha=0.05):
    """Percentile bootstrap interval, resampling games."""
    v = np.asarray(values, float)
    if len(v) < 2:
        return [None, None]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(v), (n, len(v)))
    s = np.array([stat(v[i]) for i in idx])
    return [round(float(np.quantile(s, alpha / 2)), 4), round(float(np.quantile(s, 1 - alpha / 2)), 4)]
