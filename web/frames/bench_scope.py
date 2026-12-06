"""
Scoped benchmark runs (Sam, 2026-12-01: "standard for all bench runs"): image_bench builds only the items a change
can affect, not the whole set.

How an item is judged unaffected, without building it:

1. Every item build records its code trace: each function of the commit's code that ran for it (file, first line,
   name, in every process the item used: its plan and tile jobs and the pools they start) and each repo file it
   opened (a table, a calibration file). The build's setup steps (resolve, the private geometry refresh) keep a
   trace of their own, which counts for every item. The traces live beside the item's pictures (trace.json), so the
   base a run builds anyway leaves them for the next run.
2. For a run base B, candidate C and an item whose trace was taken on commit A (B itself when it was built there,
   else the nearest commit that has one, on the same inputs), the change sets are diff(A, B) and diff(A, C), read
   as Python code, not as lines: a function whose syntax tree (docstrings and comments aside) differs; a module- or
   class-level name whose binding statement differs, which marks every function that mentions the name, and every
   other module-level statement that does (repeated until nothing new is marked); a module-level statement that
   binds nothing (a call, a registration) marks its whole file; a data file that differs.
3. The item is skipped when none of what its trace ran or read is in those sets: every function it runs on B and on
   C is then A's to the byte, with the same names around it and the same files, so both commits draw it alike. A
   function that is new on C only runs when changed code calls it, and that caller is in the set.

The item is built when it ran or read anything changed (the report says what), when it has no trace yet on these
inputs (its first run, a changed item definition, other archives or geometry), when the setup steps ran changed
code, or when it is a --target. A few skipped items are built anyway as a spot check (--spot): if one of them
changes, the selection missed something and the run fails.

Recording uses sys.monitoring where Python has it (3.12+: one call per function, then nothing), else a global
sys.settrace hook (3.11, the Macs' venv) that returns no local tracer, so no line events.
"""
import ast
import copy
import hashlib
import json
import os
import subprocess
import sys
import threading

TRACE_VERSION = "trace-v1"   # bump when what a trace records changes (older traces stop counting)
TRACE_ENV = "CASSINI_BENCH_TRACE"            # the folder a process writes its trace parts into
TRACE_ROOT_ENV = "CASSINI_BENCH_TRACE_ROOT"  # the commit's checkout: only its files are recorded


# ---------------------------------------------------------------- recording (inside a build's worker processes)

_started = False


def start_from_env():
    """Start recording when the environment names a trace folder (a worker, or a pool process it spawned)."""
    out, root = os.environ.get(TRACE_ENV), os.environ.get(TRACE_ROOT_ENV)
    if out and root and out != "0":
        start(out, root)


