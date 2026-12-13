#!/usr/bin/env python3
"""Build farm (web/frames/farm.py): units and their order, claims shared by two machines (heavy end and light end,
pinned units, a restart resuming its own claim), the prebuild commands a unit runs, shipping with freeing, and
verify / compare / merge of the machines' caches.

  python web/test_farm.py
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import farm  # noqa: E402
import slices  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def test_units():
    months = {(2004, 3): 100, (2004, 9): 300, (2005, 1): 40, (2007, 2): 500, (2007, 8): 500, (1999, 1): 5}
    units = farm.make_units(months, split_share=0.3)
    names = [u["unit"] for u in units]
    assert names == ["2007a", "2007b", "2004", "2005", "1999"], names        # 2007 is >30%: two halves
    u = units[0]
    assert (u["from"], u["until"], u["pictures"]) == ("2007-01-01", "2007-07-01", 500)
    assert units[2]["years"] == "2004" and units[2]["pictures"] == 400
    costly = farm.make_units(months, year_cost={"2005": 30}, split_share=0.9)
    assert costly[0]["unit"] == "2005", costly                               # 40 pictures at 30x outweigh 1000
    assert farm.unit_spans(units[0]) == [("2007-01-01T00:00:00", "2007-07-01T00:00:00")]
    assert farm.unit_spans(units[2]) == [("2004-01-01T00:00:00", "2005-01-01T00:00:00")]
    return 1


def test_estimate():
    plan = {"units": [{"unit": "all-frames", "only": "mini", "hours": 1.0, "weight": 0},
                      {"unit": "a", "weight": 3600}, {"unit": "b", "weight": 3600}, {"unit": "c", "weight": 3600}]}
    f = {"s_per_picture": 1.0, "machines": {"mini": {"speed": 1, "end": "light"}, "mbp": {"speed": 2, "end": "heavy"}}}
    est = farm.estimate(plan, f)
    assert abs(est["machines"]["mbp"] - 1.0) < 1e-9 and abs(est["machines"]["mini"] - 2.0) < 1e-9, est
    assert abs(est["hours"] - 2.0) < 1e-9
    return 1


def test_claims(tmp):
    shared = farm.Shared(os.path.join(tmp, "farm"))
    plan = {"units": [{"unit": "all-frames", "only": "mini", "phases": ["frames"]},
                      {"unit": "2007", "weight": 9}, {"unit": "2005", "weight": 5}, {"unit": "2003", "weight": 1}]}
    mini, mbp = {"end": "light"}, {"end": "heavy"}
    assert farm.next_unit(shared, plan, "mbp", mbp)["unit"] == "2007"       # heaviest; never the pinned one
    assert farm.next_unit(shared, plan, "mini", mini)["unit"] == "all-frames"
    # mini restarted before finishing all-frames: it resumes its own claim, it doesn't take another
    assert farm.next_unit(shared, plan, "mini", mini)["unit"] == "all-frames"
    shared.write("{}", "done", "all-frames.json")
    assert farm.next_unit(shared, plan, "mini", mini)["unit"] == "2003"     # the lightest left
    shared.write("{}", "done", "2007.json")
    assert farm.next_unit(shared, plan, "mbp", mbp)["unit"] == "2005"
    shared.write("{}", "done", "2005.json")
    shared.write("{}", "done", "2003.json")
    assert farm.next_unit(shared, plan, "mbp", mbp) is None
    assert json.loads(shared.read("claims", "2005", "owner.json"))["machine"] == "mbp"
    assert shared.claim("2005") is False
    return 1


def test_slots(tmp):
    """Two slots of one machine never get the same unit; build_unit runs every phase and writes done/."""
    shared = farm.Shared(os.path.join(tmp, "slotfarm"))
    plan = {"phases": ["composites", "processed"], "units": [{"unit": "2017-08", "weight": 9}, {"unit": "2017-04", "weight": 8},
                                                             {"unit": "2017-09", "weight": 1}]}
    m = {"end": "heavy"}
    a = farm.next_unit(shared, plan, "mbp", m)
    b = farm.next_unit(shared, plan, "mbp", m, busy={a["unit"]})
    assert (a["unit"], b["unit"]) == ("2017-08", "2017-04"), (a, b)
    # a restart with both claims open: each slot resumes a different one of its own
    c = farm.next_unit(shared, plan, "mbp", m)
    d = farm.next_unit(shared, plan, "mbp", m, busy={c["unit"]})
    assert {c["unit"], d["unit"]} == {"2017-08", "2017-04"}, (c, d)
    fake = os.path.join(tmp, "fakepy")
    write(fake, "#!/bin/sh\necho \"$@\"\n")
    os.chmod(fake, 0o755)
    logdir = os.path.join(tmp, "slotlogs")
    os.makedirs(logdir)
    mach = {"name": "mbp", "cache": os.path.join(tmp, "c"), "status": os.path.join(tmp, "s", "slot1"), "procs": 8}
    write(os.path.join(tmp, "s", "slot1", "errors-processed-1of8.jsonl"), '{"item": "OLD", "error": "from an earlier unit", "at": 1}\n')
    fake_err = os.path.join(tmp, "fakepy-err")
    write(fake_err, "#!/bin/sh\necho \"$@\"\nphase=$3; while [ $# -gt 0 ]; do [ \"$1\" = --status ] && st=$2; shift; done\n"
                    "mkdir -p $st; echo \"{\\\"item\\\": \\\"NEW\\\", \\\"error\\\": \\\"IndexError\\\", \\\"at\\\": $(date +%s)}\" "
                    "> $st/errors-$phase-0of8.jsonl\n")
    os.chmod(fake_err, 0o755)
    farm.build_unit(shared, {}, plan, "mbp", mach, a, fake_err, dict(os.environ), logdir)
    kept = open(os.path.join(logdir, "errors-2017-08-processed.jsonl")).read()
    assert "NEW" in kept and "OLD" not in kept, kept
    done = json.loads(shared.read("done", "2017-08.json"))
    assert list(done["phases"]) == ["composites", "processed"] and all(r["exit"] == 0 for r in done["phases"].values())
    assert "--procs 8" in open(os.path.join(logdir, "processed-2017-08.log")).read()
    log = shared.read("logs", "mbp", "phases.log").splitlines()
    assert len(log) == 4 and log[0].startswith("2017-08 composites start"), log
    # the slots still building share the machine's processes: 16 over 3 slots, then over the 2 and the 1 left
    # a phase that still fails after its retry: failed/, never done/, the claim kept (no machine takes it again)
    fake_fail = os.path.join(tmp, "fakepy-fail")
    write(fake_fail, "#!/bin/sh\nexit 1\n")
    os.chmod(fake_fail, 0o755)
    farm.FAIL_PAUSE = 0
    farm.build_unit(shared, {}, plan, "mbp", mach, {"unit": "2017-09", "weight": 1}, fake_fail, dict(os.environ), logdir)
    assert shared.read("done", "2017-09.json") is None
    bad = json.loads(shared.read("failed", "2017-09.json"))
    assert all(r["exit"] == 1 and r["attempts"] == 2 for r in bad["phases"].values()), bad
    shared.claim("2017-09")
    shared.write(json.dumps({"machine": "mbp"}), "claims", "2017-09", "owner.json")
    assert farm.next_unit(shared, plan, "mbp", m, busy={"2017-08", "2017-04"}) is None   # held, not resumed
    os.remove(shared.path("failed", "2017-09.json"))
    assert farm.next_unit(shared, plan, "mbp", m, busy={"2017-08", "2017-04"})["unit"] == "2017-09"
    assert [farm.slot_procs(16, n) for n in (3, 2, 1, 0)] == [6, 8, 16, 16]
    assert [farm.slot_procs(9, n) for n in (2, 1)] == [5, 9] and farm.slot_procs(1, 3) == 1
    # ... asked as each phase starts: a slot that ran out of units between this unit's phases leaves it more
    left = iter([6, 8])
    farm.build_unit(shared, {}, plan, "mbp", dict(mach, procs=16), b, fake, dict(os.environ), logdir, procs=lambda: next(left))
    assert "--procs 6 " in open(os.path.join(logdir, "composites-2017-04.log")).read()
    assert "--procs 8 " in open(os.path.join(logdir, "processed-2017-04.log")).read()
    return 1


def test_preflight(tmp):
    """A machine missing an input, with inputs that differ from the hub's, or loading too few kernels must not build."""
    d = os.path.join(tmp, "inputs")
    write(os.path.join(d, "data.zip"), "x" * 10)
    write(os.path.join(d, "kernels.zip"), "k" * 20)
    write(os.path.join(d, "cisscal", "a.dat"), "c" * 5)
    write(os.path.join(d, "cisscal-fix", "flat", "flat129.full.npy"), "f" * 3)
    write(os.path.join(d, "geometry.sqlite"), "g")
    os.makedirs(os.path.join(d, "spice"))
    env = {"CASSINI_DATA": os.path.join(d, "data.zip"), "CASSINI_KERNELS": os.path.join(d, "kernels.zip"),
           "CASSINI_CISSCAL": os.path.join(d, "cisscal"), "CASSINI_GEOMETRY_CACHE": os.path.join(d, "geometry.sqlite"),
           "CASSINI_SPICE_CACHE": os.path.join(d, "spice"), "CASSINI_ORIGINALS": os.path.join(d, "spice"),
           "CASSINI_CISSCAL_FIX": os.path.join(d, "cisscal-fix")}
    want = farm.fingerprint(env)
    assert want == {"CASSINI_DATA": 10, "CASSINI_KERNELS": 20, "CASSINI_CISSCAL": [1, 5], "CASSINI_CISSCAL_FIX": [1, 3]}, want
    assert farm.preflight_problems(env, want, {2017: 109}) == []
    no_k = dict(env)
    del no_k["CASSINI_KERNELS"]
    probs = farm.preflight_problems(no_k, want, {2017: 3})
    assert any("CASSINI_KERNELS missing" in p for p in probs) and any("only 3 SPICE kernels" in p for p in probs), probs
    # the 12-bit originals are an input too ("off" only for a test build)
    no_o = dict(env)
    del no_o["CASSINI_ORIGINALS"]
    assert any("CASSINI_ORIGINALS missing" in p for p in farm.preflight_problems(no_o, want, {2017: 109}))
    assert farm.preflight_problems(dict(env, CASSINI_ORIGINALS="off"), want, {2017: 109}) == []
    write(os.path.join(d, "cisscal", "b.dat"), "c")
    assert any("CASSINI_CISSCAL differs" in p for p in farm.preflight_problems(env, want, {2017: 109}))
    assert farm.plan_years({"units": [{"unit": "2017-08", "from": "2017-08-01", "until": "2017-09-01"},
                                      {"unit": "2004", "years": "2004"}]}) == [2004, 2017]
    return 1


