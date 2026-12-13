import sys, sqlite3, numpy as np, datetime as dt, collections, json
sys.path.insert(0, sys.argv[1]); from index import index
d = np.load(sys.argv[2]); t = d['t']; R, E, P = index(d['v'], d['names'])
ok = ~np.isnan(R); t, R = t[ok], R[ok]
db = sqlite3.connect(sys.argv[3])
rows = db.execute("select frame,INSTRUMENT_ID,DATA_CONVERSION_TYPE,INST_CMPRS_TYPE,EXPOSURE_DURATION,TARGET_NAME,OBSERVATION_ID,IMAGE_MID_TIME,INSTRUMENT_MODE_ID,FILTER_NAME from l where IMAGE_MID_TIME >= '2004'").fetchall()
out = []
for f, inst, conv, cmp_, exp, tgt, obs, mid, mode, filt in rows:
    try: ts = dt.datetime.strptime(mid[:17], '%Y-%jT%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp()
    except: continue
    i = np.searchsorted(t, ts); i = min(max(i, 1), len(t)-1)
    j = i if abs(t[i]-ts) < abs(t[i-1]-ts) else i-1
    if abs(t[j]-ts) > 3600: continue
    out.append((f, inst, conv, cmp_, float(exp or 0), tgt, obs, mid, mode, filt, float(R[j])))
json.dump(out, open(sys.argv[4], 'w'))
by = collections.defaultdict(list)
for r in out: by[r[6]].append(r)
summ = []
for k, rs in by.items():
    if len(rs) < 8: continue
    r = np.array([x[10] for x in rs]); e = np.array([x[4] for x in rs])
    summ.append((np.median(r), np.max(r), len(rs), k, rs[0][7][:17], collections.Counter(x[5] for x in rs).most_common(1)[0][0], np.median(e), collections.Counter(x[2] for x in rs).most_common(1)[0][0]))
summ.sort()
print(len(out), 'frames with index;', len(summ), 'obs >=8 frames')
print('TOP'); [print(f"{a:9.0f} {b:9.0f} {c:4d} {k:28s} {m} {tg:10s} exp={ex:.0f} {cv}") for a,b,c,k,m,tg,ex,cv in summ[-45:]]