def start(out_dir, root):
    """Record, for this process and the threads and processes it starts, every function of root's code that runs and
    every file under root that is opened, as lines in out_dir/<pid>.txt (written as they are first seen, so a pool
    process that is killed still leaves what it ran)."""
    global _started
    if _started:
        return
    _started = True
    roots = tuple({os.path.join(os.path.abspath(root), ""), os.path.join(os.path.realpath(root), "")})
    os.makedirs(out_dir, exist_ok=True)
    lock = threading.RLock()
    state = {"pid": None, "fh": None}
    seen_codes, seen_files, rel_of = set(), set(), {}

    def rel(path):
        r = rel_of.get(path, False)
        if r is False:
            p = os.path.abspath(path)
            r = next((p[len(x):] for x in roots if p.startswith(x)), None)
            rel_of[path] = r
        return r

    def emit(line):
        with lock:
            if state["pid"] != os.getpid():
                state["pid"] = os.getpid()
                state["fh"] = open(os.path.join(out_dir, f"{os.getpid()}.txt"), "a", buffering=1)
            state["fh"].write(line + "\n")

    def code_seen(code):
        seen_codes.add(code)
        name = code.co_name
        if name.startswith("<") and name != "<module>":   # lambdas, comprehensions: their function is recorded
            return
        r = rel(code.co_filename)
        if r and r.endswith(".py"):
            emit(f"C\t{r}\t{code.co_firstlineno}\t{getattr(code, 'co_qualname', name)}")

    def audit(event, args):
        if event not in ("open", "sqlite3.connect") or not args:
            return
        path = args[0]
        if isinstance(path, int):
            return
        try:
            path = os.fsdecode(os.fspath(path))
        except TypeError:
            return
        if path in seen_files or path.endswith((".py", ".pyc")) or "__pycache__" in path:
            return
        seen_files.add(path)
        r = rel(path)
        if r:
            emit(f"F\t{r}")

    def after_fork():
        nonlocal lock
        lock = threading.RLock()
        state["pid"] = None

    os.register_at_fork(after_in_child=after_fork)
    sys.addaudithook(audit)
    mon = getattr(sys, "monitoring", None)
    if mon is not None and os.environ.get("CASSINI_BENCH_TRACE_MODE") != "settrace":   # (settrace: the tests' 3.11 path)
        for tool in (4, 3, 5, 2):
            try:
                mon.use_tool_id(tool, "image_bench trace")
            except ValueError:
                continue

            def on_start(code, offset):
                if code not in seen_codes:
                    code_seen(code)
                return mon.DISABLE
            mon.register_callback(tool, mon.events.PY_START, on_start)
            mon.set_events(tool, mon.events.PY_START)
            return
    # (3.11: the global hook is called once per frame and asks for no line events)

    def tracer(frame, event, arg):
        code = frame.f_code
        if code not in seen_codes:
            code_seen(code)
        return None
    threading.settrace(tracer)
    sys.settrace(tracer)


def read_parts(folder):
    """(codes, files) from a trace folder's parts: codes {(file, first line, name)}, files {file}."""
    codes, files = set(), set()
    if not os.path.isdir(folder):
        return codes, files
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".txt"):
            continue
        with open(os.path.join(folder, f), errors="replace") as fh:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if p[0] == "C" and len(p) == 4 and p[2].isdigit():
                    codes.add((p[1], int(p[2]), p[3]))
                elif p[0] == "F" and len(p) == 2:
                    files.add(p[1])
    return codes, files


def compact(parts, out, extra, merge=False):
    """Write a trace folder's parts as one JSON (out) with extra fields, then remove the parts. With merge, the codes
    and files already in out are kept too (the setup trace grows with each build of the commit)."""
    import shutil
    codes, files = read_parts(parts)
    if merge and os.path.exists(out):
        old = load_trace(out) or {}
        codes |= {tuple(c) for c in old.get("codes", [])}
        files |= set(old.get("files", []))
    data = {"version": TRACE_VERSION, **extra, "codes": sorted(codes), "files": sorted(files)}
    tmp = out + ".part"
    with open(tmp, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, out)
    shutil.rmtree(parts, ignore_errors=True)
    return data


def load_trace(path):
    try:
        with open(path) as fh:
            t = json.load(fh)
    except (OSError, ValueError):
        return None
    return t if t.get("version") == TRACE_VERSION else None


def item_key(it):
    """A short hash of an item's definition: a trace counts only for the item as it was defined then."""
    return hashlib.sha256(json.dumps(it, sort_keys=True).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- reading code changes as Python

def _strip_doc(body):
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        return body[1:]
    return body


class _NoDocs(ast.NodeTransformer):
    def _visit(self, node):
        node.body = _strip_doc(node.body) or [ast.Pass()]
        self.generic_visit(node)
        return node
    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _visit


class _Stub(ast.NodeTransformer):
    """A statement with the bodies of the functions in it left out (they are compared as functions of their own)."""
    def _visit(self, node):
        node.body = [ast.Pass()]
        return node
    visit_FunctionDef = visit_AsyncFunctionDef = _visit


def _dump(node, stub=False):
    node = _NoDocs().visit(copy.deepcopy(node))
    if stub:
        node = _Stub().visit(node)
    return ast.dump(node, include_attributes=False)


def _refs(node):
    """The identifiers a piece of code mentions: names, attributes, imported names, and identifier-like strings
    (getattr(x, "name"))."""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.alias):
            out.add(n.name.split(".")[0])
            out.add(n.name.split(".")[-1])
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier():
            out.add(n.value)
    return out


