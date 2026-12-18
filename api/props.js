import { redis, getJSON, setJSON, authorized } from "./_lib.js";

// Live NBA player props (paper tracking only).
// POST /api/props               (Bearer MODEL_SECRET) {slate, leans} -> store tonight's slate; append NEW leans to the ledger
// POST /api/props?grades=1      (Bearer MODEL_SECRET) {grades}       -> store grades (first grade per lean is kept)
// GET  /api/props               -> tonight's slate
// GET  /api/props?ledger=1      -> every logged lean with its grade, plus a summary
// The ledger is append-only: a lean is logged once, at the price seen when it first appeared, and never edited.
const KEY = "props:nba:";

export default async function handler(req, res) {
  try {
    if (req.method === "POST") {
      if (!authorized(req, process.env.MODEL_SECRET)) return res.status(401).json({ error: "Wrong or missing MODEL_SECRET." });
      const body = req.body || {};
      if (req.query.grades) {
        let saved = 0;
        for (const g of body.grades || []) {
          if (!g || !g.id) continue;
          saved += Number(await redis("HSETNX", `${KEY}grades`, g.id, JSON.stringify(g))) || 0;
        }
        return res.json({ ok: true, saved });
      }
      if (!body.slate || !Array.isArray(body.slate.rows)) return res.status(400).json({ error: "Upload is missing slate.rows." });
      body.slate.uploaded_at = new Date().toISOString();
      await setJSON(`${KEY}latest`, body.slate);
      let logged = 0;
      for (const e of body.leans || []) {
        if (!e || !e.id) continue;
        const isNew = Number(await redis("HSETNX", `${KEY}ledger:ids`, e.id, e.logged_at || body.slate.generated_at)) || 0;
        if (!isNew) continue;
        const month = String(e.tip || body.slate.game_date).slice(0, 7);
        await redis("SADD", `${KEY}ledger:months`, month);
        await redis("RPUSH", `${KEY}ledger:${month}`, JSON.stringify(e));
        logged++;
      }
      return res.json({ ok: true, rows: body.slate.rows.length, new_leans: logged, uploaded_at: body.slate.uploaded_at });
    }

    if (req.query.ledger) {
      const months = ((await redis("SMEMBERS", `${KEY}ledger:months`)) || []).sort();
      const entries = [];
      for (const m of months) {
        for (const s of (await redis("LRANGE", `${KEY}ledger:${m}`, 0, -1)) || []) entries.push(JSON.parse(s));
      }
      const raw = (await redis("HGETALL", `${KEY}grades`)) || [];
      const grades = {};
      if (Array.isArray(raw)) for (let i = 0; i < raw.length; i += 2) grades[raw[i]] = JSON.parse(raw[i + 1]);
      else for (const [id, v] of Object.entries(raw)) grades[id] = JSON.parse(v);
      for (const e of entries) if (grades[e.id]) e.grade = grades[e.id];
      return res.json({ entries, summary: summarize(entries) });
    }

    const slate = await getJSON(`${KEY}latest`);
    res.json(slate || null);
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
}

export function summarize(entries) {
  const out = { all: tally([]) };
  const by = {};
  for (const e of entries) (by[e.stat] = by[e.stat] || []).push(e);
  out.all = tally(entries);
  out.by_stat = Object.fromEntries(Object.entries(by).map(([k, v]) => [k, tally(v)]));
  return out;
}

function tally(list) {
  const graded = list.filter((e) => e.grade && e.grade.result !== "void");
  const decided = graded.filter((e) => e.grade.result === "win" || e.grade.result === "loss");
  const profit = graded.reduce((s, e) => s + (e.grade.profit || 0), 0);
  const clv = graded.filter((e) => typeof e.grade.clv === "number");
  return {
    logged: list.length, graded: graded.length, pending: list.filter((e) => !e.grade).length,
    wins: decided.filter((e) => e.grade.result === "win").length, losses: decided.filter((e) => e.grade.result === "loss").length,
    pushes: graded.filter((e) => e.grade.result === "push").length,
    units: Math.round(profit * 100) / 100, roi: graded.length ? Math.round((profit / graded.length) * 10000) / 10000 : null,
    avg_clv: clv.length ? Math.round((clv.reduce((s, e) => s + e.grade.clv, 0) / clv.length) * 10000) / 10000 : null,
    beat_close: clv.length ? Math.round((clv.filter((e) => e.grade.clv > 0).length / clv.length) * 1000) / 1000 : null,
  };
}
