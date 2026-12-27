// Run: npm test   (no packages needed). Lives outside api/ so Vercel does not turn it into a route.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Fake Redis and Odds API, set before the library is loaded.
process.env.KV_REST_API_URL = "https://redis.test";
process.env.KV_REST_API_TOKEN = "t";
process.env.ODDS_API_KEY = "k";
const store = { lists: {}, sets: {}, kv: {} };
function run([cmd, key, ...a]) {
  if (cmd === "GET") return store.kv[key] ?? null;
  if (cmd === "SET") { store.kv[key] = a[0]; return "OK"; }
  if (cmd === "RPUSH") { (store.lists[key] ||= []).push(...a); return store.lists[key].length; }
  if (cmd === "LRANGE") return store.lists[key] || [];
  if (cmd === "SADD") { (store.sets[key] ||= new Set()).add(a[0]); return 1; }
  if (cmd === "SMEMBERS") return [...(store.sets[key] || [])];
  throw new Error(`unexpected ${cmd}`);
}
const soon = new Date(Date.now() + 6 * 3600e3).toISOString();
const event = {
  id: "abc123def456", commence_time: soon, home_team: "Boston Celtics", away_team: "New York Knicks",
  bookmakers: [
    { key: "fanduel", title: "FanDuel", markets: [
      { key: "spreads", outcomes: [{ name: "Boston Celtics", point: -6.5, price: -110 }, { name: "New York Knicks", point: 6.5, price: -110 }] },
      { key: "totals", outcomes: [{ name: "Over", point: 228.5, price: -110 }, { name: "Under", point: 228.5, price: -110 }] }] },
    { key: "draftkings", title: "DraftKings", markets: [
      { key: "spreads", outcomes: [{ name: "Boston Celtics", point: -6, price: -115 }, { name: "New York Knicks", point: 6, price: -105 }] },
      { key: "totals", outcomes: [{ name: "Over", point: 227.5, price: -112 }, { name: "Under", point: 227.5, price: -108 }] }] }],
};
globalThis.fetch = async (url, opts) => {
  url = String(url);
  if (url.startsWith("https://redis.test")) {
    const body = JSON.parse(opts.body);
    const out = url.endsWith("/pipeline") ? body.map((c) => ({ result: run(c) })) : { result: run(body) };
    return { json: async () => out };
  }
  if (url.includes("api.the-odds-api.com")) {
    return { ok: true, status: 200, json: async () => [event],
             headers: { get: (h) => (h === "x-requests-remaining" ? "321" : h === "x-requests-used" ? "179" : null) } };
  }
  throw new Error(`unexpected fetch ${url}`);
};

const L = await import("../api/_lib.js");
const { SITE_CONFIG } = await import("../api/_config.js");

test("site settings match model/config/site.json", () => {
  const json = JSON.parse(readFileSync(new URL("../model/config/site.json", import.meta.url)));
  for (const key of ["version", "injury_weights", "confidence_edge_range", "h1"]) {
    assert.deepEqual(SITE_CONFIG[key], json[key], `${key} differs`);
  }
});

test("fair first-half line splits the full-game line", () => {
  assert.deepEqual(L.fairH1(L.SPORTS.nba, { spread_home: -6.5, total: 228.5 }),
    { spread_home: -3.6, total: 115.5, tSD: 11.9, mSD: 11.3 });
  assert.equal(L.fairH1(L.SPORTS.nfl, { spread_home: -3, total: 44.5 }).spread_home, -2);
  assert.equal(L.fairH1(L.SPORTS.nba, { spread_home: null, total: null }), null);
});

test("best book takes the best number, then the better price", () => {
  const books = [{ k: "a", hs: -6.5, hp: -110, ot: 228.5, op: -110 }, { k: "b", hs: -6, hp: -115, ot: 228.5, op: -105 }];
  assert.equal(L.bestBook(books, "home").book, "b");     // -6 beats -6.5 for the home side
  assert.equal(L.bestBook(books, "over").book, "b");     // same total, better price
  assert.equal(L.bestBook([], "away"), null);
});

test("confidence is null without a prediction and stays within 0-5", () => {
  const g = { spread_home: -6.5, home_abbr: "BOS", away_abbr: "NYK", books: [] };
  assert.equal(L.confidence(L.SPORTS.nba, g, null, null, [], null), null);
  const c = L.confidence(L.SPORTS.nba, g, { margin: 10, total: 230 }, { home: [], away: [] }, [], -6.5);
  assert.ok(c.score >= 0 && c.score <= 5);
  assert.equal(c.side, "home");
});

