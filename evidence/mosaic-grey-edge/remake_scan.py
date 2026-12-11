"""List the cached pictures PR 676 can change (read only): every picture under a pass folder of the obs cache whose
report says it is drawn in colour (filters > 1) over the gray base (luminance true), i.e. where over_grey ran.
An upper bound: a picture changes only where the base reached past the colour or its match hit the 4x cap, but the
bench found 16 of the ~20 colour mosaics it holds changed, so all are remade.
  python3 remake_scan.py OBS_DIR OUT.txt      (OBS_DIR e.g. .../cache-half-93958f7/obs-v174-q95)
OUT.txt: one picture file per line (.webp, .hdr.webp, .png, .jpg beside each report)."""
import collections, json, os, sys
root, out = sys.argv[1], open(sys.argv[2], "w")
st, kinds, passes, nbytes = collections.Counter(), collections.Counter(), set(), 0
for d in sorted(os.listdir(root)):
    pd = os.path.join(root, d)
    if not os.path.isdir(pd):
        continue
    for top in os.listdir(pd):
        if top.startswith("tiles-") or not os.path.isdir(os.path.join(pd, top)):
            continue
        for dp, dn, fn in os.walk(os.path.join(pd, top)):
            dn[:] = [x for x in dn if not x.startswith("filters")]   # the filter mosaics do not change
            for f in fn:
                if not f.endswith(".json"):
                    continue
                try:
                    r = json.load(open(os.path.join(dp, f)))
                except Exception:
                    continue
                if not isinstance(r, dict) or not isinstance(r.get("filters"), int):
                    continue
                st["pictures"] += 1
                if r["filters"] > 1 and r.get("luminance"):
                    st["colour over base"] += 1
                    passes.add(d)
                    kinds[r.get("kind")] += 1
                    for ext in (".webp", ".hdr.webp", ".png", ".jpg"):
                        p = os.path.join(dp, f[:-5] + ext)
                        if os.path.exists(p):
                            st["files"] += 1
                            nbytes += os.path.getsize(p)
                            out.write(p + "\n")
print(dict(st), "passes", len(passes), "pictures by kind", dict(kinds), "GB", round(nbytes / 1e9, 2))
