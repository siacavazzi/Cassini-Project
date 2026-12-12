# cmp_step.py: stepwalk today vs fixed. Counts steps where the window shows a picture older than one already shown,
# and the per-step picture kinds (c colour, p plain, m movie/mosaic, - nothing)
import json, re, glob
ET = {}
for f in glob.glob('../months/*.json'):
    d = json.load(open(f)); ET.update(zip(d['id'], d['et']))
def newest(u):
    fs = re.findall(r'[NW]1\d{9}_\d+', u or ''); return max(fs, key=lambda f: ET.get(f, 0)) if fs else None
def kind(u):
    u = u or ''
    return 'Movie' if '/frames/movie/' in u else 'Mosaic' if '/mosaic/' in u else 'colour' if 'color.webp' in u else 'plain' if '/processed/' in u else 'blob' if u.startswith('blob') else 'none'
R = {}
for side in ('before', 'after'):
    for l in open(f'step-{side}.jsonl'):
        r = json.loads(l); R[(side, r['name'])] = r
names = [json.loads(l)['name'] for l in open('step-before.jsonl')]
out = {}
for n in names:
    b, a = R[('before', n)], R.get(('after', n))
    def stats(r):
        back = 0; shownmax = -1e18; seq = []; where = []
        for s in r['steps']:
            if not s['vis']: seq.append('-'); continue
            k = kind(s['src']); f = newest(s['src']); e = ET.get(f, 0)
            if e < shownmax - 1: back += 1; where.append(s['id'])
            shownmax = max(shownmax, e); seq.append(k[0])
        return back, ''.join(seq), where
    bb, bs, bw = stats(b); ab, as_, aw = stats(a)
    ch = sum(1 for x, y in zip(b['steps'], a['steps']) if (x['src'] or '').split('#')[0] != (y['src'] or '').split('#')[0])
    out[n] = dict(kind=b['kind'], today=bb, fixed=ab, changed=ch, n=len(b['steps']), today_seq=bs, fixed_seq=as_, today_at=bw, fixed_at=aw)
    print(f"{n[:40]:40s} {b['kind']:6s} older picture back: today {bb:2d} fixed {ab:2d}  steps changed {ch:2d}/{len(b['steps'])}\n   today {bs}\n   fixed {as_}")
json.dump(out, open('fixcheck.json', 'w'), indent=1)
