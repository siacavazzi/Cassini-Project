"""Scoped benchmark runs (bench_scope): what counts as a change to an item's code, the trace a build records (in the
worker, its threads and the pool processes it spawns), the selection from kept traces, and the report's scope.
The last test builds a made-up pipeline with the real Builder (worktrees, workers, traces) and checks the selection
end to end. Set BENCH_SCOPE_PY to another Python (the Macs' 3.11) to run the workers on it.
Run: python -m pytest web/frames/test_bench_scope.py"""
import json
import os
import subprocess
import sys
import textwrap

import numpy as np
import pytest
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_scope  # noqa: E402
import image_bench  # noqa: E402

MOD = '''"""A module."""
import os
K = 3
TABLE = {"a": K}


def f(x):
    """Adds K."""
    return x + K  # a comment


def g(x):
    return TABLE["a"]


class C:
    Z = 1

    def m(self):
        return self.Z

    @property
    def p(self):
        return 2


register(f)
'''


def test_module_changes():
    mc = bench_scope.module_changes
    none = {"defs": set(), "names": set(), "whole": False}
    # comments and docstrings are not code
    assert mc(MOD, MOD.replace("# a comment", "# another").replace('"""Adds K."""', '"""Adds K, the constant."""')) == none
    assert mc(MOD, MOD.replace('"""A module."""', '"""The module."""')) == none
    # a function's body
    assert mc(MOD, MOD.replace('return TABLE["a"]', 'return 1 + TABLE["a"]')) == {**none, "defs": {"g"}}
    # a constant: its name, which the functions mentioning it carry (Against grows TABLE from K)
    assert mc(MOD, MOD.replace("K = 3", "K = 4")) == {**none, "names": {"K"}}
    # a class attribute, a method, a decorator
    assert mc(MOD, MOD.replace("Z = 1", "Z = 2")) == {**none, "names": {"Z"}}
    assert mc(MOD, MOD.replace("return self.Z", "return -self.Z"))["defs"] == {"C.m"}
    ch = mc(MOD, MOD.replace("    @property\n", ""))
    assert ch["defs"] == {"C.p"} and "p" in ch["names"]
    # a statement that binds nothing (a registration) marks the whole file
    assert mc(MOD, MOD.replace("register(f)", "register(g)"))["whole"]
    # a new function binds a new name; a removed one is a changed function
    assert mc(MOD, MOD + "\n\ndef h():\n    pass\n") == {**none, "names": {"h"}}
    gone = mc(MOD, MOD.replace("def g(x):\n    return TABLE[\"a\"]\n", ""))
    assert gone["defs"] == {"g"} and "g" in gone["names"]
    # a file that no longer parses, or is deleted: all of it
    assert mc(MOD, "def (")["whole"] and mc(MOD, None)["whole"]
    # a new file: nothing the base ran was in it
    assert mc(None, MOD) == none
    # one name defined in an if and its else: both kept, each compared
    two = "if X:\n    def f():\n        return 1\nelse:\n    def f():\n        return 2\n"
    assert mc(two, two.replace("return 2", "return 3"))["defs"] == {"f#"}


def test_def_at():
    m = bench_scope.Module(MOD)
    line = {n: i + 1 for i, n in enumerate(MOD.splitlines())}
    assert m.def_at(line["def g(x):"]) == "g"
    assert m.def_at(line["    @property"]) == "C.p"       # (a decorated function's code starts at its decorator)
    assert m.def_at(line["K = 3"]) is None


def run_traced(tmp_path, code, mode=None, py=None):
    root = tmp_path / "repo"
    root.mkdir(exist_ok=True)
    (root / "data.csv").write_text("1\n")
    (root / "lib.py").write_text(textwrap.dedent('''\
        import threading


        def used(x):
            return x + 1


        def unused(x):
            return x - 1


        def in_thread(out):
            out.append(used(1))


        def in_pool(x):
            with open(__file__.replace("lib.py", "data.csv")) as fh:
                return used(int(fh.read()))


        def run():
            out = []
            t = threading.Thread(target=in_thread, args=(out,))
            t.start()
            t.join()
            return out
        '''))
    (root / "main.py").write_text(code)
    env = {**os.environ, bench_scope.TRACE_ENV: str(tmp_path / "trace"), bench_scope.TRACE_ROOT_ENV: str(root),
           "PYTHONPATH": HERE}
    if mode:
        env["CASSINI_BENCH_TRACE_MODE"] = mode
    subprocess.run([py or sys.executable, str(root / "main.py")], cwd=root, env=env, check=True)
    return bench_scope.read_parts(str(tmp_path / "trace"))


