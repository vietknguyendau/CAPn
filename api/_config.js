// Numbers the website uses. Must match model/config/site.json (checked by test/api.test.js).
export const SITE_CONFIG = {
  version: "site-1.0",
  injury_weights: { out: 1, doubtful: 0.85, questionable: 0.5 },
  confidence_edge_range: { nba: [2.5, 6], nfl: [2, 4] },
  h1: {
    nba: { tA: 9.9, tB: 0.462, mA: -0.2, mB: 0.578, tSD: 11.9, mSD: 11.3 },
    nfl: { tA: 0.51, tB: 0.496, mA: 0.41, mB: 0.545, tSD: 8.8, mSD: 9.3 },
  },
};
