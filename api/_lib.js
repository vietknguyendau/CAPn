// Shared helpers. Files starting with "_" are not turned into routes by Vercel.
import { SITE_CONFIG } from "./_config.js";
import { classify as gzClassify, GZ_CONFIG } from "../lib/gz.js";

// ---------- Redis (Upstash REST, no packages needed) ----------
const REDIS_URL = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL;
const REDIS_TOKEN = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN;

function checkRedis() {
  if (!REDIS_URL || !REDIS_TOKEN) {
    throw new Error("Redis isn't connected. In Vercel, open Storage, add Upstash Redis to this project, then redeploy.");
  }
}

export async function redis(...cmd) {
  checkRedis();
  const r = await fetch(REDIS_URL, {
    method: "POST",
    headers: { Authorization: `Bearer ${REDIS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify(cmd),
  });
  const j = await r.json();
  if (j.error) throw new Error(`Redis: ${j.error}`);
  return j.result;
}

export async function pipeline(cmds) {
  if (!cmds.length) return [];
  checkRedis();
  const r = await fetch(`${REDIS_URL}/pipeline`, {
    method: "POST",
    headers: { Authorization: `Bearer ${REDIS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify(cmds),
  });
  const j = await r.json();
  if (!Array.isArray(j)) throw new Error(`Redis: ${j.error || "pipeline failed"}`);
  return j.map((x) => x.result);
}

export async function getJSON(key) {
  const v = await redis("GET", key);
  return v ? JSON.parse(v) : null;
}

export async function setJSON(key, val) {
  return redis("SET", key, JSON.stringify(val));
}

export function authorized(req, secret) {
  return Boolean(secret) && req.headers.authorization === `Bearer ${secret}`;
}

// ---------- Team names (Odds API / ESPN full names -> model abbreviations) ----------
const NBA_TEAMS = {
  "Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN",
  "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE",
  "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET",
  "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
  "Los Angeles Clippers": "LAC", "LA Clippers": "LAC", "Los Angeles Lakers": "LAL",
  "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL",
  "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK",
  "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI",
  "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC",
  "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA",
  "Washington Wizards": "WAS",
};

// nflverse abbreviations (note: Rams are LA, not LAR).
const NFL_TEAMS = {
  "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL",
  "Buffalo Bills": "BUF", "Carolina Panthers": "CAR", "Chicago Bears": "CHI",
  "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE", "Dallas Cowboys": "DAL",
  "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
  "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX",
  "Kansas City Chiefs": "KC", "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC",
  "Los Angeles Rams": "LA", "Miami Dolphins": "MIA", "Minnesota Vikings": "MIN",
  "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
  "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT",
  "San Francisco 49ers": "SF", "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB",
  "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
};

// The NBA keeps its original storage keys so existing line history carries over.
const NHL_TEAMS = {
  "Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF", "Calgary Flames": "CGY",
  "Carolina Hurricanes": "CAR", "Chicago Blackhawks": "CHI", "Colorado Avalanche": "COL", "Columbus Blue Jackets": "CBJ",
  "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
  "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montréal Canadiens": "MTL", "Montreal Canadiens": "MTL",
  "Nashville Predators": "NSH", "New Jersey Devils": "NJD", "New York Islanders": "NYI", "New York Rangers": "NYR",
  "Ottawa Senators": "OTT", "Philadelphia Flyers": "PHI", "Pittsburgh Penguins": "PIT", "San Jose Sharks": "SJS",
  "Seattle Kraken": "SEA", "St Louis Blues": "STL", "St. Louis Blues": "STL", "Tampa Bay Lightning": "TBL",
  "Toronto Maple Leafs": "TOR", "Utah Mammoth": "UTA", "Utah Hockey Club": "UTA", "Vancouver Canucks": "VAN",
  "Vegas Golden Knights": "VGK", "Washington Capitals": "WSH", "Winnipeg Jets": "WPG",
};

// precomputed: the Python model uploads a prediction per upcoming game (matched here by team and date).
// espn null: no injury feed for that sport. fullNames: show school names (too many colleges to abbreviate).
// linesOnly (unused now): market lines and best prices only, no model or Green Zone.
export const SPORTS = {
  nba: { id: "nba", odds: "basketball_nba", espn: "basketball/nba", teams: NBA_TEAMS, prefix: "", staleMin: 30 },
  nfl: { id: "nfl", odds: "americanfootball_nfl", espn: "football/nfl", teams: NFL_TEAMS, prefix: "nfl:", staleMin: 120 },
  ncaaf: { id: "ncaaf", odds: "americanfootball_ncaaf", espn: null, teams: {}, prefix: "ncaaf:", staleMin: 180,
           precomputed: true, fullNames: true },
  nhl: { id: "nhl", odds: "icehockey_nhl", espn: null, teams: NHL_TEAMS, prefix: "nhl:", staleMin: 60, precomputed: true },
  ncaab: { id: "ncaab", odds: "basketball_ncaab", espn: null, teams: {}, prefix: "ncaab:", staleMin: 120,
           precomputed: true, fullNames: true },
  // Soccer: also captures the 3-way moneyline (3 requests per capture instead of 2).
  epl: { id: "epl", odds: "soccer_epl", espn: null, teams: {}, prefix: "epl:", staleMin: 90, precomputed: true, fullNames: true, soccer: true },
  ucl: { id: "ucl", odds: "soccer_uefa_champs_league", espn: null, teams: {}, prefix: "ucl:", staleMin: 90, precomputed: true,
         fullNames: true, soccer: true },
};

export function sportFrom(req) {
  const id = String(req.query?.sport || "nba").toLowerCase();
  return SPORTS[id] || SPORTS.nba;
}

export const k = (sport, name) => `${sport.prefix}${name}`;

export function abbr(name, sport = SPORTS.nba) {
  if (sport.fullNames) return name;
  const T = sport.teams;
  if (T[name]) return T[name];
  const last = name.split(" ").pop();
  const hit = Object.keys(T).find((x) => x.endsWith(last));
  return hit ? T[hit] : name.slice(0, 3).toUpperCase();
}

// ---------- Odds capture ----------
function median(a) {
  if (!a.length) return null;
  const s = [...a].sort((x, y) => x - y);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

// suffix "" for full-game markets, "_h1" for first-half markets.
function summarize(e, sport, suffix = "") {
  const spreads = [];
  const totals = [];
  const books = [];
  for (const b of e.bookmakers || []) {
    const row = { k: b.key, n: b.title || b.key };
    for (const m of b.markets || []) {
      if (m.key === `spreads${suffix}`) {
        const h = m.outcomes.find((x) => x.name === e.home_team);
        const a = m.outcomes.find((x) => x.name === e.away_team);
        if (h && h.point != null) { spreads.push(h.point); row.hs = h.point; row.hp = h.price; }
        if (a && a.point != null) { row.as = a.point; row.ap = a.price; }
      }
      if (m.key === "h2h" && !suffix) {   // soccer 3-way moneyline
        const h = m.outcomes.find((x) => x.name === e.home_team), a = m.outcomes.find((x) => x.name === e.away_team);
        const d = m.outcomes.find((x) => x.name === "Draw");
        if (h && a && d) { row.mh = h.price; row.md = d.price; row.ma = a.price; }
      }
      if (m.key === `totals${suffix}`) {
        const o = m.outcomes.find((x) => x.name === "Over");
        const u = m.outcomes.find((x) => x.name === "Under");
        if (o && o.point != null) { totals.push(o.point); row.ot = o.point; row.op = o.price; }
        if (u && u.point != null) { row.ut = u.point; row.up = u.price; }
      }
    }
    if (row.hs != null || row.ot != null || row.mh != null) books.push(row);
  }
  return {
    id: e.id,
    commence_time: e.commence_time,
    home: e.home_team,
    away: e.away_team,
    home_abbr: abbr(e.home_team, sport),
    away_abbr: abbr(e.away_team, sport),
    spread_home: median(spreads), // consensus (median) home spread, e.g. -5.5
    total: median(totals),        // consensus total
    books,                        // every book's numbers, for line shopping
  };
}

export async function captureOdds(sport, model, inj = null) {
  const key = process.env.ODDS_API_KEY;
  if (!key) throw new Error("ODDS_API_KEY is missing. Add it in Vercel under Settings, Environment Variables, then redeploy.");

  const markets = sport.soccer ? "h2h,spreads,totals" : "spreads,totals";
  const url = `https://api.the-odds-api.com/v4/sports/${sport.odds}/odds?apiKey=${key}&regions=us&markets=${markets}&oddsFormat=american`;
  const r = await fetch(url);
  if (!r.ok) throw new Error(`The Odds API returned ${r.status}: ${await r.text()}`);
  const events = await r.json();
  const remaining = r.headers.get("x-requests-remaining");
  const t = new Date().toISOString();
  // Requests left are shared by every sport on the account, so keep one copy for the whole site.
  if (remaining != null) await setJSON("quota", { remaining, used: r.headers.get("x-requests-used"), t });
  const games = events.map((e) => summarize(e, sport));

  await setJSON(k(sport, "odds:latest"), { captured_at: t, remaining, games });

  // Save a snapshot for every game that hasn't tipped yet (pre-game lines only),
  // with the confidence score at that moment so History can grade picks by confidence.
  const now = Date.now();
  const upcoming = games.filter((g) => Date.parse(g.commence_time) > now);
  const prev = await pipeline(upcoming.map((g) => ["LRANGE", `snaps:${g.id}`, 0, -1]));
  const changes = await getInjuryChanges(sport);
  const cmds = [];
  upcoming.forEach((g, i) => {
    const injuries = inj ? { home: teamInjuries(sport, inj, model, g.home_abbr), away: teamInjuries(sport, inj, model, g.away_abbr) } : null;
    const p = model ? predict(sport, model, g, injuries) : null;
    const snap = { t, spread: g.spread_home, total: g.total, pm: p ? +p.margin.toFixed(2) : null, pt: p ? +p.total.toFixed(2) : null };
    const snaps = [...(prev[i] || []).map((x) => JSON.parse(x)), snap];
    const news = model ? newsAlerts(sport, model, g, changes, snaps) : [];
    const c = confidence(sport, g, p, injuries, news, snaps[0]?.spread ?? null);
    if (c) { snap.cf = c.score; snap.side = c.side; }
    cmds.push(["RPUSH", `snaps:${g.id}`, JSON.stringify(snap)]);
    const entry = ledgerEntry(sport, model, g, p, c, injuries, t, !(inj && inj.error));
    cmds.push(["RPUSH", ledgerKey(sport, t), JSON.stringify(entry)]);
    cmds.push(["SADD", k(sport, "ledger:months"), t.slice(0, 7)]);
    cmds.push(["SET", `game:${g.id}`, JSON.stringify({ commence_time: g.commence_time, home: g.home_abbr, away: g.away_abbr })]);
    cmds.push(["SADD", k(sport, "games:all"), g.id]);
  });
  await pipeline(cmds);

  return { captured_at: t, remaining, games };
}

// ---------- First half (1H) ----------
// The fair 1H line is the consensus full-game line split with ratios fitted chronologically on past seasons
// (model/h1, Dec 2026). In testing it matched actual first halves better than our own models or team
// "fast start" trends, so it is the reference. tSD/mSD: how far real first halves land from it.
export const H1 = SITE_CONFIG.h1;

export function fairH1(sport, g) {
  const c = H1[sport.id];
  if (!c || (g.spread_home == null && g.total == null)) return null;
  const r = (x) => Math.round(x * 10) / 10;
  return {
    spread_home: g.spread_home == null ? null : r(-(c.mA + c.mB * -g.spread_home)),
    total: g.total == null ? null : r(c.tA + c.tB * g.total),
    tSD: c.tSD,
    mSD: c.mSD,
  };
}

// 1H lines for one game. The Odds API only serves these one game at a time; it charges per market returned
// (spread + total = 2 requests) and nothing when no book has posted them yet.
export async function captureH1(sport, id) {
  const key = process.env.ODDS_API_KEY;
  if (!key) throw new Error("ODDS_API_KEY is missing. Add it in Vercel under Settings, Environment Variables, then redeploy.");
  const url = `https://api.the-odds-api.com/v4/sports/${sport.odds}/events/${encodeURIComponent(id)}/odds?apiKey=${key}&regions=us&markets=spreads_h1,totals_h1&oddsFormat=american`;
  const r = await fetch(url);
  if (r.status === 404) throw new Error("The Odds API no longer lists this game.");
  if (!r.ok) throw new Error(`The Odds API returned ${r.status}: ${await r.text()}`);
  const e = await r.json();
  const remaining = r.headers.get("x-requests-remaining");
  const t = new Date().toISOString();
  if (remaining != null) await setJSON("quota", { remaining, used: r.headers.get("x-requests-used"), t });
  const s = summarize(e, sport, "_h1");
  const h1 = { t, spread_home: s.spread_home, total: s.total, books: s.books };
  if (!h1.books.length) return { ...h1, remaining };
  // Every capture is kept so 1H lines can be graded against real first halves later.
  await pipeline([
    ["SET", `h1:${id}`, JSON.stringify(h1)],
    ["RPUSH", `h1snaps:${id}`, JSON.stringify({ t, spread: h1.spread_home, total: h1.total })],
    ["SADD", k(sport, "h1:all"), id],
  ]);
  return { ...h1, remaining };
}

// ---------- Paper-tracking ledger ----------
// Append-only: every capture adds the board's prediction for each upcoming game exactly as it stood then
// (model version, settings version, market, best prices, Green Zone, key injuries). Nothing ever edits or
// deletes an entry, so results can be graded later without hindsight. Stored by month: ledger:<YYYY-MM>.
export const LEDGER_VERSION = 1;
export const ledgerKey = (sport, t) => k(sport, `ledger:${t.slice(0, 7)}`);

export function bestBook(books, side) {
  const pick = { home: ["hs", "hp", 1], away: ["as", "ap", 1], over: ["ot", "op", -1], under: ["ut", "up", 1] }[side];
  let best = null;
  for (const b of books || []) {
    const pt = b[pick[0]], pr = b[pick[1]];
    if (pt == null) continue;
    if (!best || pick[2] * (pt - best.pt) > 0 || (pt === best.pt && (pr ?? -999) > (best.pr ?? -999))) best = { pt, pr: pr ?? null, book: b.k };
  }
  return best;
}

// Green Zone 2.0 at capture time, rated on every book (the board re-rates on your books).
export function greenZone(sport, g, pred, injuries, injuriesOk = true, oddsAgeMin = 0, books = null) {
  const uncertain = [...(injuries?.home || []), ...(injuries?.away || [])]
    .filter((x) => x.key && !x.longTerm && (x.level === "questionable" || x.level === "doubtful")).map((x) => x.name);
  const ctx = { oddsAgeMin, injuriesOk, uncertain, books };
  return { spread: gzClassify(sport.id, "spread", g, pred, ctx), total: gzClassify(sport.id, "total", g, pred, ctx) };
}

export function ledgerEntry(sport, model, g, pred, conf, injuries, t, injuriesOk = true) {
  const r2 = (x) => (x == null ? null : Math.round(x * 100) / 100);
  const inj = (list) => (list || []).filter((x) => x.key || x.impact != null)
    .map((x) => ({ n: x.name, l: x.level, v: r2(x.impact) }));
  return {
    v: LEDGER_VERSION, t, sport: sport.id, id: g.id, commence_time: g.commence_time, home: g.home_abbr, away: g.away_abbr,
    model: model ? { uploaded_at: model.uploaded_at ?? null, trained_through: model.trained_through ?? null,
                     config: model.config_version ?? null } : null,
    site_config: SITE_CONFIG.version,
    pred: pred ? { margin: r2(pred.margin), total: r2(pred.total) } : null,
    market: { spread_home: g.spread_home, total: g.total, books: (g.books || []).length },
    best: { home: bestBook(g.books, "home"), away: bestBook(g.books, "away"),
            over: bestBook(g.books, "over"), under: bestBook(g.books, "under") },
    green: conf ? { score: conf.score, side: conf.side } : null,
    gz_version: sport.linesOnly ? null : GZ_CONFIG.version,
    gz: sport.linesOnly ? null : Object.fromEntries(Object.entries(greenZone(sport, g, pred, injuries, injuriesOk)).map(([m, r]) => [m, {
      cls: r.cls, side: r.side ?? null, line: r.line ?? null, price: r.price ?? null, book: r.book ?? null,
      ev: r.ev == null ? null : Math.round(r.ev * 10000) / 10000, p_market: r.p_market == null ? null : Math.round(r.p_market * 10000) / 10000,
    }])),
    injuries: injuries ? { home: inj(injuries.home), away: inj(injuries.away) } : null,
  };
}

// ---------- Confidence (0-5) ----------
// A checklist, not a probability. Each check is something that tends to separate real edges from noise.
// The History tab tracks how picks at each level actually do, which is the only way to know if it works.
const SWEET = SITE_CONFIG.confidence_edge_range;   // edge (points) worth acting on; bigger usually means the model is missing something

export function confidence(sport, g, pred, injuries, news, openSpread) {
  if (!pred || g.spread_home == null || pred.margin == null) return null;
  const e = pred.margin + g.spread_home;               // > 0 means the model likes the home side
  if (Math.abs(e) < 0.5) return null;                  // no real lean
  const side = e > 0 ? "home" : "away";
  const team = side === "home" ? g.home_abbr : g.away_abbr;
  const [lo, hi] = SWEET[sport.id] || SWEET.nba;
  const checks = [];
  let score = 0;
  const add = (pts, ok, text) => { score += pts; checks.push({ ok, text }); };
  const r1 = (x) => Math.round(x * 10) / 10;

  // 1. Edge size
  const ae = Math.abs(e);
  if (ae >= hi) add(-1, false, `Edge of ${r1(ae)} is so big the model is probably missing something`);
  else if (ae >= lo) add(1, true, `Edge of ${r1(ae)} on ${team} is in the useful range (${lo} to ${hi})`);
  else add(0, false, `Edge of ${r1(ae)} is small (under ${lo})`);

  // 2. Line movement since the board first saw this game
  if (openSpread == null || openSpread === g.spread_home) add(0, null, "No line movement yet");
  else {
    const toward = side === "home" ? openSpread - g.spread_home : g.spread_home - openSpread;
    if (toward >= 0.5) add(1, true, `Line moved ${r1(toward)} toward ${team} since the first saved line`);
    else if (toward <= -0.5) add(-1, false, `Line moved ${r1(-toward)} away from ${team} since the first saved line`);
    else add(0, null, "Line has barely moved");
  }

  // 3. Injury news the line hasn't caught up to
  const fresh = (news || []).filter((n) => n.unpriced && n.expected != null);
  const helps = fresh.filter((n) => (side === "home" ? n.expected < 0 : n.expected > 0));
  const hurts = fresh.filter((n) => (side === "home" ? n.expected > 0 : n.expected < 0));
  if (helps.length) add(1, true, `Fresh news favors ${team} and isn't priced in yet`);
  else if (hurts.length) add(-1, false, `Fresh news goes against ${team} and isn't priced in yet`);
  else add(0, null, "No unpriced injury news");

  // 4. A better number than the market at some book
  const bookLines = (g.books || []).map((b) => (side === "home" ? b.hs : b.as)).filter((x) => x != null);
  const market = side === "home" ? g.spread_home : -g.spread_home;
  const best = bookLines.length ? Math.max(...bookLines) : null;
  if (best != null && best - market >= 0.5) add(1, true, `A book has ${team} ${best > 0 ? "+" : ""}${best}, ${r1(best - market)} better than the market`);
  else add(0, false, "No book beats the market number");

  // 5. Nobody important still uncertain
  const all = [...(injuries?.home || []), ...(injuries?.away || [])];
  const uncertain = all.filter((x) => x.key && !x.longTerm && (x.level === "questionable" || x.level === "doubtful"));
  if (uncertain.length) add(0, false, `${uncertain[0].name} is ${uncertain[0].level}; wait for news`);
  else add(1, true, "No key players questionable");

  score = Math.max(0, Math.min(5, score));
  const level = score >= 4 ? "Strong" : score === 3 ? "Good" : score === 2 ? "Fair" : "Low";
  return { score, level, side, team, checks };
}

// ---------- Model ----------
// Calendar date of the game in Eastern time, as YYYY-MM-DD.
function gameDay(iso) {
  return new Date(iso).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
}

function daysBetween(a, b) {
  return Math.round((Date.parse(b) - Date.parse(a)) / 86400000);
}

export function predict(sport, model, g, injuries = null) {
  if (sport.linesOnly) return null;
  if (sport.precomputed) return predictPrecomputed(sport, model, g);
  return sport.id === "nfl" ? predictNFL(model, g) : predictNBA(model, g, injuries);
}

// Team names in one form (matches ncaaf_model.norm): no accents, punctuation or case.
export function teamKey(name) {
  return String(name).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/&/g, " and ").replace(/[^a-z0-9 ]/g, "").replace(/\s+/g, " ").trim();
}
// The Odds API and ESPN name a few colleges differently.
const NAME_ALIASES = { "appalachian state mountaineers": "app state mountaineers", "louisiana monroe warhawks": "ul monroe warhawks",
  "southern mississippi golden eagles": "southern miss golden eagles", "massachusetts minutemen": "umass minutemen",
  "connecticut huskies": "uconn huskies", "miami oh redhawks": "miami oh redhawks", "sam houston state bearkats": "sam houston bearkats" };

// NCAAF and NHL predictions are computed by their Python models; find this game's row. College games at
// neutral sites can list home and away the other way round, so a swapped match flips the margin.
function predictPrecomputed(sport, model, g) {
  const day = gameDay(g.commence_time);
  const key = (x) => { const n = teamKey(x); return NAME_ALIASES[n] || n; };
  const same = (a, b) => (sport.fullNames ? key(a) === key(b) : a === b);
  const near = (x) => Math.abs(daysBetween(x.gameday, day)) <= 1;
  const list = model.predictions || [];
  // flip = -1 when the odds feed lists home and away the other way round (neutral sites)
  const out = (x, flip) => {
    const r = { margin: flip * x.margin, total: x.total };
    if (x.p_home != null) Object.assign(r, flip > 0
      ? { p_home: x.p_home, p_draw: x.p_draw, p_away: x.p_away, xg_home: x.xg_home, xg_away: x.xg_away }
      : { p_home: x.p_away, p_draw: x.p_draw, p_away: x.p_home, xg_home: x.xg_away, xg_away: x.xg_home });
    return r;
  };
  let p = list.find((x) => near(x) && same(x.home, g.home_abbr) && same(x.away, g.away_abbr));
  if (p) return out(p, 1);
  p = list.find((x) => near(x) && same(x.home, g.away_abbr) && same(x.away, g.home_abbr));
  if (p) return out(p, -1);
  if (!sport.fullNames) return null;
  // Colleges: when names differ ("UT-Arlington" vs "UT Arlington", "Loyola (Chi)" vs "Loyola Chicago"), compare
  // the words. Both teams must match well (word overlap >= 0.5) and the pick must be clearly the best.
  let best = null, second = 0;
  for (const x of list) {
    if (!near(x)) continue;
    for (const [h, a, flip] of [[x.home, x.away, 1], [x.away, x.home, -1]]) {
      const s = Math.min(wordSim(h, g.home_abbr), wordSim(a, g.away_abbr));
      if (s >= 0.5 && (!best || s > best.s)) { second = best ? best.s : second; best = { s, x, flip }; }
      else if (s > second) second = s;
    }
  }
  return best && best.s > second ? out(best.x, best.flip) : null;
}

const wordsOf = (n) => new Set(String(n).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/&/g, " and ").replace(/\bst\b\.?/g, "state").replace(/[^a-z0-9]+/g, " ").trim().split(" ").filter(Boolean));
export function wordSim(a, b) {
  const A = wordsOf(a), B = wordsOf(b);
  let both = 0;
  for (const w of A) if (B.has(w)) both++;
  return both / (A.size + B.size - both || 1);
}

// NFL predictions are computed by nfl_model.py; here we just find this game's row.
function predictNFL(model, g) {
  const day = gameDay(g.commence_time);
  const p = (model.predictions || []).find((x) =>
    x.home === g.home_abbr && x.away === g.away_abbr && Math.abs(daysBetween(x.gameday, day)) <= 1);
  if (!p) return null;
  return { margin: p.margin, total: p.total, home_rest: p.home_rest, away_rest: p.away_rest, week: p.week };
}

function km(arenas, a, b) {
  const A = arenas?.[a], B = arenas?.[b];
  if (!A || !B) return 0;
  const r = Math.PI / 180;
  const dp = (B[0] - A[0]) * r, dl = (B[1] - A[1]) * r;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(A[0] * r) * Math.cos(B[0] * r) * Math.sin(dl / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

function predictNBA(model, g, injuries) {
  const h = model.teams?.[g.home_abbr];
  const a = model.teams?.[g.away_abbr];
  if (!h || !a) return null;

  const day = gameDay(g.commence_time);
  const rest = (t) => (t.last_game ? Math.min(Math.max(daysBetween(t.last_game, day), 0), 4) : 4);
  const rh = rest(h);
  const ra = rest(a);
  // Games in the last few days (from each team's last three game dates).
  const within = (t, n) => (t.recent_dates || []).filter((d) => {
    const x = daysBetween(d, day);
    return x >= 1 && x <= n;
  }).length;
  const h3 = within(h, 3) >= 2 ? 1 : 0, a3 = within(a, 3) >= 2 ? 1 : 0;   // 3rd game in 4 nights
  const h4 = within(h, 5) >= 3 ? 1 : 0, a4 = within(a, 5) >= 3 ? 1 : 0;   // 4th game in 6 nights

  // Travel to tonight's arena (the home team's) from each team's last game.
  const arenas = model.arenas || {};
  const here = g.home_abbr;
  const kmH = h.last_loc ? km(arenas, h.last_loc, here) : 0;
  const kmA = a.last_loc ? km(arenas, a.last_loc, here) : 0;
  const tz = (x) => arenas[x]?.[2] ?? 0;
  const tzH = h.last_loc ? tz(here) - tz(h.last_loc) : 0;
  const tzA = a.last_loc ? tz(here) - tz(a.last_loc) : 0;
  const trip = Math.min((a.away_streak ?? 0) + 1, 7);
  const alt = (model.altitude || []).includes(here) ? 1 : 0;

  // Schedule features computed here; team ratings are looked up by name below, so any feature the
  // model uses (D_X = home X - away X, X_H / X_A, S_X = home + away) works without code changes.
  // Injuries are added below, player by player.
  const f = {
    D_REST: rh - ra,
    D_B2B: (rh === 1 ? 1 : 0) - (ra === 1 ? 1 : 0),
    D_G3IN4: h3 - a3,
    D_G4IN6: h4 - a4,
    D_TRAVEL: (kmH - kmA) / 1000,
    D_TZ_EAST: tzH - tzA,
    TRIP_A: trip,
    HOME_ALT: alt,
    D_MISS_VAL: 0, S_MISS_VAL: 0,
  };
  const val = (k) => {
    if (k in f) return f[k];
    const num = (x) => (typeof x === "number" && Number.isFinite(x) ? x : null);
    if (k.startsWith("D_")) { const x = num(h[k.slice(2)]), y = num(a[k.slice(2)]); return x == null || y == null ? null : x - y; }
    if (k.startsWith("S_")) { const x = num(h[k.slice(2)]), y = num(a[k.slice(2)]); return x == null || y == null ? null : x + y; }
    if (k.endsWith("_H")) return num(h[k.slice(0, -2)]);
    if (k.endsWith("_A")) return num(a[k.slice(0, -2)]);
    return null;
  };
  const lin = (m) => {
    let s = m.intercept;
    for (let i = 0; i < m.features.length; i++) {
      const x = val(m.features[i]);
      if (x == null) return NaN;               // a missing input means no prediction, never a silent zero
      s += m.coefs[i] * x;
    }
    return s;
  };
  const base = lin(model.margin);
  const baseTotal = lin(model.total);
  if (!Number.isFinite(base) || !Number.isFinite(baseTotal)) return null;

  // Injury adjustment: each listed player's value, times how likely he is to sit.
  const sum = (list, key) => (list || []).reduce((s, x) => s + (x[key] || 0), 0);
  const adjHome = sum(injuries?.home, "eff_m"), adjAway = sum(injuries?.away, "eff_m");
  const injMargin = adjHome - adjAway;
  const injTotal = sum(injuries?.home, "eff_t") + sum(injuries?.away, "eff_t");
  // nba-1.1: injuries didn't improve the spread model out of sample, so they aren't added to the margin
  // (players' values are still shown and still mark key players).
  const useM = model.injuries_in_margin !== false, useT = model.injuries_in_total !== false;

  return {
    margin: base + (useM ? injMargin : 0), total: baseTotal + (useT ? injTotal : 0),
    base_margin: base, base_total: baseTotal, inj_margin: useM ? injMargin : 0, inj_total: useT ? injTotal : 0,
    inj_home: adjHome, inj_away: adjAway,
    rest_home: rh, rest_away: ra, g3_home: h3, g3_away: a3, g4_home: h4, g4_away: a4,
    km_home: Math.round(kmH), km_away: Math.round(kmA), tz_home: tzH, tz_away: tzA,
    trip_away: trip, altitude: alt,
  };
}

// ---------- Injuries (ESPN's public feed, cached 20 minutes) ----------
export function normName(name) {
  return String(name || "")
    .normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/[^a-z ]/g, "")
    .replace(/\b(jr|sr|ii|iii|iv)\b/g, "")
    .split(/\s+/).filter(Boolean).join(" ");
}

function level(inj) {
  const s = `${inj.status || ""} ${inj.details?.fantasyStatus?.description || ""}`.toLowerCase();
  if (s.includes("out")) return "out";
  if (s.includes("doubtful")) return "doubtful";
  if (s.includes("questionable") || s.includes("day-to-day") || s.includes("gtd")) return "questionable";
  return null; // probable or unknown: ignore
}

export async function getInjuries(sport) {
  if (sport.linesOnly || !sport.espn) return { t: null, teams: {} };   // no injury feed for this sport
  let cached = null;
  try { cached = await getJSON(k(sport, "injuries:latest")); } catch {}
  if (cached && Date.now() - Date.parse(cached.t) < 20 * 60000) return cached;
  try {
    const r = await fetch(`https://site.api.espn.com/apis/site/v2/sports/${sport.espn}/injuries`);
    if (!r.ok) throw new Error(`ESPN ${r.status}`);
    const j = await r.json();
    const teams = {};
    for (const team of j.injuries || []) {
      const ab = abbr(team.displayName || "", sport);
      teams[ab] = (team.injuries || []).map((inj) => ({
        name: inj.athlete?.displayName || "",
        n: normName(inj.athlete?.displayName),
        level: level(inj),
        pos: inj.athlete?.position?.abbreviation || "",
        detail: inj.shortComment || inj.details?.type || "",
      })).filter((x) => x.level && x.n);
    }
    const out = { t: new Date().toISOString(), teams };
    if (cached?.teams) await recordChanges(sport, cached.teams, teams, out.t);
    await setJSON(k(sport, "injuries:latest"), out);
    return out;
  } catch (e) {
    return cached ? { ...cached, stale: true } : { t: null, teams: {}, error: e.message };
  }
}

// ---------- Injury news: status changes between reports ----------
// Kept for 48 hours. "none" means the player is no longer listed (cleared to play).
async function recordChanges(sport, before, after, t) {
  const changes = [];
  for (const team of new Set([...Object.keys(before), ...Object.keys(after)])) {
    const was = new Map((before[team] || []).map((x) => [x.n, x]));
    const now = new Map((after[team] || []).map((x) => [x.n, x]));
    for (const n of new Set([...was.keys(), ...now.keys()])) {
      const from = was.get(n)?.level || "none", to = now.get(n)?.level || "none";
      if (from !== to) changes.push({ t, team, n, name: (now.get(n) || was.get(n)).name, from, to });
    }
  }
  if (!changes.length) return;
  let list = [];
  try { list = (await getJSON(k(sport, "injuries:changes"))) || []; } catch {}
  const cutoff = Date.now() - 48 * 3600e3;
  list = [...list.filter((c) => Date.parse(c.t) > cutoff), ...changes].slice(-400);
  await setJSON(k(sport, "injuries:changes"), list);
}

export async function getInjuryChanges(sport) {
  try { return (await getJSON(k(sport, "injuries:changes"))) || []; } catch { return []; }
}

// Did the line move as much as the news says it should? Uses the board's saved lines.
// snaps: this game's saved lines, oldest first. Returns alerts for news in the last 24 hours.
export function newsAlerts(sport, model, g, changes, snaps) {
  const out = [];
  const players = model?.players || [];
  const since = Date.now() - 24 * 3600e3;
  for (const c of changes) {
    if (Date.parse(c.t) < since || (c.team !== g.home_abbr && c.team !== g.away_abbr)) continue;
    const hit = players.find((x) => x.n === c.n && x.t === c.team);
    if (!hit) continue;
    const before = [...snaps].reverse().find((s) => Date.parse(s.t) <= Date.parse(c.t));
    const after = snaps.length ? snaps[snaps.length - 1] : null;
    const fresh = !after || Date.parse(after.t) <= Date.parse(c.t);   // no line captured since the news
    if (sport.id === "nfl") {
      if (hit.role !== "QB1") continue;
      out.push({ name: c.name, team: c.team, from: c.from, to: c.to, t: c.t, qb: true, fresh,
                 moved: !fresh && before ? after.spread - before.spread : null });
      continue;
    }
    if (hit.mg == null) continue;
    const sitFrom = SIT[c.from] ?? 0, sitTo = SIT[c.to] ?? 0;
    const dTeam = hit.mg * (hit.fr ?? 1) * (sitTo - sitFrom);       // change to that team's margin
    if (Math.abs(dTeam) < 1.5) continue;                              // only news worth 1.5+ points
    const dHome = c.team === g.home_abbr ? dTeam : -dTeam;
    const expected = -dHome;                                          // expected change in the home spread
    const moved = !fresh && before ? after.spread - before.spread : null;
    const priced = moved == null ? null : Math.max(0, Math.min(1, moved / expected));
    out.push({ name: c.name, team: c.team, from: c.from, to: c.to, t: c.t, worth: Math.abs(dTeam),
               expected, moved, priced, fresh, unpriced: fresh || (priced != null && priced < 0.5) });
  }
  return out;
}

// Injuries for one team, with minutes from the model so we know who matters.
export function teamInjuries(sport, inj, model, team) {
  if (sport.linesOnly || !sport.espn) return [];
  return sport.id === "nfl" ? nflInjuries(inj, model, team) : nbaInjuries(inj, model, team);
}

// NFL: only starters matter here (from recent snap counts). The starting QB is always key;
// other starters become key when two or more are out or doubtful.
function nflInjuries(inj, model, team) {
  const list = inj.teams?.[team] || [];
  const players = model?.players || [];
  const out = list.map((p) => {
    const hit = players.find((x) => x.n === p.n && x.t === team);
    if (!hit && players.length) return null;
    return { name: p.name, level: p.level, pos: hit?.pos || p.pos, role: hit?.role || null,
             share: hit?.pct ?? null, key: hit?.role === "QB1" };
  }).filter(Boolean);
  const bigOut = out.filter((x) => x.role === "starter" && x.level !== "questionable");
  if (bigOut.length >= 2) bigOut.forEach((x) => { x.key = true; });
  const rank = (x) => (x.role === "QB1" ? 2 : 0) + (x.level === "out" ? 1 : 0);
  return out.sort((a, b) => rank(b) - rank(a));
}

// Chance a player sits, by status. Questionable players play more often than not, so they count half.
const SIT = SITE_CONFIG.injury_weights;

function nbaInjuries(inj, model, team) {
  const list = inj.teams?.[team] || [];
  const players = model?.players || [];
  const valued = players.some((x) => x.mg != null);
  if (!valued) return nbaInjuriesOld(list, players, model, team);
  return list.map((p) => {
    const hit = players.find((x) => x.n === p.n && x.t === team);
    if (!hit) return null; // not in the rotation
    const fr = hit.fr ?? 1;
    // A player who has sat most recent games is already reflected in the team's ratings.
    const longTerm = fr < 0.3;
    const sit = SIT[p.level] ?? 0;
    const impact = hit.mg * fr; // points of margin lost if he sits, adjusted for recent availability
    return { name: p.name, level: p.level, detail: p.detail, mpg: hit.m, impact,
             eff_m: impact * sit, eff_t: (hit.tt || 0) * fr * sit,
             key: impact <= -2.5, longTerm };
  }).filter((x) => x && (x.impact <= -0.3 || x.key))
    .sort((a, b) => a.impact - b.impact);
}

// For a model uploaded before player values existed.
function nbaInjuriesOld(list, players, model, team) {
  const teamGames = model?.teams?.[team]?.games || 0;
  return list.map((p) => {
    const hit = players.find((x) => x.n === p.n && x.t === team) || players.find((x) => x.n === p.n);
    const mpg = hit ? hit.m : null;
    const longTerm = hit && teamGames >= 8 ? hit.gp < teamGames * 0.4 : !hit && players.length > 0;
    const key = mpg != null && mpg >= 24 && !longTerm;
    return { name: p.name, level: p.level, detail: p.detail, mpg, key, longTerm };
  }).filter((p) => p.mpg == null ? !players.length : p.mpg >= 15)
    .sort((a, b) => (b.mpg || 0) - (a.mpg || 0));
}
