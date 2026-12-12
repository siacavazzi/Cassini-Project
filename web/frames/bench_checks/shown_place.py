"""
Shown-body place check (2026-12-12: the 2001-10-30/31 Jupiter stills N1383124726_1 and N1383182086_1, archive target
UNK, came out of the redraw with Jupiter at the frame's left edge, moved away from the middle by twice its offset).
A frame whose archive target SPICE cannot name (SKY, UNK) is placed on the body it shows (bootleg_autonav.seen_body);
its target row is worked out on that body, so its x, y are find_target's own shift. shown_targets negated them, as if
they were the bodies table's places on the frame, and every such frame's picture, stack and movie took the
negative: 3,417 frames over the mission (Saturn 3,139, Iapetus 80, Enceladus 50 ...), 1,201 centred pictures in the
live cache. No check saw it: the pictures are centred "by SPICE", only on the wrong side.

  shown_place   frames shown_targets places other than at the shift of the target row worked out on the body it
                names (the seen rule's frames: t.target = the body), over the mission's geometry cache. Limit 0.
"""
from bench_checks import Result, check


def misplaced(db, version, shown):
    """Frames of shown whose shift differs from the target row worked out on the same body."""
    rows = {f: (t, x, y) for f, t, x, y in db.execute("SELECT frame, target, x, y FROM target WHERE version = ? "
                                                        "AND error IS NULL", (version,))}
    out = []
    for f, (body, x, y, _) in shown.items():
        row = rows.get(f)
        if row and row[0] == body and (abs(row[1] - x) > 1e-6 or abs(row[2] - y) > 1e-6):
            out.append(f)
    return sorted(out)


@check("shown_place", kinds=("still", "composite", "movie"), default=True, owner="jupiter centring thread",
       worse_by=0.0, about="frames placed on the body they show at the negative of SPICE's shift (UNK/SKY frames)")
def shown_place(p, limit=0):
    got = p.collected("shown_place")
    if not got or got.get("mission") is None:
        return Result(None, limit, True, "the build kept no geometry facts (collect hook missing)")
    n = got["mission"]
    return Result(n, limit, n <= limit, f"{n} frames placed on the body they show away from SPICE's shift for it",
                  where=", ".join(got.get("examples") or []) or None)


@shown_place.collect
def _shown(ctx):
    import bootleg_autonav as ba
    if not ba.GEOMETRY_CACHE:
        return None
    bad = misplaced(ba._geometry_db(), ba.GEOMETRY_VERSION, ba.shown_targets())
    return {"mission": len(bad), "examples": bad[:3]}


ITEMS = [
    {"name": "titan-shown-still", "kind": "still", "frame": "N1481149251_3", "group": "hard",
     "watch": "Titan in an optical-navigation frame filed under SKY (2004-12), centred on Titan, not pushed down-left",
     "checks": {"shown_place": {}}},
]
