import { redis, k, sportFrom } from "./_lib.js";

// GET /api/ledger?sport=nba|nfl            -> months that have entries
// GET /api/ledger?sport=nba&month=2026-12  -> every entry for that month, oldest first
// Read-only: the ledger is written only by odds captures and never edited.
export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  try {
    const sport = sportFrom(req);
    const month = String(req.query.month || "");
    if (!month) {
      const months = ((await redis("SMEMBERS", k(sport, "ledger:months"))) || []).sort();
      return res.json({ sport: sport.id, months });
    }
    if (!/^\d{4}-\d{2}$/.test(month)) return res.status(400).json({ error: "month must look like 2026-12" });
    const rows = (await redis("LRANGE", k(sport, `ledger:${month}`), 0, -1)) || [];
    res.json({ sport: sport.id, month, entries: rows.map((x) => JSON.parse(x)) });
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
}
