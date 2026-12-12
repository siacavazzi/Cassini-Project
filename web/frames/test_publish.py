#!/usr/bin/env python3
"""
Checks the publisher (web/frames/publish.py, WP3).

  python web/frames/test_publish.py
      the parts that need no picture cache: how a report is kept (whole, trimmed, sidecar) and a marker, the mirror's
      shape and its metadata round trip, the R2 client against a local stand-in for R2's S3 API (signed requests, MD5,
      metadata as x-amz-meta-*), a second store writing nothing, refused and missing URLs, a none asked again before
      it is believed, and the manifest's shape

  CASSINI_PUBLISH_CACHE=CACHE CASSINI_PUBLISH_MIRROR=MIRROR [CASSINI_PUBLISH_SERVER=http://HOST:PORT] \\
    python web/frames/test_publish.py
      on a mirror publish.py --to-dir wrote from CACHE (its state folder MIRROR.state beside it), with the pipeline's
      environment (CASSINI_DATA, ...) and resolve() filled in (WP1): every URL publish.py enumerates is published, a
      marker, or listed missing with a reason; the manifest validates and names every family; 1,000 sampled objects
      have the bytes and the report of the frame server's own answer (a normal frame server on CACHE at
      CASSINI_PUBLISH_SERVER; without it, of resolve()); and a second publish into the mirror writes nothing.
"""
import hashlib
import http.server
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import publish  # noqa: E402
from publish import keys  # noqa: E402

FAILED = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILED.append(what)


class FakeAnswer:
    def __init__(self, kind, path=None, mime=None, headers=None, status=200, body=None, why=None):
        self.kind, self.path, self.mime, self.headers, self.status, self.body = kind, path, mime, headers or {}, status, body
        self.why = why


# ---------- storage ----------
def test_storage():
    route = publish.ROUTE["color"]
    small = {"observation": "ISS_X", "ids": ["N1", "N2", "N3"], "kind": "color", "width": 1024, "height": 1024}
    a = FakeAnswer("file", "/x.webp", "image/webp", {"X-Composite": json.dumps(small)})
    objs = publish.objects_for(a, route, "composite/t1/frames/color.webp~ids=a", lambda _: b"PIC")
    check(len(objs) == 1 and objs[0][3] == {"x-composite": publish.compact(small)} and objs[0][4] == "whole",
          "a small report is kept whole, as compact JSON under the header's lower-case name")
    check(objs[0][2] == "image/webp" and objs[0][1] == b"PIC", "the picture keeps its bytes and content type")

    big = dict(small, notes=["x" * 100] * 40)   # a field the page does not read, past the budget
    objs = publish.objects_for(FakeAnswer("file", "/x", "image/webp", {"X-Composite": json.dumps(big)}), route, "k", lambda _: b"P")
    meta = objs[0][3]
    check(objs[0][4] == "trimmed" and meta.get("x-report-trimmed") == "1" and json.loads(meta["x-composite"]) == small,
          "a report over the budget is trimmed to the fields the page reads (headers.json page_reads)")
    check(publish.meta_size(meta) <= publish.BUDGET, "trimmed metadata fits the budget")

    huge = dict(small, why="y" * 3000)   # a field the page reads, past the budget even trimmed
    objs = publish.objects_for(FakeAnswer("file", "/x", "image/webp", {"X-Composite": json.dumps(huge)}), route, "k", lambda _: b"P")
    check(len(objs) == 2 and objs[0][3] == {"x-report-sidecar": "1"} and objs[1][0] == "k.h.json"
          and json.loads(objs[1][1]) == huge and objs[1][2] == "application/json",
          "a report too big even trimmed goes whole into a sidecar object <key>.h.json")

    view = {"centre": False, "why": "a sky pass"}
    neg = FakeAnswer("negative", status=404, headers={"X-Center": json.dumps(view)}, body=json.dumps(view).encode())
    wide = {"centre": False, "why": "Iapetus’ dark side"}
    objs = publish.objects_for(FakeAnswer("negative", status=404, headers={"X-Center": json.dumps(wide)},
                                          body=json.dumps(wide, ensure_ascii=False).encode()), route, "k", None)
    check(objs[0][3]["x-body"].isascii() and json.loads(objs[0][3]["x-body"]) == wide,
          "a marker's body with a non-ASCII character is kept as ASCII JSON (metadata travels as HTTP headers)")
    objs = publish.objects_for(neg, route, "k", None)
    check(objs == [("k", b"", "application/json", {"x-status": "404", "x-center": publish.compact(view),
                                                    "x-body": json.dumps(view)}, "marker")],
          "Auto center's 404 is an empty marker object with x-status, x-center and x-body (headers.json markers)")

    frame = publish.objects_for(FakeAnswer("file", "/x", "image/webp"), publish.ROUTE["frame"], "k", lambda _: b"F")
    check(frame[0][3] == {}, "a route with no report keeps no metadata")


# ---------- targets ----------
def test_mirror(tmp):
    m = publish.Mirror(os.path.join(tmp, "mirror"))
    key = "composite/tabc/frames/color.webp~center=1&ids=N1500000000_1,N1500000001_1&size=1024"
    custom = {"x-composite": '{"a":1}'}
    led = publish.Ledger(os.path.join(tmp, "state", "ledger.sqlite"))
    first = publish.store(m, led, [(key, b"PIC", "image/webp", custom, "whole")])
    check(first[0][3] is True, "the mirror writes a new object")
    with open(os.path.join(m.root, key + ".meta.json")) as fh:
        meta = json.load(fh)
    check(meta == {"httpMetadata": {"contentType": "image/webp"}, "customMetadata": custom},
          "metadata sits beside the object as <key>.meta.json in the shape of R2's put() options (WP4's loader)")
    check(m.held(key) == (hashlib.md5(b"PIC").hexdigest(), "image/webp", custom), "the mirror reads its object back")
    again = publish.store(m, led, [(key, b"PIC", "image/webp", custom, "whole")])
    check(again[0][3] is False, "the same object again is not written")
    fresh = publish.store(m, None, [(key, b"PIC", "image/webp", custom, "whole")])
    check(fresh[0][3] is False, "without the ledger the target's own md5 and metadata say it is there")
    changed = publish.store(m, led, [(key, b"PIC", "image/webp", {"x-composite": '{"a":2}'}, "whole")])
    check(changed[0][3] is True, "changed metadata is written again")
    try:
        m._path("../outside")
        check(False, "a key cannot leave the mirror")
    except ValueError:
        check(True, "a key cannot leave the mirror")


