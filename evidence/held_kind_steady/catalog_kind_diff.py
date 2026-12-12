import json, glob, os, collections
A = "/Users/lazarus/claude-scratch/redraw-plan/public-8981/data/catalog"
B = "/Users/lazarus/claude-scratch/runplan/public-8983c/data/catalog"
def load(d):
    out = {}
    for f in sorted(glob.glob(d + "/*.json")):
        c = json.load(open(f))
        if not isinstance(c, dict) or "groups" not in c: continue
        P = c["groups"]["passes"]
        for i, fid in enumerate(c["id"]):
            p = c["pass"][i]
            e = P.get(str(p)) if p is not None and p >= 0 else None
            out[fid] = (c["obs"][i], c["cam"][i], (e[0] or None, e[4]) if e else (None, 0))
    return out
a, b = load(A), load(B)
by = collections.defaultdict(lambda: collections.Counter())
for fid in a.keys() & b.keys():
    if a[fid][2] != b[fid][2]:
        by[(a[fid][0], a[fid][1])][(a[fid][2], b[fid][2])] += 1
print("frames in both", len(a.keys() & b.keys()), "only 8981", len(a.keys() - b.keys()), "only 8983", len(b.keys() - a.keys()))
print("observation-cameras whose pass kind/size changed:", len(by))
for k, c in sorted(by.items()):
    print(k[0], k[1], dict(c))