test("a capture saves line snapshots and appends one ledger entry per upcoming game", async () => {
  const model = { uploaded_at: "2026-12-06T12:00:00Z", trained_through: "2026-12-05", config_version: "nba-1.0", players: [], teams: {} };
  const odds = await L.captureOdds(L.SPORTS.nba, model, { teams: {} });
  assert.equal(odds.games.length, 1);
  const month = odds.captured_at.slice(0, 7);
  const entries = (store.lists[`ledger:${month}`] || []).map((x) => JSON.parse(x));
  assert.equal(entries.length, 1);
  const e = entries[0];
  assert.equal(e.v, L.LEDGER_VERSION);
  assert.equal(e.id, event.id);
  assert.equal(e.market.spread_home, -6.25);              // median of -6.5 and -6
  assert.equal(e.best.home.book, "draftkings");
  assert.equal(e.model.config, "nba-1.0");
  assert.equal(e.site_config, SITE_CONFIG.version);
  assert.ok(["green", "yellow", "red", "gray"].includes(e.gz.spread.cls) && e.gz.total.cls);   // 2 books only: gray
  assert.equal(e.gz.spread.cls, "gray");
  assert.ok(store.sets["ledger:months"].has(month));
  assert.equal((store.lists[`snaps:${event.id}`] || []).length, 1);
  // a second capture appends; nothing is overwritten
  await L.captureOdds(L.SPORTS.nba, model, { teams: {} });
  assert.equal(store.lists[`ledger:${month}`].length, 2);
});

test("NCAAF and NHL: school names kept, NHL abbreviated, no injury feed", async () => {
  assert.equal(L.abbr("Army Black Knights", L.SPORTS.ncaaf), "Army Black Knights");
  assert.equal(L.abbr("Montréal Canadiens", L.SPORTS.nhl), "MTL");
  assert.equal(L.abbr("Utah Mammoth", L.SPORTS.nhl), "UTA");
  assert.deepEqual((await L.getInjuries(L.SPORTS.nhl)).teams, {});
  assert.equal(L.predict(L.SPORTS.ncaaf, { teams: {} }, {}), null);
  assert.deepEqual(L.teamInjuries(L.SPORTS.nhl, { teams: {} }, null, "BOS"), []);
  assert.equal(L.sportFrom({ query: { sport: "NHL" } }).odds, "icehockey_nhl");
});

// ---------------- Green Zone 2.0 ----------------
const GZ = await import("../lib/gz.js");

test("Green Zone settings match model/config/greenzone.json", () => {
  const json = JSON.parse(readFileSync(new URL("../model/config/greenzone.json", import.meta.url)));
  for (const key of ["version", "locked_at", "rules", "nba", "nfl", "ncaaf", "nhl", "ncaab", "epl", "ucl"]) assert.deepEqual(GZ.GZ_CONFIG[key], json[key], `${key} differs`);
});

test("JavaScript reproduces the Python math (test/gz_vectors.json)", () => {
  const cases = JSON.parse(readFileSync(new URL("./gz_vectors.json", import.meta.url)));
  for (const c of cases) {
    const C = GZ.GZ_CONFIG[c.sport];
    const sd = c.kind === "spread" ? C.sd_market_margin : C.sd_market_total;
    const w8 = c.kind === "spread" ? C.margin_weights : (C.total_weights || null);
    const center = GZ.centerFromPrice(GZ.noVig(c.pa, c.pb), c.side, c.line, sd, w8);
    assert.ok(Math.abs(center - c.center) < 1e-3, `center ${center} vs ${c.center}`);
    const o = GZ.outcome(GZ.dist(c.center, sd, w8), c.side, c.alt);
    assert.ok(Math.abs(o.win - c.win) < 1e-4 && Math.abs(o.push - c.push) < 1e-4, `win/push differ for ${JSON.stringify(c)}`);
  }
});

const bk = (k, hs, hp, ap, ot = 228.5, op = -110, up = -110) => ({ k, n: k, hs, hp, as: -hs, ap, ot, op, ut: ot, up });
const game = (books) => ({ home_abbr: "BOS", away_abbr: "NYK", books });
const ok = { oddsAgeMin: 5, injuriesOk: true, uncertain: [], books: null };

