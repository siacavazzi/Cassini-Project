# analyse.py results.jsonl [...] -> flags per (pass, mode), counts per flag kind; writes flags.json
import json, sys, re, os, collections, urllib.request
BASE = "http://192.168.68.51:8981"
recs = [json.loads(l) for f in sys.argv[1:] for l in open(f) if l.strip()]
def kind(u):
    u = u or ""
    if u.startswith("blob:"): return "drawn"
    if "/frames/movie/" in u: return "rolling" if "mode=rolling" in u else "movie"
    if "/frames/mosaic/" in u: return "mosaic"
    if "color.webp" in u or "/frames/color" in u: return "colour"
    if "/frames/processed/" in u: return "plain"
    if "/frames/raw" in u or "/frames/thumb" in u: return "raw"
    if not u: return "none"
    return "other:" + u[:40]
fid = lambda u: (re.findall(r"[NW]1\d{9}_\d+", u or "") or [None])
flags = collections.defaultdict(list)
def flag(k, r, **kw): flags[k].append(dict(i=r["i"], mode=r["mode"], run=r["run"], strat=r["strat"], obs=r["obs"], cam=r["cam"], local=r.get("local"), label=r.get("label"), **kw))
have = {}
def cache_has(fid_):
    if fid_ not in have:
        try: have[fid_] = urllib.request.urlopen(f"{BASE}/frames/processed/{fid_}.webp?center=1&size=1024", timeout=20).status
        except Exception as e: have[fid_] = getattr(e, "code", -1)
    return have[fid_]
