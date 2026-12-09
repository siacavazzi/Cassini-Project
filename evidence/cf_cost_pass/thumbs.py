import json,sys,re
from urllib.parse import urlparse, parse_qsl
MIX = {"landing": .25, "play60": .15, "play600": .15, "play3600": .05, "movie": .05, "mosaic": .05, "jump": .05, "windows": .05, "phone": .20}
run=sys.argv[1]
tot={'film128':0,'chan256':0,'all':0,'dropped':0}
for s,w in MIX.items():
    d=json.load(open(f'{run}/{s}.json')); m=d['seconds']/60
    c={'film128':0,'chan256':0,'all':0,'dropped':0}
    for r in d['requests']:
        if '/frames/' not in r['url'] or not r['url'].startswith('http') or r['cache']!='net': continue
        u=urlparse(r['url']); q=dict(parse_qsl(u.query)); c['all']+=1
        if r.get('canceled'): c['dropped']+=1
        if q.get('size')=='128' and (u.path.startswith('/frames/movie/') or re.match(r'^/frames/[NW]\d',u.path)): c['film128']+=1
        if q.get('size')=='256' and u.path.startswith('/frames/processed/'): c['chan256']+=1
    print(s, {k:round(v/m,1) for k,v in c.items()})
    for k in tot: tot[k]+=w*c[k]/m
print('mix', {k:round(v,1) for k,v in tot.items()}, {k:f"{100*v/tot['all']:.0f}%" for k,v in tot.items()})
