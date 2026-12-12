"""Loud failures (Sam 2026-12-12, the silent-failure audit before launch: "throw a proper error instead of swallowing
the problem and exporting a bad picture"):

  - a build or frame server without its geometry cache, pointed at one that is not there, or at one far short of the
    index, stops with GeometryMissing (a BaseException no "except Exception" fallback swallows) instead of drawing every
    picture unplaced; a geometry cache set but missing is never read as "no places" (stacking.places, reel.geometry);
  - the frame server refuses to start without a geometry cache, or on an empty frames folder;
  - color_image and obs_mosaic share one SPICE lock (bootleg_autonav.SPICE_LOCK), which load_kernels and
    unload_kernels take themselves (the 8981 abort inside CSPICE, 12-12);
  - failures.py: a frame's own answer (sky, behind the camera, close-up) is a named outcome, a kernel gap or a bug a
    failure; a failure recorded while an item is made makes it an error of the build (prebuild.make), written to
    errors-<phase>.jsonl and counted in its status;
  - a tile that failed is left out of its pass but its report is not kept (it was every later build's answer);
  - centre_view says why SPICE has no place, and records a kernel gap as a failure;
  - a stored coverage failure (SPKINSUFFDATA) is worked out again by the next fill of the geometry cache.

Run: python web/test_loud_failures.py"""
import atexit
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types

tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "web", "frames")
GEO = os.path.join(tempfile.mkdtemp(), "geometry.sqlite")
os.environ["CASSINI_GEOMETRY_CACHE"] = GEO
os.environ.pop("CASSINI_ALLOW_NO_GEOMETRY", None)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import bootleg_autonav as ba  # noqa: E402
import failures  # noqa: E402


def raises(fn, kind, text=""):
    try:
        fn()
    except kind as e:
        assert text in str(e), (text, str(e))
        return str(e)
    raise AssertionError(f"{fn} did not raise {kind.__name__}")


# --- the geometry cache: missing, unset, short, full ---------------------------------------------------------------
assert issubclass(ba.GeometryMissing, BaseException) and not issubclass(ba.GeometryMissing, Exception)
raises(ba.geometry_off, ba.GeometryMissing, "does not exist")                  # set, not there: never "no places"
raises(lambda: ba.check_geometry("test"), ba.GeometryMissing, "does not exist")
import stacking  # noqa: E402
raises(lambda: stacking.places(["N1"]), ba.GeometryMissing)                     # was {}: every frame unplaced
ba.GEOMETRY_CACHE = None
assert ba.geometry_off() is True and stacking.places(["N1"]) == {}             # no cache at all: a script's own SPICE
raises(lambda: ba.check_geometry("test"), ba.GeometryMissing, "is not set")
ba.GEOMETRY_CACHE = GEO
ba._geometry_db()                                                                # an empty cache: far too few frames
raises(lambda: ba.check_geometry("test"), ba.GeometryMissing, "holds 0 of the index's")
with open(os.path.join(ROOT, "Image_index.csv"), "rb") as fh:
    frames = sum(1 for _ in fh) - 1
db = sqlite3.connect(GEO)
db.executemany("INSERT INTO target VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               ((f"F{i}", ba.GEOMETRY_VERSION, 1.0, 2.0, 3.0, 0.0, 0.0, "CASSINI_ISS_NAC", "SATURN", 1.0, None)
                for i in range(int(frames * ba.GEOMETRY_FULL) + 1)))
db.commit()
assert ba.check_geometry("test") >= frames * ba.GEOMETRY_FULL
os.environ["CASSINI_ALLOW_NO_GEOMETRY"] = "1"
ba.GEOMETRY_CACHE = None
assert ba.check_geometry("test") is None                                         # a test's own way round it, said
ba.GEOMETRY_CACHE = GEO
del os.environ["CASSINI_ALLOW_NO_GEOMETRY"]

# --- the frame server refuses to start without geometry, or with no frames -----------------------------------------
env = {k: v for k, v in os.environ.items() if not k.startswith("CASSINI_")}
run = subprocess.run([sys.executable, os.path.join(HERE, "frame_server.py"), "--port", "0", "--allow-no-replay-data",
                      "--cache", tempfile.mkdtemp()], env=dict(env, CASSINI_DATA=tempfile.mkdtemp()),
                     capture_output=True, text=True, timeout=120)