def _bound(node):
    """The names a module- or class-level statement binds."""
    out = set()
    for n in ast.walk(_Stub().visit(copy.deepcopy(node))):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.attr)
        elif isinstance(n, ast.alias):
            out.add((n.asname or n.name).split(".")[0])
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            out.update(n.names)
    return out


_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
_COMPOUND = tuple(getattr(ast, k) for k in ("If", "Try", "TryStar", "With", "AsyncWith", "For", "AsyncFor", "While",
                                             "Match") if hasattr(ast, k))


class Module:
    """One Python file's functions (by qualified name, with where they start and end) and its module- and
    class-level statements (what each binds and mentions)."""

    def __init__(self, src):
        self.defs, self.units, self.classes = {}, {}, {}
        self.ok = True
        try:
            tree = ast.parse(src)
        except (SyntaxError, ValueError):
            self.ok = False
            return
        self._body(tree.body, "")

    def _def(self, node, qual):
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        while qual in self.defs:     # (one name defined twice, in an if and its else: both kept, in order)
            qual += "#"
        self.defs[qual] = {"start": start, "line": node.lineno, "end": node.end_lineno, "node": node, "name": node.name,
                           "dump": _dump(node), "deco": "|".join(ast.dump(d, include_attributes=False)
                                                                 for d in node.decorator_list)}

    def _body(self, body, prefix):
        seen = {}
        for st in _strip_doc(body):
            if isinstance(st, _DEFS):
                self._def(st, prefix + st.name)
            elif isinstance(st, ast.ClassDef):
                qual = prefix + st.name
                head = copy.deepcopy(st)
                head.body = []
                self.classes[qual] = ast.dump(head, include_attributes=False)
                self._body(st.body, qual + ".")
            else:
                names = tuple(sorted(_bound(st)))
                k = (prefix, names, seen.setdefault((prefix, names), 0))
                seen[(prefix, names)] += 1
                self.units[k] = {"names": set(names), "dump": _dump(st, stub=True), "refs": _refs(st),
                                 "start": st.lineno, "end": st.end_lineno}
                if isinstance(st, _COMPOUND):   # functions defined inside an if/try at this level
                    for sub in ast.walk(st):
                        if isinstance(sub, _DEFS) and sub is not st:
                            self._def(sub, prefix + sub.name)

    def def_at(self, line):
        """The innermost recorded function whose lines hold line (decorators included)."""
        if not hasattr(self, "_at"):
            self._at = {}
            for q, d in sorted(self.defs.items(), key=lambda kv: kv[1]["start"]):   # (inner ones last: they win)
                for n in range(d["start"], d["end"] + 1):
                    self._at[n] = q
        return self._at.get(line)


def module_changes(old_src, new_src):
    """What differs between two versions of a Python file, in the old file's terms:
    {"defs": {qualified names of old functions that differ or are gone}, "names": {names whose binding differs},
     "whole": True when a statement that binds nothing differs (or a version does not parse)}."""
    out = {"defs": set(), "names": set(), "whole": False}
    if old_src is None:          # a new file: nothing the base ran was in it
        return out
    a = Module(old_src)
    b = Module(new_src) if new_src is not None else None
    if not a.ok or b is None or not b.ok:
        out["whole"] = True
        out["defs"] = set(a.defs)
        return out
    for q, d in a.defs.items():
        e = b.defs.get(q)
        if e is None or e["dump"] != d["dump"]:
            out["defs"].add(q)
        if e is None or e["deco"] != d["deco"]:
            out["names"].add(d["name"])
    for q, e in b.defs.items():
        if q not in a.defs:
            out["names"].add(e["name"])
    for q in set(a.classes) | set(b.classes):
        if a.classes.get(q) != b.classes.get(q):
            out["names"].add(q.split(".")[-1])
            out["defs"] |= {d for d in a.defs if d.startswith(q + ".")}
    for k in set(a.units) | set(b.units):
        u, v = a.units.get(k), b.units.get(k)
        if u and v and u["dump"] == v["dump"]:
            continue
        names = (u or {}).get("names", set()) | (v or {}).get("names", set())
        if names:
            out["names"] |= names
        else:
            out["whole"] = True
    return out


