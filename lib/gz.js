// Green Zone 2.0: shared by the website (browser) and the API (ledger). Mirrors model/greenzone/gz.py.
// The settings below are model/config/greenzone.json, learned on earlier seasons and locked (test/api.test.js
// checks they match). Regenerate by running model/greenzone/fit.py, then copying the numbers here.
export const GZ_CONFIG = {
 "version": "gz-1.3",
 "locked_at": "2026-12-06",
 "rules": {
  "ev_min_default": 0.02,
  "ev_low_min": 0.0,
  "low_sd_factor": 1.2,
  "min_books": 3,
  "max_odds_age_min": {
   "nba": 90,
   "nfl": 180,
   "ncaaf": 180,
   "nhl": 90,
   "ncaab": 120,
   "epl": 90,
   "ucl": 90
  },
  "max_injury_age_min": 120
 },
 "nba": {
  "sd_market_margin": 12.48,
  "sd_market_total": 18.25,
  "sd_model_margin": 12.965,
  "sd_model_total": 19.13,
  "margin_weights": [
   0.0549,
   0.8198,
   0.9822,
   1.0371,
   1.0691,
   1.1519,
   1.2589,
   1.0449,
   1.4105,
   1.3658,
   0.9998,
   1.2381,
   0.9505,
   0.924,
   1.1635,
   0.7902,
   0.6951,
   0.7229,
   0.965,
   0.9856,
   1.15,
   1.1843,
   0.6094,
   0.9636,
   0.8028,
   1.1928,
   0.5332,
   0.5975,
   0.6709,
   1.0375,
   0.9556
  ],
  "trust": {
   "spread": 0.05,
   "total": 0.0
  },
  "ev_min": 0.02,
  "ev_min_learned": false
 },
 "nfl": {
  "sd_market_margin": 12.744,
  "sd_market_total": 13.471,
  "sd_model_margin": 13.116,
  "sd_model_total": 13.87,
  "margin_weights": [
   0.2041,
   0.7674,
   0.7611,
   2.6895,
   0.8311,
   0.8119,
   1.3128,
   1.6788,
   0.9975,
   0.4208,
   1.2758,
   0.6161,
   0.5525,
   0.5168,
   1.559,
   0.6082,
   0.8852,
   1.1145,
   0.8628,
   0.483,
   0.9092,
   0.9656,
   0.5674,
   0.9022,
   1.3932,
   0.7759,
   1.3003,
   0.9105,
   1.4318,
   0.7674,
   0.7786
  ],
  "trust": {
   "spread": 0.05,
   "total": 0.0
  },
  "ev_min": 0.02,
  "ev_min_learned": false
 },
 "ncaaf": {
  "sd_market_margin": 15.277,
  "sd_market_total": 15.673,
  "sd_model_margin": 16.218,
  "sd_model_total": 16.192,
  "margin_weights": [
   0.0391,
   0.8681,
   0.8911,
   2.6786,
   1.0252,
   0.564,
   0.841,
   2.3708,
   0.8895,
   0.3495,
   1.4058,
   0.7081,
   0.4569,
   0.6984,
   1.4263,
   0.6016,
   0.3838,
   1.4808,
   0.8965,
   0.4735,
   0.7705,
   1.7845,
   0.6384,
   0.5802,
   1.3084,
   0.8124,
   0.7319,
   0.8131,
   1.8488,
   0.666,
   0.5024
  ],
  "trust": {
   "spread": 0.1,
   "total": 0.1
  },
  "ev_min": 0.02,
  "ev_min_learned": false
 },
 "nhl": {
  "sd_market_margin": 2.722,
  "sd_market_total": 2.285,
  "sd_model_margin": 2.52,
  "sd_model_total": 2.289,
  "margin_weights": [
   0.0062,
   1.6392,
   0.9234,
   1.5113,
   0.9318,
   0.5325,
   0.3526,
   0.4013,
   0.1187,
   0.2718,
   0.3935,
   0.6843,
   0.892,
   0.9729,
   0.9944,
   0.999,
   0.9998,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0,
   1.0
  ],
  "total_weights": [
   0.0715,
   0.4406,
   0.2539,
   1.0305,
   0.5565,
   1.2869,
   0.6726,
   1.496,
   0.8136,
   1.9453,
   0.9867,
   3.1346,
   1.314,
   3.9085,
   1.4246,
   0.8994,
   0.97,
   1.9837,
   0.998,
   0.9996,
   0.9999
  ],
  "trust": {
   "spread": 0.15,
   "total": 0.0
  },
  "ev_min": 0.02,
  "ev_min_learned": false
 },
 "ncaab": {
  "sd_market_margin": 11.296,
  "sd_market_total": 16.307,
  "sd_model_margin": 11.496,
  "sd_model_total": 16.564,
  "margin_weights": [
   0.0127,
   0.8786,
   1.1488,
   1.0942,
   1.179,
   1.2012,
   1.0144,
   1.0787,
   1.1068,
   1.0675,
   1.0602,
   1.0719,
   1.1634,
   0.9673,
   0.9649,
   0.9895,
   0.9237,
   0.8903,
   0.9931,
   0.9923,
   0.8977,
   0.8784,
   0.8993,
   0.7657,
   0.7777,
   0.8399,
   1.0304,
   0.8502,
   0.9378,
   0.9936,
   0.8311
  ],
  "trust": {
   "spread": 0.0,
   "total": 0.0
  },
  "ev_min": 0.02,
  "ev_min_learned": false,
  "_trust_note": "Validation (2022-23) learned 0.20 spread / 0.05 total, but both made held-out Brier worse (2025-26 + 2026-27: spread 0.25092 vs market 0.24989; total 0.24996 vs 0.24993), so set to 0: no consistent out-of-sample gain."
 },
 "epl": {
  "kind": "soccer",
  "trust": {
   "ml3": 0.0,
   "total": 0.0
  },
  "ev_min": 0.02,
  "_trust_note": "Blend weights learned on validation EPL seasons (2020-21..2022-23): moneyline 0.0; totals 0.15 helped in only 2 of 4 held-out seasons, so 0 (model/soccer/select_soccer.py)."
 },
 "ucl": {
  "kind": "soccer",
  "trust": {
   "ml3": 0.0,
   "total": 0.0
  },
  "ev_min": 0.02,
  "_trust_note": "Blend weights learned on validation EPL seasons (2020-21..2022-23): moneyline 0.0; totals 0.15 helped in only 2 of 4 held-out seasons, so 0 (model/soccer/select_soccer.py)."
 }
};