assert run.returncode != 0 and "CASSINI_GEOMETRY_CACHE is not set" in run.stderr, run.stderr[-600:]
empty = tempfile.mkdtemp()
run = subprocess.run([sys.executable, os.path.join(HERE, "frame_server.py"), "--port", "0", "--allow-no-replay-data",
                      "--cache", tempfile.mkdtemp()],
                     env=dict(env, CASSINI_DATA=empty, CASSINI_ALLOW_NO_GEOMETRY="1"), capture_output=True, text=True,
                     timeout=120)
assert run.returncode != 0 and "no frames in CASSINI_DATA" in run.stderr, run.stderr[-600:]

# --- one SPICE lock -------------------------------------------------------------------------------------------------
import color_image  # noqa: E402
import obs_mosaic  # noqa: E402
assert color_image.spice_lock is ba.SPICE_LOCK and obs_mosaic._spice_lock is ba.SPICE_LOCK
calls, held = [], threading.Event()
real_kclear, real_clear = ba.sp.kclear, ba.ds.clear_spice_cache
ba.sp.kclear = lambda: calls.append(time.monotonic())
ba.ds.clear_spice_cache = lambda: None
try:
    def holder():
        with obs_mosaic._spice_lock:          # a tile's SPICE call in obs_mosaic...
            held.set()
            time.sleep(0.5)
    t = threading.Thread(target=holder)
    t0 = time.monotonic()
    t.start()
    held.wait()
    ba.unload_kernels()                       # ...is never cleared under by another thread's unload
    t.join()
    assert calls and calls[0] - t0 >= 0.45, calls
finally:
    ba.sp.kclear, ba.ds.clear_spice_cache = real_kclear, real_clear

# --- failures: outcomes and failures --------------------------------------------------------------------------------
assert failures.outcome("NotFoundError: Spice returns not found for function: bodn2c") == "unknown target"
assert failures.outcome("ValueError: SATURN is behind the camera") == "behind the camera"
assert failures.outcome("SpiceSPKINSUFFDATA: Insufficient ephemeris data ... 599 (JUPITER)") is None
assert failures.outcome(TypeError("'NoneType' object is not subscriptable")) is None
assert failures.short("SpiceSPKINSUFFDATA: \n=====\n\nSPICE(SPKINSUFFDATA) --\n\nInsufficient ephemeris data has been "
                      "loaded").startswith("SPICE(SPKINSUFFDATA): Insufficient ephemeris")
ledger = os.path.join(tempfile.mkdtemp(), "failures.jsonl")
os.environ["CASSINI_FAILURES"] = ledger
with failures.collecting() as got:
    assert failures.centre("ValueError: SATURN is behind the camera", ["N1"]) == "behind the camera"
    assert failures.centre("SpiceSPKINSUFFDATA: no Jupiter", ["N2"]) is None
assert [e["frames"] for e in got] == [["N2"]] and got[0]["kind"] == "centre"
assert [json.loads(l)["frames"] for l in open(ledger)] == [["N2"]]

# a failure recorded while an item is made: the item is an error of the build, counted and written
import prebuild  # noqa: E402
cache, status = tempfile.mkdtemp(), tempfile.mkdtemp()
items = [("good", lambda c: None),
         ("quiet", lambda c: failures.record("tile", KeyError("box"), ["N3"], "left out of its pass")),
         ("raises", lambda c: (_ for _ in ()).throw(RuntimeError("boom")))]
errors = open(os.path.join(status, "errors-test.jsonl"), "a")
args = types.SimpleNamespace(threads=1, cache=cache)


class Status:
    def __init__(self):
        self.s = {"errors": 0, "done": 0, "made_s": 0.0}
        self.lock = threading.Lock()

    def update(self, **k):
        self.s.update(k)


class Holds:
    EVERY = 0

    def why(self):
        return None


st = Status()
prebuild.make(args, items, st, errors, Holds())
errors.close()
rows = [json.loads(l) for l in open(os.path.join(status, "errors-test.jsonl"))]
names = {r["item"]: r for r in rows}
assert set(names) == {"quiet", "raises"}, rows
assert names["quiet"]["error"].startswith("PipelineFailure: tile x1") and "KeyError" in names["quiet"]["error"], rows
assert st.s["errors"] == 2 and st.s["done"] == 3, st.s

