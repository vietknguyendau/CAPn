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
  assert.ok(store.sets["ledger:months"].has(month));
  assert.equal((store.lists[`snaps:${event.id}`] || []).length, 1);
  // a second capture appends; nothing is overwritten
  await L.captureOdds(L.SPORTS.nba, model, { teams: {} });
  assert.equal(store.lists[`ledger:${month}`].length, 2);
});

test("NCAAF and NHL are lines-only: school names kept, NHL abbreviated, no injuries or model", async () => {
  assert.equal(L.abbr("Army Black Knights", L.SPORTS.ncaaf), "Army Black Knights");
  assert.equal(L.abbr("Montréal Canadiens", L.SPORTS.nhl), "MTL");
  assert.equal(L.abbr("Utah Mammoth", L.SPORTS.nhl), "UTA");
  assert.deepEqual((await L.getInjuries(L.SPORTS.nhl)).teams, {});
  assert.equal(L.predict(L.SPORTS.ncaaf, { teams: {} }, {}), null);
  assert.deepEqual(L.teamInjuries(L.SPORTS.nhl, { teams: {} }, null, "BOS"), []);
  assert.equal(L.sportFrom({ query: { sport: "NHL" } }).odds, "icehockey_nhl");
});