// ---- outcome distribution around a center (expected margin or total) ----
function ndtr(x) {               // standard normal CDF (Abramowitz-Stegun 7.1.26 via erf, |error| < 1.5e-7)
  const z = Math.abs(x) / Math.SQRT2, t = 1 / (1 + 0.3275911 * z);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z);
  return x >= 0 ? 0.5 * (1 + y) : 0.5 * (1 - y);
}
const cell = (k, mu, sd) => ndtr((k + 0.5 - mu) / sd) - ndtr((k - 0.5 - mu) / sd);

export function dist(mu, sd, weights = null) {
  const lo = Math.floor(mu - 6 * sd), hi = Math.ceil(mu + 6 * sd);
  const ks = [], ps = [];
  let sum = 0;
  for (let k = lo; k <= hi; k++) {
    let p = cell(k, mu, sd);
    if (weights) { const a = Math.abs(k); p *= a < weights.length ? weights[a] : 1; }
    ks.push(k); ps.push(p); sum += p;
  }
  return { ks, ps: ps.map((p) => p / sum) };
}

export function outcome(d, side, line) {      // { win, push } for a bet; side home/away/over/under
  let win = 0, push = 0;
  d.ks.forEach((k, i) => {
    const v = side === "home" ? k + line : side === "away" ? line - k : side === "over" ? k - line : line - k;
    if (v > 0) win += d.ps[i]; else if (v === 0) push += d.ps[i];
  });
  return { win, push };
}
export const decided = (o) => (o.push < 1 ? o.win / (1 - o.push) : 0.5);

