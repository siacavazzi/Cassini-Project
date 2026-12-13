import sys, json, io, urllib.request, numpy as np
from PIL import Image
sys.path.insert(0, sys.argv[1]); from spikes import spikes
pick = json.load(open(sys.argv[2])); out = {}
for r in pick:
    f = r[1]
    try:
        data = urllib.request.urlopen(f"http://localhost:8981/frames/{f}.webp?size=full", timeout=120).read()
        im = np.asarray(Image.open(io.BytesIO(data)).convert('L'))
        n, s, thr = spikes(im, floor=12)
        out[f] = dict(n=n, h=im.shape[0], w=im.shape[1], sigma=s, thr=thr, bytes=len(data), mean=float(im.mean()))
    except Exception as e:
        out[f] = dict(err=str(e))
    print(f, out[f], flush=True)
json.dump(out, open(sys.argv[3], 'w'))
