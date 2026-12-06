"""
Green Zone 2.0 math, shared by the fitting script and (line for line) by api/_gz.js on the website.

1. Each book's line and two prices imply where the market centers the result (its expected margin or total).
   We invert the outcome distribution to find that center, then take the median across books.
2. The outcome distribution around a center is learned from history: a normal curve with a spread measured
   on validation seasons, reweighted by how often each final margin actually happens (NFL key numbers 3, 7...).
3. With that, any line at any book has a win, push and loss chance, so a better number at one book shows up
   as real expected value. The model moves the market's probability only by the learned trust weight.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.special import ndtr


def cell(k, mu, sd):
    return ndtr((k + 0.5 - mu) / sd) - ndtr((k - 0.5 - mu) / sd)


def dist(mu, sd, weights=None):
    """Chance of each whole-number result given a center mu. weights[k] reweights |result| == k."""
    lo, hi = math.floor(mu - 6 * sd), math.ceil(mu + 6 * sd)
    ks = np.arange(lo, hi + 1)
    p = cell(ks, mu, sd)
    if weights is not None:
        w = np.array([weights[abs(k)] if abs(k) < len(weights) else 1.0 for k in ks])
        p = p * w
    return ks, p / p.sum()


def outcome(ks, p, side, line):
    """(win, push) for a bet. side: home/away (ks = home margin) or over/under (ks = total)."""
    if side == "home":
        v = ks + line
    elif side == "away":
        v = line - ks
    elif side == "over":
        v = ks - line
    else:
        v = line - ks
    return float(p[v > 0].sum()), float(p[v == 0].sum())


def decided(win, push):
    return win / (1 - push) if push < 1 else 0.5


def center_from_price(q, side, line, sd, weights=None):
    """The center that makes P(side wins | no push) at `line` equal q (bisection)."""
    if side in ("home", "away"):
        lo, hi = -60.0, 60.0
    else:
        lo, hi = line - 80.0, line + 80.0
    up = side in ("home", "over")          # a higher center helps home / over
    for _ in range(60):
        mid = (lo + hi) / 2
        ks, p = dist(mid, sd, weights)
        d = decided(*outcome(ks, p, side, line))
        if (d < q) == up:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def to_decimal(am):
    am = float(am)
    return 1 + am / 100 if am > 0 else 1 + 100 / abs(am)


def no_vig(pa, pb):
    a, b = 1 / to_decimal(pa), 1 / to_decimal(pb)
    return a / (a + b)


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def blend(p_mkt, p_fund, w):
    return 1 / (1 + math.exp(-(logit(p_mkt) + w * (logit(p_fund) - logit(p_mkt)))))


def ev(p_dec, push, price):
    """Expected profit per unit: win pays (decimal - 1), push refunds, loss costs 1."""
    return p_dec * (1 - push) * (to_decimal(price) - 1) - (1 - p_dec) * (1 - push)
