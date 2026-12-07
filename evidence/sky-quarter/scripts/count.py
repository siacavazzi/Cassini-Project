"""passes that show no body (pass_turn keeps the camera's axes) and whose axes are >45 deg from north: the ones a
'always the quarter nearest north' rule would turn. Geometry only."""
import sys, json, time, collections
sys.path.insert(0, 'web/frames'); sys.path.insert(0, '.')
import numpy as np
import reel, obs_mosaic as om
reel.load_index(); idx, obs = om._observations(); om._row_of()
wrap = lambda a: (a + 180) % 360 - 180
c = collections.Counter(); tg = collections.Counter(); ex = []; t0 = time.time()
for k, (target, ob, inst) in enumerate(list(obs.keys())):
    cam = "N" if inst == "ISSNA" else "W"
    try: us = om.units(target, ob, cam)
    except Exception: c["err"] += 1; continue
    for u in us:
        placed = [fr for fr in u["frames"] if fr[7]]
        if not placed: continue
        m = om.mean_turn([fr[1] for fr in placed])
        if m is None: continue
        c["passes"] += 1; c["frames"] += len(placed)
        if om.body_in_view(target, cam, [(fr[5], fr[6], fr[7]) for fr in placed]): continue
        c["nobody_passes"] += 1; c["nobody_frames"] += len(placed)
        q = round(m / 90.0) % 4
        if q:
            c["would_turn_passes"] += 1; c["would_turn_frames"] += len(placed); tg[target] += 1
            if len(ex) < 4000: ex.append([target, ob, cam, len(placed), round(m, 1), q * 90])
    if k % 4000 == 0: print(k, dict(c), f"{time.time()-t0:.0f}s", flush=True)
res = {"counts": dict(c), "by_target": tg.most_common(25), "examples": ex, "secs": round(time.time() - t0)}
json.dump(res, open(sys.argv[1], "w"), indent=1); print(json.dumps({k: res[k] for k in ("counts", "by_target", "secs")}, indent=1))
