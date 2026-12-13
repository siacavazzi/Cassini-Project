import sys, os, glob, re, numpy as np, datetime as dt
src, out = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(os.path.join(src, '*.CSV')))
best = {}
for f in files:
    m = re.search(r'_(\d{7})_(\d\d)\.CSV$', f); best[m.group(1)] = max(best.get(m.group(1), ''), f)  # highest version
cols = None; rows = []
for day in sorted(best):
    with open(best[day]) as fh:
        hdr = fh.readline().strip().replace('"','').split(',')
        if cols is None:
            cols = hdr; want = ['E0','E1','E2','E3','E4','P1','P2','P3','P4','P5','P6','P7','P8','P9','C0','C6','A0']
            idx = [hdr.index(w) for w in want]; iu = hdr.index('UTC')
        for line in fh:
            p = line.split(',')
            if not p[0].startswith('"sci'): continue
            t = p[iu]
            try:
                ts = dt.datetime.strptime(t[:17], '%Y-%jT%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp()
            except Exception: continue
            v = []
            for i in idx:
                try: x = float(p[i])
                except: x = np.nan
                if x < -1e30: x = np.nan
                v.append(x)
            rows.append([ts] + v)
a = np.array(rows, dtype=np.float64)
np.savez_compressed(out, t=a[:,0], v=a[:,1:], names=np.array(want))
print(a.shape, len(best), 'days', dt.datetime.utcfromtimestamp(a[0,0]), dt.datetime.utcfromtimestamp(a[-1,0]))