test("Green Zone: a fair market with no off-market book is Red", () => {
  const g = game([bk("a", -6.5, -110, -110), bk("b", -6.5, -110, -110), bk("c", -6.5, -112, -108)]);
  assert.equal(GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, ok).cls, "red");
  assert.equal(GZ.classify("nba", "total", g, { margin: 7, total: 229 }, ok).cls, "red");
});

test("Green Zone: a book well off the market at a good price is Green, and only for a side the model allows", () => {
  const g = game([bk("a", -6.5, -110, -110), bk("b", -6.5, -110, -110), bk("c", -6.5, -110, -110), bk("x", -3.5, -105, -115)]);
  const r = GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, ok);
  assert.equal(r.cls, "green");
  assert.equal(r.label, "BOS");
  assert.equal(r.book, "x");
  assert.ok(r.ev > 0.02 && r.ev_low > 0);
  const against = GZ.classify("nba", "spread", g, { margin: 1, total: 229 }, ok);   // model likes NYK
  assert.equal(against.cls, "yellow");
});

test("Green Zone: uncertain lineups make it Yellow; stale or thin data makes it Gray", () => {
  const g = game([bk("a", -6.5, -110, -110), bk("b", -6.5, -110, -110), bk("c", -6.5, -110, -110), bk("x", -3.5, -105, -115)]);
  assert.equal(GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, { ...ok, uncertain: ["Star Player"] }).cls, "yellow");
  assert.equal(GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, { ...ok, oddsAgeMin: 500 }).cls, "gray");
  assert.equal(GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, { ...ok, injuriesOk: false }).cls, "gray");
  assert.equal(GZ.classify("nba", "spread", g, null, ok).cls, "gray");
  assert.equal(GZ.classify("nba", "spread", game([bk("a", -6.5, -110, -110)]), { margin: 7, total: 229 }, ok).cls, "gray");
  assert.equal(GZ.classify("nba", "spread", g, { margin: 7, total: 229 }, { ...ok, books: new Set(["zzz"]) }).cls, "gray");
});

test("Green Zone: NFL key numbers make +3 worth far more than +2.5", () => {
  const C = GZ.GZ_CONFIG.nfl;
  const d = GZ.dist(3, C.sd_market_margin, C.margin_weights);         // home favored by 3
  const at25 = GZ.outcome(d, "away", 2.5), at3 = GZ.outcome(d, "away", 3), at35 = GZ.outcome(d, "away", 3.5);
  assert.ok(at3.push > 0.06);                                            // lands exactly on 3 often
  assert.ok(at35.win - at25.win > 0.06);                                 // the half points around 3 are valuable
  const flat = GZ.dist(3, C.sd_market_margin);                           // without key-number weights
  assert.ok(at3.push > 1.5 * GZ.outcome(flat, "away", 3).push);
});

test("NCAAF and NHL captures carry a Green Zone rating (Gray until their model uploads)", async () => {
  const odds = await L.captureOdds(L.SPORTS.nhl, null, null);
  const month = odds.captured_at.slice(0, 7);
  const e = (store.lists[`nhl:ledger:${month}`] || []).map((x) => JSON.parse(x)).at(-1);
  assert.ok(e);
  assert.equal(e.pred, null);
  assert.equal(e.gz.spread.cls, "gray");
});

test("NCAAF and NHL predictions are matched by team and date, including swapped neutral-site games", () => {
  const ncaaf = { predictions: [
    { home: "Hawai\u02bbi Rainbow Warriors", away: "App State Mountaineers", gameday: "2026-12-19", margin: 3.5, total: 55 },
    { home: "Navy Midshipmen", away: "Army Black Knights", gameday: "2026-12-12", margin: 6, total: 38 }] };
  const d = (x) => `${x}T20:00:00Z`;
  let p = L.predict(L.SPORTS.ncaaf, ncaaf, { home_abbr: "Hawaii Rainbow Warriors", away_abbr: "Appalachian State Mountaineers", commence_time: d("2026-12-19") });
  assert.deepEqual(p, { margin: 3.5, total: 55 });
  p = L.predict(L.SPORTS.ncaaf, ncaaf, { home_abbr: "Army Black Knights", away_abbr: "Navy Midshipmen", commence_time: d("2026-12-12") });
  assert.deepEqual(p, { margin: -6, total: 38 });                        // listed the other way round
  assert.equal(L.predict(L.SPORTS.ncaaf, ncaaf, { home_abbr: "Navy Midshipmen", away_abbr: "Army Black Knights", commence_time: d("2026-12-25") }), null);
  const nhl = { predictions: [{ home: "TBL", away: "MTL", gameday: "2026-12-12", margin: 0.4, total: 6.1 }] };
  assert.deepEqual(L.predict(L.SPORTS.nhl, nhl, { home_abbr: L.abbr("Tampa Bay Lightning", L.SPORTS.nhl), away_abbr: L.abbr("Montréal Canadiens", L.SPORTS.nhl), commence_time: d("2026-12-12") }), { margin: 0.4, total: 6.1 });
});


