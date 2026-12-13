"""
SPICE place check (Sam 2026-12-12, two days before launch: Jupiter's departure pictures, 2001-03-08, "not centered at
all" though SPICE centring exists; "how do we not catch that?"). The mission kernels had no Jupiter after 2001-03-07
12:00, find_target failed with SPICE(SPKINSUFFDATA) for 1,335 Jupiter frames, the geometry cache kept the error, and
every picture drawing on it fell back without a word to the frame as taken ("SPICE has no place for the frame"). Every
other check judged pictures that SPICE did place, and the comparison only sees what a change moves, so a stretch wrong
from the start and touched by no fix was never seen.

  spice_place   frames SPICE could not place for want of kernel coverage (no ephemeris or no pointing at their time),
                among the item's own frames, and (an item with {"mission": true}, jupiter-departure-still) over the
                whole mission's geometry cache, so any bench run sees the mission's count. A frame whose archive target SPICE
                cannot name (SKY, UNK: the seen rule's business) or a body behind the camera is the frame's own
                answer, not counted. Limit 0: each such frame is a picture published uncentred.
"""
from bench_checks import Result, check

# SPICE's errors for a moment its kernels do not cover (not the frame's own answer: a kernel is missing)
COVERAGE = ("SPKINSUFFDATA", "CKINSUFFDATA", "NOFRAMECONNECT", "FRAMEDATANOTFOUND", "NOTINPOINTING", "NOPOINTING")


def coverage_gaps(db, version, frames=None):
    """{frame: error} of the geometry cache's target rows holding a coverage error (COVERAGE), of frames or of all."""
    where = " OR ".join("error LIKE ?" for _ in COVERAGE)
    args = [f"%{c}%" for c in COVERAGE]
    rows = db.execute(f"SELECT frame, error FROM target WHERE version = ? AND ({where})", (version, *args))
    out = {f: e for f, e in rows}
    if frames is not None:
        out = {f: e for f, e in out.items() if f in set(frames)}
    return out


@check("spice_place", kinds=("still", "composite", "movie"), default=True, owner="jupiter centring thread",
       worse_by=0.0, about="pictures published uncentred because the SPICE kernels miss their moment (2001 Jupiter)")
def spice_place(p, limit=0, mission=False):
    """The item's frames SPICE could not place for want of coverage; with mission (the item that carries the
    mission-wide sweep, jupiter-departure-still), every such frame of the mission's geometry cache counts too."""
    got = p.collected("spice_place")
    if not got or got.get("mission") is None:
        return Result(None, limit, True, "the build kept no geometry facts (collect hook missing)")
    n, own = got["mission"], got.get("item") or []
    where = ", ".join(own[:3]) or (", ".join(got.get("examples") or []) if mission else None) or None
    by = ", ".join(f"{k} {v}" for k, v in sorted((got.get("by_target") or {}).items(), key=lambda kv: -kv[1])[:4])
    value = len(own) + (n if mission else 0)
    return Result(value, limit, value <= limit,
                  f"{len(own)} of this item's frames and {n} of the mission's SPICE could not place for want of kernel "
                  f"coverage ({by or 'none'})", where=where)


@spice_place.collect
def _place(ctx):
    import collections
    import bootleg_autonav as ba
    if not ba.GEOMETRY_CACHE:
        return None
    db = ba._geometry_db()
    gaps = coverage_gaps(db, ba.GEOMETRY_VERSION)
    it, u = ctx.item, ctx.unit
    frames = [fr[1] for fr in u["frames"]] if u else list(it.get("set") or [it.get("frame")])
    by = collections.Counter()
    for (target,) in db.execute(f"SELECT target FROM target WHERE version = ? AND frame IN "
                                f"({','.join('?' * len(gaps))})", (ba.GEOMETRY_VERSION, *gaps)) if gaps else ():
        by[target or "?"] += 1
    # (the target column is empty on an error row: named from the index instead)
    if gaps and not sum(v for k, v in by.items() if k != "?"):
        try:
            idx, row = ctx.om._row_of()
            by = collections.Counter(str(idx.iloc[row[f]]["TARGET_NAME"]) for f in gaps if f in row)
        except Exception:   # noqa: BLE001
            pass
    return {"mission": len(gaps), "item": sorted(f for f in frames if f in gaps), "by_target": dict(by),
            "examples": sorted(gaps)[:3]}


ITEMS = [
    {"name": "jupiter-departure-still", "kind": "still", "frame": "N1362758004_1", "group": "hard",
     "watch": "Jupiter crescent 2001-03-08 centred on SPICE's Jupiter (no Jupiter ephemeris after 03-07 12:00 before)",
     "checks": {"spice_place": {"mission": True}}},
    {"name": "jupiter-departure-composite", "kind": "composite", "frame": "N1362758108_1", "group": "hard",
     "watch": "Jupiter crescent in colour 2001-03-08, centred, channels on one disk"},
]