def test_exec(tmp):
    """A submitted command runs on a worker at its commit, writes into $FARM_OUT, and its output lands in exec_results;
    a job for another machine or another commit is left alone."""
    import argparse
    root = os.path.join(tmp, "execfarm")
    results = os.path.join(tmp, "exec-results")
    os.makedirs(root)
    write(os.path.join(root, "farm.json"), json.dumps({"exec_results": results, "machines": {
        "mini": {"cache": os.path.join(tmp, "execcache", "c"), "env": {}}}}))
    shared = farm.Shared(root)
    head = farm.git("rev-parse", "HEAD")
    ns = lambda **k: argparse.Namespace(**dict(dict(shared=root, machine="mini", only=None, name=None, by="test", commit=None,
                                                    once=True, argv=[]), **k))
    cli = lambda *a: subprocess.run([sys.executable, farm.__file__, *a], capture_output=True, text=True)
    got = cli("exec", "submit", "--shared", root, "--name", "hello", "--by", "test", "--",
              "sh", "-c", "echo hi > $FARM_OUT/out.txt")          # as documented: options, then -- and the command
    assert got.returncode == 0, got.stderr
    farm.cmd_exec(ns(action="submit", name="typo", argv=["no-such-program-xyz", "--flag"]))
    farm.cmd_exec(ns(action="submit", name="other", only="mbp", argv=["true"]))
    farm.cmd_exec(ns(action="submit", name="oldcode", commit="0" * 40, argv=["true"]))
    write(os.path.join(root, "exec", "queue", "20990101T000000-half.json.part123"), '{"argv": ["tr')
    write(os.path.join(root, "exec", "queue", "20990101T000000-broken.json"), '{"argv": ["tr')
    status = cli("exec", "status", "--shared", root)
    assert status.returncode == 0 and "hello" in status.stdout and "waiting" in status.stdout, status
    saved = farm.kernel_probe, farm.preflight_problems
    farm.kernel_probe, farm.preflight_problems = (lambda *a: {2004: 147}), (lambda *a: [])
    try:
        for _ in range(3):                                # hello, typo, then nothing else it may run: returns
            farm.exec_worker(shared, ns(action="worker"))
    finally:
        farm.kernel_probe, farm.preflight_problems = saved
    done = sorted(shared.listing("exec", "done"))
    assert len(done) == 2 and any("hello" in n for n in done) and any("typo" in n for n in done), done
    typo = json.loads(shared.read("exec", "done", [n for n in done if "typo" in n][0]))
    assert typo["exit"] == 127, typo                    # a bad command fails its job; the worker went on
    d = json.loads(shared.read("exec", "done", [n for n in done if "hello" in n][0]))
    assert d["exit"] == 0 and d["machine"] == "mini"
    assert open(os.path.join(d["out"], "out.txt")).read().strip() == "hi"
    assert len([n for n in shared.listing("exec", "queue") if n.endswith(".json")]) == 5 and head
    assert farm.new_job_id("same") != farm.new_job_id("same")   # two submits in one second never share an id
    return 1


