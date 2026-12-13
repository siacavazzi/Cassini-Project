import sys, os, json, csv, glob, zipfile, lzma
sys.path.insert(0, sys.argv[1]); import numpy as np
from data_source import read_img_bytes
from spikes import spikes
O = '/Volumes/SAM_IAC_PHOTO/cassini-work/orig12'
want = set(json.load(open(sys.argv[2]))); where = {}
for m in glob.glob(O + '/manifest/*.csv'):
    for row in csv.DictReader(open(m)):
        if row['fid'] in want: where[row['fid']] = (row['volume'], row['path'])
out = {}
for f in sorted(want):
    if f not in where: out[f] = dict(err='no original'); continue
    vol, path = where[f]
    try:
        z = zipfile.ZipFile(f'{O}/volumes/{vol}.zip')
        name = next(n for n in z.namelist() if n.startswith(f + '.IMG'))
        data = z.read(name)
        if name.endswith('.xz'): data = lzma.decompress(data)
        dn = read_img_bytes(data)
        n, s, thr = spikes(dn.astype(np.float32), floor=30)
        out[f] = dict(n=n, h=int(dn.shape[0]), w=int(dn.shape[1]), sigma=s, thr=thr, med=float(np.median(dn)))
    except Exception as e:
        out[f] = dict(err=repr(e))
    print(f, out[f], flush=True)
json.dump(out, open(sys.argv[3], 'w'))
