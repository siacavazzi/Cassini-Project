"""scope.py: which image-bench items change under the sky-quarter rule (run from the repo root).
An item changes when its pass is sky_turned (no body in view, turned off north) or, for a lone
still, when centre_view marks it sky."""
import sys, json
sys.path.insert(0, 'web/frames'); sys.path.insert(0, '.')
import reel, obs_mosaic as om
reel.load_index()
its = json.load(open('web/frames/image_bench_items.json')); its = its['items'] if isinstance(its, dict) else its
hit = []
for it in its:
    f = it.get('frame') or (it.get('frames') or [None])[0]
    if not f: print('no frame', it['name']); continue
    u = om.unit_of(f)
    if u: changes = om.sky_turned(u[0])
    else:
        try: changes = bool(om.centre_view(f).get('sky'))
        except Exception: changes = False
    if changes: hit.append(it['name'])
    print(it['name'], f, 'CHANGES' if changes else '')
print('affected:', hit)
