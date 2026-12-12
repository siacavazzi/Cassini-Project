import sys, json, numpy as np, datetime as dt, collections
sys.path.insert(0, 'scripts'); from index import index
from scipy.stats import spearmanr
m = np.load('work/m1.npz'); tm = m['t']; Rm, _, _ = index(m['v'], m['names'])
P = json.load(open('work/all_pick.json')); S = json.load(open('work/all_served.json')); W = json.load(open('work/all_raw.json'))
rows = []
for g, f, inst, conv, cmp_, exp, tgt, obs, mid, mode, filt, rh in P:
    ts = dt.datetime.strptime(mid[:17], '%Y-%jT%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp()
    j = np.argmin(np.abs(tm - ts)); r1 = Rm[j] if abs(tm[j]-ts) < 120 else np.nan
    s = S.get(f, {}); w = W.get(f, {})
    rows.append(dict(g=g, f=f, inst=inst, conv=conv, cmp=cmp_, exp=exp, tgt=tgt, obs=obs, mid=mid, mode=mode, r1=float(r1), rh=rh,
                     served=s.get('n'), raw=w.get('n'), rawsig=w.get('sigma'), rawmed=w.get('med'), h=s.get('h')))
json.dump(rows, open('work/rows.json', 'w'))
by = collections.defaultdict(list)
for r in rows: by[(r['g'], r['obs'])].append(r)
print(f"{'grp':4s} {'observation':30s} {'n':>3s} {'index':>8s} {'exp ms':>7s} {'raw hits':>9s} {'served':>7s} tgt")
for (g, o), rs in sorted(by.items(), key=lambda kv: -np.nanmedian([r['r1'] for r in kv[1]])):
    med = lambda k: np.nanmedian([np.nan if r[k] is None else r[k] for r in rs])
    print(f"{g:4s} {o:30s} {len(rs):3d} {med('r1'):8.0f} {med('exp'):7.0f} {med('raw'):9.0f} {med('served'):7.0f} {rs[0]['tgt']} {rs[0]['mid'][:8]} {collections.Counter(r['inst'] for r in rs).most_common()} {collections.Counter(r['mode'] for r in rs).most_common()}")
ok = [r for r in rows if r['raw'] is not None and not np.isnan(r['r1'])]
x = np.array([r['r1'] for r in ok]); y = np.array([r['raw'] for r in ok]); e = np.array([r['exp'] for r in ok])
print('raw: spearman index vs hits', spearmanr(x, y)); print('raw: spearman index vs hits/exposure-s', spearmanr(x, y/np.maximum(e/1000, 0.005)))
print('raw: spearman exposure vs hits', spearmanr(e, y))
ok2 = [r for r in rows if r['served'] is not None and not np.isnan(r['r1'])]
print('served: spearman', spearmanr([r['r1'] for r in ok2], [r['served'] for r in ok2]))