# --- a failed tile is left out, but not kept as its answer ---------------------------------------------------------
pdir = tempfile.mkdtemp()
u = {"frames": [(os.path.join(pdir, "N1.png"), "N1", "CL1/CL2", 0.0, 650.0, 1.0, 2.0, 3.0)], "z": 3.0,
     "key": ("TITAN", "ISS_000TI_TEST", "N", "0"), "mosaic": True}
patch = {"small_body": lambda u, fr: None, "on_disk": lambda u, fr: None, "mosaic_sky_tile": lambda *a: None,
         "tile_scale": lambda *a, **k: {}, "_same_pointing": lambda u, n: None, "view_turn": lambda u: 0.0}
kept = {k: getattr(obs_mosaic, k) for k in patch}
real_pf = color_image.processed_frame
try:
    for k, v in patch.items():
        setattr(obs_mosaic, k, v)

    def broken(*a, **k):
        raise FileNotFoundError("/scratch/nodata/wac_data/N1.lbl")
    color_image.processed_frame = broken
    base = os.path.join(pdir, "tiles-x", "0")
    with failures.collecting() as got:
        out = obs_mosaic._tile_made(u, 0, pdir, None, base)
    assert "FileNotFoundError" in out["why"] and "offset" not in out, out
    assert not os.path.exists(base + ".json"), "a failed tile's report must not be kept"
    assert [e["kind"] for e in got] == ["tile"] and got[0]["frames"] == ["N1"], got
finally:
    color_image.processed_frame = real_pf
    for k, v in kept.items():
        setattr(obs_mosaic, k, v)

# --- centre_view: why SPICE has no place, a kernel gap recorded ----------------------------------------------------
db.executemany("INSERT OR REPLACE INTO target VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               [("NGAP_1", ba.GEOMETRY_VERSION, None, None, None, None, None, None, None, None,
                 "SpiceSPKINSUFFDATA: \n===\nSPICE(SPKINSUFFDATA) --\nInsufficient ephemeris data 599 (JUPITER)"),
                ("NSKY_1", ba.GEOMETRY_VERSION, None, None, None, None, None, None, None, None,
                 "Spice returns not found for function: bodn2c; seen: nothing, its group not relabelled")])
db.commit()
real_row = obs_mosaic._row_of
obs_mosaic._row_of = lambda: (None, {"NGAP_1": 0, "NSKY_1": 1})
try:
    with failures.collecting() as got:
        gap = obs_mosaic.centre_view("NGAP_1")
        sky = obs_mosaic.centre_view("NSKY_1")
    assert gap["centre"] is False and gap["outcome"] == "failed" and "SPKINSUFFDATA" in gap["error"], gap
    assert sky["outcome"] == "unknown target", sky
    assert [e["frames"] for e in got] == [["NGAP_1"]], got
finally:
    obs_mosaic._row_of = real_row

# --- a stored coverage failure is worked out again by the next fill ------------------------------------------------
assert ba.coverage_error("SpiceSPKINSUFFDATA: ...") and not ba.coverage_error("ValueError: SATURN is behind the camera")
# ... and at read time: a stored coverage error is worked out again with the kernels loaded now (cached_target None),
# never served as the frame's answer; a frame's own answer (behind the camera) still raises
class _Label:
    def __init__(self, f):
        self.path, self.info = f"nac_data/{f}.png", {"TARGET_NAME": "JANUS"}
real_fid, real_usgs = ba.frame_id, ba._needs_usgs
ba.frame_id, ba._needs_usgs = (lambda label: os.path.basename(label.path)[:-4]), (lambda f: False)
try:
    ba._store_rows([ba._row("NSTALE_1", error="SpiceSPKINSUFFDATA: Insufficient ephemeris data ... 610 (JANUS)"),
                    ba._row("NBEHIND_1", error="ValueError: JANUS is behind the camera")])
    assert ba.cached_target(_Label("NSTALE_1")) is None
    raises(lambda: ba.cached_target(_Label("NBEHIND_1")), ValueError, "behind the camera")
finally:
    ba.frame_id, ba._needs_usgs = real_fid, real_usgs
print("ok")


# a SKY frame that shows a body its group could not relabel: a named outcome of its own, counted apart
assert failures.outcome("Spice returns not found for function: bodn2c; seen: RHEA, its group not relabelled") == "seen, not relabelled"
assert failures.outcome("Spice returns not found for function: bodn2c; seen: nothing, its group not relabelled") == "unknown target"
assert failures.outcome("Spice returns not found for function: bodn2c") == "unknown target"
print("seen outcome: ok")
