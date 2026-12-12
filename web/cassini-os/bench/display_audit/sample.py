# sample.py: stratified pass sample from the page's own month tables (/data/months/*.json) -> sample.json
import json, glob, random, collections, sys, urllib.request
random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
BASE = "http://192.168.68.51:8981"
P = collections.defaultdict(lambda: {"ids": [], "et": [], "sets": set()})
info, sets = {}, {}
for f in sorted(glob.glob("../months/*.json")):
    d = json.load(open(f))
    for k, v in d["groups"]["passes"].items(): info[int(k)] = v
    for k, v in d["groups"]["sets"].items(): sets[int(k)] = v
    for i, pid in enumerate(d["pass"]):
        if pid < 0: continue
        p = P[pid]; p["ids"].append(d["id"][i]); p["et"].append(d["et"][i]); p["cam"] = d["cam"][i]; p["obs"] = d["obs"][i]
        p["target"] = d["target"][i]
        if d["set"][i] >= 0: p["sets"].add(d["set"][i])
def year(et): return 2000 + int(et // 31557600)
rows = []
for pid, p in P.items():
    if pid not in info: continue
    kind, obs, pn, last, n, toss = info[pid]
    rows.append(dict(pass_=pid, kind=kind or "still", obs=obs, cam=p["cam"], n=len(p["ids"]), year=year(p["et"][0]), toss=toss,
                     target=p["target"], ids=p["ids"], et=p["et"], sets=sorted(p["sets"])))
by = collections.defaultdict(list)
for r in rows:
    k = r["kind"]
    if k == "still": k = "colour-true" if any(sets[s][0] == "true" for s in r["sets"]) else "colour-false" if r["sets"] else "plain"
    r["strat"] = k; by[k].append(r)
print({k: len(v) for k, v in by.items()}, file=sys.stderr)
WANT = {"plain": 25, "colour-true": 18, "colour-false": 12, "mosaic": 22, "mosaic_movie": 16, "movie": 45}
out = []
for k, n in WANT.items():
    pool = by[k]; pool.sort(key=lambda r: r["et"][0])
    # spread across time: split into n bins, one random per bin; alternate cameras
    for b in range(n):
        seg = pool[b * len(pool) // n:(b + 1) * len(pool) // n]
        cam = "NW"[b % 2]; c = [r for r in seg if r["cam"] == cam] or seg
        out.append(random.choice(c))
# Sam's known moments
def at(utc_prefix_et, cam=None, obs_has=None, lo=None, hi=None):
    c = [r for r in rows if lo <= r["et"][0] <= hi and (not cam or r["cam"] == cam) and (not obs_has or obs_has in r["obs"])]
    return c
def et_of(iso):
    import datetime; t = datetime.datetime.fromisoformat(iso).replace(tzinfo=datetime.timezone.utc).timestamp()
    return t - 946727935.816
known = []
for lab, iso, span, cam, has in [("Sam 188SA FEATRAK001", "2013-05-03T20:07:31", 3600, "N", "FEATRAK"),
                                  ("Sam Enceladus 2005-02-17", "2005-02-17T05:46:09", 86400, None, "EN_"),
                                  ("Jupiter approach Oct 2000", "2000-10-20T00:00:00", 86400 * 10, None, "JU_"),
                                  ("Jupiter approach Nov 2000", "2000-11-20T00:00:00", 86400 * 10, None, "JU_"),
                                  ("Saturn approach Apr 2004", "2004-04-15T00:00:00", 86400 * 10, None, None),
                                  ("Saturn approach Jun 2004", "2004-06-05T00:00:00", 86400 * 10, None, None),
                                  ("Earth Smiled 2013-07-19", "2013-07-19T21:30:00", 7200, None, None),
                                  ("Enceladus plume", None, None, None, "PLUME")]:
    if iso:
        e = et_of(iso); c = [r for r in rows if r["et"][0] - span <= e <= r["et"][-1] + span and (not cam or r["cam"] == cam) and (not has or has in r["obs"])]
        c.sort(key=lambda r: (r["kind"] == "still", abs(r["et"][0] - e)))
        c = c[:2]
    else:
        c = [r for r in rows if has in r["obs"] and r["target"] == "ENCELADUS"]; c.sort(key=lambda r: -r["n"]); c = c[:2]
    for r in c: known.append(dict(r, strat=r["strat"], label=lab))
seen = set(); res = []
for r in known + out:
    if r["pass_"] in seen: continue
    seen.add(r["pass_"]); r = dict(r); r.setdefault("label", "")
    # whether the page draws the movie (steady table) or the server ({"local": false})
    if r["kind"] in ("movie",):
        try: r["steady"] = json.load(urllib.request.urlopen(f"{BASE}/frames/movie/{r['ids'][len(r['ids'])//2]}.steady.json", timeout=20))
        except Exception as ex: r["steady"] = {"error": str(ex)}
        r["local"] = r["steady"].get("local", True) if isinstance(r["steady"], dict) else True
        r.pop("steady")
    res.append(r)
json.dump(res, open(sys.argv[2] if len(sys.argv) > 2 else "sample.json", "w"))
print(len(res), collections.Counter(r["strat"] for r in res), collections.Counter(str(r.get("local")) for r in res if r["kind"] == "movie"), file=sys.stderr)
# top up: movie passes the server draws whole ({"local": false}), up to 15
whole = [r for r in res if r.get("local") is False]
pool = by["movie"][:]; random.shuffle(pool)
for r in pool:
    if len(whole) >= 15: break
    if r["pass_"] in seen: continue
    try: st = json.load(urllib.request.urlopen(f"{BASE}/frames/movie/{r['ids'][len(r['ids'])//2]}.steady.json", timeout=20))
    except Exception: continue
    if isinstance(st, dict) and st.get("local") is False:
        r = dict(r, local=False, label="whole"); seen.add(r["pass_"]); res.append(r); whole.append(r)
json.dump(res, open(sys.argv[2] if len(sys.argv) > 2 else "sample.json", "w"))
print(len(res), "whole", len(whole), file=sys.stderr)
