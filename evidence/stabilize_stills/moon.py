# the moon's centre in each grabbed frame: the round lit blob nearest the middle (not Saturn's lit limb, which touches the edge)
import glob, sys, numpy as np, cv2
from PIL import Image
def centre(f):
    a = np.asarray(Image.open(f).convert("L"), np.uint8); h, w = a.shape
    bg = cv2.GaussianBlur(a, (0, 0), 25).astype(np.int16)
    m = ((a.astype(np.int16) - bg) > 12).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    best = None
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if area < 30 or x == 0 or y == 0 or x + bw >= w or y + bh >= h or not 0.6 < bw / bh < 1.6 or area < 0.5 * bw * bh: continue
        d = np.hypot(cen[i][0] - w / 2, cen[i][1] - h / 2)
        if best is None or d < best[0]: best = (d, cen[i], area)
    return None if best is None else best[1] * 1024.0 / w
for d in sys.argv[1:]:
    c = [centre(f) for f in sorted(glob.glob(d + "/*.png"))]
    ok = np.array([x for x in c if x is not None]); st = np.hypot(*np.diff(ok, axis=0).T)
    print(f"{d}: found {len(ok)}/{len(c)}  step (px of 1024) median {np.median(st):.2f} mean {st.mean():.2f} p90 {np.percentile(st,90):.2f} max {st.max():.1f}  spread sd {ok.std(axis=0).round(2)}")