test("NBA prediction finds model inputs by name and refuses to guess a missing one", () => {
  const team = (net, ew, sos, clean) => ({ NET_L10: net, NET_SZN: net, NET_EW5: ew, SOS: sos, CLEAN_SZN: clean, CLEAN_L10: clean,
    PACE_SZN: 100, PACE_L10: 100, ORTG_SZN: 115, DRTG_SZN: 113, last_game: "2026-12-10", recent_dates: ["2026-12-10"], last_loc: "BOS", away_streak: 0 });
  const model = {
    teams: { BOS: team(8, 7, -0.5, 9), NYK: team(2, 3, 0.4, 1) }, arenas: {}, altitude: [], injuries_in_margin: false,
    margin: { intercept: 2, features: ["D_NET_SZN", "D_NET_EW5", "D_SOS", "D_CLEAN_SZN", "D_REST"], coefs: [0.3, 0.2, 0.5, 0.1, 0.5] },
    total: { intercept: 10, features: ["PACE_SZN_H", "PACE_SZN_A", "ORTG_SZN_H", "S_MISS_VAL"], coefs: [0.5, 0.5, 1, 1] },
  };
  const g = { home_abbr: "BOS", away_abbr: "NYK", commence_time: "2026-12-12T00:30:00Z" };
  const inj = { home: [{ eff_m: -2, eff_t: -1 }], away: [] };
  const p = L.predict(L.SPORTS.nba, model, g, inj);
  const expect = 2 + 0.3 * 6 + 0.2 * 4 + 0.5 * -0.9 + 0.1 * 8 + 0.5 * 0;
  assert.ok(Math.abs(p.margin - expect) < 1e-9);          // injuries not added to the margin in nba-1.1
  assert.equal(p.inj_margin, 0);
  assert.ok(Math.abs(p.total - (10 + 50 + 50 + 115 - 1)) < 1e-9);   // still added to the total
  const broken = { ...model, margin: { ...model.margin, features: [...model.margin.features, "D_UNKNOWN_STAT"], coefs: [...model.margin.coefs, 1] } };
  assert.equal(L.predict(L.SPORTS.nba, broken, g, inj), null);
});

test("props ledger summary: units, ROI, CLV and beat-the-close", async () => {
  const { summarize } = await import("../api/props.js");
  const s = summarize([
    { id: "1", stat: "FG3", grade: { result: "win", profit: 1.2, clv: 0.02 } },
    { id: "2", stat: "FG3", grade: { result: "loss", profit: -1, clv: -0.01 } },
    { id: "3", stat: "REB", grade: { result: "push", profit: 0 } },
    { id: "4", stat: "REB", grade: { result: "void", profit: 0 } },
    { id: "5", stat: "AST" },
  ]);
  assert.equal(s.all.logged, 5);
  assert.equal(s.all.graded, 3);          // voids don't count
  assert.equal(s.all.pending, 1);
  assert.equal(s.all.wins, 1); assert.equal(s.all.losses, 1); assert.equal(s.all.pushes, 1);
  assert.equal(s.all.units, 0.2);
  assert.equal(s.all.roi, 0.0667);
  assert.equal(s.all.avg_clv, 0.005);
  assert.equal(s.all.beat_close, 0.5);
  assert.equal(s.by_stat.FG3.wins, 1);
});

