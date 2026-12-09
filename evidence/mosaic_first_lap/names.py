import sys, os, json
sys.path.insert(0, "web/frames")
import obs_mosaic as om
cache, outp = sys.argv[1], sys.argv[2]
survey = {r[0]: r for r in json.load(open(sys.argv[3])) if r[2] and isinstance(r[3], int) and r[4] > r[3]}
idx, rows = om._observations()
out = {}
for (tg, obs, inst) in rows:
    cam = "N" if inst.endswith("NA") else "W"
    try: us = om.units(tg, obs, cam)
    except Exception: continue
    for u in us:
        if u.get("kind") != "mosaic_movie": continue
        f = os.path.basename(om.folder(u, cache))
        if f not in survey: continue
        whole = survey[f][4]
        names = {}
        for n in range(min(whole + 1, len(u["frames"]))):
            try:
                r = om.rolling_layout(u, n, cache, 1, made_only=True, skipped=[])
                names[u["frames"][n][1]] = r[-1] if r else None
            except Exception as e:
                names[u["frames"][n][1]] = "err:" + str(e)[:60]
        out[f] = {"key": "_".join(map(str, u["key"])), "frames": len(u["frames"]), "ids": [fr[1] for fr in u["frames"]], "names": names}
json.dump(out, open(outp, "w"))
print(len(out), "passes")