def test_commands():
    m = {"name": "mbp", "cache": "/c", "status": "/s", "pause": "/p", "procs": 16, "max_load": 40, "min_free": 50}
    cmd = farm.prebuild_cmd(m, {"unit": "2007a", "from": "2007-01-01", "until": "2007-07-01"}, "movies", "py")
    s = " ".join(cmd)
    assert cmd[0] == "py" and cmd[2].endswith("prebuild.py") and cmd[3] == "movies", cmd
    for want in ("--cache /c", "--status /s", "--pause /p", "--procs 16 --balanced", "--watched-first",
                 "--from 2007-01-01 --until 2007-07-01", "--max-load 40", "--min-free 50"):
        assert want in s, (want, s)
    cmd = farm.prebuild_cmd(dict(m, procs=1), {"unit": "all-frames", "phases": ["frames"]}, "frames", "py")
    assert "--years" not in cmd and "--from" not in cmd and "--procs" not in cmd and "--watched-first" not in cmd
    assert "--years" in farm.prebuild_cmd(m, {"unit": "2004", "years": "2004"}, "processed", "py")
    return 1


def test_ship_and_free(tmp):
    cache, hub = os.path.join(tmp, "mbp-cache"), os.path.join(tmp, "hub", "incoming-mbp")   # made by the shipper
    write(os.path.join(cache, "processed", "v1", "1024", "A.webp"), "a")
    write(os.path.join(cache, "obs", "SAT_1", "plan.json"), "{}")
    write(os.path.join(cache, "processed", "v1", "1024", "B.webp.part123"), "half")
    slices.record(cache, "processed", [("2004-01-01T00:00:00", "2005-01-01T00:00:00")], {"v": "1"})
    m = {"name": "mbp", "cache": cache, "ship_to": hub, "free": True}
    sh = farm.Shipper(m, os.path.join(tmp, "ship.log"))
    sh.boundary()                       # after unit 1: copies in the background
    sh.thread.join()
    assert os.path.exists(os.path.join(hub, "processed", "v1", "1024", "A.webp"))
    assert not os.path.exists(os.path.join(hub, "processed", "v1", "1024", "B.webp.part123"))
    assert os.path.exists(os.path.join(cache, "processed", "v1", "1024", "A.webp"))   # not freed yet
    write(os.path.join(cache, "processed", "v1", "1024", "C.webp"), "c")              # unit 2 makes C
    sh.boundary(final=True)             # frees unit 1's files, ships and frees unit 2's
    assert not os.path.exists(os.path.join(cache, "processed", "v1", "1024", "A.webp"))
    assert not os.path.exists(os.path.join(cache, "processed", "v1", "1024", "C.webp"))
    assert os.path.exists(os.path.join(hub, "processed", "v1", "1024", "C.webp"))
    assert os.path.exists(os.path.join(cache, "slices.json"))                         # kept: later records join it
    assert json.load(open(os.path.join(hub, "slices-mbp.json")))["records"][0]["phase"] == "processed"
    # a file missing on the hub is never freed
    write(os.path.join(cache, "x", "D.webp"), "d")
    path, n = sh._manifest()
    assert n == 1
    sh.manifests = [path]
    sh.free()
    assert os.path.exists(os.path.join(cache, "x", "D.webp")) and sh.manifests == [path]
    return 1


