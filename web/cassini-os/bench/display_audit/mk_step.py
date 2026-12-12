import json, glob, collections
fr = []; sets = {}
for f in sorted(glob.glob('../months/*.json')):
    d = json.load(open(f)); P = d['groups']['passes']
    for k, v in d['groups']['sets'].items(): sets[int(k)] = v
    for i in range(len(d['id'])):
        pk = P.get(str(d['pass'][i]), [''])[0] if d['pass'][i] >= 0 else ''
        fr.append(dict(et=d['et'][i], id=d['id'][i], cam=d['cam'][i], obs=d['obs'][i], tgt=d['target'][i], set=d['set'][i], pk=pk))
fr.sort(key=lambda x: x['et'])
def stretch(cam, obs=None, lo=None, hi=None, n=40):
    s = [x for x in fr if x['cam'] == cam and (obs is None or x['obs'] == obs) and (lo is None or lo <= x['et'] <= hi)]
    return s[:n]
E = []
def add(name, rows, kind):
    if rows: E.append(dict(name=name, kind=kind, cam=rows[0]['cam'], ids=[r['id'] for r in rows], et=[r['et'] for r in rows], sets=[r['set'] for r in rows]))
add('jupiter-2x2atm008', stretch('N', 'ISS_C24JU_2X2ATM008_PRIME', n=30), 'held')
add('v2-flat-fields', stretch('N', 'V2_FLAT_FIELDS', n=30), 'held')
add('uvis-bright19001', [x for x in fr if x['cam']=='N' and x['obs']=='UVIS_C35ST_BRIGHT19001_PRIME' and x['id']>='N1421838806_1'][:30], 'held')
for i, cam in ((55, None), (56, None)):
    r = json.load(open('sample-main.json'))[i]
    add(f'sample{i}-{r["obs"]}', stretch(r['cam'], r['obs'], n=30), 'held')
# real colour cycles: observations (still kind) whose camera frames are all in sets, >= 4 sets, Jupiter/Saturn
by = collections.defaultdict(list)
for x in fr: by[(x['cam'], x['obs'])].append(x)
good = []
for (cam, obs), L in by.items():
    if L[0]['tgt'] not in ('JUPITER', 'SATURN', 'TITAN') or len(L) < 9: continue
    if any(x['pk'] in ('movie', 'mosaic', 'mosaic_movie') for x in L): continue
    if all(x['set'] >= 0 for x in L) and len(set(x['set'] for x in L)) >= 4: good.append((L[0]['et'], cam, obs))
good.sort()
pick = [good[int(j * (len(good) - 1) / 5)] for j in range(6)] if len(good) >= 6 else good
for et, cam, obs in pick: add(f'cycle-{obs}', by[(cam, obs)][:24], 'cycle')
# colour movie passes (Jupiter 2000, Saturn storm): should be unchanged
S = json.load(open('sample-main.json'))
for i in (3, 5):
    r = S[i]; add(f'movie{i}-{r["obs"]}', stretch(r['cam'], r['obs'], n=20), 'movie')
st = [x for x in by.items() if 'STORM' in (x[0][1] or '') and x[1][0]['pk'] == 'movie' and sum(1 for y in x[1] if y['set'] >= 0) > 10]
if st: add(f'movie-{st[0][0][1]}', st[0][1][:20], 'movie')
json.dump(E, open('step.json', 'w'))
for e in E: print(e['name'], e['kind'], e['cam'], len(e['ids']), sum(1 for s in e['sets'] if s < 0), 'setless')
print(len(good), 'cycle candidates')
