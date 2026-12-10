"""moment_pictures.add: where a flyby's or milestone's pictures are. Run: python web/test_moment_pictures.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "replay"))
import moment_pictures as mp

H = 3600
def slim(rows): return {"et": [r[0] for r in rows], "target": [r[1] for r in rows]}
pics = []
pics += [(1000 * H + i * 60, "TITAN") for i in range(10)]                 # at flyby A
pics += [(2000 * H - 5 * H + i * 600, "TITAN") for i in range(6)]         # 5 h to 4.2 h before flyby B
pics += [(2000 * H + 6 * H + i * 600, "TITAN") for i in range(6)]         # and 6 h after it
pics += [(3000 * H + 4 * H + i * 600, "TITAN") for i in range(3)]         # only after flyby C
pics += [(4000 * H + 600, "SKY")]                                         # at flyby D, no target named
pics += [(5000 * H + 3 * H, "SATURN")]                                    # near small-moon pass E, another target
pics += [(7000 * H - 20 * H, "TITAN")]                                    # 20 h before close flyby G
enc = [
    {"kind": "flyby", "body": "TITAN", "et": 1000 * H, "altitude_km": 1000, "utc": "A"},
    {"kind": "flyby", "body": "TITAN", "et": 2000 * H, "altitude_km": 1000, "utc": "B"},
    {"kind": "flyby", "body": "TITAN", "et": 3000 * H, "altitude_km": 1000, "utc": "C"},
    {"kind": "flyby", "body": "ENCELADUS", "et": 4000 * H, "altitude_km": 95, "utc": "D"},
    {"kind": "flyby", "body": "METHONE", "et": 5000 * H, "altitude_km": 9000, "utc": "E"},
    {"kind": "flyby", "body": "ENCELADUS", "et": 6000 * H, "altitude_km": 96, "utc": "F"},
    {"kind": "flyby", "body": "TITAN", "et": 7000 * H, "altitude_km": 1000, "utc": "G"},
    {"kind": "milestone", "label": "Huygens lands on Titan", "et": 8000 * H, "utc": "M"},
    {"kind": "milestone", "label": "Something", "et": 5000 * H + 6 * H, "utc": "N"},
    {"kind": "flyby", "body": "TITAN", "et": 10000 * H, "altitude_km": 7926, "utc": "T"},
    {"kind": "milestone", "label": "At pictures", "et": 1000 * H + 300, "utc": "P"},
    {"kind": "observation", "et": 9000 * H, "end_et": 9001 * H, "utc": "O", "no_pics": True},
]
R = {"TITAN": 2575, "METHONE": 1.5, "ENCELADUS": 252}
n = mp.add(enc, [slim(pics[:20]), slim(pics[20:])], R)
A, B, C, D, E, F, G, M, N, T, P, O = enc
fails = 0
def ok(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m); fails += not c
ok(not any(k in A for k in ("pics_et", "no_pics", "hide")), "a flyby with pictures at it is left as it is")
ok(B.get("pics_et") == 2000 * H - 5 * H and B.get("pics_end") == 2000 * H - 5 * H + 3000, f"pictures before and after: opens on the approach run ({B.get('pics_et')}, {B.get('pics_end')})")
ok(C.get("pics_et") == 3000 * H + 4 * H and C.get("pics_end") == 3000 * H + 4 * H + 1200, "pictures only after: opens on them")
ok(not any(k in D for k in ("pics_et", "no_pics", "hide")), "a picture at the flyby with no target named counts")
ok(E.get("hide") is True, "a far pass of a small moon with no picture of it within two days is left out")
ok(F.get("no_pics") is True and "hide" not in F, "a close flyby with no pictures stays, 3D view only")
ok(G.get("no_pics") is True, "pictures 20 h away are not the flyby's: 3D view only")
ok(M.get("no_pics") is True, "a milestone with no pictures: 3D view only")
ok(N.get("no_pics") is True and "pics_et" not in N, "a milestone with pictures only hours away: 3D view only, not opened on them")
ok(not any(k in P for k in ("pics_et", "no_pics", "hide")), "a milestone with pictures at it (of anything) is left as it is")
ok(T.get("no_pics") is True and "hide" not in T, "a Titan flyby at 8,000 km (3 radii) with no pictures stays, 3D view only")
ok("no_pics" not in O, "other kinds are left alone (a stale field is cleared)")
ok(n == {"pics": 2, "no_pics": 5, "hide": 1}, f"counts {n}")
n2 = mp.add(enc, [slim(pics)], R)
ok(n2 == n, "running it again gives the same")
sys.exit(1 if fails else 0)
