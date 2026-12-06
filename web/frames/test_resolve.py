#!/usr/bin/env python3
"""
Tests of the cache-only resolver (resolve.py) and the frame server's --public mode (public site, WP1).

  python web/frames/test_resolve.py
      the guard alone (no archive needed): inside resolve.cache_only() no file is written, no folder made or removed,
      no thread started, and code outside it is untouched

  python web/frames/test_resolve.py --cache DIR --fast '/frames/mosaic/W1628774938_1.webp?size=512&force=1'
      resolve() answers each --fast URL within --fast-seconds (its budget, 5 s, and 3 more) and makes nothing: a pass whose ring fits, panel
      registration, solve or surface reprojection the cache does not keep answers "none" at once (the 2009-08 ring
      pass ISS_116RI_EQXMOSAIC001_PRIME took two minutes of fitting before it)

  python web/frames/test_resolve.py --normal http://127.0.0.1:8960 --public http://127.0.0.1:8910 --cache DIR \\
         --urls OUT_DIR [--urls OUT_DIR ...] [--public-pid PID] [--requests 1000]
      against a cache the normal server (--normal, on that --cache) made while the zero-origin harness played sessions
      on it (--urls: the harness's --out folders, whose request logs give the sampled URLs of every route). For each
      sampled picture URL, in its canonical form (web/public/keys.py): the normal server sends a finished picture
      (a stand-in it would ask for again is skipped, and counted), resolve() names a file of the cache whose bytes and
      X-* report are what the normal server sent, and --public sends the same bytes and report; Auto center's 404s
      answer the same X-Center; table routes answer the same JSON (where the normal server has it worked out).
      Refused URLs answer 404 (405 for POST and PUT). --public makes nothing (the cache is unchanged by its answers
      and by resolve()) and its thread count stays flat over --requests requests. Run it with the archive environment
      the servers use (CASSINI_DATA, CASSINI_KERNELS, ...): resolve() reads the index of the frames as they do.
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "public"))

failures = []


def check(ok, what):
    if not ok:
        failures.append(what)
        print("FAIL", what, flush=True)
    return ok


# ---------- the guard (no archive needed) ----------
def test_guard():
    # cache_only as the first thing a process does (nothing has imported frame_server yet): entering it must not trip
    # its own guard (importing frame_server starts a process)
    first = subprocess.run([sys.executable, "-c", "import sys, tempfile; sys.path.insert(0, sys.argv[1]); import resolve\n"
                            "with resolve.cache_only(tempfile.mkdtemp()):\n    pass\nprint('entered')", HERE],
                           capture_output=True, text=True)
    check("entered" in first.stdout, f"cache_only works before anything imported frame_server ({first.stderr[-300:]})")
    import resolve
    check(resolve.resolve("/frames/N1500060789_2.webp", {}, tempfile.mkdtemp()).kind == "none",
          "resolve() answers none on an empty cache")
    why = resolve.none_why() or ""
    check(why.startswith("no file ") and "N1500060789_2" in why, f"and none_why() names the file that was not there ({why})")
    route = resolve._route
    try:
        om = resolve._fs().obs_mosaic
        for raised, kind, said in ((om.NotKept("the pass's plan"), "none", "not kept: the pass's plan"),
                                   (om.NotKept("ring fits", budget=True), "busy", None),
                                   (KeyError("x"), "none", "KeyError: 'x'"),
                                   (FileNotFoundError("plan.json"), "none", "FileNotFoundError: plan.json")):
            def raising(*a, e=raised):
                raise e
            resolve._route = raising
            got = resolve.resolve("/frames/N1500060789_2.webp", {}, tempfile.mkdtemp())
            check(got.kind == kind and resolve.none_why() == said,
                  f"{type(raised).__name__}: {kind}, none_why() {said!r} ({got.kind}, {resolve.none_why()!r})")
    finally:
        resolve._route = route
    d = tempfile.mkdtemp()
    stopped = []
    for name, act in [
        ("write", lambda: open(os.path.join(d, "a"), "wb").close()),
        ("append", lambda: open(os.path.join(d, "a"), "a").close()),
        ("os.open create", lambda: os.close(os.open(os.path.join(d, "b"), os.O_WRONLY | os.O_CREAT))),
        ("mkdir", lambda: os.makedirs(os.path.join(d, "x", "y"))),
        ("thread", lambda: threading.Thread(target=lambda: None).start()),
        ("child process", lambda: subprocess.run(["true"])),
        ("database in the cache", lambda: __import__("sqlite3").connect(os.path.join(d, "x.sqlite"))),
        ("a tile not kept", lambda: resolve._fs().obs_mosaic._not_kept("tile 0", budgeted=False)),
    ]:
        try:
            with resolve.cache_only(d):
                act()
        except (resolve.NotMade, resolve._fs().obs_mosaic.NotKept):
            stopped.append(name)
    check(len(stopped) == 8, f"cache_only stops writes, folders, threads, child processes, databases opened for writing "
                             f"and a pass's work the cache does not keep (stopped {stopped})")
    # fits the cache does not keep run while the budget lasts, then stop
    om = resolve._fs().obs_mosaic
    with om.kept_only(0.2):
        om._not_kept("ring fits")
        time.sleep(0.3)
        try:
            om._not_kept("ring fits")
            check(False, "kept_only stops budgeted work once its budget is spent")
        except om.NotKept as e:
            check(e.budget, "work stopped by the budget says so (busy, not 'not there')")
        try:
            om._not_kept("tile 0", budgeted=False)
        except om.NotKept as e:
            check(not e.budget, "a tile or plan the cache lacks is 'not there', not busy")
    om._not_kept("ring fits", budgeted=False)   # (outside kept_only: nothing)
    # outside the cache: files are written (SPICE's kernel cache, for one), and a database in the cache opens read-only
    outside = tempfile.mkdtemp()
    with resolve.cache_only(d):
        with open(os.path.join(outside, "k"), "w") as fh:
            fh.write("kernel")
        import sqlite3
        sqlite3.connect(os.path.join(outside, "g.sqlite")).close()
    check(os.path.exists(os.path.join(outside, "k")), "cache_only lets files outside the cache be written")
    db = os.path.join(outside, "ro.sqlite")
    sqlite3.connect(db).close()
    os.replace(db, os.path.join(d, "ro.sqlite"))
    with resolve.cache_only(d):
        sqlite3.connect(f"file:{os.path.join(d, 'ro.sqlite')}?mode=ro", uri=True).close()
    os.remove(os.path.join(d, "ro.sqlite"))
    check(not os.listdir(d), "nothing was made in the folder")
    # a maker's broad except cannot swallow it
    try:
        with resolve.cache_only(d):
            try:
                open(os.path.join(d, "c"), "w")
            except Exception:
                pass
        check(False, "NotMade passes through a maker's except Exception")
    except resolve.NotMade:
        pass
    # reading is allowed, and outside cache_only everything works
    p = os.path.join(d, "r")
    with open(p, "w") as fh:
        fh.write("x")
    with resolve.cache_only(d):
        with open(p) as fh:
            check(fh.read() == "x", "reading inside cache_only")
    t = threading.Thread(target=lambda: None)
    t.start()
    t.join()
    # a thread started outside (the server's own) is not affected by a request in cache_only on another thread
    seen = []

    def other():
        with open(os.path.join(d, "o"), "w") as fh:
            fh.write("ok")
        seen.append(True)
    with resolve.cache_only(d):
        pass
    th = threading.Thread(target=other)
    th.start()
    th.join()
    check(seen == [True], "other threads write as before")
    print("guard: ok" if not failures else "guard: FAILED", flush=True)


# ---------- against servers and a cache ----------
def get(url, method="GET", timeout=600):
    req = urllib.request.Request(url, method=method, data=b"" if method in ("POST", "PUT") else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def reports(headers):
    """The X-* reports as JSON objects (the page reads them as JSON; key order is the server's)."""
    out = {}
    for k, v in headers.items():
        if k.startswith("x-") and k not in ("x-hdr",):
            try:
                out[k] = json.loads(v)
            except ValueError:
                out[k] = v
    return out


def sampled(dirs):
    """The frames-host URLs the harness sessions asked for (path with query), in order, once each."""
    seen = collections.OrderedDict()
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "S*.json"))):
            with open(f) as fh:
                log = json.load(fh)
            for r in log.get("requests", []):
                k = r.get("k") or {}
                if k.get("cls") != "frames" or r.get("method") != "GET":
                    continue
                u = urlsplit(r["url"])
                seen.setdefault(u.path + ("?" + u.query if u.query else ""), None)
    return list(seen)


