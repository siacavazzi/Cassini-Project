"""passes.py OUT.csv: every pass the sky-quarter rule renames (its cache names get the _nq1 tag),
with camera axes, the turn today and the turn after this PR. Run from the repo root."""
import sys, csv
sys.path.insert(0, 'web/frames'); sys.path.insert(0, '.')
import reel, obs_mosaic as om
reel.load_index(); idx, obs = om._observations()
w = csv.writer(open(sys.argv[1], 'w', newline=''))
w.writerow(['target', 'observation', 'camera', 'first_frame', 'frames', 'camera_axes_deg', 'turn_after_deg', 'set_by'])
n = 0
for target, ob, inst in obs.keys():
    cam = "N" if inst == "ISSNA" else "W"
    try: us = om.units(target, ob, cam)
    except Exception: continue
    for u in us:
        if not om.sky_turned(u): continue
        ids = [fr[1] for fr in u['frames'] if fr[7]] or [u['frames'][0][1]]
        m = om.mean_turn(ids); after = om.view_turn(u)
        north = round(m - 90 * round(m / 90), 2) if m is not None else None
        by = 'north' if after is not None and north is not None and abs(after - north) < 1e-6 else 'body neighbour'
        w.writerow([target, ob, cam, u['frames'][0][1], len(u['frames']), m, after, by]); n += 1
print('passes', n)