def test_merge_shipped(tmp):
    """The Shipper sends the list of each shipment's files; the hub's merge --shipped links just those, never walking
    the millions already in the incoming folder, and keeps a list whose files are not all in yet."""
    cache, hub, into = (os.path.join(tmp, "ms", x) for x in ("mbp-cache", "incoming-mbp", "hub-cache"))
    write(os.path.join(cache, "processed", "v1", "1024", "A.webp"), "a")
    write(os.path.join(hub, "processed", "v1", "1024", "OLD.webp"), "already merged long ago")
    sh = farm.Shipper({"name": "mbp", "cache": cache, "ship_to": hub, "free": True}, os.path.join(tmp, "ms.log"))
    sh.boundary(final=True)
    lists = farm.shipped_lists(hub)
    assert len(lists) == 1 and os.path.basename(lists[0]).startswith("mbp-"), lists
    assert open(lists[0]).read().split() == [os.path.join("processed", "v1", "1024", "A.webp")]
    got = farm.merge_shipped(into, hub, check=False, link=True)
    assert got["linked"] == 1 and got["lists"] == 1 and got["missing"] == 0, got
    assert os.path.exists(os.path.join(into, "processed", "v1", "1024", "A.webp"))
    assert not os.path.exists(os.path.join(into, "processed", "v1", "1024", "OLD.webp"))   # not listed: not walked
    assert not farm.shipped_lists(hub) and os.listdir(os.path.join(hub, ".shipped", "done"))
    # a list naming a file still on its way stays for the next pass
    write(os.path.join(hub, ".shipped", "mbp-2.txt"), "processed/v1/1024/B.webp\nprocessed/v1/1024/A.webp\n../escape\n")
    got = farm.merge_shipped(into, hub, check=False, link=True)
    assert got["missing"] == 1 and got["same"] == 1 and got["lists"] == 0, got
    write(os.path.join(hub, "processed", "v1", "1024", "B.webp"), "b")
    got = farm.merge_shipped(into, hub, check=False, link=True)
    assert got["linked"] == 1 and got["lists"] == 1 and not farm.shipped_lists(hub), got
    # a list that never reaches the hub: its files are not freed here, and are listed again at the next boundary
    write(os.path.join(cache, "processed", "v1", "1024", "C.webp"), "c")
    sh2 = farm.Shipper({"name": "mbp", "cache": cache, "ship_to": hub, "free": True}, os.path.join(tmp, "ms.log"))
    real = sh2._send_list
    sh2._send_list = lambda path: 1
    sh2.boundary(final=True)
    assert os.path.exists(os.path.join(cache, "processed", "v1", "1024", "C.webp")) and sh2.manifests   # kept
    assert not farm.shipped_lists(hub)
    sh2._send_list = real
    sh2.free()                                            # list sent again, then freed
    assert not os.path.exists(os.path.join(cache, "processed", "v1", "1024", "C.webp")) and not sh2.manifests
    assert farm.merge_shipped(into, hub, check=False, link=True)["linked"] == 1
    assert os.path.exists(os.path.join(into, "processed", "v1", "1024", "C.webp"))
    out = farm.merge(into, hub, link=True)               # a full walk never takes the lists for cache files
    assert not os.path.exists(os.path.join(into, ".shipped")), out
    return 1


