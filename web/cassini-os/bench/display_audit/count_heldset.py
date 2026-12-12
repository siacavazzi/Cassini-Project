# mission-wide: frames where head-quiet viewOf holds the previous colour set (same cam/obs/target) although plain
# frames of that camera (in no set) went up after that set was ready
import json, glob, collections
fr = []; sets = {}
for f in sorted(glob.glob('../months/*.json')):
    d = json.load(open(f))
    for k, v in d['groups']['sets'].items(): sets[int(k)] = v
    P = d['groups']['passes']
    for i in range(len(d['id'])):
        pk = P.get(str(d['pass'][i]), [''])[0] if d['pass'][i] >= 0 else ''
        fr.append((d['et'][i], d['id'][i], d['cam'][i], d['obs'][i], d['target'][i], d['set'][i], pk))
fr.sort(); ET = {x[1]: x[0] for x in fr}; BY = {x[1]: x for x in fr}
ready = {s: max(ET.get(i, -1e18) for i in v[1]) for s, v in sets.items()}
TG = collections.Counter(); hits = 0; passes = set(); examples = []
for cam in "NW":
    seq = [x for x in fr if x[2] == cam]
    lastplain = -1e18; setinfo = {}
    for et, fid, c, obs, tgt, s, pk in seq:
        if s < 0: lastplain = et; continue
        if ready.get(s, 1e18) <= et: continue
        # previous set (by id order, as catalog.sets) of the camera: same obs & target, ready by now
        q = s - 1
        while q in sets and not sets[q][1][0].startswith(cam): q -= 1
        if q in sets and ready.get(q, 1e18) <= et and lastplain > ready[q]:
            qx = BY.get(sets[q][1][-1])
            if qx and qx[3] == obs and qx[4] == tgt:
                if pk in ('movie', 'mosaic', 'mosaic_movie'): continue
                hits += 1; passes.add(obs); TG[tgt] += 1
                if tgt in ('SATURN', 'TITAN', 'ENCELADUS', 'JUPITER') and len(examples) < 12: examples.append((fid, obs, sets[q][1], round(et - ready[q])))
print("frames", hits, "observations", len(passes), TG.most_common(8))
for e in examples: print(e)
