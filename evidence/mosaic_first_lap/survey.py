import sys, os, json
sys.path.insert(0, "web/frames")
import obs_mosaic as om
cache = sys.argv[1]
idx, rows = om._observations()
out = []
for (tg, obs, inst) in rows:
    cam = "N" if "NARROW" in inst else "W"
    try: us = om.units(tg, obs, cam)
    except Exception as e: continue
    for u in us:
        if u.get("kind") != "mosaic_movie": continue
        f = om.folder(u, cache)
        pf = os.path.join(f, om.PLAN_FILE)
        if not os.path.exists(pf): out.append((os.path.basename(f), len(u["frames"]), None, None, None)); continue
        p = json.load(open(pf))
        colour = p.get("colour")
        if not colour: out.append((os.path.basename(f), len(u["frames"]), None, 0, 0)); continue
        td = [d for d in os.listdir(f) if d.startswith("tiles-")]
        def report(j, td=td, f=f):
            q = os.path.join(f, td[0], f"{j}.json") if td else None
            return json.load(open(q)) if q and os.path.exists(q) else None
        try: a, b = om.colour_opening(u, colour, report)
        except Exception as e: a, b = "err", str(e)[:80]
        out.append((os.path.basename(f), len(u["frames"]), colour, a, b))
json.dump(out, open(sys.argv[2], "w"))
mm = len(out); col = [r for r in out if r[2]]; aff = [r for r in col if isinstance(r[3], int) and r[4] > r[3]]
print("mosaic movies", mm, "no plan", sum(1 for r in out if r[3] is None and r[2] is None and r[4] is None), "colour", len(col), "affected", len(aff),
      "frames held today (0..whole)", sum(r[4] for r in aff), "of", sum(r[1] for r in aff))
for r in sorted(aff, key=lambda r: -r[4])[:15]: print(r)
