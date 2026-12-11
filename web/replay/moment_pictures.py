#!/usr/bin/env python3
"""
Where the pictures of a flyby or milestone moment are (Sam 2026-12-10: "why are they milestone moments to begin with
if there's no activity?").

Flybys come from the trajectory (every close pass of a moon) and milestones from the mission's calendar, so nothing
said whether the cameras were taking pictures then: 67 of the 258 had no picture within two hours (at most Titan
flybys the radar had Titan at closest approach and the cameras took the approach and the departure, hours either
side), and jumping to one showed empty camera windows. This adds to each flyby and milestone of encounters.json what
the catalog says:

  pics_et, pics_end   a flyby: the first and last picture of the run of pictures of its body a jump should open on,
                      when no picture was taken within NEAR of the flyby itself but some were within REACH: the
                      nearest run before it (the approach), else the nearest after. A run is pictures no more than
                      RUN_GAP apart, and at most RUN_MOST long counted back from its end
  no_pics: true       no picture near it: the moment is the 3D view's alone (the Huygens landing, the final plunge, a
                      flyby other instruments had). A milestone is an instant, so pictures hours from it are not its
                      pictures: none within NEAR is none
  hide: true          a flyby with no picture of its body within FAR that was not a close pass (over CLOSE km and over
                      CLOSE_RADII of the body's radii, where the radii are known): a small moon Cassini happened to
                      pass, never a target. The page leaves it out of its lists

A flyby counts pictures of its own body; where a picture near it is of another target or has no target named (the
catalog names some sky, unknown or another body), any picture within NEAR still means the cameras were busy and the
moment is left as it is. A milestone counts every picture.

  python web/replay/moment_pictures.py web/replay/data      # an existing data folder, patched in place
build_data.py calls add() for every build.
"""
import bisect, glob, json, os, re, sys

NEAR = 2 * 3600        # a picture this close: the moment has its pictures
REACH = 12 * 3600      # the nearest run of pictures may be this far
FAR = 48 * 3600        # no picture of the body this far either side: never photographed on this pass
CLOSE = 5000           # km: a flyby this close is kept whatever the cameras did
CLOSE_RADII = 10       # and one within this many radii of its body (Titan at 8,000 km; not Methone at 9,000)
RUN_GAP = 30 * 60
RUN_MOST = 3 * 3600


def _run(ts, i, step):
    """The run of pictures around ts[i] (no more than RUN_GAP apart), as [first, last]; grown backwards from i when
    step is -1 (a run ending at i, at most RUN_MOST long), forwards when +1 (a run starting at i)."""
    j = i
    while 0 <= j + step < len(ts) and abs(ts[j + step] - ts[j]) <= RUN_GAP and abs(ts[j + step] - ts[i]) <= RUN_MOST:
        j += step
    return [ts[min(i, j)], ts[max(i, j)]]


def _within(ts, t, w):
    return bisect.bisect_right(ts, t + w) - bisect.bisect_left(ts, t - w)


def add(enc, slims, radii=None):
    """Adds pics_et/pics_end, no_pics and hide to the flybys and milestones of enc (in place), from the slim catalogs
    ({"et": [...], "target": [...]}, any order). radii: {BODY: km} where known (mission.json's bodies). Answers how
    many of each it set."""
    radii = radii or {}
    every, by_body = [], {}
    for slim in slims:
        for t, target in zip(slim["et"], slim["target"]):
            every.append(t)
            by_body.setdefault(target, []).append(t)
    every.sort()
    for v in by_body.values():
        v.sort()
    n = {"pics": 0, "no_pics": 0, "hide": 0}
    for e in enc:
        for k in ("pics_et", "pics_end", "no_pics", "hide"):
            e.pop(k, None)
        if e.get("kind") not in ("flyby", "milestone"):
            continue
        t = e["et"]
        own = by_body.get(e.get("body"), []) if e["kind"] == "flyby" else every
        if _within(own, t, NEAR) or _within(every, t, NEAR):
            continue
        if e["kind"] == "milestone":
            e["no_pics"] = True
            n["no_pics"] += 1
            continue
        i = bisect.bisect_left(own, t)
        before = own[i - 1] if i > 0 and t - own[i - 1] <= REACH else None
        after = own[i] if i < len(own) and own[i] - t <= REACH else None
        if before is not None:
            e["pics_et"], e["pics_end"] = [round(v, 2) for v in _run(own, i - 1, -1)]
            n["pics"] += 1
        elif after is not None:
            e["pics_et"], e["pics_end"] = [round(v, 2) for v in _run(own, i, 1)]
            n["pics"] += 1
        elif not _within(own, t, FAR) and e.get("altitude_km", 0) > max(CLOSE, CLOSE_RADII * radii.get(e.get("body"), 0)):
            e["hide"] = True
            n["hide"] += 1
        else:
            e["no_pics"] = True
            n["no_pics"] += 1
    return n


def radii_of(bodies):
    """mission.json's bodies -> {NAME: mean radius, km}"""
    return {name: sum(b["radii"]) / len(b["radii"]) for name, b in bodies.items() if b.get("radii")}


def main():
    data = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    files = sorted(f for f in glob.glob(os.path.join(data, "catalog", "*.json")) if re.fullmatch(r"\d{4}\.json", os.path.basename(f)))
    if not files:
        raise SystemExit(f"{data}: no catalog/<year>.json")
    slims = [json.load(open(f)) for f in files]
    path = os.path.join(data, "encounters.json")
    enc = json.load(open(path))
    n = add(enc, slims, radii_of(json.load(open(os.path.join(data, "mission.json"))).get("bodies", {})))
    json.dump(enc, open(path, "w"))
    kinds = sum(e.get("kind") in ("flyby", "milestone") for e in enc)
    print(f"{path}: {kinds} flybys and milestones; {n['pics']} open on pictures hours away, {n['no_pics']} have none (3D view only), {n['hide']} left out")
    for e in enc:
        if e.get("hide") or e.get("no_pics"):
            print(f"  {'left out' if e.get('hide') else '3D only '}  {e['utc'][:16]}  {e.get('label') or e.get('body')}  {e.get('altitude_km', '')}")


if __name__ == "__main__":
    main()