test("NCAAB: precomputed predictions match by school name, swapped neutral site flips the margin", () => {
  const d = (x) => `${x}T23:00:00Z`;
  const m = { predictions: [{ home: "Duke Blue Devils", away: "UConn Huskies", gameday: "2026-12-19", margin: 4.5, total: 148.2 }] };
  assert.equal(L.sportFrom({ query: { sport: "ncaab" } }).odds, "basketball_ncaab");
  let p = L.predict(L.SPORTS.ncaab, m, { home_abbr: "Duke Blue Devils", away_abbr: "Connecticut Huskies", commence_time: d("2026-12-19") });
  assert.deepEqual(p, { margin: 4.5, total: 148.2 });
  p = L.predict(L.SPORTS.ncaab, m, { home_abbr: "Connecticut Huskies", away_abbr: "Duke Blue Devils", commence_time: d("2026-12-19") });
  assert.deepEqual(p, { margin: -4.5, total: 148.2 });
});

test("NCAAB: names that differ by punctuation still match, a weak match does not", () => {
  const d = (x) => `${x}T23:00:00Z`;
  const m = { predictions: [{ home: "UT Arlington Mavericks", away: "Loyola Chicago Ramblers", gameday: "2026-12-19", margin: 2, total: 140 }] };
  assert.deepEqual(L.predict(L.SPORTS.ncaab, m, { home_abbr: "UT-Arlington Mavericks", away_abbr: "Loyola (Chi) Ramblers", commence_time: d("2026-12-19") }), { margin: 2, total: 140 });
  assert.equal(L.predict(L.SPORTS.ncaab, m, { home_abbr: "Texas Longhorns", away_abbr: "Chicago State Cougars", commence_time: d("2026-12-19") }), null);
});

test("Soccer: 3-way odds pass through matching (flipped when home and away are swapped)", () => {
  const d = (x) => `${x}T15:00:00Z`;
  const m = { predictions: [{ home: "Crystal Palace", away: "Arsenal", gameday: "2026-12-27", margin: -1.27, total: 2.94,
    p_home: 0.14, p_draw: 0.2, p_away: 0.66, xg_home: 0.83, xg_away: 2.11 }] };
  assert.equal(L.sportFrom({ query: { sport: "epl" } }).odds, "soccer_epl");
  assert.equal(L.sportFrom({ query: { sport: "ucl" } }).odds, "soccer_uefa_champs_league");
  const p = L.predict(L.SPORTS.epl, m, { home_abbr: "Crystal Palace", away_abbr: "Arsenal", commence_time: d("2026-12-27") });
  assert.equal(p.p_away, 0.66); assert.equal(p.xg_home, 0.83);
  const q = L.predict(L.SPORTS.epl, m, { home_abbr: "Arsenal", away_abbr: "Crystal Palace", commence_time: d("2026-12-27") });
  assert.equal(q.p_home, 0.66); assert.equal(q.xg_away, 0.83); assert.equal(q.margin, 1.27);
});

test("Soccer Green Zone: moneyline and totals at identical lines", () => {
  const g = { home_abbr: "Crystal Palace", away_abbr: "Arsenal", books: [
    { k: "a", n: "A", mh: 600, md: 330, ma: -230, ot: 2.5, op: -120, ut: 2.5, up: 100 },
    { k: "b", n: "B", mh: 650, md: 340, ma: -240, ot: 2.5, op: -125, ut: 2.5, up: 105 },
    { k: "c", n: "C", mh: 700, md: 320, ma: -220, ot: 2.5, op: -118, ut: 2.5, up: -102 },
    { k: "d", n: "D", mh: 900, md: 300, ma: -250, ot: 3.5, op: 150, ut: 3.5, up: -180 }] };
  const pred = { p_home: 0.14, p_draw: 0.2, p_away: 0.66, xg_home: 0.83, xg_away: 2.11 };
  const ctx = { oddsAgeMin: 10, books: null };
  const ml = GZ.classifySoccer("epl", "ml3", g, pred, ctx);
  assert.ok(["green", "yellow", "red"].includes(ml.cls));
  assert.equal(ml.label, "Crystal Palace");             // book D's +900 is far above the market's no-vig price
  assert.ok(ml.ev > 0.02);
  assert.ok(ml.reasons.some((r) => r.includes("least favorable") || r.includes("model")) || ml.cls === "green");
  const tot = GZ.classifySoccer("epl", "total", g, pred, ctx);
  assert.equal(tot.line, 2.5);                          // the line most books use; book D's 3.5 is left out
  assert.equal(GZ.classifySoccer("epl", "ml3", g, pred, { oddsAgeMin: 200, books: null }).cls, "gray");
  assert.equal(GZ.classifySoccer("epl", "ml3", g, null, ctx).cls, "gray");
});