# ---------------------------------------------------------------- the selection

def _git(repo, *args, check=True):
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()[:300]}")
    return p.stdout if p.returncode == 0 else None


class Repo:
    """Commits' files and diffs, kept once read."""

    def __init__(self, repo):
        self.repo = repo
        self._src, self._mod, self._diff = {}, {}, {}

    def source(self, sha, path):
        k = (sha, path)
        if k not in self._src:
            self._src[k] = _git(self.repo, "show", f"{sha}:{path}", check=False)
        return self._src[k]

    def module(self, sha, path):
        k = (sha, path)
        if k not in self._mod:
            src = self.source(sha, path)
            self._mod[k] = Module(src) if src is not None else None
        return self._mod[k]

    def changes(self, a, x):
        """diff(a, x) in a's terms: {"py": {path: module_changes}, "data": {paths}, "files": [lines]}."""
        if (a, x) in self._diff:
            return self._diff[(a, x)]
        out = {"py": {}, "data": set(), "files": []}
        if a != x:
            for line in _git(self.repo, "diff", "--name-status", "-M", a, x).splitlines():
                p = line.split("\t")
                st, old, new = p[0], p[1], p[-1]
                out["files"].append(line)
                if st.startswith(("A", "C")):    # (a new file, or a copy: nothing the base ran is in it)
                    old = None
                if st.startswith("D"):
                    new = None
                if (old or new).endswith(".py"):
                    if old is None:
                        continue
                    if st.startswith("R") and not new.endswith(".py"):
                        new = None
                    out["py"][old] = module_changes(self.source(a, old), self.source(x, new) if new else None)
                elif old:
                    out["data"].add(old)
        self._diff[(a, x)] = out
        return out

    def distance(self, a, b):
        """How far commit a is from b (commits on either side); None when a is not here."""
        if a == b:
            return 0
        n = _git(self.repo, "rev-list", "--count", f"{a}...{b}", check=False)
        return int(n) if n else None


class Against:
    """The change sets of a run (base, candidate) seen from commit a, where a trace was taken, and the verdict on
    each function a trace ran there (kept, so items sharing functions are judged once)."""

    def __init__(self, repo, a, base, cand, files):
        self.repo, self.a = repo, a
        self.sets = [repo.changes(a, base), repo.changes(a, cand)]
        self.defs, self.data, self.names, self.whole = {}, set(), set(), set()
        for ch in self.sets:
            for path, c in ch["py"].items():
                self.defs.setdefault(path, set()).update(c["defs"])
                self.names |= c["names"]
                if c["whole"]:
                    self.whole.add(path)
            self.data |= ch["data"]
        # (a module-level statement that mentions a changed name binds a changed name too, or marks its file whole:
        # grown over the files the traces ran, until nothing new is marked)
        mods = {f: repo.module(a, f) for f in sorted(files) if f.endswith(".py")}
        grew = bool(self.names)
        while grew:
            grew = False
            for f, m in mods.items():
                if not m or not m.ok or f in self.whole:
                    continue
                for u in m.units.values():
                    if u["refs"] & self.names:
                        if not u["names"]:
                            self.whole.add(f)
                            grew = True
                            break
                        if not u["names"] <= self.names:
                            self.names |= u["names"]
                            grew = True
        self._code = {}

    def code(self, path, line):
        """Why the function at path:line (as a trace on a has it) is touched, or None."""
        k = (path, line)
        if k not in self._code:
            self._code[k] = self._judge(path, line)
        return self._code[k]

    def _judge(self, path, line):
        if path in self.whole:
            return f"{path}: a module-level statement it runs under changed"
        m = self.repo.module(self.a, path)
        if m is None or not m.ok:
            return None
        q = m.def_at(line)
        if q is None:
            return None
        if q in self.defs.get(path, ()):
            return f"{path}: {q} changed"
        if self.names:
            d = m.defs[q]
            if "refs" not in d:
                d["refs"] = _refs(d["node"])
            common = d["refs"] & self.names
            if common:
                return f"{path}: {q} uses {', '.join(sorted(common)[:3])}, which changed"
        return None

    def hits(self, trace, limit=6):
        """What of a trace the change sets touch, as short lines; [] when nothing."""
        out = [f"reads {f}, which changed" for f in sorted(set(trace.get("files", [])) & self.data)]
        for path, line, _ in sorted({tuple(c) for c in trace.get("codes", [])}):
            if len(out) >= limit:
                break
            why = self.code(path, line)
            if why and why not in out:
                out.append(why)
        return out[:limit]