MAIN = '''\
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bench_scope
bench_scope.start_from_env()
import lib


if __name__ == "__main__":
    lib.run()
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        assert list(pool.map(lib.in_pool, [1])) == [2]
'''


@pytest.mark.parametrize("mode", [None, "settrace"])
def test_trace_records_threads_and_pools(tmp_path, mode):
    codes, files = run_traced(tmp_path, MAIN, mode)
    names = {(f, q) for f, _, q in codes}
    assert ("lib.py", "used") in names and ("lib.py", "run") in names
    assert ("lib.py", "in_thread") in names                # a thread the code started
    assert ("lib.py", "in_pool") in names                  # a spawned pool process
    assert ("lib.py", "unused") not in names
    assert ("lib.py", "<module>") in names
    assert files == {"data.csv"}                           # the repo file it opened (not its .py files)
    assert len(os.listdir(tmp_path / "trace")) >= 2        # one part per process


def test_trace_on_311(tmp_path):
    py = os.environ.get("BENCH_SCOPE_PY311") or "/usr/bin/python3.11"
    if not os.path.exists(py):
        pytest.skip("no Python 3.11 here")
    codes, files = run_traced(tmp_path, MAIN, None, py)    # (3.11 has no sys.monitoring: the settrace hook)
    assert {"used", "in_thread", "in_pool"} <= {q for _, _, q in codes} and files == {"data.csv"}


# ---------------------------------------------------------------- the selection, on a made-up repo and kept traces