class FakeS3(http.server.BaseHTTPRequestHandler):
    objects, seen = {}, []
    protocol_version = "HTTP/1.1"   # keeps connections open, as R2 does
    drop_after = None               # the server closes the connection after this many answers on it (a stale keep-alive)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.answers = getattr(self, "answers", 0) + 1
        super().end_headers()
        if FakeS3.drop_after and self.answers >= FakeS3.drop_after:
            self.close_connection = True   # closed without saying so (no Connection: close), as an idle timeout does

    def _empty(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _checks(self, body):
        auth = self.headers.get("Authorization", "")
        FakeS3.seen.append((self.command, self.path, dict(self.headers)))
        ok = auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDTEST/") and "/auto/s3/aws4_request" in auth \
            and "Signature=" in auth and self.headers.get("x-amz-content-sha256") == hashlib.sha256(body).hexdigest()
        if not ok:
            self._empty(403)
        return ok

    def do_PUT(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not self._checks(body):
            return
        import base64
        if self.headers.get("Content-MD5") != base64.b64encode(hashlib.md5(body).digest()).decode():
            self._empty(400)
            return
        meta = {k.lower(): v for k, v in self.headers.items() if k.lower().startswith("x-amz-meta-")}
        FakeS3.objects[urllib.parse.unquote(self.path)] = (body, self.headers.get("Content-Type"), meta)
        self.send_response(200)
        self.send_header("ETag", '"' + hashlib.md5(body).hexdigest() + '"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _get(self, head):
        if not self._checks(b""):
            return
        got = FakeS3.objects.get(urllib.parse.unquote(self.path))
        if got is None:
            self._empty(404)
            return
        body, ctype, meta = got
        self.send_response(200)
        self.send_header("ETag", '"' + hashlib.md5(body).hexdigest() + '"')
        self.send_header("Content-Type", ctype)
        for k, v in meta.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def do_HEAD(self):
        self._get(True)

    def do_GET(self):
        self._get(False)


def test_r2(tmp):
    try:
        publish.R2(env={})
        check(False, "R2 needs its credentials from the environment")
    except SystemExit as e:
        check("R2_ACCOUNT_ID" in str(e) and "R2_BUCKET" in str(e), "R2 needs its credentials from the environment")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeS3)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = {"R2_ACCOUNT_ID": "acct", "R2_ACCESS_KEY_ID": "AKIDTEST", "R2_SECRET_ACCESS_KEY": "s3cr3t-never-sent",
           "R2_BUCKET": "cassini-os", "R2_ENDPOINT": f"http://127.0.0.1:{srv.server_port}"}
    r2 = publish.R2(env=env)
    key = "pass/tabc/frames/movie/N1500000000_1.webp~color=0&size=1024"
    custom = {"x-movie": '{"frame":3,"of":9}', "x-report-trimmed": "1"}
    led = publish.Ledger(os.path.join(tmp, "r2state", "ledger.sqlite"))
    first = publish.store(r2, led, [(key, b"MOVIE", "image/webp", custom, "trimmed")])
    stored = FakeS3.objects.get("/cassini-os/" + key)
    check(first[0][3] and stored == (b"MOVIE", "image/webp", {f"x-amz-meta-{k}": v for k, v in custom.items()}),
          "R2 gets the object with its content type and metadata as x-amz-meta-* (R2's customMetadata), signed, MD5 checked")
    check(r2.held(key) == (hashlib.md5(b"MOVIE").hexdigest(), "image/webp", custom), "a HEAD reads the ETag and metadata back")
    n = len(FakeS3.seen)
    again = publish.store(r2, led, [(key, b"MOVIE", "image/webp", custom, "trimmed")])
    check(not again[0][3] and len(FakeS3.seen) == n, "a second store asks nothing of R2 (the ledger holds it)")
    verify = publish.store(r2, led, [(key, b"MOVIE", "image/webp", custom, "trimmed")], verify=True)
    check(not verify[0][3] and [s[0] for s in FakeS3.seen[n:]] == ["HEAD"], "--verify asks with one HEAD and writes nothing")
    check(all("s3cr3t-never-sent" not in json.dumps(s) for s in FakeS3.seen), "the secret key is never sent")
    r2.SINGLE_PUT_MAX = 4
    try:
        r2.put("big", b"12345", "image/webp", {})
        check(False, "an object past one PUT's limit is refused, never sent as multipart (its ETag would not be its md5)")
    except RuntimeError:
        check("/cassini-os/big" not in FakeS3.objects,
              "an object past one PUT's limit is refused, never sent as multipart (its ETag would not be its md5)")
    check(r2._url_path("a/b~c=1&d=2,3") == "/cassini-os/a/b~c%3D1%26d%3D2%2C3", "keys are escaped in the S3 path")

    # the upload's speed: one kept-alive connection, no HEAD on a fresh bucket, puts from threads
    r2 = publish.R2(env=env)
    led = publish.Ledger(os.path.join(tmp, "r2fast", "ledger.sqlite"))
    n = len(FakeS3.seen)
    objs = [(f"frame/t1/frames/N15000000{i:02d}_1.webp~size=512", b"P%d" % i, "image/webp", {}, "whole") for i in range(20)]
    for o in objs[:10]:
        publish.store(r2, led, [o])
    check(r2.connections == 1 and [x[0] for x in FakeS3.seen[n:]] == ["HEAD", "PUT"] * 10,
          "one thread's requests share one kept-alive connection (no TLS handshake per object)")
    n = len(FakeS3.seen)
    for o in objs[10:]:
        publish.store(r2, led, [o], fresh=True)
    check([x[0] for x in FakeS3.seen[n:]] == ["PUT"] * 10 and all(FakeS3.objects.get("/cassini-os/" + o[0]) for o in objs),
          "--fresh puts what the ledger lacks without asking R2 first (no HEAD)")
    again = [publish.store(r2, led, [o], fresh=True)[0][3] for o in objs]
    check(not any(again), "--fresh still skips what the ledger holds")
    FakeS3.drop_after = 2
    try:
        r2b = publish.R2(env=env)
        for i in range(5):
            r2b.put(f"stale/{i}", b"S%d" % i, "image/webp", {})
        check(all(FakeS3.objects.get(f"/cassini-os/stale/{i}") for i in range(5)) and r2b.connections >= 3,
              "a kept-alive connection the server closed is replaced at once and the put goes through")
    finally:
        FakeS3.drop_after = None
    up = publish.Uploader(4)
    led2 = publish.Ledger(os.path.join(tmp, "r2up", "ledger.sqlite"))
    many = [(f"processed/t1/frames/processed/N15000001{i:02d}_1.webp~center=1&size=512", b"Q%d" % i, "image/webp",
             {"x-composite": '{"i":%d}' % i}, "whole") for i in range(40)]
    rows = publish.store(r2, led2, many, fresh=True, uploader=up)
    up.drain()
    check(all(r[3] for r in rows) and all(FakeS3.objects.get("/cassini-os/" + o[0]) for o in many)
          and all(led2.matches(k, publish.md5_hex(d), c, m) for k, d, c, m, _ in many) and r2.connections <= 1 + 4,
          "puts from the upload threads all land, each noted in the ledger, one connection per thread")

    class Broken:
        def held(self, key):
            return None

        def put(self, key, data, ctype, custom):
            if key.endswith("bad"):
                raise RuntimeError("R2 PUT bad: 500")
    up = publish.Uploader(2)
    led3 = publish.Ledger(os.path.join(tmp, "r2bad", "ledger.sqlite"))
    publish.store(Broken(), led3, [("ok", b"1", "image/webp", {}, "whole"), ("bad", b"2", "image/webp", {}, "whole")],
                  fresh=True, uploader=up)
    try:
        up.drain()
        check(False, "a put that fails in an upload thread fails the batch")
    except RuntimeError:
        check(not led3.matches("bad", publish.md5_hex(b"2"), "image/webp", {}),
              "a put that fails in an upload thread fails the batch and is not noted in the ledger")
    srv.shutdown()


def test_one():
    tags = {f: "t000000000000" for f in publish.FAMILIES}
    refused = publish.one({"family": "pass", "year": 2004, "urls": ["/frames/movie/N1500000000_1.webp?trail=3"]},
                          tags=tags, cache="/nowhere", resolve_fn=lambda *a: 1 / 0, target=None, ledger=None)
    check(refused[0]["outcome"] == "refused" and "trail" in refused[0]["reason"],
          "a URL the policy refuses is never resolved or published")
    from resolve import NONE
    missing = publish.one({"family": "frame", "year": 2004, "urls": ["/frames/N1500000000_1.webp?size=1024"]},
                          tags=tags, cache="/nowhere", resolve_fn=lambda *a: NONE, target=None, ledger=None)
    check(missing[0]["outcome"] == "missing" and missing[0]["key"] == "frame/t000000000000/frames/N1500000000_1.webp~size=1024"
          and missing[0]["reason"], "a URL the cache cannot answer is listed missing, with its key and a reason")
    led = publish.Ledger(os.path.join(tempfile.mkdtemp(), "ledger.sqlite"))
    led.note("frame/t000000000000/frames/N1500000000_1.webp~size=1024", "m", "image/webp", {})
    kept = publish.one({"family": "frame", "year": 2004, "urls": ["/frames/N1500000000_1.webp?size=1024"]},
                       tags=tags, cache="/nowhere", resolve_fn=lambda *a: NONE, target=None, ledger=led)
    check(kept[0]["outcome"] == "held" and "earlier" in kept[0]["reason"],
          "--add from a cache that lacks a picture an earlier publish put in the target: held, not missing")
    view = {"centre": False, "why": "sky"}
    asked = []

    def fake(path, q, cache):
        asked.append((path, q))
        if q.get("center") == ["1"]:
            return FakeAnswer("negative", status=404, headers={"X-Center": json.dumps(view)}, body=json.dumps(view).encode())
        return FakeAnswer("file", "/p", "image/webp", {"X-Composite": "{}"})
    recs = publish.one({"family": "processed", "year": 2004,
                        "urls": ["/frames/processed/N1500000000_1.webp?size=512&center=1"],
                        "as_is": ["/frames/processed/N1500000000_1.webp?size=512"]},
                       tags=tags, cache="/c", resolve_fn=fake, target=None, ledger=None, dry=True,
                       read_fn=lambda a: b"P")
    check([r["outcome"] for r in recs] == ["marker", "published"] and recs[1]["key"].endswith("N1500000000_1.webp"),
          "Auto center's 404 is published as a marker and the picture as it is follows it")
    recs = publish.one({"family": "processed", "year": 2004,
                        "urls": ["/frames/processed/N1500000000_1.webp?size=512&center=1"],
                        "as_is": ["/frames/processed/N1500000000_1.webp?size=512"]},
                       tags=tags, cache="/c", resolve_fn=lambda *a: FakeAnswer("file", "/p", "image/webp", {}),
                       target=None, ledger=None, dry=True, read_fn=lambda a: b"P")
    check(len(recs) == 1, "a centred picture is published without its as-is copy")

    calls, slow = [], publish.SLOW
    publish.SLOW = -1   # every resolve counts as slow

    def nothing(path, q, cache):
        calls.append(path)
        return NONE
    gave_up = {}
    for n in (1, 2, 3):
        recs = publish.one({"family": "pass", "year": 2009, "pass": "P",
                            "urls": [f"/frames/mosaic/N150000000{n}_1.webp?size=1024"]},
                           tags=tags, cache="/c", resolve_fn=nothing, target=None, ledger=None, dry=True, gave_up=gave_up)
    publish.SLOW = slow
    busy = publish.one({"family": "pass", "year": 2009, "pass": "Q", "urls": ["/frames/mosaic/N1500000001_1.webp?size=512"]},
                       tags=tags, cache="/c", resolve_fn=lambda *a: FakeAnswer("busy", status=503), target=None,
                       ledger=None, dry=True, gave_up={})
    s = publish.summary(busy)
    check(busy[0]["outcome"] == "busy" and len(s["busy"]) == 1 and not s["missing"],
          "a busy answer (resolve()'s work budget ran out) is never counted missing: it is kept to be asked again, "
          "and listed busy if it stays so")
    check(len(calls) == 1 and recs[0]["outcome"] == "missing" and "earlier frame" in recs[0]["reason"],
          "a route resolve() gives up on slowly is not asked again for the rest of the pass, and is listed missing")


def test_known(tmp):
    """A URL an earlier run put in the target is recorded from the ledger, without a lookup, while its cache file is
    as it was (Ledger.answer, settle): the same records, nothing resolved or read; a file made again is looked up."""
    cache = os.path.join(tmp, "kcache")
    os.makedirs(os.path.join(cache, "sub"))
    files = {"a.webp": b"AAAA", "sub/b.webp": b"BBBBBB", "c.webp": b"CC"}
    for rel, data in files.items():
        with open(os.path.join(cache, rel), "wb") as fh:
            fh.write(data)
    tags = {f: "t000000000000" for f in publish.FAMILIES}
    view = {"centre": False, "why": "sky"}
    huge = {"observation": "ISS_X", "why": "y" * 3000}   # (a report that needs a sidecar object: two objects for one URL)
    asked = []

    def fake(path, q, c):
        asked.append(path + "?" + urllib.parse.urlencode(sorted((k, v[0]) for k, v in q.items())))
        if "color.webp" in path:
            if not os.path.isfile(os.path.join(c, "c.webp")):
                return FakeAnswer("none")   # (as resolve(): a picture that is not in the cache)
            return FakeAnswer("file", os.path.join(c, "c.webp"), "image/webp", {"X-Composite": json.dumps(huge)})
        if ".png" in path:   # (the archive's own PNG, a member of a zip: no plain file of the cache)
            return FakeAnswer("file", "/archive.zip!/N1500000000_1.png", "image/png")
        if q.get("center") == ["1"]:
            return FakeAnswer("negative", status=404, headers={"X-Center": json.dumps(view)}, body=json.dumps(view).encode())
        return FakeAnswer("file", os.path.join(c, "a.webp" if "processed" not in path else "sub/b.webp"), "image/webp",
                          {"X-Composite": "{}"} if "processed" in path else {})

    def read(a):
        if "!" in a.path:
            return b"ARCHIVE"
        with open(a.path, "rb") as fh:
            return fh.read()
    work = [{"family": "frame", "year": 2004, "urls": ["/frames/N1500000000_1.webp?size=1024"]},
            {"family": "archive", "year": 2004, "urls": ["/frames/N1500000000_1.png"]},
            {"family": "processed", "year": 2004, "urls": ["/frames/processed/N1500000000_1.webp?size=512&center=1"],
             "as_is": ["/frames/processed/N1500000000_1.webp?size=512"]},
            {"family": "composite", "year": 2004, "urls": ["/frames/color.webp?ids=N1500000000_1,N1500000001_1&size=512"]}]
    mirror = publish.Mirror(os.path.join(tmp, "kmirror"))
    led = publish.Ledger(os.path.join(tmp, "kstate", "ledger.sqlite"))

    def run(c=cache, settle=True, check=0, code="c1", **k):
        del asked[:]
        recs = [r for u in work for r in publish.one(u, tags=tags, cache=c, resolve_fn=fake, target=mirror, ledger=led,
                                                     read_fn=read, check=check, code=code, **k)]
        return publish.settle(recs, led, code) if settle else recs
    fields = ("url", "key", "family", "year", "route", "bytes", "objects", "role", "meta")
    same = lambda a, b: [{k: r.get(k) for k in fields} for r in a] == [{k: r.get(k) for k in fields} for r in b]

    first = run(settle=False)
    check([r["outcome"] for r in first] == ["published", "published", "marker", "published", "published"] and len(asked) == 5,
          "a first run resolves every URL and publishes it (a marker, and the picture as it is after it)")
    check(all("_keep" in r for r in first), "a record that went through the target carries what settle() needs")
    again = run()
    check(len(asked) == 5 and [r["outcome"] for r in again] == ["held", "held", "marker", "held", "held"],
          "a run stopped before its batch was settled recorded nothing: the next one resolves every URL again")
    check(not any("_keep" in r for r in again), "settle() takes its working field off the records")
    known = run()
    check(asked == [] and all(r.get("known") for r in known), "once settled, no URL is looked up again: the ledger answers")
    check([r["outcome"] for r in known] == ["held", "held", "marker", "held", "held"] and same(known, again),
          "a known URL's record is the one a lookup gives: key, bytes, objects (a sidecar's two), role, metadata size; "
          "the marker still brings the picture as it is after it")
    sa, sk = publish.summary(again), publish.summary(known)
    check(all(sa[k] == sk[k] for k in ("total", "families", "by_year", "outcomes", "storage", "metadata")),
          "the run's summary (the manifest's counts) is the same with and without the lookups")

    with open(os.path.join(cache, "a.webp"), "wb") as fh:
        fh.write(b"A-made-again")
    changed = run()
    check(len(asked) == 1 and "N1500000000_1.webp" in asked[0] and changed[0]["outcome"] == "published"
          and changed[0]["bytes"] == 12 and not changed[0].get("known") and all(r.get("known") for r in changed[1:]),
          "a cache file made again (another size) is looked up, read and published again; the others stay known")
    with open(os.path.join(mirror.root, changed[0]["key"]), "rb") as fh:
        check(fh.read() == b"A-made-again", "and the target holds its new bytes")
    check(run() and asked == [], "then it is known again")
    st = os.stat(os.path.join(cache, "sub", "b.webp"))
    os.utime(os.path.join(cache, "sub", "b.webp"), ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
    touched = run()
    check(len(asked) == 1 and "processed" in asked[0] and touched[3]["outcome"] == "held" and not touched[3].get("known"),
          "a file with another modification time is looked up again too (held: its bytes are the same)")
    with open(os.path.join(cache, "sub", "b.json"), "w") as fh:
        fh.write("{}")
    check(run() and len(asked) == 1 and "processed" in asked[0],
          "and so is one whose report (the .json beside it, which its X-* header is read from) appeared or changed")
    check(run() and asked == [], "then it is known again, report and all")
    os.remove(os.path.join(cache, "c.webp"))
    gone = run()
    check(len(asked) == 1 and "color.webp" in asked[0] and gone[4]["outcome"] == "held" and not gone[4].get("known")
          and "earlier publish" in gone[4]["reason"],
          "a file that is gone is looked up again (none: held from the earlier publish, as an --add from a cache "
          "without it)")
    check("_again" not in gone[4], "and its none is believed: the file an earlier run read it from is not in this cache")
    with open(os.path.join(cache, "c.webp"), "wb") as fh:
        fh.write(files["c.webp"])
    check(run() and len(asked) == 1 and run() and asked == [], "and when it is back (made again) it is looked up once more")

    clone = os.path.join(tmp, "kclone")
    shutil.copytree(cache, clone)   # (copy2: the modification times come along, as with cp -c -R or cp -a)
    moved = run(c=clone)
    check(asked == [] and all(r.get("known") for r in moved),
          "the same cache at another path (publish-unit.sh's clone) is known: the file is recorded relative to the cache")
    check(len(run(verify=True)) == 5 and len(asked) == 5, "--verify looks every URL up (and asks the target)")
    check(len(run(known=False)) == 5 and len(asked) == 5, "--resolve-all looks every URL up")
    dry = run(dry=True)
    check(len(asked) == 5 and not any("_keep" in r or r.get("known") for r in dry), "a dry run looks every URL up and records nothing")
    check(led.answer("no/such/key", cache, "c1") is None, "a key the ledger has no answer for is not known")

    # the code: an answer is believed under the code it was resolved under only (a merge can send a URL to another cache
    # file with no version change, the old file left as it was)
    under = run()
    check(asked == [] and all(r.get("known") for r in under) and led.other_code("c1")[0] == 0,
          "(known under the code it was recorded under)")
    other = run(code="c2")
    check(len(asked) == 5 and not any(r.get("known") for r in other) and same(other, under)
          and [r["outcome"] for r in other] == ["held", "held", "marker", "held", "held"],
          "under other code (another commit) every URL is looked up again: the same records, nothing taken on trust")
    check(run(code="c2") and asked == [], "once: under that code they are known again from then on")
    check(led.other_code("c1")[0] == 5 and led.other_code("c1")[1] == "c2" and led.other_code("c2")[0] == 0,
          "the ledger says how many of its answers are another code's")
    check(len(run()) == 5 and len(asked) == 5 and run() and asked == [], "and back under the first code they are looked up once more")
    nocode = run(code=None, settle=False)
    check(len(asked) == 5 and not any(r.get("known") for r in nocode), "with no code (git cannot say) no URL is known")
    del asked[:]
    recs = [r for u in work for r in publish.one(u, tags=tags, cache=cache, resolve_fn=fake, target=mirror, ledger=led,
                                                 read_fn=read, check=0)]
    publish.settle(recs, led)
    check(len(asked) == 5 and led.other_code("c1")[0] == 0, "and nothing is recorded without one")
    check(run() and asked == [], "(the first code's answers are still there)")

    # the check: one known URL in CHECK is looked up all the same
    now = run()
    every = run(check=1)
    check(len(asked) == 5 and all(r.get("checked") and not r.get("known") for r in every)
          and not any(r.get("drift") for r in every) and same(every, now),
          "a known URL picked as a check is looked up; its answer is the ledger's: no drift")
    picks = [k for k in ("composite/t/a%d" % n for n in range(2000)) if publish._picked(k, 100)]
    check(5 <= len(picks) <= 45 and not publish._picked("composite/t/a1", 0), "about one key in CHECK is picked; none with 0")
    view["why"] = "another reason"   # (the cache decides otherwise under the same key: the marker's body changes)
    check(run() and asked == [], "a decision that changed under the same versions goes unseen by the ledger alone")
    drifted = run(check=1)
    check([bool(r.get("drift")) for r in drifted] == [False, False, True, False, False] and drifted[2]["outcome"] == "marker",
          "the check sees it: the URL's record says drift, and why (main() then looks every URL up again)")
    check(run(check=1) and not any(r.get("drift") for r in run(check=1)), "once published again it is no drift")

    def none(path, q, c):
        asked.append(path)
        return FakeAnswer("none")
    lost = [r for u in work[:1] for r in publish.one(u, tags=tags, cache=cache, resolve_fn=none, target=mirror, ledger=led,
                                                      read_fn=read, check=1, code="c1")]
    check(lost[0]["outcome"] == "held" and "drift" in lost[0],
          "a known picture the cache no longer answers for is a drift too (the target keeps it: held)")
    check(lost[0].get("_again") is True and led.answer(lost[0]["key"], cache, "c1") is not None,
          "and one to ask again before the drift is believed (ask_again): its file is in the cache, its record stays")
    expected = lambda path, q, c: FakeAnswer("none", why="no tile placed")
    exp = publish.settle([r for u in work[:1] for r in publish.one(u, tags=tags, cache=cache, resolve_fn=expected,
                                                                    target=mirror, ledger=led, read_fn=read, check=1,
                                                                    code="c1")], led, "c1")
    check(exp[0]["outcome"] == "expected" and "drift" in exp[0] and "_gone" not in exp[0]
          and led.answer(exp[0]["key"], cache, "c1") is None,
          "one the server itself now answers 404 for is forgotten: it is looked up, not known, from then on")
    check(exp[0].get("_again") is True, "and asked again too: an earlier publish found a picture there")
    after = publish.one(work[0], tags=tags, cache=cache, resolve_fn=expected, target=mirror, ledger=led, read_fn=read,
                        check=1, code="c1")
    check(after[0]["outcome"] == "expected" and "drift" not in after[0] and after[0].get("_again") is True,
          "also once its record is forgotten, while the target holds its key")
    new = {"family": "frame", "year": 2004, "urls": ["/frames/N1500000009_1.webp?size=1024"]}
    fresh = publish.one(new, tags=tags, cache=cache, resolve_fn=expected, target=mirror, ledger=led, read_fn=read,
                        check=1, code="c1")
    check(fresh[0]["outcome"] == "expected" and "_again" not in fresh[0],
          "the server's own 404 for a URL the target never held is believed as it is")
    quick = publish.one(new, tags=tags, cache=cache, resolve_fn=none, target=mirror, ledger=led, read_fn=read, check=1,
                        code="c1", gave_up={})
    check(quick[0]["outcome"] == "missing" and quick[0].get("_again") is True and quick[0]["reason"] == "not in the cache (resolve: none)",
          "a quick none for a URL the target does not hold is listed missing, and asked again")
    quick_was, publish.QUICK = publish.QUICK, -1
    try:
        slow = publish.one(new, tags=tags, cache=cache, resolve_fn=none, target=mirror, ledger=led, read_fn=read, check=1,
                           code="c1", gave_up={})
        lost_slowly = publish.one(work[1], tags=tags, cache=cache, resolve_fn=none, target=mirror, ledger=led,
                                  read_fn=read, check=1, code="c1")
    finally:
        publish.QUICK = quick_was
    check(slow[0]["outcome"] == "missing" and "_again" not in slow[0],
          "a none that did not come at once (work the cache does not keep) is not asked again")
    check(lost_slowly[0]["outcome"] == "held" and "drift" in lost_slowly[0] and "_again" not in lost_slowly[0],
          "nor is a known URL's: that drift stands")
    publish._W["budget"] = 30
    try:
        late = publish.one(new, tags=tags, cache=cache, resolve_fn=none, target=mirror, ledger=led, read_fn=read, check=1,
                           code="c1", gave_up={})
    finally:
        del publish._W["budget"]
    check(late[0]["outcome"] == "missing" and "_again" not in late[0],
          "nor one that came in a busy round's larger budget: it is what the work came to")
    gu = {publish.keys.canonical("GET", work[3]["urls"][0], tags)["route"]: "not asked: slow"}
    kept = [r for r in publish.one(work[3], tags=tags, cache=cache, resolve_fn=fake, target=mirror, ledger=led,
                                   read_fn=read, check=1, gave_up=gu, code="c1")]
    check(kept[0].get("known") and not kept[0].get("drift"),
          "a known URL of a route the pass gave up on stays known: it is not checked, and not counted missing")


def test_code_stamp(tmp):
    """code_stamp(): the commit, with a digest of uncommitted changes to tracked files; None outside a checkout."""
    import subprocess
    repo = os.path.join(tmp, "coderepo")
    os.makedirs(repo)
    git = lambda *a: subprocess.check_output(("git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                              "-c", "commit.gpgsign=false") + a, text=True, stderr=subprocess.DEVNULL).strip()
    was = publish.REPO
    try:
        publish.REPO = repo
        check(publish.code_stamp() is None, "no code outside a git checkout (then no URL is known)")
        git("init", "-q")
        with open(os.path.join(repo, "route.py"), "w") as fh:
            fh.write("a = 1\n")
        git("add", "route.py")
        git("commit", "-q", "-m", "one")
        one = publish.code_stamp()
        check(one == git("rev-parse", "HEAD") and publish.code_stamp() == one, "a clean checkout's code is its commit")
        with open(os.path.join(repo, "route.py"), "w") as fh:
            fh.write("a = 2\n")
        dirty = publish.code_stamp()
        check(dirty.startswith(one + "+") and publish.code_stamp() == dirty,
              "uncommitted changes to tracked files make it other code, the same while they stay as they are")
        with open(os.path.join(repo, "route.py"), "w") as fh:
            fh.write("a = 3\n")
        check(publish.code_stamp() not in (one, dirty), "and other code again when they change")
        git("commit", "-q", "-a", "-m", "two")
        two = publish.code_stamp()
        check(two == git("rev-parse", "HEAD") and two != one, "a new commit is other code")
    finally:
        publish.REPO = was


FAKE_RESOLVER = """
import os
from resolve import Answer, NONE
BUDGET = float(os.environ.get("CASSINI_RESOLVE_BUDGET", "5"))
def prepare():
    pass
def resolve(path, query, cache):
    if "N1500000001" in path:          # slow: answers only with a work budget of 30 s or more
        return Answer("file", 200, os.path.join(cache, "slow.webp"), "image/webp") if BUDGET >= 30 else Answer("busy", 503)
    if "N1500000003" in path:          # busy, then none once the budget lets it finish (a fit that ends at a refused write)
        return NONE if BUDGET >= 30 else Answer("busy", 503)
    if "N1500000002" in path:          # never within any budget
        return Answer("busy", 503)
    return Answer("file", 200, os.path.join(cache, "fast.webp"), "image/webp")
def read(answer):
    with open(answer.path, "rb") as fh:
        return fh.read()
"""


def test_busy_retry(tmp):
    """run_units then the busy rounds, as main() runs them, with a stand-in resolver in the worker processes."""
    import argparse
    import resolve
    if "busy" not in resolve.KINDS:
        check(True, "busy retry: skipped (this resolve.py has no busy answer yet)")
        return
    fake = os.path.join(tmp, "fakeres")
    os.makedirs(fake)
    with open(os.path.join(fake, "fake_resolver.py"), "w") as fh:
        fh.write(FAKE_RESOLVER)
    cache = os.path.join(tmp, "fcache")
    os.makedirs(cache)
    for name in ("fast", "slow"):
        with open(os.path.join(cache, name + ".webp"), "wb") as fh:
            fh.write(name.encode())
    old = {k: os.environ.get(k) for k in ("CASSINI_PUBLISH_RESOLVER", "PYTHONPATH", "CASSINI_RESOLVE_BUDGET",
                                          "CASSINI_PUBLISH_CHECK")}
    os.environ["CASSINI_PUBLISH_RESOLVER"] = "fake_resolver"
    os.environ["CASSINI_PUBLISH_CHECK"] = "0"   # (no known URL picked as a check: the second run below is exact)
    check_was, publish.CHECK = publish.CHECK, 0
    os.environ["PYTHONPATH"] = os.pathsep.join([fake, HERE] + ([old["PYTHONPATH"]] if old["PYTHONPATH"] else []))
    os.environ.pop("CASSINI_RESOLVE_BUDGET", None)
    sys.path.insert(0, fake)   # (spawned workers start with the parent's sys.path)
    try:
        tags = {f: "t000000000000" for f in publish.FAMILIES}
        work = [{"family": "frame", "year": 2009, "urls": [f"/frames/N150000000{n}_1.webp?size=1024"]} for n in (0, 1, 2, 3)]
        args = argparse.Namespace(jobs=2, verify=False, dry_run=False, code="c1")
        spec = "dir:" + os.path.join(tmp, "busy-mirror")
        state = os.path.join(tmp, "busy-state")
        os.makedirs(state)
        recs = publish.run_units(work, args, cache, spec, state, tags, "p")
        first = sorted(r["outcome"] for r in recs)
        recs = publish.retry_busy(work, recs, args, cache, spec, state, tags, "p", log=lambda m: None)
        out = {r["url"].split("/")[2][:11]: r["outcome"] for r in recs}
        check(first == ["busy", "busy", "busy", "published"]
              and out == {"N1500000000": "published", "N1500000001": "published", "N1500000002": "busy",
                          "N1500000003": "missing"},
              "a URL answered busy is asked again with a larger work budget: published when it resolves, counted none "
              "(missing) when it then answers none, and reported busy when it stays busy")
        mirror = publish.Mirror(spec[4:])
        keys_held = [r["key"] for r in recs if mirror.held(r["key"])]
        check(sorted(k.split("/")[-1][:11] for k in keys_held) == ["N1500000000", "N1500000001"],
              "nothing is uploaded for a URL that ends busy or none (no fallback in its place)")
        short = lambda rs: {r["url"].split("/")[2][:11]: (r["outcome"], bool(r.get("known"))) for r in rs}
        again = short(publish.run_units(work, args, cache, spec, state, tags, "p"))
        check(again == {"N1500000000": ("held", True), "N1500000001": ("held", True), "N1500000002": ("busy", False),
                        "N1500000003": ("busy", False)},
              "a second run takes the URLs the first one published from the ledger its worker processes settled: the "
              "slow one is not asked (it would answer busy), the ones that were not published are")
        args.resolve_all = True
        every = short(publish.run_units(work, args, cache, spec, state, tags, "p"))
        check(every["N1500000000"] == ("held", False) and every["N1500000001"] == ("busy", False),
              "--resolve-all asks every URL again in the worker processes")
        fresh = argparse.Namespace(jobs=2, verify=False, dry_run=False, code="c1")
        os.makedirs(state + "-2")
        recs, checked, drift, asked = publish.lookups(work, fresh, cache, "dir:" + os.path.join(tmp, "busy-mirror-2"),
                                                      state + "-2", tags, "p", log=lambda m: None)
        check({r["url"].split("/")[2][:11]: r["outcome"] for r in recs} == out and asked == {"urls": 0, "changed": []}
              and not any("_again" in r for r in recs),
              "through lookups() the same: a none a busy round's larger budget came to is not asked again")
    finally:
        publish.CHECK = check_was
        sys.path.remove(fake)
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_retry_as_is():
    """retry_busy on a unit whose busy URL turns negative: its as-is pictures recorded in the first round are not asked
    again (they would be recorded twice and counted twice in the manifest), and the ones not yet recorded are."""
    import argparse
    busy, held, fresh = ("/frames/mosaic/X/0.webp?size=1024", "/frames/processed/N1500000000_1.webp?size=512",
                         "/frames/processed/N1500000001_1.webp?size=512")
    work = [{"family": "mosaic", "year": 2009, "urls": [busy], "as_is": [held, fresh]}]
    recs = [{"url": busy, "outcome": "busy", "year": 2009}, {"url": held, "outcome": "published", "year": 2009}]
    asked = []

    def run_units(again, *a, **k):
        asked.append([dict(u) for u in again])
        return [{"url": x, "outcome": "missing" if x == busy else "published", "year": 2009}
                for u in again for x in u["urls"] + (u.get("as_is") or [])]

    real, publish.run_units = publish.run_units, run_units
    try:
        out = publish.retry_busy(work, recs, argparse.Namespace(jobs=1), "c", "dir:m", "s", {}, "p", log=lambda m: None)
    finally:
        publish.run_units = real
    urls = sorted(r["url"] for r in out)
    check(len(asked) == 1 and asked[0][0]["urls"] == [busy] and asked[0][0]["as_is"] == [fresh],
          "a retried unit asks its busy URL again and only the as-is pictures not yet recorded")
    check(urls == sorted([busy, held, fresh]) and len(out) == 3,
          "each URL is recorded once after the retry (an as-is picture already published is not counted twice)")


BLIP_RESOLVER = """
import os
from resolve import Answer, NONE
WHY = [None]
def prepare():
    pass
def none_why():
    return WHY[0]
def resolve(path, query, cache):
    name = path.split("/")[2][:11]
    WHY[0] = None
    with open(os.path.join(cache, "asked.log"), "a") as fh:
        fh.write(name + "\\n")
    if os.path.exists(os.path.join(cache, "blip", name)):    # not there the first time it is looked for, there after
        try:
            os.close(os.open(os.path.join(cache, "blipped", name), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            WHY[0] = "no file " + name + ".webp"
            return NONE
        except FileExistsError:
            pass
    if os.path.exists(os.path.join(cache, "gone", name)):    # the cache answers none for it every time
        return NONE
    other = os.path.join(cache, "other", name + ".webp")     # the cache answers another picture for it every time
    return Answer("file", 200, other if os.path.exists(other) else os.path.join(cache, name + ".webp"), "image/webp")
def read(answer):
    with open(answer.path, "rb") as fh:
        return fh.read()
"""


def test_ask_again(tmp):
    """lookups(), as main() runs it, with a stand-in resolver in the worker processes: a picture that reads as none
    once (12-02: six pictures of a pass, while their cache was merged into) is asked again and published; as a check
    it no longer sends the run to look every URL up; a none that stays, and a check that answers another picture,
    still do."""
    import argparse
    import collections
    fake = os.path.join(tmp, "blipres")
    os.makedirs(fake)
    with open(os.path.join(fake, "blip_resolver.py"), "w") as fh:
        fh.write(BLIP_RESOLVER)
    cache = os.path.join(tmp, "bcache")
    names = [f"N150000000{n}" for n in range(5)]
    os.makedirs(cache)
    for name in names[:4]:   # (the fifth is never in the cache)
        with open(os.path.join(cache, name + ".webp"), "wb") as fh:
            fh.write(name.encode())
    old = {k: os.environ.get(k) for k in ("CASSINI_PUBLISH_RESOLVER", "PYTHONPATH", "CASSINI_PUBLISH_CHECK")}
    check_was = publish.CHECK
    os.environ["CASSINI_PUBLISH_RESOLVER"] = "blip_resolver"
    os.environ["PYTHONPATH"] = os.pathsep.join([fake, HERE] + ([old["PYTHONPATH"]] if old["PYTHONPATH"] else []))
    sys.path.insert(0, fake)   # (spawned workers start with the parent's sys.path)
    tags = {f: "t000000000000" for f in publish.FAMILIES}
    work = [{"family": "frame", "year": 2009, "urls": [f"/frames/{name}_1.webp?size=1024"]} for name in names]
    spec = "dir:" + os.path.join(tmp, "blip-mirror")
    state = os.path.join(tmp, "blip-state")
    os.makedirs(state)
    mirror = publish.Mirror(spec[4:])

    def run(every, blip=(), gone=("N1500000004",), other=(), lookups=True):
        """One run. every: each known URL is looked up as a check (CHECK 1), else none is (0). Returns ({name: record},
        checked, drift, asked, {name: times it was looked up}, what the run said, its args)."""
        for folder, which in (("blip", blip), ("blipped", ()), ("gone", gone), ("other", other)):
            shutil.rmtree(os.path.join(cache, folder), ignore_errors=True)
            os.makedirs(os.path.join(cache, folder))
            for name in which:
                with open(os.path.join(cache, folder, name + (".webp" if folder == "other" else "")), "wb") as fh:
                    fh.write(b"another " + name.encode())
        if os.path.exists(os.path.join(cache, "asked.log")):
            os.remove(os.path.join(cache, "asked.log"))
        publish.CHECK = 1 if every else 0   # (fork: the workers take the parent's; spawn: the environment's)
        os.environ["CASSINI_PUBLISH_CHECK"] = str(publish.CHECK)
        args = argparse.Namespace(jobs=2, verify=False, dry_run=False, code="c1")
        said = []
        if lookups:
            recs, checked, drift, asked = publish.lookups(work, args, cache, spec, state, tags, "p", log=said.append)
        else:   # (what main() did before ask_again: the units, then the busy ones)
            recs = publish.retry_busy(work, publish.run_units(work, args, cache, spec, state, tags, "p"), args, cache,
                                      spec, state, tags, "p", log=said.append)
            checked, drift, asked = None, [r for r in recs if r.get("drift")], None
        with open(os.path.join(cache, "asked.log")) as fh:
            times = collections.Counter(fh.read().split())
        return {r["url"].split("/")[2][:11]: r for r in recs}, checked, drift, asked, dict(times), said, args

    try:
        # a first publish: one new picture is not there the first time it is looked for
        out, checked, drift, asked, times, said, args = run(False, blip=("N1500000001",))
        check([out[n]["outcome"] for n in names] == ["published"] * 4 + ["missing"] and len(out) == 5,
              "a new picture the cache answers none for once is asked again and published; one that is not there stays missing")
        with open(os.path.join(mirror.root, out["N1500000001"]["key"]), "rb") as fh:
            check(fh.read() == b"N1500000001", "the target holds its bytes")
        check(times == {"N1500000000": 1, "N1500000001": 2, "N1500000002": 1, "N1500000003": 1, "N1500000004": 2},
              "only the nones are looked up a second time")
        check(asked["urls"] == 2 and [(c["url"].split("/")[2][:11], c["first"], c["then"]) for c in asked["changed"]]
              == [("N1500000001", "missing: not in the cache (resolve: none)", "published")]
              and any("answered otherwise the second time" in m and "--resolve-all" in m for m in said),
              "the run says which URL answered otherwise the second time, and what to do to be sure of the rest")
        check(asked["changed"][0].get("cause") == "no file N1500000001.webp"
              and any("(no file N1500000001.webp)" in m for m in said) and "cause" not in out["N1500000004"],
              "with what the resolver said of the first none (resolve.none_why), where it says")
        check(drift == [] and not any("_again" in r for r in out.values()) and not getattr(args, "resolve_all", False),
              "no drift, no look-up of every URL, and the working field is off the records")
        quiet = run(False)
        check(quiet[3] == {"urls": 1, "changed": []} and quiet[4]["N1500000004"] == 2 and len(quiet[4]) == 1
              and not any("otherwise" in m for m in quiet[5]),
              "a run where nothing changes asks only its none again, and says nothing more")

        # known pictures looked up as a check: two read as none once
        was = run(True, blip=("N1500000001", "N1500000002"), lookups=False)
        check(sorted(r["url"].split("/")[2][:11] for r in was[2]) == ["N1500000001", "N1500000002"]
              and all("recorded 11, now 0" in r["drift"] for r in was[2]),
              "(before: a check that reads as none once is a drift, and main() looked every URL up again)")
        out, checked, drift, asked, times, said, args = run(True, blip=("N1500000001", "N1500000002"))
        check(drift == [] and checked == 4 and not getattr(args, "resolve_all", False),
              "asked again, it answers as the ledger recorded: no drift")
        check(times == {"N1500000000": 1, "N1500000001": 2, "N1500000002": 2, "N1500000003": 1, "N1500000004": 2},
              "and every URL is not looked up again: the other known URLs were looked up once")
        check([out[n]["outcome"] for n in names] == ["held"] * 4 + ["missing"]
              and [out[n]["bytes"] for n in names[:4]] == [11] * 4 and not any(out[n].get("reason") for n in names[:4]),
              "the records are the ones a quiet run gives")
        check(asked["urls"] == 3 and sorted((c["url"].split("/")[2][:11], c["first"], c["then"]) for c in asked["changed"])
              == [("N1500000001", "held: kept from an earlier publish", "held"),
                  ("N1500000002", "held: kept from an earlier publish", "held")],
              "and the run still says which answered otherwise the second time")

        # a none that stays: the drift stands
        out, checked, drift, asked, times, said, args = run(True, gone=("N1500000001", "N1500000004"))
        check([d["url"].split("/")[2][:11] for d in drift] == ["N1500000001"] and args.resolve_all is True
              and any("Looking every URL up again" in m for m in said),
              "a known picture the cache answers none for both times is a drift: every URL is looked up again")
        check(times == {"N1500000000": 2, "N1500000001": 4, "N1500000002": 2, "N1500000003": 2, "N1500000004": 4}
              and out["N1500000001"]["outcome"] == "held" and out["N1500000001"]["reason"] == publish.KEPT
              and asked == {"urls": 4, "changed": []},
              "(each none asked twice in each round; the target keeps the picture: held from the earlier publish)")

        # a check that answers another picture: written to the target the first time, never asked again
        out, checked, drift, asked, times, said, args = run(True, other=("N1500000000",))
        check([d["url"].split("/")[2][:11] for d in drift] == ["N1500000000"] and "other bytes" in drift[0]["why"]
              and args.resolve_all is True and times["N1500000000"] == 2 and asked["urls"] == 2,
              "a check that answers another picture is a drift as before: not asked again, every URL looked up again")
        with open(os.path.join(mirror.root, out["N1500000000"]["key"]), "rb") as fh:
            check(fh.read() == b"another N1500000000", "(the target holds the picture the cache answers now)")
    finally:
        publish.CHECK = check_was
        sys.path.remove(fake)
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_ask_again_rules():
    """ask_again on records as one() leaves them, run_units stood in for: which URLs are asked again, which drift is
    let go, and that each URL is recorded once."""
    import argparse
    u = lambda n: f"/frames/N150000000{n}_1.webp?size=1024"
    centred, held, fresh = ("/frames/processed/N1500000000_1.webp?size=512&center=1",
                            "/frames/processed/N1500000000_1.webp?size=512", "/frames/processed/N1500000000_1.webp?size=256")
    work = [{"family": "frame", "year": 2009, "urls": [u(n)]} for n in range(7)] + \
        [{"family": "processed", "year": 2009, "urls": [centred], "as_is": [held, fresh]}]
    rec = lambda url, outcome, **k: dict({"url": url, "key": "k" + url, "family": "frame", "year": 2009,
                                          "outcome": outcome, "bytes": 0}, **k)
    none, lost = "not in the cache (resolve: none)", "bytes: recorded 4, now 0"
    recs = [rec(u(0), "held", bytes=4, known=True),
            rec(u(1), "missing", reason=none, _again=True),
            rec(u(2), "held", reason=publish.KEPT, checked=True, drift=lost, _again=True),
            rec(u(3), "held", reason=publish.KEPT, checked=True, drift=lost, _again=True),
            rec(u(4), "expected", reason="the server's 404: no tile placed", checked=True, _again=True,
                drift="recorded held, the cache now answers expected"),
            rec(u(5), "published", bytes=9, checked=True, drift="the target held other bytes or metadata for it"),
            rec(u(6), "held", reason=publish.KEPT, checked=True, drift=lost, _again=True),
            rec(centred, "missing", reason=none, _again=True), rec(held, "published", bytes=3)]
    known = rec(u(6), "held", bytes=4, known=True)   # (as one() records a known URL of a route its pass gave up on)
    second = {u(1): [rec(u(1), "missing", reason=none, _again=True)],
              u(2): [rec(u(2), "held", bytes=4, checked=True)],
              u(3): [rec(u(3), "busy", reason="resolve() busy after 5 s (its work budget)")],
              u(4): [rec(u(4), "published", bytes=7)],
              u(6): [known],
              centred: [rec(centred, "marker")],
              fresh: [rec(fresh, "missing", reason=none, _again=True), rec(fresh, "published", bytes=3)]}
    asked = []

    def run_units(again, *a, **k):
        asked.append(([dict(x) for x in again], k.get("check"), [r["url"] for r in k.get("before", ())]))
        return [dict(second[x].pop(0)) for un in again for x in un["urls"] + (un.get("as_is") or [])]

    real, publish.run_units = publish.run_units, run_units
    try:
        out, count = publish.ask_again(work, [dict(r) for r in recs], argparse.Namespace(jobs=1), "c", "dir:m", "s", {},
                                       "p", log=lambda m: None)
        nothing = publish.ask_again(work, [dict(recs[0]), dict(recs[5])], argparse.Namespace(jobs=1), "c", "dir:m", "s",
                                    {}, "p", log=lambda m: None)
    finally:
        publish.run_units = real
    by = {r["url"]: r for r in out}
    check([x["urls"] for x in asked[0][0]] == [[u(1)], [u(2)], [u(3)], [u(4)], [u(6)], [centred]]
          and asked[0][1] == 1 and asked[0][2] == [u(0), u(5), held],
          "the nones are asked again, each known one as a check; a URL known from the ledger and a check that answered "
          "another picture are not")
    check(asked[0][0][5]["as_is"] == [fresh] and len(out) == len(by) == 10
          and sorted(by) == sorted([u(n) for n in range(7)] + [centred, held, fresh]),
          "a unit asked again brings only its as-is pictures not yet recorded: each URL is recorded once")
    check(by[u(1)]["outcome"] == "missing" and by[centred]["outcome"] == "marker" and not any("_again" in r for r in out),
          "the second answer is the URL's record: a second none is believed, and not asked a third time")
    check(len(asked) == 2 and [(x["urls"], x["as_is"]) for x in asked[1][0]] == [([fresh], [])]
          and by[fresh]["outcome"] == "published",
          "an as-is picture asked for the first time in that round, and answered none, is asked once more in turn")
    check(by[u(6)]["drift"] == lost and by[u(6)].get("known"),
          "a record taken from the ledger without a lookup lets no drift go")
    check("drift" not in by[u(2)] and by[u(2)]["bytes"] == 4,
          "a check that read as none and now answers as the ledger recorded is no drift")
    check(by[u(3)]["outcome"] == "held" and by[u(3)]["drift"] == lost,
          "one that answers busy the second time keeps its first record, drift and all")
    check(by[u(4)]["outcome"] == "published" and by[u(4)]["drift"] == recs[4]["drift"],
          "one that then answers a picture the target did not hold keeps its drift")
    check(by[u(5)]["drift"] == recs[5]["drift"], "a check that answered another picture keeps its drift")
    check(count["urls"] == 7 and [c["url"] for c in count["changed"]] == [u(2), u(4), u(6), centred, fresh]
          and count["changed"][0] == {"url": u(2), "key": "k" + u(2), "first": "held: kept from an earlier publish", "then": "held"},
          "the count names each URL that answered otherwise the second time, with both answers")
    check(asked[2:] == [] and nothing[1] == {"urls": 0, "changed": []} and len(nothing[0]) == 2,
          "with no none to ask again, no worker is started")


class FakeOM:
    """obs_mosaic as pass_units reads it: a plan's scale, whether it sharpens, whether the page evens the pass."""
    class NotKept(Exception):
        pass

    def __init__(self, filled, evens, error=None):
        self.filled, self.evens, self.error = filled, evens, error

    def plan(self, u, cache):
        if self.error:
            raise self.error
        return {"display_scale": "filled" if self.filled else "plain"}

    def sharpens(self, scale):
        return scale == "filled"

    def page_evens(self, u, cache, colour, centre):
        return self.evens


def test_pass_units(tmp):
    import resolve
    u = {"key": ("SATURN", "ISS_X", "N", 0), "kind": "movie", "mosaic": False, "frames": [(None, "N1500000000_1", "CL1", 0)]}
    cache = os.path.join(tmp, "pcache")
    os.makedirs(cache, exist_ok=True)

    def urls(om):
        return list(publish.pass_units(u, cache, True, om))[0]
    got = urls(FakeOM(True, False))
    check(got["unsure"] == {"detail=0": False, "exposure": False}
          and any("detail=0" in x for x in got["urls"]) and any("exposure=8" in x for x in got["urls"]),
          "a filled pass the page cannot even is read as such: planes before detail and evened frames listed")
    got = urls(FakeOM(False, True))
    check(got["unsure"] == {"detail=0": False, "exposure": False}
          and not any("detail=0" in x or ("exposure=" in x and "color=0" not in x) for x in got["urls"]),
          "a plain pass the page evens itself lists neither planes before detail nor evened frames")
    check(sum("color=0" in x and "exposure=8" in x for x in got["urls"]) == 2
          and any(x.endswith("size=512&color=0") for x in got["urls"]),
          "a movie pass lists its colours-off frames (color=0 at 512, evened at 1024 and 512: prebuild make_grey)")
    got = urls(FakeOM(True, True, error=FakeOM.NotKept("no plan")))
    check(got["unsure"] == {"detail=0": True, "exposure": True}, "a pass whose plan is not kept is unsure (both listed)")
    try:
        urls(FakeOM(True, True, error=TypeError("a mistake in the call")))
        check(False, "any other error in reading a pass is raised, not taken for unsure")
    except TypeError:
        check(True, "any other error in reading a pass is raised, not taken for unsure")
    check(resolve.cache_only is not None, "pass_units calls resolve.cache_only with the cache where it takes one")


def test_manifest():
    tags = keys.family_tags({"frame_server.FRAME_VERSION": "frames-q95"})
    m = publish.manifest("20261111T120000Z-abcdef1", "abcdef1", {"frame_server.FRAME_VERSION": "frames-q95"}, tags,
                         {"spans": None, "phases": {}}, {"version": "x"}, {"total": {"objects": 0, "bytes": 0}})
    with open(os.path.join(publish.PUBLIC, "manifest.schema.json")) as fh:
        schema = json.load(fh)
    check(set(schema["required"]) <= set(m) and set(m) <= set(schema["properties"]), "the manifest has the schema's fields")
    try:
        import jsonschema
        jsonschema.validate(m, schema)
        check(True, "the manifest validates against manifest.schema.json")
    except ImportError:
        import re
        check(re.match(schema["properties"]["publish_id"]["pattern"], m["publish_id"]) is not None
              and all(re.match(r"^t[0-9a-f]{12}$", t) for t in m["families"].values()) and len(m["families"]) == 7,
              "the manifest's id and family tags have the schema's shapes (jsonschema not installed)")
    check(keys.KEYS["manifest"]["key_format"].format(publish_id=m["publish_id"]) == "manifest/20261111T120000Z-abcdef1.json",
          "the manifest's key is manifest/<publish_id>.json")


def test_stretches(tmp):
    """--add: the manifest's timeline is every stretch finished runs to the target published under the same tags."""
    state = os.path.join(tmp, "stretch-state")
    os.makedirs(state, exist_ok=True)
    a, b = {"frame": "t000000000001"}, {"frame": "t000000000002"}
    y2013 = [("2013-01-01T00:00:00", "2014-01-01T00:00:00")]
    y2008a = [("2008-01-01T00:00:00", "2008-07-01T00:00:00")]
    check(publish.stretches_with(state, y2013, a) == y2013, "a first --add run's timeline is its own stretch")
    publish.keep_stretches(state, y2013, a)
    check(publish.stretches_with(state, y2008a, a) == y2008a + y2013,
          "a second chunk's timeline holds the first one's year too, in time order")
    publish.keep_stretches(state, y2008a, a)
    publish.keep_stretches(state, [("2014-01-01T00:00:00", "2014-07-01T00:00:00")], a)
    check(publish.published_stretches(state, a) == y2008a + [("2013-01-01T00:00:00", "2014-07-01T00:00:00")],
          "touching stretches are joined")
    check(publish.stretches_with(state, y2013, b) == y2013,
          "stretches published under other picture versions are left off (their pictures have other keys)")
    check(publish.stretches_with(state, None, a) is None, "a whole-mission run's timeline is the whole mission")


def test_revisions(tmp):
    """A picture written over at the same key (a redraw under the same picture versions) names its shard in the
    manifest's revisions; a new key, the same bytes again, a table or a family whose tag changed does not."""
    m = publish.Mirror(os.path.join(tmp, "rev-mirror"))
    state = os.path.join(tmp, "rev-state")
    led = publish.Ledger(os.path.join(state, "ledger.sqlite"))
    tags = {"pass": "t00000000000a", "frame": "t00000000000b", "table": "t00000000000c", "composite": "t00000000000d"}
    movie = "pass/t00000000000a/frames/movie/N1500060789_2.webp~size=1024"
    other = "pass/t00000000000a/frames/movie/N1600000000_1.webp~size=1024"
    frame = "frame/t00000000000b/frames/W1500100000_1.webp"
    table = "table/t00000000000c/pass/x/info.json"
    color = "composite/t00000000000d/frames/color.webp~ids=N1500000000_1,W1700000000_1&size=1024"
    for k in (movie, other, frame, table, color):
        publish.store(m, led, [(k, b"v174", "image/webp", {}, "whole")])
    a = "20261209T120000Z-abcdef1"
    check(publish.with_revisions({"spans": None}, state, tags, a)["revisions"] == {},
          "a first publish revises nothing (every key was new)")
    publish.store(m, led, [(movie, b"v174", "image/webp", {}, "whole")])
    check(publish.with_revisions({"spans": None}, state, tags, a)["revisions"] == {}, "the same bytes again revise nothing")
    publish.store(m, led, [(movie, b"redrawn", "image/webp", {}, "whole")])
    publish.store(m, led, [(table, b"new table", "application/json", {}, "whole")])
    publish.store(m, led, [(color, b"redrawn", "image/webp", {}, "whole")])
    b = "20261210T120000Z-abcdef2"
    rb = publish.rev_of(b)
    got = publish.with_revisions({"spans": None}, state, tags, b)
    check(got["spans"] is None and got["revisions"] == {"pass": {rb: "N15000"}, "composite": {rb: "N15000 W17000"}},
          "an overwritten picture names its shard (every frame id in its key) under the family, at this publish's revision; "
          "tables are left out")
    # the ledger lost (or a new state folder): the target's own copy says the key was there
    led2 = publish.Ledger(os.path.join(tmp, "rev-state2", "ledger.sqlite"))
    publish.store(m, led2, [(frame, b"redrawn", "image/webp", {}, "whole")])
    c = "20261211T120000Z-abcdef3"
    rc = publish.rev_of(c)
    got2 = publish.with_revisions({"spans": None}, os.path.join(tmp, "rev-state2"), tags, c)
    check(got2["revisions"] == {"frame": {rc: "W15001"}}, "an object the ledger does not know but the target holds counts")
    publish.store(m, led, [(movie, b"redrawn again", "image/webp", {}, "whole")])
    publish.store(m, led, [(other, b"redrawn", "image/webp", {}, "whole")])
    got = publish.with_revisions({"spans": None}, state, tags, c)
    check(got["revisions"]["pass"] == {rc: "N15000 N16000"}, "a shard written over again takes the later revision")
    check(got["revisions"]["composite"] == {rb: "N15000 W17000"}, "a shard not written over again keeps its revision")
    check(publish.with_revisions({"spans": None}, state, {**tags, "pass": "t0000000000ff"}, c)["revisions"].get("pass") is None,
          "a family under a new tag carries none (its pictures have new keys)")
    check(publish.rev_of("20260101T000000Z-x") == "0" and publish.rev_of(b) < publish.rev_of(c)
          and len(publish.rev_of("20301231T235959Z-x")) <= 6, "revisions are short and grow with the publish time")
    check(publish.shards_of("thumb/t1/frames/thumb.webp~size=256") == ["*"], "a key with no frame id is shard *")


# ---------- on a real cache and mirror ----------
def test_mirror_of_cache(cache, mirror, server):
    state = mirror.rstrip("/") + ".state"
    with open(os.path.join(state, "published.json")) as fh:
        pub = json.load(fh)
    check(not pub.get("partial") and not pub.get("dry_run"), "the publish finished (published.json is not partial)")
    target = publish.Mirror(mirror)
    import frame_server
    versions = frame_server.picture_versions()
    tags = keys.family_tags(versions)
    man_path = os.path.join(mirror, pub["manifest_key"])
    with open(man_path) as fh:
        man = json.load(fh)
    check(man["families"] == tags and man["versions"] == json.loads(json.dumps(versions)),
          "the manifest's tags are keys.family_tags(picture_versions()) of the code that resolves the cache")
    with open(os.path.join(publish.PUBLIC, "manifest.schema.json")) as fh:
        schema = json.load(fh)
    try:
        import jsonschema
        jsonschema.validate(man, schema)
        check(True, "the published manifest validates")
    except ImportError:
        check(set(schema["required"]) <= set(man), "the published manifest has the schema's required fields")

    # every enumerated URL is published, a marker, or listed missing
    missing = {m["url"] for m in pub["missing"] if m.get("url")}
    work = publish.units(cache, [tuple(s) for s in pub["spans"]] if pub.get("spans") else None,
                         None, [f for f in publish.FAMILIES if f not in ("thumb", "table")], log=lambda m: None)
    unaccounted, markers, total = [], 0, 0
    for u in work:
        urls = list(u["urls"])
        while urls:
            link = urls.pop(0)
            total += 1
            ans = keys.canonical("GET", link, tags)
            if ans["store"] == "refused":
                unaccounted.append((link, "refused"))
                continue
            held = target.held(ans["key"])
            if held is not None:
                if (held[2] or {}).get("x-status"):
                    markers += 1
                    urls += u.get("as_is") or []
                    u["as_is"] = []
            elif link not in missing:
                unaccounted.append((link, ans["key"]))
    check(not unaccounted, f"every enumerated URL ({total}, {markers} markers) is in the mirror or listed missing"
          + (f": {unaccounted[:3]}" if unaccounted else ""))
    check(all(m.get("reason") for m in pub["missing"]), f"each of the {len(pub['missing'])} missing URLs has a reason")

    # 1,000 sampled objects: the server's bytes and report
    import resolve
    published = []
    for u in work:
        for link in u["urls"]:
            ans = keys.canonical("GET", link, tags)
            if ans.get("key") and link not in missing:
                published.append((link, ans["key"]))
    random.Random(7).shuffle(published)
    sample, bad, how = published[:1000], [], "frame server at " + server if server else "resolve() + read()"
    for link, key in sample:
        held = target.held(key)
        if held is None or held[2].get("x-status"):
            continue
        with open(os.path.join(mirror, key), "rb") as fh:
            data = fh.read()
        if server:
            try:
                with urllib.request.urlopen(server.rstrip("/") + link, timeout=120) as r:
                    want, hdrs = r.read(), {k: v for k, v in r.headers.items() if k.lower().startswith("x-")}
            except urllib.error.HTTPError as e:
                bad.append((link, f"server {e.code}"))
                continue
        else:
            p = urllib.parse.urlsplit(link)
            a = resolve.resolve(p.path, urllib.parse.parse_qs(p.query), cache)
            want, hdrs = resolve.read(a), a.headers
        if data != want:
            bad.append((link, "bytes differ"))
            continue
        route = publish.ROUTE[keys.canonical("GET", link)["route"]]
        header = route.get("header")
        got = {k.lower(): v for k, v in hdrs.items()}
        if header and header.lower() in got:
            report = json.loads(got[header.lower()])
            custom = held[2]
            if custom.get("x-report-sidecar") == "1":
                with open(os.path.join(mirror, key + ".h.json")) as fh:
                    kept = json.load(fh)
            else:
                kept = json.loads(custom[header.lower()])
                if custom.get("x-report-trimmed") == "1":
                    keep = publish.HEADERS["page_reads"][header]
                    report = {k: v for k, v in report.items() if k in keep}
            if kept != report:
                bad.append((link, "report differs"))
    check(len(sample) >= min(1000, len(published)) and not bad,
          f"{len(sample)} sampled objects have the bytes and report of the {how}" + (f": {bad[:3]}" if bad else ""))

    # a second run writes nothing
    env = dict(os.environ)
    args = [sys.executable, os.path.join(HERE, "publish.py"), "--cache", cache, "--to-dir", mirror,
            "--families", ",".join(f for f in publish.FAMILIES if f != "table"), "--jobs", str(os.cpu_count() or 4)]
    if pub.get("spans") is not None and os.environ.get("CASSINI_PUBLISH_YEARS"):
        args += ["--years", os.environ["CASSINI_PUBLISH_YEARS"]]
    if os.environ.get("CASSINI_PUBLISH_SITE"):
        args += ["--site", os.environ["CASSINI_PUBLISH_SITE"]]
    second_state = tempfile.mkdtemp(prefix="publish-second-")
    shutil.copy(os.path.join(state, "ledger.sqlite"), second_state)
    out = subprocess.run(args + ["--state", second_state], env=env, capture_output=True, text=True)
    with open(os.path.join(second_state, "published.json")) as fh:
        again = json.load(fh)
    pictures = again["outcomes"].get("published", 0)
    check(out.returncode == 0 and pictures == 0, f"a second publish writes no picture (outcomes {again['outcomes']})")
    shutil.rmtree(second_state, ignore_errors=True)


def test_need_geometry(tmp):
    """The families whose pictures depend on SPICE's places are not published without the geometry cache."""
    there = os.path.join(tmp, "geometry.sqlite")
    open(there, "w").close()

    def stops(families, env):
        try:
            publish.need_geometry(families, env)
        except SystemExit as e:
            return str(e)
        return None
    for fam in publish.GEOMETRY_FAMILIES:
        check("is not set" in (stops([fam], {}) or ""), f"need_geometry: {fam} stops with no CASSINI_GEOMETRY_CACHE")
    gone = stops(["frame", "pass"], {"CASSINI_GEOMETRY_CACHE": there + ".gone"})
    check(gone is not None and "not there" in gone and "pass" in gone and "frame" not in gone.split(":")[0],
          "need_geometry: a file that is not there stops it too, and names the families that need it")
    check(stops(list(publish.FAMILIES), {"CASSINI_GEOMETRY_CACHE": there}) is None, "need_geometry: with the file there, every family goes on")
    others = [f for f in publish.FAMILIES if f not in publish.GEOMETRY_FAMILIES]
    check(bool(others) and stops(others, {}) is None, f"need_geometry: {', '.join(others)} need none")


def test_kept_failure(tmp):
    """A URL the cache cannot answer that the target holds from an earlier publish (KEPT) is counted, listed and,
    outside the routes allowed, fails the run: no manifest (12-12: 15,944 size-128 movie frames and 57,008 renamed
    rolling pictures would have gone on serving old pictures silently)."""
    def rec(route, unit, reason=publish.KEPT, outcome="held"):
        return {"url": f"/frames/{route}/{unit}", "key": f"k/{route}/{unit}", "route": route, "unit": unit,
                "family": "pass", "year": 2010, "outcome": outcome, "reason": reason, "bytes": 0}
    recs = [rec("movie", "p1"), rec("movie", "p1"), rec("rolling", "p2"), rec("thumb", "p3"),
            rec("movie", "p4", reason=None, outcome="published")]
    report, failed = publish.kept_failure(recs)
    check(failed and report["count"] == 4 and report["unallowed"] == 4 and report["by_route"] == {"movie": 2, "rolling": 1, "thumb": 1}
          and report["by_unit"]["p1"] == 2 and len(report["listed"]) == 4,
          "kept URLs are counted by route and pass, listed, and fail the run by default")
    report, failed = publish.kept_failure(recs, ["thumb"], most=2)
    check(failed and report["allowed"] == 1 and report["unallowed"] == 3,
          "three outside the allowed route with two tolerated: still failed")
    report, failed = publish.kept_failure(recs, ["thumb", "movie"], most=1)
    check(not failed and report["allowed"] == 3 and report["unallowed"] == 1,
          "routes allowed by --keep-held and a tolerated count pass")
    unchanged = [rec("movie", "p5", reason=None), rec("thumb", "p5", reason=None), rec("movie", "p6", reason="")]
    check(publish.kept_failure(unchanged)[1] is False and publish.kept_failure(unchanged)[0]["count"] == 0,
          "an ordinary run whose answers are all unchanged (outcome held, no KEPT reason) passes: only KEPT counts")
    check(publish.kept_failure([rec("movie", "p4", reason=None, outcome="published")]) == (
        {"count": 0, "allowed": 0, "unallowed": 0, "routes_allowed": [], "keys_allowed": 0, "most": 0, "by_route": {}, "by_unit": {},
         "listed": []}, False), "a run that keeps nothing passes")
    report, failed = publish.kept_failure(recs, ["thumb", "movie"], keys_ok={"k/rolling/p2"})
    check(not failed and report["unallowed"] == 0 and report["keys_allowed"] == 1,
          "a key listed in --keep-held-keys is an exact allowance")
    keyfile = os.path.join(tmp, "held-keys.txt")
    with open(keyfile, "w") as fh:
        fh.write("# intended\nk/rolling/p2  # renamed\n\n")
    check(publish.held_keys(keyfile) == {"k/rolling/p2"} and publish.held_keys("") == set(), "the key file is read")

    # end to end: main() on a run whose lookups keep two URLs writes no manifest, records no stretch, exits 2
    import frame_server
    import slices
    mirror = os.path.join(tmp, "kept-mirror")
    st = mirror + ".state"
    os.makedirs(st, exist_ok=True)
    publish.write_json(os.path.join(st, publish.STRETCHES), {"tags": {}, "spans": [["2004-01-01", "2005-01-01"]]})
    with open(os.path.join(st, publish.STRETCHES)) as fh:
        before = fh.read()
    saved = {n: getattr(publish, n) for n in ("units", "lookups", "published_slices", "code_stamp", "git_commit")}
    saved_fs = (frame_server.picture_versions, frame_server.site_version, slices.covered)
    try:
        frame_server.picture_versions = lambda: {"frame_server.FRAME_VERSION": "frames-q95"}
        frame_server.site_version = lambda site: {"version": "x"}
        slices.covered = lambda cache, versions: {"spans": None}
        publish.units = lambda *a, **k: [{"family": "pass", "year": 2010, "urls": ["/a", "/b"], "pass": "p1"}]
        publish.lookups = lambda *a, **k: ([rec("movie", "p1"), rec("rolling", "p1")], 0, [], {"urls": 0, "changed": []})
        publish.published_slices = lambda *a: {"spans": None, "phases": {}}
        publish.code_stamp = lambda: "abc"
        publish.git_commit = lambda: "abcdef1234567"
        code = publish.main(["--cache", tmp, "--to-dir", mirror, "--families", "pass", "--years", "2010"])
        with open(os.path.join(st, "published.json")) as fh:
            rep = json.load(fh)
        with open(os.path.join(st, publish.STRETCHES)) as fh:
            after = fh.read()
        check(code == 2 and rep["manifest_key"] is None and rep["failed"] and rep["kept"]["unallowed"] == 2
              and not os.path.isdir(os.path.join(mirror, "manifest")),
              "a run that keeps URLs outside its allowance exits 2 and writes no manifest")
        check(after == before, "and does not record its stretch (a later --add chunk would put it in its manifest)")
        code = publish.main(["--cache", tmp, "--to-dir", mirror, "--families", "pass", "--years", "2010",
                             "--keep-held", "movie,rolling"])
        with open(os.path.join(st, publish.STRETCHES)) as fh:
            after = fh.read()
        check(code == 0 and after != before and os.path.isdir(os.path.join(mirror, "manifest")),
              "allowed, the same run writes its manifest and records its stretch")
    finally:
        for n, f in saved.items():
            setattr(publish, n, f)
        frame_server.picture_versions, frame_server.site_version, slices.covered = saved_fs

    # a failed run's objects get no manifest later either
    state = os.path.join(tmp, "kept-state")
    os.makedirs(state, exist_ok=True)
    publish.write_json(os.path.join(state, "published.json"), {"partial": False, "dry_run": False,
                                                                 "failed": "kept from an earlier publish: 3"})

    class A:
        pass
    try:
        publish.manifest_only(A(), tmp, state, "dir:" + tmp, "20261212T000000Z-abc", "abc", {}, {})
        check(False, "manifest-only after a failed run refuses")
    except SystemExit as e:
        check("failed" in str(e), "manifest-only after a run that failed on kept URLs writes no manifest")


def main():
    tmp = tempfile.mkdtemp(prefix="test-publish-")
    try:
        test_storage()
        test_mirror(tmp)
        test_r2(tmp)
        test_one()
        test_known(tmp)
        test_code_stamp(tmp)
        test_busy_retry(tmp)
        test_retry_as_is()
        test_ask_again(tmp)
        test_ask_again_rules()
        test_pass_units(tmp)
        test_manifest()
        test_stretches(tmp)
        test_revisions(tmp)
        test_need_geometry(tmp)
        test_kept_failure(tmp)
        cache, mirror = os.environ.get("CASSINI_PUBLISH_CACHE"), os.environ.get("CASSINI_PUBLISH_MIRROR")
        if cache and mirror:
            test_mirror_of_cache(os.path.abspath(cache), os.path.abspath(mirror), os.environ.get("CASSINI_PUBLISH_SERVER"))
        else:
            print("skip the cache checks: set CASSINI_PUBLISH_CACHE and CASSINI_PUBLISH_MIRROR (see the docstring)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(FAILED)} failed" if FAILED else "\nall passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