def select(repo_dir, results_root, base, cand, items, inputs, targets=(), log=print):
    """Which items a run base..cand builds, and why: {"included": {name: reason}, "skipped": {name: reason},
    "references": {name: commit}, "changed_files": [...]}. base and cand are full shas; items the list's
    definitions; inputs the key of this machine's inputs (image_bench.inputs_key)."""
    repo = Repo(repo_dir)
    # every kept trace on these inputs: {item: [(commit, trace)]}, and each commit's setup traces
    found, setup = {}, {}
    rdir = os.path.join(results_root, "results")
    for d in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        folder = os.path.join(rdir, d)
        try:
            with open(os.path.join(folder, "build.json")) as fh:
                info = json.load(fh)
        except (OSError, ValueError):
            continue
        sha = info.get("commit")
        st = load_trace(os.path.join(folder, "setup-trace.json"))
        if not sha or not st or st.get("inputs") != inputs:
            continue
        setup.setdefault(sha, []).append(st)
        for name in info.get("built", []):
            t = load_trace(os.path.join(folder, name, "trace.json"))
            if t and t.get("inputs") == inputs:
                found.setdefault(name, []).append((sha, t))
    dist = {}

    def near(sha):
        if sha not in dist:
            dist[sha] = 0 if sha == cand else repo.distance(sha, base)
        return dist[sha]

    included, skipped, refs, chosen = {}, {}, {}, {}
    for it in items:
        name = it["name"]
        if name in targets:
            included[name] = "target"
            continue
        want = item_key(it)
        best = None
        for sha, t in found.get(name, []):
            n = near(sha)
            if n is not None and t.get("item") == want and (best is None or n < best[0]):
                best = (n, sha, t)
        if best is None:
            included[name] = "no trace on these inputs yet (built in full; it leaves one for the next run)"
        else:
            chosen[name] = best[1:]
    # (one view of the change per commit a trace was taken on, over every file its traces ran)
    views = {}
    for a in sorted({a for a, _ in chosen.values()}):
        files = {c[0] for _, (b, t) in chosen.items() if b == a for c in t["codes"]}
        files |= {c[0] for s in setup.get(a, []) for c in s["codes"]}
        views[a] = Against(repo, a, base, cand, files)
        st = {"codes": [c for s in setup.get(a, []) for c in s["codes"]],
              "files": [f for s in setup.get(a, []) for f in s["files"]]}
        views[a].setup = views[a].hits(st, limit=3)
    for name, (a, t) in chosen.items():
        refs[name] = a
        v = views[a]
        if v.setup:
            included[name] = "the build's setup runs changed code: " + "; ".join(v.setup)
            continue
        h = v.hits(t)
        if h:
            included[name] = "; ".join(h)
        else:
            skipped[name] = f"runs and reads nothing that changed (trace from {a[:10]})"
    changed = repo.changes(base, cand)["files"]
    order = [it["name"] for it in items]
    return {"included": {n: included[n] for n in order if n in included},
            "skipped": {n: skipped[n] for n in order if n in skipped},
            "references": refs, "changed_files": changed}


def spot_pick(skipped, items, cand, n):
    """n skipped items built anyway as a check on the selection: the cheapest kinds first (stills, composites),
    rotating with the candidate so runs cover different ones."""
    if n <= 0 or not skipped:
        return []
    kind = {it["name"]: it["kind"] for it in items}
    order = {"still": 0, "composite": 1}
    names = sorted(skipped, key=lambda s: (order.get(kind.get(s), 2),
                                           hashlib.sha256((cand + s).encode()).hexdigest()))
    return names[:n]