export function centerFromPrice(q, side, line, sd, weights = null) {
  let lo = side === "home" || side === "away" ? -60 : line - 80;
  let hi = side === "home" || side === "away" ? 60 : line + 80;
  const up = side === "home" || side === "over";
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    const d = decided(outcome(dist(mid, sd, weights), side, line));
    if ((d < q) === up) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

export const toDecimal = (am) => (am > 0 ? 1 + am / 100 : 1 + 100 / Math.abs(am));
export function noVig(pa, pb) { const a = 1 / toDecimal(pa), b = 1 / toDecimal(pb); return a / (a + b); }
const logit = (p) => { const q = Math.min(Math.max(p, 1e-6), 1 - 1e-6); return Math.log(q / (1 - q)); };
export const blend = (pm, pf, w) => 1 / (1 + Math.exp(-(logit(pm) + w * (logit(pf) - logit(pm)))));
export const evOf = (p, push, price) => p * (1 - push) * (toDecimal(price) - 1) - (1 - p) * (1 - push);
const median = (a) => { const s = [...a].sort((x, y) => x - y), m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

// ---- classification for one market of one game ----
// g: { home_abbr, away_abbr, books: [{k, n, hs, hp, as, ap, ot, op, ut, up}] }
// pred: { margin, total } from our model, or null.  ctx: { oddsAgeMin, injuriesOk, uncertain: [names], books: Set|null }
// Returns { cls: green|yellow|red|gray, side, label, line, price, book, p_market, p_model, p_blend, push, ev, ev_low, reasons }
export function classify(sport, market, g, pred, ctx) {
  const C = GZ_CONFIG[sport], R = GZ_CONFIG.rules;
  const spread = market === "spread";
  const sd = spread ? C.sd_market_margin : C.sd_market_total;
  const sdModel = spread ? C.sd_model_margin : C.sd_model_total;
  const w8 = spread ? C.margin_weights : (C.total_weights || null);   // NHL totals: small whole numbers
  const w = C.trust[market];
  const [A, B] = spread ? ["home", "away"] : ["over", "under"];
  const keys = spread ? { home: ["hs", "hp"], away: ["as", "ap"] } : { over: ["ot", "op"], under: ["ut", "up"] };
  const all = (g.books || []).filter((b) => b[keys[A][0]] != null && b[keys[A][1]] != null && b[keys[B][1]] != null);
  const mine = ctx.books ? all.filter((b) => ctx.books.has(b.k)) : all;
  const gray = (why) => ({ cls: "gray", reasons: [why] });
  if (all.length < R.min_books) return gray(`Only ${all.length} book${all.length === 1 ? "" : "s"} priced this market; the market price isn't reliable yet.`);
  if (ctx.oddsAgeMin != null && ctx.oddsAgeMin > R.max_odds_age_min[sport]) return gray(`Odds are ${Math.round(ctx.oddsAgeMin)} minutes old. Capture fresh odds to rate this game.`);
  if (!ctx.injuriesOk) return gray("The injury report didn't load, so missing players can't be checked.");
  const mu = spread ? pred?.margin : pred?.total;
  if (mu == null) return gray("No model numbers for this game yet.");
  if (!mine.length) return gray("None of your sportsbooks has priced this market.");

  // Where the market centers the result: each book's line and no-vig price, then the median.
  const center = median(all.map((b) => centerFromPrice(noVig(b[keys[A][1]], b[keys[B][1]]), A, b[keys[A][0]], sd, w8)));
  const mkt = dist(center, sd, w8), low = dist(center, sd * R.low_sd_factor, w8), fund = dist(mu, sdModel, w8);
  let best = null;
  for (const side of [A, B]) {
    for (const b of mine) {
      const line = b[keys[side][0]], price = b[keys[side][1]];
      if (line == null || price == null) continue;
      const om = outcome(mkt, side, line), pm = decided(om), pf = decided(outcome(fund, side, line));
      const pb = blend(pm, pf, w), ev = evOf(pb, om.push, price);
      const ol = outcome(low, side, line), evLow = evOf(decided(ol), ol.push, price);
      if (!best || ev > best.ev) best = { side, line, price, book: b.n || b.k, p_market: pm, p_model: pf, p_blend: pb, push: om.push, ev, ev_low: evLow };
    }
  }
  if (!best) return gray("No complete prices at your sportsbooks.");
  const label = best.side === "home" ? g.home_abbr : best.side === "away" ? g.away_abbr : best.side === "over" ? "Over" : "Under";
  const out = { ...best, label, center };
  const pct = (x) => `${(x * 100).toFixed(1)}%`;
  const ln = spread && best.line > 0 ? `+${best.line}` : `${best.line}`;
  if (best.ev <= 0) {
    return { ...out, cls: "red", reasons: [`No side has positive expected value after the vig. Best available: ${label} ${ln} at ${best.book}, ${best.ev < 0 ? "\u2212" : ""}${pct(Math.abs(best.ev))}.`] };
  }
  const reasons = [`${label} ${ln} at ${best.book}: estimated value ${pct(best.ev)} per bet (market ${pct(best.p_market)}, model ${pct(best.p_model)}, blended ${pct(best.p_blend)}).`];
  const fails = [];
  if (best.ev < C.ev_min) fails.push(`Value is under the ${pct(C.ev_min)} minimum.`);
  if (best.ev_low <= R.ev_low_min) fails.push("On cautious assumptions (market only, wider spread of results) the value disappears.");
  if (best.p_model <= 0.5) fails.push("Our model doesn't favor this side at this number.");
  if (ctx.uncertain?.length) fails.push(`${ctx.uncertain.join(", ")} ${ctx.uncertain.length === 1 ? "is" : "are"} questionable or doubtful; wait for the lineup.`);
  return { ...out, cls: fails.length ? "yellow" : "green", reasons: [...reasons, ...fails] };
}

// ---------- Soccer (EPL, UCL) ----------
// Priced outcomes at identical lines: the 3-way moneyline (home / draw / away) and total goals at the line most
// books use. Market = median no-vig probability across books; cautious = the least favorable no-vig probability
// any book gives. The model's weight is learned per market (soccer: 0, it didn't beat the close in held-out
// seasons), so Green means one of your books beats the market, with the model as a check.
const poissonOver = (lam, line) => {
  let p = Math.exp(-lam), cdf = 0;
  for (let k = 0; k <= Math.floor(line); k++) { cdf += p; p *= lam / (k + 1); }
  return 1 - cdf;
};
const am = (x) => (x > 0 ? `+${x}` : `${x}`);

export function classifySoccer(sport, market, g, pred, ctx) {
  const C = GZ_CONFIG[sport], R = GZ_CONFIG.rules;
  const gray = (why) => ({ cls: "gray", reasons: [why] });
  const maxAge = R.max_odds_age_min[sport] ?? 90;
  if (ctx.oddsAgeMin == null || ctx.oddsAgeMin > maxAge) return gray(`Odds are older than ${maxAge} minutes. Capture again before acting.`);
  const books = g.books || [];
  let sets, names, line = null;
  if (market === "ml3") {
    sets = books.filter((b) => b.mh != null && b.md != null && b.ma != null).map((b) => ({ k: b.k, n: b.n, pr: [b.mh, b.md, b.ma] }));
    names = [g.home_abbr, "Draw", g.away_abbr];
  } else {
    const ok = books.filter((b) => b.ot != null && b.op != null && b.up != null && b.ut === b.ot);
    const n = {};
    for (const b of ok) n[b.ot] = (n[b.ot] || 0) + 1;
    line = Object.keys(n).map(Number).sort((a, b) => n[b] - n[a] || Math.abs(a - 2.5) - Math.abs(b - 2.5))[0] ?? null;
    sets = ok.filter((b) => b.ot === line).map((b) => ({ k: b.k, n: b.n, pr: [b.op, b.up] }));
    names = ["Over", "Under"];
  }
  if (sets.length < R.min_books) return gray(`Only ${sets.length} book${sets.length === 1 ? "" : "s"} priced this the same way; Green Zone needs ${R.min_books}.`);
  if (!pred || pred.p_home == null) return gray("No model numbers for this match yet.");
  const nv = sets.map((s) => { const q = s.pr.map((x) => 1 / toDecimal(x)), t = q.reduce((a, b) => a + b, 0); return q.map((x) => x / t); });
  const idx = names.map((_, i) => i);
  let pm = idx.map((i) => median(nv.map((r) => r[i])));
  const tot = pm.reduce((a, b) => a + b, 0);
  pm = pm.map((x) => x / tot);
  const plow = idx.map((i) => Math.min(...nv.map((r) => r[i])));
  const po = market === "ml3" ? null : poissonOver(pred.xg_home + pred.xg_away, line);
  const pf = market === "ml3" ? [pred.p_home, pred.p_draw, pred.p_away] : [po, 1 - po];
  const w = (C.trust || {})[market] ?? 0;
  const pb = idx.map((i) => (1 - w) * pm[i] + w * pf[i]);
  let best = null;
  for (const i of idx) for (const s of sets) {
    if (ctx.books && !ctx.books.has(s.k)) continue;
    const d = toDecimal(s.pr[i]), ev = pb[i] * d - 1, evLow = plow[i] * d - 1;
    if (!best || ev > best.ev) best = { i, price: s.pr[i], book: s.n || s.k, ev, ev_low: evLow };
  }
  if (!best) return gray("None of your sportsbooks priced this.");
  const label = names[best.i], what = market === "ml3" ? label : `${label} ${line}`;
  const pct = (x) => `${(x * 100).toFixed(1)}%`;
  const out = { side: label, label, line, price: best.price, book: best.book, p_market: pm[best.i], p_model: pf[best.i],
                p_blend: pb[best.i], ev: best.ev, ev_low: best.ev_low, market_probs: pm, model_probs: pf };
  if (best.ev <= 0) return { ...out, cls: "red", reasons: [`No outcome has value after the vig. Best available: ${what} ${am(best.price)} at ${best.book}, ${best.ev < 0 ? "\u2212" : ""}${pct(Math.abs(best.ev))}.`] };
  const evMin = C.ev_min ?? R.ev_min_default;
  const reasons = [`${what} ${am(best.price)} at ${best.book}: estimated value ${pct(best.ev)} per bet (market ${pct(pm[best.i])}, model ${pct(pf[best.i])}).`];
  const fails = [];
  if (best.ev < evMin) fails.push(`Value is under the ${pct(evMin)} minimum.`);
  if (best.ev_low <= R.ev_low_min) fails.push("At the least favorable book's odds instead of the market's, the value disappears.");
  if (pf[best.i] <= pm[best.i]) fails.push("Our model doesn't rate this outcome above the market.");
  return { ...out, cls: fails.length ? "yellow" : "green", reasons: [...reasons, ...fails] };
}
