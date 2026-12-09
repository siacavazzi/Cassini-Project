import json, sqlite3, os
H=os.path.expanduser("~/claude-scratch/mosaic-first-lap/")
ch=json.load(open(H+"changed.json"))
db=sqlite3.connect("file:/Volumes/SAM_IAC_PHOTO/claude-scratch/cf-deploy/state-r2/ledger.sqlite?mode=ro", uri=True)
tags=set(); pics=[]; missing=[]
for f,v in ch.items():
    for fid in v["changed"]:
        got=[]
        for tag in ("tc554987adde0",):
            p=f"pass/{tag}/frames/movie/{fid}.webp~mode=rolling"
            got=[r[0] for r in db.execute("select key from held where key >= ? and key < ?", (p, p+"\x7f"))]
        if not got: missing.append(fid)
        pics += got
tab=[l.strip() for l in open(H+"tables.txt")]
keys={v["key"] for v in ch.values()}
tables=[t for t in tab if t.split("/")[3] in keys]
json.dump({"pics":pics,"tables":tables,"missing":missing},open(H+"keys.json","w"))
import collections
print(len(pics), collections.Counter(p.split("~",1)[1] for p in pics), "tables", len(tables), "missing frames", len(missing), "passes with tables", len({t.split('/')[3] for t in tables}))