def test_merge_compare_verify(tmp):
    a, b = os.path.join(tmp, "mini"), os.path.join(tmp, "incoming")
    write(os.path.join(a, "obs", "NY_PASS", "512", "f1.webp"), "same")
    write(os.path.join(a, "obs", "NY_PASS", "512", "f2.webp"), "mini")
    write(os.path.join(b, "obs", "NY_PASS", "512", "f1.webp"), "same")      # New Year pass: both built it
    write(os.path.join(b, "obs", "NY_PASS", "512", "f2.webp"), "mbp!")
    write(os.path.join(b, "obs", "NY_PASS", "512", "f3.webp"), "new")
    write(os.path.join(b, "processed", "v1", "1024", "Z.webp"), "z")        # a whole folder mini lacks
    vers = {"frame_server.PROC_VERSION": "proc-v19"}
    slices.record(a, "processed", [("2003-01-01T00:00:00", "2004-01-01T00:00:00")], vers)
    slices.record(b, "processed", [("2004-01-01T00:00:00", "2005-01-01T00:00:00")], vers, errors=0)
    got = farm.compare(a, b)
    assert got["common"] == 2 and got["differ"] == [os.path.join("obs", "NY_PASS", "512", "f2.webp")], got
    units = [{"unit": "2003", "years": "2003"}, {"unit": "2004", "years": "2004"}]
    assert farm.check_cache(a, units, ["processed"], vers) == ["2004 processed: not recorded"]
    out = farm.merge(a, b, move=True)
    assert out["same"] == 1 and out["differ"] == [os.path.join("obs", "NY_PASS", "512", "f2.webp")], out
    assert out["moved"] == 2, out
    assert open(os.path.join(a, "obs", "NY_PASS", "512", "f2.webp")).read() == "mini"   # the target's is kept
    assert os.path.exists(os.path.join(a, "processed", "v1", "1024", "Z.webp"))
    assert not os.path.exists(os.path.join(b, "processed"))                              # moved, not copied
    assert farm.join_slices(a, [b]) == 1 and farm.join_slices(a, [b]) == 0               # joined once
    assert farm.check_cache(a, units, ["processed"], vers) == []
    assert slices.covered(a, vers)["spans"] == [["2003-01-01T00:00:00", "2005-01-01T00:00:00"]]
    slices.record(a, "processed", [("2004-01-01T00:00:00", "2005-01-01T00:00:00")], {"other": "v"}, errors=3)
    probs = farm.check_cache(a, units, ["processed"], vers)
    assert any("other version" in p for p in probs), probs
    l_src, l_into = os.path.join(tmp, "lsrc"), os.path.join(tmp, "linto")
    write(os.path.join(l_src, "obs", "P", "a.webp"), "a")
    write(os.path.join(l_src, ".hidden.webp.Xy12"), "rsync temp")
    out = farm.merge(l_into, l_src, move=True, link=True)
    assert out["linked"] == 1 and os.path.exists(os.path.join(l_src, "obs", "P", "a.webp")), out      # source kept
    assert os.stat(os.path.join(l_src, "obs", "P", "a.webp")).st_ino == os.stat(os.path.join(l_into, "obs", "P", "a.webp")).st_ino
    assert not os.path.exists(os.path.join(l_into, ".hidden.webp.Xy12"))                                  # temp skipped
    assert farm.merge(l_into, l_src, link=True)["same"] == 1                                              # rerun: nothing new
    write(os.path.join(l_src, ".rsync-partial", "b.webp"), "truncat")    # an interrupted transfer is never merged
    farm.merge(l_into, l_src, link=True)
    assert not os.path.exists(os.path.join(l_into, ".rsync-partial"))
    c = os.path.join(tmp, "copy")
    out = farm.merge(c, a)
    assert out["copied"] == 4 and os.path.exists(os.path.join(a, "obs", "NY_PASS", "512", "f3.webp"))
    return 1