def git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, files, msg):
    for p, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(repo, p)) or repo, exist_ok=True)
        with open(os.path.join(repo, p), "w") as fh:
            fh.write(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", msg)
    return git(repo, "rev-parse", "HEAD")


TONE = '''GAIN = 2


def level(x):
    return x * GAIN


def other(x):
    return x
'''
MAKE = '''import tone


def still(x):
    return tone.level(x)


def movie(x):
    return tone.other(x)


def table():
    return open("table.csv").read()
'''


def lines_of(src):
    return {ln.split("(")[0].replace("def ", ""): i + 1 for i, ln in enumerate(src.splitlines()) if ln.startswith("def ")}


@pytest.fixture
def made(tmp_path):
    repo = str(tmp_path / "repo")
    os.makedirs(repo)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@t")
    git(repo, "config", "user.name", "t")
    a = commit(repo, {"tone.py": TONE, "make.py": MAKE, "table.csv": "1\n", "README.md": "x\n"}, "a")
    root = str(tmp_path / "bench")
    res = os.path.join(root, "results", a[:12] + "-k")
    T, M = lines_of(TONE), lines_of(MAKE)
    traces = {   # what each item ran on commit a
        "still": [("make.py", M["still"], "still"), ("tone.py", T["level"], "level")],
        "movie": [("make.py", M["movie"], "movie"), ("tone.py", T["other"], "other")],
        "tabled": [("make.py", M["table"], "table")],
    }
    items = [{"name": n, "kind": "still", "frame": n} for n in ("still", "movie", "tabled", "new")]
    for it in items[:3]:
        os.makedirs(os.path.join(res, it["name"]))
        json.dump({"version": bench_scope.TRACE_VERSION, "commit": a, "inputs": "I", "item": bench_scope.item_key(it),
                   "codes": traces[it["name"]] + [("tone.py", 1, "<module>"), ("make.py", 1, "<module>")],
                   "files": ["table.csv"] if it["name"] == "tabled" else []},
                  open(os.path.join(res, it["name"], "trace.json"), "w"))
    json.dump({"commit": a, "built": [it["name"] for it in items[:3]]}, open(os.path.join(res, "build.json"), "w"))
    json.dump({"version": bench_scope.TRACE_VERSION, "commit": a, "inputs": "I", "codes": [("make.py", 1, "<module>")],
               "files": []}, open(os.path.join(res, "setup-trace.json"), "w"))
    return repo, root, a, items


def pick(made, files, targets=(), inputs="I"):
    repo, root, a, items = made
    c = commit(repo, files, "c")
    return bench_scope.select(repo, root, a, c, items, inputs, targets)


def test_select_function_change(made):
    s = pick(made, {"tone.py": TONE.replace("return x\n", "return x + 0\n")})
    assert set(s["included"]) == {"movie", "new"} and "other changed" in s["included"]["movie"]
    assert "no trace" in s["included"]["new"]
    assert set(s["skipped"]) == {"still", "tabled"}


def test_select_constant(made):
    s = pick(made, {"tone.py": TONE.replace("GAIN = 2", "GAIN = 3")})
    assert set(s["included"]) == {"still", "new"} and "uses GAIN" in s["included"]["still"]


def test_select_comment_doc_and_unread_files(made):
    s = pick(made, {"tone.py": TONE.replace("def other(x):\n", 'def other(x):\n    """Doc."""\n    # note\n'),
                    "README.md": "y\n"})
    assert set(s["included"]) == {"new"}


def test_select_data_file(made):
    s = pick(made, {"table.csv": "2\n"})
    assert set(s["included"]) == {"tabled", "new"} and "table.csv" in s["included"]["tabled"]


def test_select_whole_module_and_setup(made):
    # a statement that binds nothing in a module every item imports: all of them
    s = pick(made, {"make.py": MAKE + "\nprint('hello')\n"})
    assert set(s["included"]) == {"still", "movie", "tabled", "new"}
    assert "setup" in s["included"]["still"]          # (the setup trace runs make.py's module code too)


def test_select_targets_items_and_inputs(made):
    s = pick(made, {"README.md": "z\n"}, targets={"still"})
    assert s["included"]["still"] == "target"
    # a trace taken on other inputs does not count
    s = pick(made, {"README.md": "w\n"}, inputs="other")
    assert set(s["included"]) == {"still", "movie", "tabled", "new"}
    # a changed item definition is a new item
    repo, root, a, items = made
    items[0]["frame"] = "elsewhere"
    s = bench_scope.select(repo, root, a, git(repo, "rev-parse", "HEAD"), items, "I")
    assert "no trace" in s["included"]["still"]


def test_select_from_an_older_trace(made):
    # the base moved on since the trace (a change to other()), the candidate changes nothing more: movie is still in,
    # because the base runs code its trace's commit did not
    repo, root, a, items = made
    b = commit(repo, {"tone.py": TONE.replace("return x\n", "return x + 0\n")}, "b")
    c = commit(repo, {"README.md": "c\n"}, "c")
    s = bench_scope.select(repo, root, b, c, items, "I")
    assert set(s["included"]) == {"movie", "new"}


def test_spot_pick():
    items = [{"name": "p", "kind": "pass"}, {"name": "s", "kind": "still"}, {"name": "c", "kind": "composite"}]
    assert bench_scope.spot_pick({"p": "", "s": "", "c": ""}, items, "x", 2) == ["s", "c"]
    assert bench_scope.spot_pick({"p": ""}, items, "x", 0) == []


# ---------------------------------------------------------------- the report

def results(root, pics, sha):
    os.makedirs(root, exist_ok=True)
    for name, v in pics.items():
        os.makedirs(os.path.join(root, name), exist_ok=True)
        a = np.full((32, 32, 4), 255, np.uint8)
        a[..., :3] = v
        Image.fromarray(a).save(os.path.join(root, name, "still.webp"), lossless=True)
        json.dump({"name": name, "kind": "still"}, open(os.path.join(root, name, "meta.json"), "w"))
    json.dump({"commit": sha, "versions": {}, "resolved": {}, "built": sorted(pics), "failed": {}, "seconds": 1},
              open(os.path.join(root, "build.json"), "w"))


def test_report_scope(tmp_path, monkeypatch):
    names = ["fix", "spot", "skipped"]
    monkeypatch.setattr(image_bench, "load_items", lambda path=None: [
        {"name": n, "kind": "still", "frame": "N1", "group": "plain", "watch": ""} for n in names])
    scope = {"mode": "scoped", "included": {"fix": "target"}, "skipped": {"spot": "x", "skipped": "x"}, "spot": ["spot"],
             "seconds": 0.1, "changed_files": ["M\ttone.py"]}
    results(str(tmp_path / "b"), {"fix": 50, "spot": 60}, "b" * 40)
    results(str(tmp_path / "c"), {"fix": 90, "spot": 60}, "c" * 40)
    q = dict(log=lambda m: None, procs=1)
    s = image_bench.compare(str(tmp_path / "b"), str(tmp_path / "c"), str(tmp_path / "o"), {"fix"}, {}, scope=scope, **q)
    assert s["verdict"] == "NEEDS EYES" and s["items"] == 2 and not s["unbuilt"]   # (skipped is not "not built")
    md = open(tmp_path / "o" / "report.md").read()
    assert "Scope: **scoped**" in md and "| fix | target |" in md and "skipped" in md
    # a spot-checked item that changed: the selection missed it
    results(str(tmp_path / "c2"), {"fix": 90, "spot": 61 + 20}, "c" * 40)
    s = image_bench.compare(str(tmp_path / "b"), str(tmp_path / "c2"), str(tmp_path / "o2"), {"fix"}, {"spot": "x"},
                            scope=scope, **q)
    assert s["verdict"] == "FAIL" and any("spot check" in f for f in s["fails"])
    # a change that can reach no item: nothing built, nothing to compare
    empty = {**scope, "included": {}, "spot": []}
    s = image_bench.compare(str(tmp_path / "nb"), str(tmp_path / "nc"), str(tmp_path / "o3"), set(), {}, scope=empty, **q)
    assert s["verdict"] == "PASS (nothing changed)" and s["items"] == 0


# ---------------------------------------------------------------- end to end: the real Builder on a made-up pipeline

FAKE = {
    "web/frames/prebuild.py": '''import os, sys
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import obs_mosaic, frame_server


def centred(frame):
    return None


def page_sets():
    return []
''',
    "web/frames/obs_mosaic.py": '''def unit_of(frame):
    return None


def tiles_ahead(*a, **k):
    pass


rolling_ahead = tiles_ahead
''',
    "web/frames/data_source.py": '''KEEP_SPICE_CACHE = False


def using_zip():
    return False
''',
    "web/frames/reel.py": '''import numpy as np


def load_index():
    return {"id": np.array(["N1", "N2", "N3"]), "seconds_1970": np.array([1e9, 1e9 + 1, 1e9 + 2])}, None
''',
    "web/frames/frame_server.py": '''import io, os
import data_source
import calibration


def picture_versions():
    return {}


def processed_webp(frame, size, cache, centre=None):
    from PIL import Image
    v = calibration.level(frame)
    b = io.BytesIO()
    Image.new("RGB", (16, 16), (v, v, v)).save(b, "WEBP", lossless=True)
    return b.getvalue()
''',
    "calibration.py": '''import os
GAIN = 40


def level(frame):
    if frame == "N3":
        return bright(frame)
    return int(frame[1:]) * GAIN


def bright(frame):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "table.csv")) as fh:
        return int(fh.read())
''',
    "bootleg_autonav.py": '''def refresh_stale():
    return 0
''',
    "table.csv": "200\n",
}


def test_end_to_end(tmp_path, monkeypatch):
    repo = str(tmp_path / "repo")
    os.makedirs(repo)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@t")
    git(repo, "config", "user.name", "t")
    base = commit(repo, FAKE, "base")
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    import sqlite3
    db = sqlite3.connect(inputs / "geometry.sqlite")
    db.execute("CREATE TABLE target (frame, version, x, y, z, angle, camera, target, scale, error)")
    db.execute("CREATE TABLE pointing (frame, kernels)")
    db.commit()
    db.close()
    env = {"CASSINI_GEOMETRY_CACHE": str(inputs / "geometry.sqlite")}
    for k in ("CASSINI_DATA", "CASSINI_KERNELS", "CASSINI_SPICE_CACHE", "CASSINI_CISSCAL", "CASSINI_INDEX_CACHE"):
        (inputs / k).mkdir()
        env[k] = str(inputs / k)
    cfg = {"python": os.environ.get("BENCH_SCOPE_PY") or sys.executable, "root": str(tmp_path / "bench"), "env": env}
    items = [{"name": f"s{n}", "kind": "still", "frame": f"N{n}", "group": "plain", "watch": ""} for n in (1, 2, 3)]
    monkeypatch.setattr(image_bench, "REPO", repo)
    monkeypatch.setattr(image_bench, "load_items", lambda path=None: [dict(i) for i in items])
    monkeypatch.setattr(image_bench, "MIN_FREE_GB", 0)
    quiet = lambda m: None   # noqa: E731
    first = image_bench.choose_scope(base, base, cfg, log=quiet)
    assert set(first["included"]) == {"s1", "s2", "s3"}     # (nothing traced yet: everything)
    res = image_bench.Builder(base, cfg, None, 2, log=quiet).build()
    t = bench_scope.load_trace(os.path.join(res, "s3", "trace.json"))
    assert ("calibration.py", "bright") in {(c[0], c[2]) for c in t["codes"]} and t["files"] == ["table.csv"]
    st = bench_scope.load_trace(os.path.join(res, "setup-trace.json"))
    assert "refresh_stale" in {c[2] for c in st["codes"]} and "load_index" in {c[2] for c in st["codes"]}
    assert not os.path.exists(os.path.join(res, "s1", "trace"))   # (the parts are folded into trace.json)

    # the table changes: only the item that reads it
    c1 = commit(repo, {"table.csv": "100\n"}, "table")
    s = image_bench.choose_scope(base, c1, cfg, spot=1, log=quiet)
    assert set(s["included"]) == {"s3"} and len(s["spot"]) == 1
    # a function only the third runs
    c2 = commit(repo, {"calibration.py": FAKE["calibration.py"].replace("int(fh.read())", "int(fh.read()) - 1")}, "bright")
    s = image_bench.choose_scope(base, c2, cfg, spot=0, log=quiet)
    assert set(s["included"]) == {"s3"} and "bright changed" in s["included"]["s3"]
    # a constant: every function that mentions it (level, which all three run, at function grain)
    c2 = commit(repo, {"calibration.py": FAKE["calibration.py"].replace("GAIN = 40", "GAIN = 41")}, "gain")
    s = image_bench.choose_scope(base, c2, cfg, spot=0, log=quiet)
    assert set(s["included"]) == {"s1", "s2", "s3"} and "uses GAIN" in s["included"]["s1"]
    # the setup's own code: everything
    c3 = commit(repo, {"bootleg_autonav.py": "def refresh_stale():\n    return 1\n"}, "refresh")
    s = image_bench.choose_scope(base, c3, cfg, spot=0, log=quiet)
    assert set(s["included"]) == {"s1", "s2", "s3"}
    # and the full scoped run for the table change: the target changes, the spot check does not
    out = image_bench.Builder(c1, cfg, {"s3"} | set(), 2, log=quiet).build()
    sel = image_bench.choose_scope(base, c1, cfg, spot=1, log=quiet)
    names = set(sel["included"]) | set(sel["spot"])
    b = image_bench.Builder(base, cfg, names, 2, log=quiet).build()
    c = image_bench.Builder(c1, cfg, names, 2, log=quiet).build()
    assert c == out
    r = image_bench.compare(b, c, str(tmp_path / "report"), set(), {"s3": "the table changed"}, log=quiet, procs=1,
                            scope=sel)
    assert r["verdict"] == "NEEDS EYES" and r["changed"] == ["s3"] and r["items"] == 2
