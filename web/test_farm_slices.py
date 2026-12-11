"""farm's slices bookkeeping: every machine's records reach the hub (each ships slices-<machine>.json, the merge joins
them all), and a merge joining records while a build on the hub records its phase loses neither's."""
import json
import multiprocessing as mp
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import farm  # noqa: E402
import slices  # noqa: E402

V = {"v": 1}


def builder(cache, n):
    for k in range(n):
        slices.record(cache, f"phase{k}", [("2008-07-01T00:00:00", "2009-01-01T00:00:00")], V)


def merger(into, src, n):
    for _ in range(n):
        farm.join_slices(into, [src])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        hub, inc = os.path.join(tmp, "hub"), os.path.join(tmp, "incoming")
        os.makedirs(inc)
        # two machines shipping to one folder: both machines' records are joined
        for m, y in (("mbp", "2014"), ("mbp2", "2012")):
            mine = os.path.join(tmp, m)
            slices.record(mine, "frames", [(f"{y}-01-01T00:00:00", f"{int(y) + 1}-01-01T00:00:00")], V)
            with open(os.path.join(mine, "slices.json")) as a, open(os.path.join(inc, f"slices-{m}.json"), "w") as b:
                b.write(a.read())
        assert farm.join_slices(hub, [inc]) == 2, slices.read(hub)
        assert farm.join_slices(hub, [inc]) == 0
        # the shipped files are bookkeeping, never merged into the cache as files
        open(os.path.join(inc, "a.webp"), "w").write("x")
        got = farm.merge(hub, inc, link=True)
        assert got["linked"] == 1 and not os.path.exists(os.path.join(hub, "slices-mbp.json")), got
        # a build recording phases on the hub while merges join records into it: nothing is lost
        for k in range(30):
            slices.record(inc, f"shipped{k}", [("2011-01-01T00:00:00", "2012-01-01T00:00:00")], V)
        ps = [mp.Process(target=builder, args=(hub, 60)), mp.Process(target=merger, args=(hub, inc, 60))]
        [p.start() for p in ps]
        [p.join() for p in ps]
        phases = {r["phase"] for r in slices.read(hub)["records"]}
        assert {f"phase{k}" for k in range(60)} <= phases and {f"shipped{k}" for k in range(30)} <= phases, \
            sorted(phases)
    print("farm slices: ok")