def test_job(tmp):
    """Units register with the Mini's job helper; a missing or failing helper never stops the build."""
    log = os.path.join(tmp, "job.log")
    fake = os.path.join(tmp, "job")
    write(fake, f"#!/bin/sh\necho \"$@\" >> {log}\n")
    os.chmod(fake, 0o755)
    shared = farm.Shared(os.path.join(tmp, "jobfarm"))
    f = {"job": {"cmd": fake}, "s_per_picture": 1.0}
    farm.job(shared, f, "start", "farm-mini-2004", "cache build: unit 2004", "--pct", 0)
    farm.job(shared, f, "done", "farm-mini-2004", "all 6 phases")
    lines = open(log).read().splitlines()
    assert lines == ["start farm-mini-2004 cache build: unit 2004 --pct 0", "done farm-mini-2004 all 6 phases"], lines
    farm.job(shared, {"job": {"cmd": os.path.join(tmp, "missing")}}, "start", "x", "y")   # no helper: no error
    farm.job(shared, {}, "start", "x", "y")                                               # no "job": nothing
    eta = farm.unit_eta(f, {"speed": 2}, {"weight": 7200})
    assert len(eta) == 16 and eta[4] == "-" and eta[13] == ":", eta
    return 1


def test_cli_plan(tmp):
    """plan writes plan.json from farm.json and a catalogue, and prints an estimate."""
    sh = os.path.join(tmp, "cli")
    os.makedirs(sh)
    idx = os.path.join(tmp, "index.csv")
    with open(idx, "w") as fh:
        fh.write("id,seconds_1970\n")
        for k in range(50):
            fh.write(f"N{k},{1100000000 + k * 3000000}\n")
    cfg = {"s_per_picture": 1, "whole_mission": [{"phase": "frames", "only": "mini"}],
           "machines": {"mini": {"speed": 1, "end": "light"}, "mbp": {"speed": 2, "end": "heavy"}}}
    write(os.path.join(sh, "farm.json"), json.dumps(cfg))
    out = subprocess.run([sys.executable, farm.__file__, "plan", "--shared", sh, "--index", idx],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    plan = json.load(open(os.path.join(sh, "plan.json")))
    assert plan["units"][0]["unit"] == "all-frames" and sum(u["pictures"] for u in plan["units"][1:]) == 50
    assert "whole build" in out.stdout, out.stdout
    return 1


def main():
    ok = 0
    with tempfile.TemporaryDirectory() as tmp:
        ok += test_units()
        ok += test_estimate()
        ok += test_claims(tmp)
        ok += test_commands()
        ok += test_slots(tmp)
        ok += test_preflight(tmp)
        ok += test_exec(tmp)
        ok += test_ship_and_free(tmp)
        ok += test_merge_compare_verify(tmp)
        ok += test_merge_shipped(tmp)
        ok += test_job(tmp)
        ok += test_cli_plan(tmp)
    print(f"farm: {ok} tests passed")


if __name__ == "__main__":
    main()
