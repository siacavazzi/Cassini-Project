import sys, json, os
sys.path.insert(0, 'web/frames'); sys.path.insert(0, '.')
import reel, obs_mosaic as om
its = json.load(open('web/frames/image_bench_items.json')); its = its['items'] if isinstance(its, dict) else its
hit = []
for it in its:
    f = it.get('frame') or (it.get('frames') or [None])[0]
    if not f: print('no frame', it['name']); continue
    u = om.unit_of(f)
    if u:
        u = u[0]; placed = [fr for fr in u['frames'] if fr[7]]
        m = om.mean_turn([fr[1] for fr in placed]); inview = om.body_in_view(u['key'][0], u['key'][2], [(fr[5], fr[6], fr[7]) for fr in placed])
    else:
        m = om.mean_turn([f]); g = reel.geometry([f]).get(f)
        r = om._row_of()[0].iloc[om._row_of()[1][f]] if f in om._row_of()[1] else None
        inview = om.body_in_view(r['TARGET_NAME'] if r is not None else None, f[0], [tuple(g[:3])] if g and g[2] else [])
    changes = m is not None and not inview and round(m / 90.0) % 4 != 0
    if changes: hit.append(it['name'])
    print(it['name'], f, m, inview, 'CHANGES' if changes else '')
print('affected:', hit)
