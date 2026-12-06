import nflreadpy as nfl, polars as pl, sys
out=[]
for y in range(2012,2027):
    p=nfl.load_pbp([y]).select(["game_id","qtr","total_home_score","total_away_score"])
    h=(p.filter(pl.col("qtr")<=2).group_by("game_id").agg(pl.col("total_home_score").max().alias("h1_home"),pl.col("total_away_score").max().alias("h1_away")))
    out.append(h); print(y,h.height,flush=True)
pl.concat(out).write_parquet(sys.argv[1])
