import { getJSON, captureH1, sportFrom, k } from "./_lib.js";

// GET /api/h1?sport=nba|nfl&id=<Odds API game id>
// Captures first-half lines for one game on demand: 2 Odds API requests (free if no book has posted them yet).
// Pre-game only, and at most once every 10 minutes per game.
export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  try {
    const sport = sportFrom(req);
    const id = String(req.query.id || "");
    if (!/^[a-zA-Z0-9]{8,64}$/.test(id)) return res.status(400).json({ error: "Missing or invalid game id." });

    const odds = await getJSON(k(sport, "odds:latest"));
    const g = (odds?.games || []).find((x) => x.id === id);
    if (!g) return res.status(404).json({ error: "That game isn't on the board. Capture odds first." });
    if (Date.parse(g.commence_time) <= Date.now()) return res.status(400).json({ error: "This game has started." });

    const last = await getJSON(`h1:${id}`);
    if (last && Date.now() - Date.parse(last.t) < 10 * 60000) {
      return res.json({ ...last, note: "1H lines were captured in the last 10 minutes. Showing those." });
    }
    const h1 = await captureH1(sport, id);
    res.json(h1.books.length ? h1 : { ...h1, note: "No book has posted 1H lines for this game yet. That check was free." });
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
}