import glob
LASTET, ETOF = {}, {}
FK = {}   # frame id -> (pass kind, set id, set colour kind)
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../months/*.json"))):
    d = json.load(open(f)); ps = d["groups"]["passes"]; ss = d["groups"]["sets"]
    for i, fid_ in enumerate(d["id"]):
        p = ps.get(str(d["pass"][i])) if d["pass"][i] >= 0 else None; st = d["set"][i]
        FK[fid_] = ((p[0] or "still") if p else "still", st, ss[str(st)][0] if st >= 0 and str(st) in ss else None)
        if st >= 0: LASTET[st] = max(LASTET.get(st, -1e18), d["et"][i]); ETOF[fid_] = d["et"][i]
def expect_frame(f):
    k, st, sk = FK.get(f, ("?", -1, None))
    if k == "movie": return {"movie", "drawn"}
    if k == "mosaic": return {"mosaic", "drawn"}
    if k == "mosaic_movie": return {"rolling", "drawn", "mosaic"}
    if st >= 0: return {"colour", "drawn", "movie"} if ETOF.get(f) == LASTET.get(st) else {"colour", "drawn", "movie", "plain"}
    return {"plain", "drawn", "colour", "movie"}
def expect(r):
    # what the camera window of the pass's camera should end on
    s = r["strat"]
    if s == "movie": return {"movie", "drawn"}
    if s == "mosaic": return {"mosaic", "drawn"}
    if s == "mosaic_movie": return {"rolling", "drawn", "mosaic"}
    if s.startswith("colour"): return {"colour", "movie", "drawn"}
    return {"plain", "drawn", "colour"}
for r in recs:
    if r.get("error"): flag("harness-error", r, error=r["error"][:200]); continue
    # (1) picture requests that failed, and what the window put up after
    for n in r.get("net", []):
        if n["s"] >= 400 or n["s"] < 0: flag("http-error", r, status=n["s"], url=n["u"], uk=kind(n["u"]))
    ups = [u for u in r.get("ups", []) if u["a"] != "load"]
    loads = [u for u in r.get("ups", []) if u["a"] == "load"]
    if r["run"] == "jump":
        for jp in r["jumps"]:
            for sh in jp["shows"]:
                if sh["cam"] != r["cam"]: continue
                last = sh.get("dsrc") or sh.get("src")
                k = kind(last)
                if k not in expect_frame(jp["id"]) and not (r["strat"] in ("plain",) and k == "none"):
                    flag("standin-left-up", r, frame=jp["id"], iso=jp["iso"], shows=k, url=(last or "")[:160], tag=sh["kind"], msg=sh["msg"] if sh["msgVis"] else "", href=jp["href"])
                # (4) wrong camera's frame
                for f in fid(last):
                    if f and f[0] != sh["cam"]: flag("wrong-camera", r, frame=jp["id"], shows=f, url=last[:160], href=jp["href"])
                # (7) "No picture"/"No signal" on a frame the cache has
                if sh["msgVis"] and re.search(r"No picture|No signal", sh["msg"]):
                    st = cache_has(jp["id"]); flag("no-picture-msg", r, frame=jp["id"], msg=sh["msg"][:80], cache=st, href=jp["href"], shows=k)
                # (6) N PLACES vs mosaic
                m = re.search(r"(\d+) PLACES", sh["kind"] or "")
                if m: flag("places-label", r, frame=jp["id"], tag=sh["kind"], report=(sh.get("report") or "")[:200], href=jp["href"])
        # (3) zoom flip within a jump: consecutive loaded pictures of the window with different aspect
        bytag = collections.defaultdict(list)
        for u in loads:
            if u["cam"] == r["cam"] and u.get("w"): bytag[u.get("ts")].append(u)
        for ts, L in bytag.items():
            for a, b in zip(L, L[1:]):
                ra, rb = a["w"] / max(1, a["h"]), b["w"] / max(1, b["h"])
                if abs(ra - rb) > 0.08 and ts:
                    flag("aspect-flip", r, at=ts, a=f"{kind(a['dsrc'] or a['src'])} {a['w']}x{a['h']}", b=f"{kind(b['dsrc'] or b['src'])} {b['w']}x{b['h']}",
                         ua=(a["dsrc"] or a["src"] or "")[:120], ub=(b["dsrc"] or b["src"] or "")[:120])
        # kinds put up within each jump that are not the expected kind before the final (transient stand-ins)
        byj = collections.defaultdict(list)
        for u in ups:
            if u["cam"] == r["cam"] and u.get("ts"): byj[u["ts"]].append(kind(u["dsrc"] or u["src"]))
        for ts, ks in byj.items():
            bad = [k for k in ks if k not in expect(r) and k != "none"]
            if bad and ks and ks[-1] in expect(r): flag("transient-standin", r, at=ts, seq=",".join(ks)[:200])
        # painted stand-ins: a picture of another kind (or an older frame) drawn on screen before the one the mode asks for
        pj = collections.defaultdict(list)
        for u in r.get("ups", []):
            if u["a"] == "paint" and u["cam"] == r["cam"] and u.get("ts"): pj[u["ts"]].append(u)
        for ts, L in pj.items():
            ks = [kind(u["dsrc"] or u["src"]) for u in L]
            exp = expect_frame(ts)
            for a, b, ka, kb in zip(L, L[1:], ks, ks[1:]):
                if ka not in exp and kb in exp:
                    flag("painted-standin", r, at=ts, shown=f"{ka} {fid(a['dsrc'] or a['src'])[0]} {a['w']}x{a['h']}", then=f"{kb} {fid(b['dsrc'] or b['src'])[0]} {b['w']}x{b['h']}", ms=round(b["t"] - a["t"]),
                         ua=(a["dsrc"] or a["src"] or "")[:150], ub=(b["dsrc"] or b["src"] or "")[:150]); break
    for e in r.get("errs", []): flag("console-error", r, err=e[:200])
out = {k: v for k, v in flags.items()}
json.dump(out, open("flags.json", "w"), indent=0)
print(f"{len(recs)} runs; passes {len(set(r['i'] for r in recs))}")
for k, v in sorted(out.items(), key=lambda kv: -len(kv[1])):
    print(f"{k:20s} {len(v):5d} flags  {len(set((x['i']) for x in v)):4d} passes  by strat {dict(collections.Counter(x['strat'] for x in v))}")
# playback runs: repeats, out-of-order, and the scrubbed page vs a fresh page at the same time
pl = collections.defaultdict(list)
def fet(f): return ETOF.get(f) or ETALL.get(f)
ETALL = {}
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../months/*.json"))):
    d = json.load(open(f)); ETALL.update(zip(d["id"], d["et"]))
for r in recs:
    if r["run"] != "play" or r.get("error"): continue
    for leg in r["legs"]:
        for cam in "NW":
            L = [u for u in leg["ups"] if u["cam"] == cam and u["a"] == "load"]
            urls = [(u["dsrc"] or u["src"] or "").split("#")[0] for u in L]
            def newest(u):
                fs = re.findall(r"[NW]1\d{9}_\d+", u or "")
                return max(fs, key=lambda f: ETALL.get(f, 0)) if fs else None
            ids = [(newest(u["dsrc"] or u["src"]), kind(u["dsrc"] or u["src"])) for u in L]
            ids = [x for x in ids if x[0]]
            rep = sum(1 for a, b in zip(urls, urls[1:]) if a == b)
            bounce = [(a, b, c) for a, b, c in zip(ids, ids[1:], ids[2:]) if a == c and a[0] != b[0]]
            if bounce: flag("play-bounce", r, speed=leg["speed"], wcam=cam, count=len(bounce), ex=[f"{a[1]}:{a[0]} {b[1]}:{b[0]} {c[1]}:{c[0]}" for a, b, c in bounce[:4]])
            back = [(a, b) for a, b in zip(ids, ids[1:]) if fet(a[0]) and fet(b[0]) and fet(b[0]) < fet(a[0]) - 1]
            pl["play-legs"].append(dict(i=r["i"], strat=r["strat"], cam=cam, speed=leg["speed"], n=len(ids), repeats=rep, backwards=len(back)))
            if back: flag("play-backwards", r, speed=leg["speed"], wcam=cam, pairs=[f"{a[1]}:{a[0]} -> {b[1]}:{b[0]}" for a, b in back[:5]], count=len(back))
            if rep: flag("play-repeat", r, speed=leg["speed"], wcam=cam, count=rep, of=len(ids))
    fin = {s["cam"]: s for s in r["marks"][-1]["shows"]}
    for s in r.get("fresh", []):
        a = fin.get(s["cam"]); 
        if not a: continue
        ua, ub = a["dsrc"] or a["src"], s["dsrc"] or s["src"]
        if fid(ua)[0] != fid(ub)[0] or kind(ua) != kind(ub):
            flag("scrub-vs-fresh", r, wcam=s["cam"], scrubbed=f"{kind(ua)} {fid(ua)[0]} {a['kind']}", fresh=f"{kind(ub)} {fid(ub)[0]} {s['kind']}", ua=(ua or "")[:140], ub=(ub or "")[:140])
json.dump({k: v for k, v in flags.items()}, open("flags.json", "w"), indent=0)
if pl["play-legs"]:
    print("play legs", len(pl["play-legs"]), "with repeats", sum(1 for x in pl["play-legs"] if x["repeats"]), "with backwards", sum(1 for x in pl["play-legs"] if x["backwards"]))
    for k in ("play-backwards", "play-repeat", "play-bounce", "scrub-vs-fresh"):
        print(k, len(flags.get(k, [])), "passes", len(set(x["i"] for x in flags.get(k, []))))