def canonical_url(ans, path):
    """The canonical request a key stands for: the path and the canonical parameters."""
    q = "&".join(f"{k}={v}" for k, v in sorted(ans["params"].items()))
    return path + ("?" + q if q else "")


def snapshot(cache):
    out = {}
    for root, dirs, files in os.walk(cache):
        for f in files:
            p = os.path.join(root, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out[p] = (st.st_size, st.st_mtime_ns)
    return out


def settle(cache, quiet=20, most=600):
    """Waits until nothing in the cache changes for quiet seconds (the normal server's look-ahead finishing)."""
    t0, last = time.time(), snapshot(cache)
    calm = time.time()
    while time.time() - t0 < most:
        time.sleep(5)
        now = snapshot(cache)
        if now != last:
            last, calm = now, time.time()
        elif time.time() - calm >= quiet:
            return now
    return last


def threads_of(pid):
    out = subprocess.run(["ps", "-M", "-p", str(pid)], capture_output=True, text=True).stdout
    return max(0, len(out.strip().splitlines()) - 1)


def test_servers(args):
    import keys
    import resolve
    urls = sampled(args.urls)
    print(f"{len(urls)} sampled frames-host URLs", flush=True)
    seen_canonical, tally = set(), collections.Counter()
    picks = []
    for u in urls:
        ans = keys.canonical("GET", u)
        if ans["refused"] or ans["store"] not in ("r2", "table"):
            tally["not r2/table"] += 1
            continue
        c = canonical_url(ans, urlsplit(u).path)
        if ans["route"] == "mosaic_kind":
            c += ("&" if "?" in c else "?") + "warm=1"   # (the key drops warm=, which is what makes it this table)
        if c in seen_canonical:
            continue
        seen_canonical.add(c)
        picks.append((ans, c))
    by_route = collections.Counter(a["route"] for a, _ in picks)
    print("canonical URLs by route:", dict(by_route), flush=True)

    # the normal server's answers first (it may still be making pictures ahead: let it settle)
    normal = {}
    with ThreadPoolExecutor(8) as ex:
        for (ans, c), res in zip(picks, ex.map(lambda p: get(args.normal + p[1]), picks)):
            normal[c] = res
    before = settle(args.cache)
    # ask again: a picture the first ask answered with a stand-in may be made now
    for ans, c in picks:
        st, h, body = normal[c]
        if st != 200 or "immutable" not in h.get("cache-control", "immutable" if ans["store"] == "table" else ""):
            normal[c] = get(args.normal + c)
    before = settle(args.cache)

    resolve.prepare()
    checked, mosaics = collections.Counter(), []
    for ans, c in picks:
        st, h, body = normal[c]
        path, query = urlsplit(c).path, parse_qs(urlsplit(c).query)
        if ans["store"] == "table":
            if st != 200 or (body.startswith(b"{") and json.loads(body).get("working")):
                tally["table not worked out by the normal server"] += 1
                continue
            pst, _, pbody = get(args.public + c)
            check(pst == 200 and json.loads(pbody) == json.loads(body), f"table {c}: --public answers the server's JSON")
            checked["table " + ans["route"]] += 1
            continue
        if st == 404 and h.get("x-center"):
            a = resolve.resolve(path, query, args.cache)
            check(a.kind == "negative" and json.loads(a.headers.get("X-Center", "null")) == json.loads(h["x-center"]),
                  f"negative {c}: resolve() answers Auto center's 404 ({a.kind})")
            pst, ph, _ = get(args.public + c)
            check(pst == 404 and json.loads(ph.get("x-center", "null")) == json.loads(h["x-center"]),
                  f"negative {c}: --public sends Auto center's 404")
            checked["marker " + ans["route"]] += 1
            continue
        if st != 200 or "immutable" not in h.get("cache-control", ""):
            tally[f"normal server {st} {'stand-in' if st == 200 else ''} ({ans['route']})"] += 1
            continue
        a = resolve.resolve(path, query, args.cache)
        if not check(a.kind == "file", f"{c}: resolve() names a file ({a.kind})"):
            continue
        data = resolve.read(a)
        check(data == body, f"{c}: resolve()'s file is the normal server's bytes ({a.path})")
        check(reports({k.lower(): v for k, v in a.headers.items()}) == reports(h), f"{c}: resolve()'s report is the server's")
        pst, ph, pbody = get(args.public + c)
        check(pst == 200 and pbody == body, f"{c}: --public sends the same bytes ({pst})")
        check(reports(ph) == reports(h), f"{c}: --public sends the same X-* reports")
        check(ph.get("content-type") == h.get("content-type"), f"{c}: --public sends the same Content-Type")
        checked[ans["route"]] += 1
        if ans["route"] == "mosaic":
            mosaics.append(c)
    # a mosaic whose layout works out its ring fits again on every request (no ring file kept): with no budget left it
    # answers "busy", never "none", and --public answers 503 with Retry-After
    saved, busy = resolve.BUDGET, []
    try:
        resolve.BUDGET = 0.0
        for c in mosaics:   # (those resolve() named a file for above, with the budget)
            a = resolve.resolve(urlsplit(c).path, parse_qs(urlsplit(c).query), args.cache)
            if a.kind != "file":
                busy.append((c, a.kind))
    finally:
        resolve.BUDGET = saved
    if busy:
        check(all(k == "busy" for _, k in busy), f"a mosaic resolved with no budget is busy, not none: {busy[:3]}")
        checked["busy with no budget"] = len(busy)
    print("checked:", dict(checked), flush=True)
    print("skipped:", dict(tally), flush=True)
    check(sum(checked.values()) > 0, "some URLs were checked")

    # refused: 404 (405 for POST and PUT), and counted by the server
    for method, u, want in [("GET", "/export/plan.json?from=0&to=1", 404), ("GET", "/reel/bodies.json", 404),
                            ("GET", "/frames/N1454725799_1.tif", 404), ("GET", "/frames/N1454725799_1.webp?look=classic", 404),
                            ("GET", "/frames/N1454725799_1.webp?bogus=1", 404), ("GET", "/stats/usage.json", 404),
                            ("GET", "/frames/mosaic/N1454725799_1/full.json", 404), ("GET", "/prebuild/0123456789abcdef.json", 404),
                            ("POST", "/export", 405), ("PUT", "/export/0123456789abcdef/sound.wav", 405), ("POST", "/flags", 405)]:
        st, _, _ = get(args.public + u, method)
        check(st == want, f"refused {method} {u}: {st}, wanted {want}")
    st, _, body = get(args.public + "/health")
    check(st == 200 and body.strip() == b"ok public", "/health answers ok public")
    st, _, _ = get(args.public + "/usage", "POST")
    check(st == 204, "the usage beacon answers 204, as the Worker does")

    # the thread count stays flat over many requests, and nothing is made
    if args.public_pid:
        t0 = threads_of(args.public_pid)
        mix = [c for _, c in picks] or ["/health"]
        work = [mix[i % len(mix)] for i in range(args.requests)]
        with ThreadPoolExecutor(16) as ex:
            list(ex.map(lambda c: get(args.public + c)[0], work))
        time.sleep(3)
        t1 = threads_of(args.public_pid)
        print(f"--public threads: {t0} before, {t1} after {args.requests} requests", flush=True)
        check(t1 <= t0 + 2, f"--public's thread count stays flat ({t0} -> {t1})")
    after = snapshot(args.cache)
    made = sorted(set(after) - set(before))
    changed = sorted(p for p in set(after) & set(before) if after[p] != before[p])
    check(not made and not changed, f"nothing in the cache was made or changed by resolve() and --public "
                                    f"({len(made)} new, {len(changed)} changed: {(made + changed)[:5]})")


def test_fast(args):
    """resolve() of each --fast URL answers within --fast-seconds and makes nothing (a pass whose fits or solves the
    cache does not keep answers "none" at once, not after working them out)."""
    import resolve
    resolve.prepare()
    if args.fast_seconds is None:
        args.fast_seconds = resolve.BUDGET + 3
    before = snapshot(args.cache)
    for u in args.fast:
        sp = urlsplit(u)
        t0 = time.time()
        a = resolve.resolve(sp.path, parse_qs(sp.query), args.cache)
        took = time.time() - t0
        print(f"fast: {u} -> {a.kind} in {took:.2f} s", flush=True)
        check(took <= args.fast_seconds, f"{u}: resolve() answered in {took:.1f} s (at most {args.fast_seconds})")
    check(snapshot(args.cache) == before, "the --fast resolves made nothing in the cache")


def test_movie_steady():
    """A movie frame is named with the pass's automatic stabilization, as the server draws it: resolve gives
    steady_of the cache, without which auto_steady is never asked and a steadied pass's frames (_s12) were all
    looked for unsteadied (2013 rehearsal, 11-30: 153,373 movie pictures reported missing)."""
    import types
    import resolve
    seen = {}
    cache = tempfile.mkdtemp()
    pic = os.path.join(cache, "134_0_0_c2_s12.webp")
    open(pic, "wb").close()

    def steady_of(u, steady, cache=None):
        seen["cache"] = cache
        return 12 if cache and not steady else steady

    def movie_path(u, n, size, cache, trail, colour, centre, steady, exposure, sharpen):
        return pic if steady == 12 else os.path.join(cache, "134_0_0_c2.webp")
    om = types.SimpleNamespace(TRAIL=12, STEADY_MOST=60, unit_of=lambda i: ({"key": [1]}, 134), steady_of=steady_of,
                               exposure_of=lambda e: int(e or 0), movie_ready=lambda *a: True, _record=lambda *a: {},
                               movie_path=movie_path)
    fs = types.SimpleNamespace(obs_mosaic=om, reel=types.SimpleNamespace(_index=object(), report_of=lambda *a: {}),
                               size_of=lambda q, d: 512, picture_format=lambda q: "webp", SIZES=(512, 1024), FULL="full")
    got = resolve._movie(fs, "N1747565367_1", {"size": ["512"]}, cache)
    check(seen.get("cache") == cache, "resolve's movie route gives steady_of the cache (auto stabilization)")
    check(got.kind == "file" and got.path == pic, f"a steadied pass's frame resolves to its _s12 picture ({got})")


def test_known_404():
    """The server's own 404s on a finished cache resolve to "none" with a why, so the publisher counts them expected,
    not missing (2013 rehearsal, 12-01: 168 of 195 "missing" were these): a mosaic the making process found blank
    (its .blank mark: _blank is per process), a mosaic frame with no tile placed (no layout), a rolling picture
    marked blank, and a movie frame the pass kept only a report for ("not placed by SPICE"). A picture beside a mark
    still wins, and a picture never made stays plain "none"."""
    import types
    import resolve
    cache = tempfile.mkdtemp()
    p = lambda name: os.path.join(cache, name)
    open(p("blank.blank"), "wb").close()
    open(p("both.blank"), "wb").close()
    open(p("both.webp"), "wb").close()
    with open(p("162_0_1_c2_s12.json"), "w") as fh:
        fh.write('{"why": "not placed by SPICE"}')
    is_blank = lambda path: os.path.exists(path[:path.rindex(".")] + ".blank")
    which = {}
    om = types.SimpleNamespace(
        TRAIL=12, STEADY_MOST=60, PLAN_FILE="plan.json", FADE_PERSIST=0, _blank=set(), is_blank=is_blank,
        parse_tune=lambda a, b: ("", ""), mosaic_pass=lambda i, force: ({"movie": False, "mosaic": True}, 3),
        unit_of=lambda i: ({"movie": False, "mosaic": True}, 3), folder=lambda u, c: cache,
        tiles_made_through=lambda u, n, c: n, layout=lambda u, n, c: which.get("laid"),
        _mosaic_path=lambda u, laid, size, c, *a: p(laid + ".webp"),
        steady_of=lambda u, s, c=None: 12, exposure_of=lambda e: 0, movie_ready=lambda *a: True,
        _record=lambda *a: {}, movie_path=lambda u, n, *a: p(f"{which['frame']}_0_1_c2_s12.webp"),
        fade_style=lambda a, b: (a, b),
        rolling_layout=lambda *a, skipped=None, **k: (skipped.extend(which.get("skipped", [])), which.get("laid"))[1],
        rolling_path=lambda u, made, size, c, fmt, out: p(made + "." + fmt))
    open(p("plan.json"), "w").close()

    def report_of(path):
        if not os.path.isfile(path):
            return {}
        with open(path) as fh:
            return json.load(fh)
    fs = types.SimpleNamespace(obs_mosaic=om, reel=types.SimpleNamespace(_index=object(), report_of=report_of),
                               size_of=lambda q, d: 512, picture_format=lambda q: "webp", SIZES=(512, 1024),
                               FULL="full", rolling_out=lambda i, c, full: 1024)
    q = {"size": ["512"]}
    for laid, kind, why in (("blank", "none", True), (None, "none", True), ("both", "file", False),
                            ("never", "none", False)):
        which["laid"] = laid
        got = resolve._mosaic(fs, "N1737356659_1", q, cache)
        check(got.kind == kind and bool(got.why) == why, f"mosaic {laid}: {kind}, why {why} ({got})")
    which["laid"] = "blank"
    got = resolve._rolling(fs, "N1740783150_1", q, cache)
    check(got.kind == "none" and got.why, f"a rolling picture marked blank is the server's 404 ({got})")
    # a mosaic movie's frame before any tile is drawn (2009 122SA GLOBDYN001: its first frames saturated and left out):
    # the server's 404 "no tile placed yet", a marker; with tiles not made yet it is not known, plain none
    which["laid"] = None
    got = resolve._rolling(fs, "N1638935166_1", q, cache)
    check(got.kind == "negative" and got.status == 404 and b"no tile placed yet" in got.body,
          f"a rolling frame with no tile drawn is the server's 404, a marker ({got})")
    which["skipped"] = [2]
    got = resolve._rolling(fs, "N1638935166_1", q, cache)
    check(got.kind == "none" and not got.why, f"a rolling frame drawn without tiles not made yet stays none ({got})")
    which["skipped"] = []
    # a centred composite SPICE cannot place (2010 N1648397726_1 set, no Janus ephemeris): drawn in memory, its
    # LookupError is the server's Auto center 404 with X-Center frame true; one that draws is simply not built
    def raises(ids, centre):
        raise LookupError("SpiceSPKINSUFFDATA: insufficient ephemeris data")
    for draw, kind in ((raises, "negative"), (lambda ids, centre: ("im", {}), "none")):
        cfs = types.SimpleNamespace(FRAME_ID=re.compile(r"^[NW]\d{10}_\d+$"), size_of=lambda q, d: 512,
                                    picture_format=lambda q: "webp", centre_decision=lambda q, i: {"centre": True, "side": 1024},
                                    obs_mosaic=types.SimpleNamespace(view_shown=lambda v: True),
                                    color_base=lambda ids, *a: p("nocolour"), _recent_composite=draw,
                                    not_centred_answer=lambda v: (404, {"X-Center": json.dumps(v)}, json.dumps(v).encode()))
        old_fs, resolve._fs = resolve._fs, (lambda: cfs)
        try:
            got = resolve._color(cfs, {"ids": ["N1648397726_1,N1648397760_1,N1648397795_1"], "center": ["1"]}, cache)
        finally:
            resolve._fs = old_fs
        check(got.kind == kind and (kind != "negative" or json.loads(got.headers["X-Center"])["frame"] is True),
              f"a centred composite missing from the cache: {kind} ({got})")
    which["frame"] = "162"
    got = resolve._movie(fs, "N1742507640_4", q, cache)
    check(got.kind == "none" and "SPICE" in (got.why or ""), f"a movie frame kept only as a report: its why ({got})")
    which["frame"] = "163"
    got = resolve._movie(fs, "N1742507640_5", q, cache)
    check(got.kind == "none" and not got.why, f"a movie frame never made stays missing ({got})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--normal")
    ap.add_argument("--public")
    ap.add_argument("--cache")
    ap.add_argument("--urls", action="append", default=[])
    ap.add_argument("--public-pid", type=int)
    ap.add_argument("--requests", type=int, default=1000)
    ap.add_argument("--fast", action="append", default=[],
                    help="a URL resolve() must answer within --fast-seconds on --cache (repeatable)")
    ap.add_argument("--fast-seconds", type=float, default=None, help="default: resolve.BUDGET + 3")
    args = ap.parse_args()
    test_guard()
    test_movie_steady()
    test_known_404()
    if args.fast and args.cache:
        test_fast(args)
    if args.normal and args.public and args.cache:
        test_servers(args)
    print("ok" if not failures else f"{len(failures)} FAILED", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
