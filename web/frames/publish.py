#!/usr/bin/env python3
"""
The public site's publisher (WP3, docs/public-site/briefs/WP3.md): copies every picture the public page can ask for
from a finished picture cache into R2 under its canonical key, and nothing else; or the same into a local folder, the
mirror, which every test uses before real R2. Nothing here makes or changes a picture: each file is the one the frame
server would send, found by resolve() (web/frames/resolve.py, WP1), and its key comes from keys.canonical()
(web/public/keys.py) with the family tags of the versions the cache was built under.

  python web/frames/publish.py --cache CACHE --to-dir MIRROR            the mirror (no network)
  python web/frames/publish.py --cache CACHE --to-r2                    R2; credentials from the environment only:
                                                                        R2_ACCOUNT_ID, R2_ACCESS_KEY_ID,
                                                                        R2_SECRET_ACCESS_KEY, R2_BUCKET
  ... --years 2004 (2004-2006, 2004,2008; or --from 2004-06-01 --until 2004-08-01)   one stretch; default: what the
                                                                        cache's slices.json records, else the mission
  ... --site web/cassini-os                                             the page's data (highlights.json) for the
                                                                        highlight thumbnails, and version.json
  ... --tables DIR                                                      WP2's tables output (default <cache>/public-tables)
  ... --jobs N                                                          processes (default: every core)
  ... --dry-run                                                         enumerate, resolve and count; write nothing
  ... --uploads N                                                       upload threads per process (default 16 to R2)
  ... --fresh                                                           a first upload to an empty bucket: no HEAD
                                                                        before each put (the ledger is the truth)
  ... --resolve-all                                                     look every URL up in the cache again, also
                                                                        the ones the ledger knows (below)

What it publishes, family by family (keys.json families; policy.json routes and the values each allows):
  frame       /frames/<ID>.webp at 128, 512 and 1024 for every frame of the stretch (prebuild phase frames)
  archive     /frames/<ID>.png, the archive's own PNG (decision D6)
  composite   /frames/color.webp for every filter set the page makes (prebuild page_sets) at 512, 1024 and full, with
              Auto center (center=1, decision D4); where Auto center answers 404 with X-Center (a pass it leaves as it
              is) that answer becomes a marker and the set is published as it is (no center), which the page asks next
  processed   /frames/processed/<ID>.webp at 256, 512 and 1024, center=1, markers as for composites; and the same with
              off=all (Processing level Raw with Auto center, prebuild rawplaced)
  pass        a pass's pictures as prebuild makes them (make_pass, make_planes, make_evened): a mosaic movie's rolling
              picture (mode=rolling) at 512, 1024 and full; a mosaic's mosaic so far at 512, 1024 and full (every frame's
              full view, D3); a movie's frames at 128, 512 and 1024, its planes (color=0 at 1024, and detail=0 for a
              filled pass), its colours-off frames (color=0 at 512, and evened at 1024 and 512), its evened frames (exposure=8) where the page cannot even it; a toss-up's
              other kind (a mosaic's movie frames, a movie's force=1 mosaics)
  thumb       /frames/thumb.webp at 256 for each highlight (<site>/data/highlights.json) in the stretch
  table       WP2's tables and alias shards as they are, under table/<tag>/ (keys.json tables)
Every URL goes through keys.canonical(); one the policy refuses is never published. Each object carries its
Content-Type and its X-* report as metadata the way headers.json storage says (whole, trimmed to the fields the page
reads, or a sidecar object <key>.h.json); a negative answer (Auto center's 404) is a marker object. The manifest
(manifest.schema.json) goes up last and its key is printed: WP8 points the Worker's MANIFEST_KEY at it.

It goes year by year, in parallel; an object whose bytes (md5, R2's ETag) and metadata are already there is skipped,
so a run stopped part way picks up where it was and a second run uploads nothing. A URL an earlier run put in the
target is not even looked up again while the code is the same (code_stamp: the commit, and any uncommitted changes)
and the cache file it came from, and the report beside it, have the size and
modification time they had then (Ledger.answer): the ledger answers for it, so a second run over a year takes the
time to list it, not to resolve, read and hash every picture (41 minutes for 2013 on 12-01, to add 27 pictures). One
such URL in CHECK is looked up all the same; if any of them answers otherwise (the cache decides differently under
the same versions), the run says so and looks every URL up again. Under new code (another commit) every URL is looked
up once: a merge can send a URL to another cache file with no version change. --resolve-all looks every URL up from the start,
and --verify asks the target too. A none is not believed on one asking (ask_again): a URL the cache answers none for
at once (within QUICK seconds) is asked once more at the end, in new processes; a picture found then is published, a check that then answers
as the ledger recorded is no reason to look every URL up, and the run says how many answered otherwise the second
time (published.json asked_again; any at all means the cache was changing while it was read).
To R2 each thread keeps one connection open
(no TLS handshake per object) and each process uploads from --uploads threads while it resolves the next pictures;
--fresh drops the HEAD that asks R2 whether an object the ledger does not know is there already. The state folder (--state) keeps a
ledger of what each target holds and published.json: objects and bytes per family and year, and every URL that was
enumerated but not published, with the reason. The mirror holds each object at its key, its metadata beside it as
<key>.meta.json in the shape of R2's put() options ({"httpMetadata": {"contentType"}, "customMetadata": {...}}), which
web/worker/tools/mirror.mjs (WP4) loads into a local R2.
"""
import argparse
import base64
import collections
import concurrent.futures
import datetime
import functools
import hashlib
import hmac
import http.client
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PUBLIC = os.path.join(REPO, "web", "public")
sys.path.insert(0, HERE)
sys.path.insert(0, PUBLIC)
import keys  # noqa: E402  (light: the contracts only)

with open(os.path.join(PUBLIC, "headers.json")) as _fh:
    HEADERS = json.load(_fh)
BUDGET = HEADERS["storage"]["metadata_budget_bytes"]
MARKER_BODY_MAX = 512
FAMILIES = tuple(keys.KEYS["families"]["list"])
# the families whose pictures a browser keeps a year at one address (Cache-Control immutable): a picture written over
# at the same key (a redraw under the same picture versions) is named in the manifest's revisions. Tables are kept five
# minutes, and archive frames never change
REVISED_FAMILIES = tuple(f for f in FAMILIES if f not in ("table", "archive"))
SHARD_ID = re.compile(r"([NW])(\d{5})\d{5}_\d+")
REV_EPOCH = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)


def shards_of(key):
    """The frame shards a key names (keys.json shard_rule: camera letter and the clock's first five digits, N15000),
    every frame id in it; ["*"] for a key that names no frame. The page (steady-local.html cassiniPublicUrl) reads its
    address the same way, so a URL whose key was written over is in at least one of the shards revised."""
    got = sorted({m.group(1) + m.group(2) for m in SHARD_ID.finditer(key)})
    return got or ["*"]


def rev_of(publish_id):
    """A manifest's revision: the seconds from 2026-01-01 to its publish time, base 36 (a few letters, larger for every
    later publish)."""
    at = datetime.datetime.strptime(publish_id[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=datetime.timezone.utc)
    n, out = max(0, int((at - REV_EPOCH).total_seconds())), ""
    while True:
        n, d = divmod(n, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[d] + out
        if not n:
            return out
ROUTE = {r["id"]: r for r in keys.POLICY["routes"]}

# what prebuild makes, at the sizes policy.json builds (a size here that a route does not build would be snapped by
# keys.canonical to one it does, and published once)
FRAME_SIZES = (128, 512, 1024)
COLOR_SIZES = ("512", "1024", "full")
PROCESSED_SIZES = (256, 512, 1024)
PASS_SIZES = (512, 1024)
STRIP_SIZE = 128
PLANE_SIZE = 1024
EVENED = 8   # obs_mosaic.EXPOSURE_SMOOTH, read from the module at enumeration


def compact(obj):
    return json.dumps(obj, separators=(",", ":"))


def md5_hex(data):
    return hashlib.md5(data).hexdigest()


def meta_size(custom):
    return sum(len(k.encode()) + len(v.encode()) for k, v in custom.items())


# ---------- storage: an answer as objects (headers.json storage and markers) ----------
def objects_for(answer, route, key, read):
    """[(key, bytes, content type, customMetadata, role)] for one resolved answer: the picture (with its report kept
    whole, trimmed or in a sidecar) or a marker. read(answer) gives a file answer's bytes."""
    if answer.kind == "negative":
        view = answer.headers.get("X-Center")
        custom = {"x-status": str(answer.status)}
        if view is not None:
            custom["x-center"] = compact(json.loads(view))
        body = (answer.body or b"").decode("utf-8", "replace")
        if not body.isascii():   # (metadata travels as HTTP headers: ASCII only; JSON keeps its meaning escaped)
            try:
                body = json.dumps(json.loads(body))
            except ValueError:
                body = body.encode("ascii", "backslashreplace").decode()
        if len(body) <= MARKER_BODY_MAX:
            custom["x-body"] = body
        return [(key, b"", HEADERS["markers"]["content_type"], custom, "marker")]
    data = read(answer)
    header = route.get("header")
    custom, out, role = {}, [], "whole"
    if header and answer.headers.get(header) is not None:
        report = json.loads(answer.headers[header])
        name = header.lower()
        custom = {name: compact(report)}
        if meta_size(custom) > BUDGET:
            keep = HEADERS["page_reads"].get(header, [])
            trimmed = {name: compact({k: v for k, v in report.items() if k in keep}) if isinstance(report, dict)
                       else compact(report), "x-report-trimmed": "1"}
            if meta_size(trimmed) <= BUDGET:
                custom, role = trimmed, "trimmed"
            else:
                custom, role = {"x-report-sidecar": "1"}, "sidecar"
                out.append((key + ".h.json", compact(report).encode(), "application/json", {}, "sidecar-object"))
    out.insert(0, (key, data, answer.mime or "application/octet-stream", custom, role))
    return out


# ---------- targets ----------
class Mirror:
    """A folder in R2's shape: each object at its key, its metadata at <key>.meta.json."""
    name = "mirror"

    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.id = "dir:" + self.root

    def _path(self, key):
        path = os.path.normpath(os.path.join(self.root, key))
        if not path.startswith(self.root + os.sep):
            raise ValueError(f"key outside the mirror: {key}")
        return path

    def held(self, key):
        """(md5, content type, customMetadata) of the object at key, or None."""
        path = self._path(key)
        try:
            with open(path, "rb") as fh:
                digest = md5_hex(fh.read())
            with open(path + ".meta.json") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            return None
        return digest, meta.get("httpMetadata", {}).get("contentType"), meta.get("customMetadata", {})

    def put(self, key, data, content_type, custom):
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        meta = compact({"httpMetadata": {"contentType": content_type}, "customMetadata": custom}).encode()
        for target, blob in ((path, data), (path + ".meta.json", meta)):
            fd, part = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".part-")
            with os.fdopen(fd, "wb") as fh:
                fh.write(blob)
            os.replace(part, target)

    def read(self, key):
        with open(self._path(key), "rb") as fh:
            return fh.read()


class R2:
    """R2 through its S3 API (Signature Version 4), standard library only. Credentials from the environment: R2_ACCOUNT_ID,
    R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET (R2_ENDPOINT overrides the account's endpoint, for a test
    server). The bucket's access is not touched: it stays as Sam made it, private."""
    name = "r2"
    REGION = "auto"

    def __init__(self, env=None):
        env = os.environ if env is None else env
        missing = [k for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET") if not env.get(k)]
        if missing:
            raise SystemExit("R2 credentials come from the environment only; missing: " + ", ".join(missing))
        self.bucket = env["R2_BUCKET"]
        self.endpoint = (env.get("R2_ENDPOINT") or f"https://{env['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com").rstrip("/")
        self.access, self.secret = env["R2_ACCESS_KEY_ID"], env["R2_SECRET_ACCESS_KEY"]
        self.id = f"r2:{self.endpoint}/{self.bucket}"
        self.host = urllib.parse.urlsplit(self.endpoint).netloc
        self._local = threading.local()   # one kept-alive connection per thread (a new TLS handshake per request
        self.connections = 0              # was most of an upload's time); counted for the tests

    def _conn(self):
        c = getattr(self._local, "conn", None)
        if c is None:
            u = urllib.parse.urlsplit(self.endpoint)
            cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
            c = self._local.conn = cls(u.netloc, timeout=120)
            self._local.used = False
            self.connections += 1
        return c

    def _drop(self):
        c = getattr(self._local, "conn", None)
        self._local.conn = None
        if c is not None:
            try:
                c.close()
            except OSError:
                pass

    def __getstate__(self):   # (a target travels to pool workers without its connections)
        return {k: v for k, v in self.__dict__.items() if k != "_local"}

    def __setstate__(self, state):
        self.__dict__.update(state)
        self._local = threading.local()

    def _url_path(self, key):
        return "/" + urllib.parse.quote(self.bucket, safe="") + "/" + urllib.parse.quote(key, safe="/-_.~")

    def _sign(self, method, path, headers, payload_hash):
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
        headers = dict(headers, host=self.host, **{"x-amz-date": amz_date, "x-amz-content-sha256": payload_hash})
        names = sorted(k.lower() for k in headers)
        lower = {k.lower(): str(v).strip() for k, v in headers.items()}
        canonical = "\n".join([method, path, "", "".join(f"{n}:{lower[n]}\n" for n in names), ";".join(names), payload_hash])
        scope = f"{day}/{self.REGION}/s3/aws4_request"
        to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        k = ("AWS4" + self.secret).encode()
        for part in (day, self.REGION, "s3", "aws4_request"):
            k = hmac.new(k, part.encode(), hashlib.sha256).digest()
        sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
        headers["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={self.access}/{scope}, SignedHeaders={';'.join(names)}, "
                                    f"Signature={sig}")
        return headers

    def _request(self, method, key, data=b"", headers=None, tries=5):
        path = self._url_path(key)
        attempt = 0
        while attempt < tries:
            h = self._sign(method, path, headers or {}, hashlib.sha256(data).hexdigest())
            c = self._conn()
            reused = self._local.used
            try:
                c.request(method, path, body=data if method == "PUT" else None, headers=h)
                r = c.getresponse()
                body = r.read()
                status, got = r.status, dict(r.getheaders())
                self._local.used = True
                if r.will_close:
                    self._drop()
            except (http.client.HTTPException, OSError):
                self._drop()
                if reused:
                    continue   # the server closed a kept-alive connection: once more on a new one, at once
                attempt += 1
                time.sleep(min(30, 2 ** attempt))
                continue
            if status == 404 and method == "HEAD":
                return 404, {}, b""
            if status < 400:
                return status, got, body
            if status < 500 and status != 429:
                raise RuntimeError(f"R2 {method} {key}: {status} {body[:300]!r}")
            attempt += 1
            time.sleep(min(30, 2 ** attempt))
        raise RuntimeError(f"R2 {method} {key}: gave up after {tries} tries")

    def held(self, key):
        status, h, _ = self._request("HEAD", key)
        if status != 200:
            return None
        h = {k.lower(): v for k, v in h.items()}
        custom = {k[len("x-amz-meta-"):]: v for k, v in h.items() if k.startswith("x-amz-meta-")}
        return h.get("etag", "").strip('"'), h.get("content-type"), custom

    SINGLE_PUT_MAX = 5 * 1024 ** 3   # S3's limit for one PUT; one PUT keeps the ETag the object's md5 (no multipart)

    def put(self, key, data, content_type, custom):
        if len(data) > self.SINGLE_PUT_MAX:
            raise RuntimeError(f"R2 PUT {key}: {len(data)} bytes is past one PUT's limit; multipart would break the md5 ETag check")
        headers = {"Content-Type": content_type, "Content-MD5": base64.b64encode(hashlib.md5(data).digest()).decode()}
        headers.update({f"x-amz-meta-{k}": v for k, v in custom.items()})
        status, h, _ = self._request("PUT", key, data, headers)
        etag = {k.lower(): v for k, v in h.items()}.get("etag", "").strip('"')
        if etag and etag != md5_hex(data):
            raise RuntimeError(f"R2 PUT {key}: ETag {etag} is not the object's md5")

    def read(self, key):
        return self._request("GET", key)[2]


class Ledger:
    """What a target holds, as this publisher put it there: key -> (md5, content type, metadata digest). A key whose
    entry matches is not asked of the target again (R2: no HEAD per object); --verify asks anyway."""

    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, timeout=60, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS held (key TEXT PRIMARY KEY, md5 TEXT, ctype TEXT, meta TEXT)")
        # a URL's whole answer, once every object of it was in the target: what one() records for it, and the cache
        # file it was read from (relative to the cache, with its size and modification time then)
        # and the code it was resolved under (code_stamp): an answer is believed under that code only
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, outcome TEXT, bytes INTEGER, "
                        "objects INTEGER, role TEXT, meta INTEGER, src TEXT, stamp TEXT, code TEXT)")
        if "code" not in [r[1] for r in self.db.execute("PRAGMA table_info(answers)")]:
            try:   # (a ledger from before answers carried their code: those are never believed, and are recorded again)
                self.db.execute("ALTER TABLE answers ADD COLUMN code TEXT")
            except sqlite3.OperationalError:
                pass   # (another worker added it meanwhile)
        # the shards whose pictures a publish wrote over at the same key (other bytes or metadata where an earlier
        # publish had put an object): family, tag, shard -> the revision (rev_of) of the manifest that first named it
        # (NULL until that manifest is written). See revisions().
        self.db.execute("CREATE TABLE IF NOT EXISTS rewrites (family TEXT, tag TEXT, shard TEXT, rev TEXT, "
                        "PRIMARY KEY (family, tag, shard))")
        self.lock = threading.Lock()

    @staticmethod
    def digest(custom):
        return hashlib.sha256(compact(dict(sorted(custom.items()))).encode()).hexdigest()[:16]

    def row(self, key):
        """(md5, content type, metadata digest) the ledger holds for key, or None."""
        with self.lock:
            return self.db.execute("SELECT md5, ctype, meta FROM held WHERE key=?", (key,)).fetchone()

    def matches(self, key, md5, ctype, custom):
        return self.row(key) == (md5, ctype, self.digest(custom))

    def note_rewrite(self, key):
        """key is being written over (an object was there with other bytes or metadata): its shards are marked for the
        next manifest's revisions (pending until stamp_rewrites)."""
        family, _, rest = key.partition("/")
        tag = rest.partition("/")[0]
        if family not in REVISED_FAMILIES or not tag:
            return
        with self.lock:
            self.db.executemany("INSERT OR REPLACE INTO rewrites VALUES (?,?,?,NULL)",
                                [(family, tag, sh) for sh in shards_of(key)])
            self.db.commit()

    def stamp_rewrites(self, rev):
        """Gives every pending rewrite this manifest's revision."""
        with self.lock:
            self.db.execute("UPDATE rewrites SET rev=? WHERE rev IS NULL", (rev,))
            self.db.commit()

    def revisions(self, tags):
        """{family: {rev: "shard shard ..."}} of the shards written over under the families' current tags (a family
        whose tag changed has new keys, so no browser holds any of its pictures: nothing to carry). Stamped ones only."""
        out = {}
        with self.lock:
            rows = self.db.execute("SELECT family, tag, shard, rev FROM rewrites WHERE rev IS NOT NULL "
                                   "ORDER BY family, rev, shard").fetchall()
        for family, tag, shard, rev in rows:
            if tags.get(family) == tag:
                fam = out.setdefault(family, {})
                fam[rev] = (fam[rev] + " " + shard) if rev in fam else shard
        return out

    def has(self, key):
        """Whether an earlier publish to this target put key there (under the same tag: keys carry it)."""
        with self.lock:
            return self.db.execute("SELECT 1 FROM held WHERE key=?", (key,)).fetchone() is not None

    def note(self, key, md5, ctype, custom):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO held VALUES (?,?,?,?)", (key, md5, ctype, self.digest(custom)))
            self.db.commit()

    def answer(self, key, cache, code):
        """What an earlier run recorded for the URL whose key this is (keep_answers), while the code is the code it was
        resolved under (code_stamp) and the cache file its answer was read from is as it was then: {outcome ("held" or
        "marker"), bytes, objects, role, meta}. None when nothing is recorded, when it was recorded under other code
        (which file a URL resolves to is the code's decision: looked up afresh, once), or when the file or the report
        beside it is gone or has another size or modification time (made again: looked up afresh). A marker and an
        archive member have no file of their own in the cache and are answered by the record alone: a key carries its
        family's version tag, so under one key and one code they do not change (and one known URL in CHECK is looked up
        anyway, to see that this holds)."""
        if code is None:
            return None
        with self.lock:
            row = self.db.execute("SELECT outcome, bytes, objects, role, meta, src, stamp, code FROM answers WHERE key=?",
                                  (key,)).fetchone()
        if row is None or row[7] != code:
            return None
        outcome, nbytes, objects, role, meta, src, stamp = row[:7]
        if src is not None:
            try:
                if _stamp(os.path.join(cache, src)) != stamp:
                    return None
            except (OSError, TypeError):
                return None
        return {"outcome": outcome, "bytes": nbytes, "objects": objects, "role": role, "meta": meta}

    def source(self, key):
        """The cache file (relative to the cache) the URL's recorded answer was read from, whatever the code it was
        recorded under; None with no record, and for an answer with no file of its own (a marker, an archive member)."""
        with self.lock:
            row = self.db.execute("SELECT src FROM answers WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def keep_answers(self, rows, gone=()):
        """rows: (key, outcome, bytes, objects, role, meta, src, stamp, code) of URLs whose every object is in the
        target now; gone: (key,) of URLs the cache has no answer for any more, whose record is dropped. One commit for
        all."""
        with self.lock:
            self.db.executemany("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?,?,?,?,?)", rows)
            self.db.executemany("DELETE FROM answers WHERE key=?", list(gone))
            self.db.commit()

    def other_code(self, code):
        """(how many answers were recorded under other code than this, one such code): what a run under new code looks
        up once before its answers are known again."""
        with self.lock:
            n, other = self.db.execute("SELECT COUNT(*), MIN(code) FROM answers WHERE code IS NOT ?", (code,)).fetchone()
        return n, other


class Uploader:
    """Puts objects from a pool of threads, so a process keeps several uploads open while it resolves the next
    pictures (an upload waits on the network, not the CPU). At most 2 x threads objects wait in memory. drain() waits
    for every put and raises the first error, so a batch never reports an object written that was not."""

    def __init__(self, threads):
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=threads, thread_name_prefix="upload")
        self.room = threading.BoundedSemaphore(threads * 2)
        self.pending = []

    def submit(self, fn, *args):
        self.room.acquire()
        f = self.pool.submit(fn, *args)
        f.add_done_callback(lambda _: self.room.release())
        self.pending.append(f)

    def drain(self):
        pending, self.pending = self.pending, []
        for f in pending:
            f.result()


def _put(target, ledger, key, data, ctype, custom, digest):
    target.put(key, data, ctype, custom)
    if ledger:
        ledger.note(key, digest, ctype, custom)


def store(target, ledger, objects, verify=False, fresh=False, uploader=None):
    """Puts each object unless the target holds it already (same md5, content type and metadata). Returns
    [(key, bytes, role, written)].
    fresh: the ledger is the whole truth about the target (a first upload to an empty bucket): a key the ledger does
    not hold is put without asking the target first (no HEAD per object). Putting an object that is there already
    writes the same bytes again, so a wrong guess costs one write, never a wrong object.
    uploader: puts go through its threads (Uploader.drain() waits for them)."""
    out = []
    for key, data, ctype, custom, role in objects:
        digest = md5_hex(data)
        had = ledger.row(key) if ledger else None
        same = had == (digest, ctype, ledger.digest(custom)) if ledger and not verify else False
        if not same:
            held = None if fresh and ledger and not verify else target.held(key)
            same = held is not None and held[0] == digest and held[1] == ctype and held[2] == custom
            if not same:
                if ledger and (had is not None or held is not None):
                    # (written over at the same key: a browser may hold the old picture at this address for a year;
                    # the manifest's revisions tell the page to ask it at a new one. Marked before the put: a put
                    # that then fails costs a refetch, never a stale picture)
                    ledger.note_rewrite(key)
                if uploader is not None:
                    uploader.submit(_put, target, ledger, key, data, ctype, custom, digest)
                else:
                    _put(target, ledger, key, data, ctype, custom, digest)
            elif ledger:
                ledger.note(key, digest, ctype, custom)
        out.append((key, len(data), role, not same))
    return out


# ---------- what to publish ----------
def url(path, **q):
    q = {k: v for k, v in q.items() if v is not None}
    return path + ("?" + urllib.parse.urlencode(q, safe=",") if q else "")


GEOMETRY_FAMILIES = ("processed", "composite", "pass", "thumb")


def need_geometry(families, env=None):
    """Stops a publish of pictures that depend on where SPICE puts the frames when the geometry cache
    (CASSINI_GEOMETRY_CACHE, as for the build) is not there. Without it the pipeline still answers, but otherwise: no
    pass is a mosaic or a movie ("passes in the stretch: 0", none listed, and no thumbnail of one), the filter sets end
    elsewhere, and Auto center leaves every frame as it is (its marker published in place of the picture: all 11,475
    centred URLs of a 13 day test run, 2026-12-01, started without the build's environment). That run printed no error."""
    needs = [f for f in GEOMETRY_FAMILIES if f in families]
    geometry = (os.environ if env is None else env).get("CASSINI_GEOMETRY_CACHE")
    if needs and not (geometry and os.path.exists(geometry)):
        raise SystemExit(f"the {', '.join(needs)} famil{'y needs' if len(needs) == 1 else 'ies need'} the geometry cache: "
                         "CASSINI_GEOMETRY_CACHE " + (f"names {geometry}, which is not there" if geometry else "is not set")
                         + ". Export the archive environment as for the build (or publish other families with --families)")


def units(cache, spans, site=None, families=FAMILIES, log=print):
    """Every unit of work, as {"family", "year", "urls": [...], "as_is": [...]}: urls are published as they resolve;
    as_is (composites and processed frames) only when the first url's answer is Auto center's 404, which the page
    follows by asking the picture as it is. In time order. Needs the pipeline (prebuild, frame_server, obs_mosaic)."""
    import prebuild
    import frame_server  # noqa: F401
    import obs_mosaic
    import reel
    global EVENED
    EVENED = obs_mosaic.EXPOSURE_SMOOTH
    need_geometry(families)
    idx, _ = reel.load_index()
    time_of = dict(zip(idx["id"].tolist(), idx["seconds_1970"].astype(float).tolist()))

    def year(frame_id):
        t = time_of.get(frame_id)
        return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).year if t is not None else 0

    def cut(phase, todo):
        return prebuild.within(phase, todo, spans) if spans else todo

    out = []
    if {"frame", "archive", "processed"} & set(families):
        ids = [t[0] for t in cut("frames", [(i, None) for i in prebuild.frame_ids()])]
        log(f"frames in the stretch: {len(ids)}")
        for i in ids:
            y = year(i)
            if "frame" in families:
                out.append({"family": "frame", "year": y,
                            "urls": [url(f"/frames/{i}.webp", size=s) for s in FRAME_SIZES]})
            if "archive" in families:
                out.append({"family": "archive", "year": y, "urls": [f"/frames/{i}.png"]})
            if "processed" in families:
                out.append({"family": "processed", "year": y,
                            "urls": [url(f"/frames/processed/{i}.webp", size=s, center=1) for s in PROCESSED_SIZES],
                            "as_is": [url(f"/frames/processed/{i}.webp", size=s) for s in PROCESSED_SIZES]})
                # Processing level Raw with Auto center (off=all, prebuild rawplaced); a frame Auto center leaves as
                # it is answers its marker, and the page shows the frame route's picture
                out.append({"family": "processed", "year": y,
                            "urls": [url(f"/frames/processed/{i}.webp", size=s, off="all", center=1) for s in PROCESSED_SIZES]})
    if "composite" in families:
        sets = cut("composites", [("_".join(s), s) for s in prebuild.page_sets()])
        log(f"filter sets in the stretch: {len(sets)}")
        for _, s in sets:
            ids = ",".join(s)
            out.append({"family": "composite", "year": year(s[-1]),
                        "urls": [url("/frames/color.webp", ids=ids, size=z, center=1) for z in COLOR_SIZES],
                        "as_is": [url("/frames/color.webp", ids=ids, size=z) for z in COLOR_SIZES]})
    if "pass" in families:
        movie_keys = {tuple(u["key"]) for u in prebuild.movie_passes()}
        mosaic_keys = {tuple(u["key"]) for u in prebuild.mosaic_passes()}
        passes = cut("movies", [("_".join(map(str, u["key"])), u) for u in prebuild.all_passes()
                                if tuple(u["key"]) in mosaic_keys | movie_keys])
        log(f"passes in the stretch: {len(passes)}")
        for _, u in passes:
            for unit in pass_units(u, cache, tuple(u["key"]) in movie_keys, obs_mosaic):
                unit["year"] = year(unit.pop("frame"))
                out.append(unit)
    if "thumb" in families:
        hints = highlight_hints(site)
        if hints is None:
            out.append({"family": "thumb", "year": 0, "urls": [], "missing": "no --site with data/highlights.json"})
        else:
            cuts = [(prebuild.slices.seconds(a) if a else -float("inf"), prebuild.slices.seconds(b) if b else float("inf"))
                    for a, b in spans or [(None, None)]]
            for hint in hints:
                ids = [hint.get("mosaic"), hint.get("frame")] + list(hint.get("color") or [])
                ts = [time_of[i] for i in ids if i in time_of]
                if not ts or not any(a <= t < b for t in ts for a, b in cuts):
                    continue
                q = {k: (",".join(v) if isinstance(v, list) else v) for k, v in hint.items()}
                out.append({"family": "thumb", "year": year(next(i for i in ids if i in time_of)),
                            "urls": [url("/frames/thumb.webp", **dict(sorted(q.items())))]})
    out.sort(key=lambda x: x["year"])
    return out


def pass_units(u, cache, movie_pass, om):
    """A pass's pictures as prebuild makes them (make_pass for the mosaics and movies phases and, for a movie pass,
    the strips phase; make_planes; make_evened), each frame its own unit. Whether a pass is filled (planes before
    detail) and whether the page evens it are read from the cache as resolve() reads it (cache only); where that is
    not known the pictures are listed, and resolve() says whether they are there."""
    resolve = resolver()
    kind, frames = u.get("kind"), u["frames"]
    filled = evens = None
    try:
        with cache_only(resolve, cache):
            p = om.plan(u, cache)
            filled = om.sharpens(p["display_scale"])
            if movie_pass:
                evens = om.page_evens(u, cache, True, True)
    except not_kept(resolve, om):
        pass   # (the pass's plan or chains are not kept: unsure, the pictures are listed and resolve() decides)
    for j, f in enumerate(frames):
        fid, urls = f[1], []
        sizes = PASS_SIZES + ((STRIP_SIZE,) if movie_pass else ())
        for size in sizes:
            if kind == "mosaic_movie":
                if size != STRIP_SIZE:
                    urls.append(url(f"/frames/movie/{fid}.webp", mode="rolling", size=size))
                if size == PASS_SIZES[-1]:   # (and its full view at every frame, D3: prebuild fullview)
                    urls.append(url(f"/frames/movie/{fid}.webp", mode="rolling", size="full"))
            elif u["mosaic"]:
                if size != STRIP_SIZE:
                    urls.append(url(f"/frames/mosaic/{fid}.webp", size=size))
            else:
                urls.append(url(f"/frames/movie/{fid}.webp", size=size))
            if size != STRIP_SIZE and u.get("tossup") and kind == "mosaic":
                urls.append(url(f"/frames/movie/{fid}.webp", size=size))
            elif size != STRIP_SIZE and u.get("tossup") and kind == "movie":
                urls.append(url(f"/frames/mosaic/{fid}.webp", size=size, force=1))
        if u["mosaic"] and kind != "mosaic_movie":
            # the full view at every frame (D3, every frame since 2026-11-16: prebuild's mosaics and fullview phases)
            urls.append(url(f"/frames/mosaic/{fid}.webp", size="full"))
        if movie_pass:
            urls.append(url(f"/frames/movie/{fid}.webp", size=PLANE_SIZE, color=0))
            # Settings > colours off (cameras.composites): each frame alone at 512, and evened at 1024 and 512
            # (prebuild make_grey)
            urls.append(url(f"/frames/movie/{fid}.webp", size=PASS_SIZES[0], color=0))
            urls += [url(f"/frames/movie/{fid}.webp", size=s, color=0, exposure=EVENED) for s in PASS_SIZES]
            if filled is not False:
                urls.append(url(f"/frames/movie/{fid}.webp", size=PLANE_SIZE, color=0, detail=0))
            if evens is not True:
                urls += [url(f"/frames/movie/{fid}.webp", size=s, exposure=EVENED) for s in PASS_SIZES]
        yield {"family": "pass", "frame": fid, "urls": urls, "pass": "_".join(map(str, u["key"])),
               "unsure": {"detail=0": filled is None, "exposure": evens is None}}


def cache_only(resolve, cache):
    """resolve.cache_only for this cache (it takes the cache folder since WP1's #423; e0cf137 took none)."""
    import inspect
    return resolve.cache_only(cache) if inspect.signature(resolve.cache_only).parameters else resolve.cache_only()


def not_kept(resolve, om):
    """The errors that mean "the cache does not keep this", where pass_units reads how a pass was built: resolve's
    NotMade, obs_mosaic's NotKept (WP1's #427), a file not there, a lookup that finds nothing. Anything else (a mistake
    in the call) is raised, not taken for "unsure"."""
    return tuple(e for e in (getattr(resolve, "NotMade", None), getattr(om, "NotKept", None)) if e) + \
        (FileNotFoundError, LookupError, ValueError)


def highlight_hints(site):
    """The thumbnail hints of the Highlights window (<site>/data/highlights.json), as frame_server.warm_thumbs reads
    them; None without the file."""
    if not site:
        return None
    try:
        with open(os.path.join(site, "data", "highlights.json")) as fh:
            entries = json.load(fh)
    except (OSError, ValueError):
        return None
    out = []
    for e in entries:
        if e.get("kind") == "milestone" or not e.get("thumb"):
            continue
        out.append({k: e["thumb"][k] for k in ("mosaic", "color", "frame") if e["thumb"].get(k)})
    return out


def table_files(folder):
    """(relative path, absolute path) of each file WP2's tables phase wrote under <folder>/table/, sorted."""
    root = os.path.join(folder, "table")
    out = []
    for dirpath, _, names in os.walk(root):
        for n in names:
            if n.endswith(".json") and not n.startswith("."):
                full = os.path.join(dirpath, n)
                out.append((os.path.relpath(full, root).replace(os.sep, "/"), full))
    return sorted(out)


# ---------- the work ----------
_W = {}


def resolver():
    """The resolver module: web/frames/resolve.py, or the one CASSINI_PUBLISH_RESOLVER names (test_publish.py's stand-in)."""
    import importlib
    return importlib.import_module(os.environ.get("CASSINI_PUBLISH_RESOLVER") or "resolve")


def _init(cache, target_spec, state, tags, verify, dry, budget=None, fresh=False, uploads=0, known=True, code=None,
          check=None):
    import faulthandler
    import signal
    resolve = resolver()
    faulthandler.register(signal.SIGUSR1, all_threads=True)   # kill -USR1 <worker>: where it is, on stderr
    if budget:
        # (a larger work budget for the URLs resolve() answered busy: WP1's CASSINI_RESOLVE_BUDGET, read by resolve.BUDGET)
        os.environ["CASSINI_RESOLVE_BUDGET"] = str(budget)
        if hasattr(resolve, "BUDGET"):
            resolve.BUDGET = float(budget)
    _W.update(cache=cache, tags=tags, verify=verify, dry=dry, resolve=resolve, budget=budget)
    resolve.prepare()
    _W["target"] = make_target(target_spec)
    _W["ledger"] = Ledger(os.path.join(state, "ledger.sqlite")) if not dry else None
    _W["fresh"] = fresh
    _W["known"] = known
    _W["code"] = code
    if check is not None:
        _W["check"] = check   # (ask_again: 1, every known URL is looked up and compared with the ledger's answer)
    _W["uploader"] = Uploader(uploads) if uploads and not dry else None


def make_target(spec):
    kind, _, arg = spec.partition(":")
    return Mirror(arg) if kind == "dir" else R2() if kind == "r2" else None


def read_answer(answer):
    resolve = resolver()
    reader = getattr(resolve, "read", None)
    if reader is not None:
        return reader(answer)
    with open(answer.path, "rb") as fh:
        return fh.read()


def one(u, tags=None, cache=None, resolve_fn=None, target=None, ledger=None, verify=False, dry=False, read_fn=None,
        gave_up=None, known=None, check=None, code=None):
    """Publishes one unit; returns its records: {url, key, family, year, outcome, bytes, objects, role, reason}.
    outcome: published (written now), held (already there), marker, expected (the server's own 404 on a finished
    cache: a blank mosaic, no tile placed, a frame SPICE could not place; nothing written), missing, refused.
    gave_up: {route: why} shared by the units of one pass: a route whose resolve() took longer than SLOW and found
    nothing (work the server does on a first view and the cache does not keep, such as a ring pass's fits) is not
    asked again for the pass's later frames; they are listed missing with that reason.
    known: whether a URL the ledger knows (Ledger.answer: an earlier run under this code, code_stamp's, put its answer
    in the target, and its cache file has not changed since) is recorded from the ledger without resolving it again;
    never with verify or dry, nor with no code (git could not say what the code is). A
    record that went through the target carries "_keep" until settle() records it for the next run. One known URL in
    check (default CHECK) is looked up all the same: its record says "checked", and "drift" with the reason when the
    cache does not answer as the ledger recorded (lookups() then looks every URL up again, unless the answer was a
    none that ask_again() finds answered as recorded a moment later). A none that may not be the cache's last word
    carries "_again" for ask_again(): one that came within QUICK seconds at the usual work budget and is a plain
    none, the server's own 404 for a key an earlier publish put in the target, or a none for a URL the ledger knows
    or whose recorded cache file is still in the cache."""
    tags = tags if tags is not None else _W["tags"]
    cache = cache or _W.get("cache")
    resolve_fn = resolve_fn or _W["resolve"].resolve
    target = target if target is not None else _W.get("target")
    ledger = ledger if ledger is not None else _W.get("ledger")
    verify = verify or _W.get("verify", False)
    dry = dry or _W.get("dry", False)
    code = _W.get("code") if code is None else code
    known = (_W.get("known", True) if known is None else known) and ledger is not None and not verify and not dry \
        and code is not None
    check = _W.get("check", CHECK) if check is None else check
    recs, checks = [], []
    if u.get("missing"):
        return [{"url": None, "key": None, "family": u["family"], "year": u["year"], "outcome": "missing",
                 "bytes": 0, "reason": u["missing"]}]
    todo, as_is = list(u["urls"]), list(u.get("as_is") or [])
    while todo:
        link = todo.pop(0)
        rec = {"url": link, "family": u["family"], "year": u["year"], "bytes": 0}
        ans = keys.canonical("GET", link, tags)
        rec["key"] = ans.get("key")
        if ans["store"] == "refused":
            rec.update(outcome="refused", reason=ans["refused"])
            recs.append(rec)
            continue
        route = ROUTE[ans["route"]]
        rec["route"] = ans["route"]
        had = ledger.answer(rec["key"], cache, code) if known else None
        if had is not None and (not _picked(rec["key"], check) or (gave_up is not None and ans["route"] in gave_up)):
            # (in the target since an earlier run, from a cache file that is as it was: no lookup, no read, no hash)
            rec.update(had, known=True)
            if had["outcome"] == "marker" and as_is:
                todo += as_is   # (as below: the page asks the picture as it is next)
                as_is = []
            recs.append(rec)
            continue
        if had is not None:
            checks.append((rec, had))   # (one in CHECK: looked up all the same, and compared below)
        parts = urllib.parse.urlsplit(link)
        if gave_up is not None and ans["route"] in gave_up:
            rec.update(outcome="missing", reason=gave_up[ans["route"]])
            recs.append(rec)
            continue
        t0 = time.monotonic()
        answer = resolve_fn(parts.path, urllib.parse.parse_qs(parts.query), cache)
        took = time.monotonic() - t0
        if answer.kind == "none" and not answer.why and _none_cause():
            rec["cause"] = _none_cause()   # (which file was not there, what the cache does not keep, the error)
        # (a none worth asking again came at once, at the usual work budget: a file that was not there when it was
        # looked for. One that took longer, or came in a busy round's larger budget, is what the work came to)
        quick = took <= QUICK and not _W.get("budget")
        if answer.kind == "busy":
            # (resolve() ran out of its work budget: not known yet, never "not there"; asked again with a larger one)
            rec.update(outcome="busy", reason=f"resolve() busy after {took:.0f} s (its work budget)")
            recs.append(rec)
            continue
        if answer.kind == "none" and answer.why:
            # (the server answers 404 here too, and so does the Worker for a key it does not have: nothing to publish)
            rec.update(outcome="expected", reason=f"the server's 404: {answer.why}", _gone=True)
            if quick and (had is not None or (ledger is not None and rec["key"] and ledger.has(rec["key"]))):
                rec["_again"] = True   # (an earlier publish found a picture here)
            recs.append(rec)
            continue
        if answer.kind == "none" and ledger is not None and rec["key"] and ledger.has(rec["key"]):
            # (--add from a cache that lacks a picture an earlier publish put there, made by a phase this cache has
            # not run: the target still holds it under the same tag, so the manifest's page still finds it. 12-01:
            # 70,341 raw-placed and thumb pictures reported missing on a fresh clone)
            rec.update(outcome="held", objects=1, role="whole", reason=KEPT, route=ans["route"], unit=u.get("pass"))
            src = ledger.source(rec["key"])
            if quick and (had is not None or (src and cache and os.path.exists(os.path.join(cache, src)))):
                rec["_again"] = True   # (the file an earlier run read it from is still in the cache)
            recs.append(rec)
            continue
        if answer.kind == "none":
            rec.update(outcome="missing", reason="not in the cache (resolve: none)", _gone=True)
            if took > SLOW and gave_up is not None:
                gave_up[ans["route"]] = (f"not asked: an earlier frame of this pass took {took:.0f} s to resolve to "
                                         "none (work the cache does not keep)")
                rec["reason"] += f", after {took:.0f} s"
            if quick:
                rec["_again"] = True
            recs.append(rec)
            continue
        if answer.kind == "negative" and not route.get("markers"):
            rec.update(outcome="missing", reason=f"a {answer.status} the policy keeps no marker for")
            recs.append(rec)
            continue
        if answer.kind == "negative" and as_is:
            todo += as_is   # the page asks the picture as it is next
            as_is = []
        src = _source(answer, cache)   # (before it is read: a file changed after this is looked up again next time)
        objs = objects_for(answer, route, ans["key"], read_fn or read_answer)
        if dry:
            written = [(k, len(d), role, True) for k, d, _, _, role in objs]   # (what would be written)
        else:
            written = store(target, ledger, objs, verify, _W.get("fresh", False), _W.get("uploader"))
        rec["bytes"] = sum(n for _, n, _, _ in written)
        rec["objects"] = len(written)
        rec["role"] = written[0][2]
        rec["meta"] = meta_size(objs[0][3])
        wrote = any(w for *_, w in written)
        rec["outcome"] = "marker" if answer.kind == "negative" else ("published" if wrote else "held")
        if had is not None and wrote:
            rec["drift"] = "the target held other bytes or metadata for it"
        if not dry:
            rec["_keep"] = src
        recs.append(rec)
    for rec, had in checks:
        rec["checked"] = True
        why = rec.get("drift") or _differs(rec, had)
        if why:
            rec["drift"] = why
    return recs


def _none_cause():
    """What the workers' resolver says of its last plain none (resolve.none_why), or None: a stand-in resolver without
    it, or one() called with a resolve_fn of its own."""
    why = getattr(_W.get("resolve"), "none_why", None)
    return why() if why else None


def _picked(key, check):
    """Whether a known URL is looked up all the same, as a check on the ledger's answers: one key in check (0: none,
    1: every one), another choice on each run and in each process."""
    if not check:
        return False
    salt = _W.setdefault("salt", os.urandom(4).hex())
    return zlib.crc32((salt + key).encode()) % check == 0


def _differs(rec, had):
    """Why a known URL that was looked up all the same does not answer as the ledger recorded (had), or None."""
    if rec.get("outcome") == "busy":
        return None   # (not known this time: nothing learnt either way)
    if rec.get("outcome") != had["outcome"]:
        return f"recorded {had['outcome']}, the cache now answers {rec.get('outcome')}"
    for k in ("bytes", "objects", "role", "meta"):
        if rec.get(k) != had[k]:
            return f"{k}: recorded {had[k]}, now {rec.get(k)}"
    return None


def _stamp(path):
    """What tells a cache picture has not been made again: its size and modification time (ns), and those of the report
    kept beside it (the same name ending .json, which its X-* header is read from) where there is one."""
    st = os.stat(path)
    out = f"{st.st_size}.{st.st_mtime_ns}"
    try:
        side = os.stat(os.path.splitext(path)[0] + ".json")
        out += f"+{side.st_size}.{side.st_mtime_ns}"
    except OSError:
        pass
    return out


@functools.lru_cache(8)
def _real(path):
    return os.path.realpath(path)


def _source(answer, cache):
    """(path relative to the cache, _stamp) of the cache file a file answer is, so a later run can tell it has not
    changed (Ledger.answer); (None, None) for an answer with no plain file of its own under the cache: a marker, an
    archive member ("<archive.zip>!/<member>"), a file kept elsewhere."""
    path = getattr(answer, "path", None)
    if getattr(answer, "kind", None) != "file" or not path or not cache:
        return None, None
    try:
        rel = os.path.relpath(os.path.realpath(path), _real(cache))
        stamp = _stamp(path)
    except (OSError, ValueError):
        return None, None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        return None, None
    return rel, stamp


def settle(recs, ledger, code=None):
    """Called once every put of recs is done (the uploader drained): records each URL that went through the target for
    the next run (Ledger.keep_answers: what one() recorded, the cache file it read, and the code it was resolved under,
    code_stamp's; nothing with no code), forgets the record of a URL the cache answered none for when it was looked up,
    and takes the working fields "_keep" and "_gone" off the records. A run stopped before this has recorded nothing
    for the batch, and resolves it again."""
    rows, gone = [], []
    for r in recs:
        src = r.pop("_keep", None)
        if r.pop("_gone", None) and r.get("key"):
            gone.append((r["key"],))
        if src is not None and ledger is not None and code is not None and r.get("key") \
                and r.get("outcome") in ("published", "held", "marker"):
            rows.append((r["key"], "marker" if r["outcome"] == "marker" else "held", r["bytes"], r["objects"], r["role"],
                         r.get("meta", 0)) + tuple(src) + (code,))
    if ledger is not None and (rows or gone):
        ledger.keep_answers(rows, gone)
    return recs


SLOW = 60   # s: a resolve (or a unit) slower than this is named on stderr
QUICK = 1.0   # s: a none that came within this is asked again (ask_again); a slower one did work to get there
KEPT = "kept from an earlier publish"   # the reason of a URL the cache answers none for and the target holds
# (a KEPT URL is one the cache this run read cannot answer, so the site goes on serving whatever an earlier publish put
# there, which may be a picture the current code no longer makes, or makes under another name. 12-12: a whole-mission
# check of the live keys found 15,944 size-128 movie frames an earlier publish put in an untagged folder, and 57,008
# rolling pictures of 211 mosaic movies a rename left undrawn, all of which a publish would have kept silently. Each
# is now counted, listed in published.json and named on stderr, and a run that keeps any outside its allowance
# (--keep-held ROUTES, --keep-held-max N) writes no manifest: kept_failure)
KEPT_LISTED = 200   # kept URLs listed in published.json (all are counted)


def held_keys(path):
    """The keys listed in a file, one a line (blank lines and # comments left out): --keep-held-keys."""
    if not path:
        return set()
    with open(path) as fh:
        return {ln.split("#", 1)[0].strip() for ln in fh} - {""}


def kept_failure(recs, routes=(), most=0, keys_ok=()):
    """The run's URLs held only because an earlier publish put them in the target (reason KEPT): (report, failed).
    routes: the routes whose keeping is intended (an --add run from a cache that has not run every phase: 12-01's
    raw-placed and thumb pictures); keys_ok: single keys whose keeping is intended (exact, where a whole route is too
    much); most: how many others are tolerated. report = {count, allowed, by_route, by_unit,
    listed}; failed when the others are more than most."""
    kept = [r for r in recs if r.get("reason") == KEPT]
    routes, keys_ok = set(routes), set(keys_ok)
    others = [r for r in kept if r.get("route") not in routes and r.get("key") not in keys_ok]
    by_route = collections.Counter(r.get("route") or "?" for r in kept)
    by_unit = collections.Counter(str(r.get("unit") or r.get("family")) for r in others)
    report = {"count": len(kept), "allowed": len(kept) - len(others), "unallowed": len(others),
              "routes_allowed": sorted(routes), "keys_allowed": len(keys_ok), "most": most, "by_route": dict(by_route.most_common()),
              "by_unit": dict(by_unit.most_common(50)),
              "listed": [{k: r.get(k) for k in ("url", "key", "route", "unit", "family", "year")} for r in others[:KEPT_LISTED]]}
    return report, len(others) > most
# one URL in this many that the ledger knows is looked up all the same (one(), _picked): a check that the ledger's
# answers are still what the cache gives (0: none)
CHECK = int(os.environ.get("CASSINI_PUBLISH_CHECK", "100"))


def _batch(us):
    out, gave_up = [], {}
    for u in us:
        t0 = time.monotonic()
        out += one(u, gave_up=gave_up.setdefault(u.get("pass"), {}) if u.get("pass") else None)
        took = time.monotonic() - t0
        if took > SLOW:
            print(f"slow unit ({took:.0f} s): {u['family']} {u['urls'][:1]}", file=sys.stderr, flush=True)
    if _W.get("uploader") is not None:
        _W["uploader"].drain()   # every put of the batch done (or its error raised) before its records go back
    return settle(out, _W.get("ledger"), _W.get("code"))


def tables_units(folder, tags):
    """Each WP2 table file as an object under table/<tag>/ (keys.json tables)."""
    tag = tags["table"]
    return [(f"table/{tag}/{rel}", full) for rel, full in table_files(folder)]


def publish_tables(folder, tags, target, ledger, verify, dry, fresh=False, uploader=None):
    recs = []
    files = tables_units(folder, tags) if os.path.isdir(os.path.join(folder, "table")) else None
    if files is None:
        return [{"url": None, "key": None, "family": "table", "year": 0, "outcome": "missing", "bytes": 0,
                 "reason": f"no tables at {folder}/table (WP2's tables phase)"}]
    for key, full in files:
        with open(full, "rb") as fh:
            data = fh.read()
        objs = [(key, data, "application/json", {}, "whole")]
        written = [(key, len(data), "whole", True)] if dry else store(target, ledger, objs, verify, fresh, uploader)
        recs.append({"url": None, "key": key, "family": "table", "year": 0, "bytes": len(data), "objects": 1,
                     "outcome": "published" if written[0][3] else "held"})
    if uploader is not None:
        uploader.drain()
    return recs


def git_commit():
    try:
        return subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "0000000"


def code_stamp():
    """What the ledger's answers are recorded under, and only believed under (Ledger.answer): the commit this code is
    at, with a digest of its uncommitted changes to tracked files when there are any. Which cache file a URL resolves
    to is the code's decision, and a merge can send a URL to another file with no version change while the old file
    stays in the cache as it was (#629 moved the Titan one-pair passes to _o1 folders, #632 moves 22 Titan movies to
    _c1/_c2 folders): the old file's size and time still match, and the ledger would answer the old picture for good.
    So under new code every URL is looked up once, and known again from then on. None when git cannot say (not a
    checkout): then no URL is known."""
    try:
        commit = subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True,
                                         stderr=subprocess.DEVNULL).strip()
        changed = subprocess.check_output(["git", "-C", REPO, "diff", "HEAD", "--binary"], stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        return None
    return commit + ("+" + hashlib.sha256(changed).hexdigest()[:12] if changed else "")


def summary(recs):
    counts = collections.defaultdict(lambda: collections.defaultdict(lambda: {"objects": 0, "bytes": 0}))
    outcomes = collections.Counter()
    roles = collections.Counter()
    missing, refused, busy, expected = [], [], [], collections.Counter()
    meta = collections.defaultdict(list)
    for r in recs:
        outcomes[r["outcome"]] += 1
        if r["outcome"] in ("published", "held", "marker"):
            c = counts[r["family"]][str(r["year"])]
            c["objects"] += r.get("objects", 1)
            c["bytes"] += r["bytes"]
            roles[r.get("role", "whole")] += 1
            if r.get("route"):
                meta[(r["route"], r.get("role", "whole"))].append(r.get("meta", 0))
        elif r["outcome"] == "expected":
            expected[r["reason"]] += 1
        elif r["outcome"] == "missing":
            missing.append({k: r.get(k) for k in ("url", "key", "family", "year", "reason")})
        elif r["outcome"] == "busy":
            busy.append({k: r.get(k) for k in ("url", "key", "family", "year", "reason")})
        elif r["outcome"] == "refused":
            refused.append({k: r.get(k) for k in ("url", "family", "year", "reason")})
    total = {"objects": sum(c["objects"] for f in counts.values() for c in f.values()),
             "bytes": sum(c["bytes"] for f in counts.values() for c in f.values())}
    per_family = {f: {"objects": sum(c["objects"] for c in ys.values()), "bytes": sum(c["bytes"] for c in ys.values())}
                  for f, ys in counts.items()}
    return {"total": total, "families": per_family, "by_year": {f: dict(sorted(ys.items())) for f, ys in sorted(counts.items())},
            "outcomes": dict(outcomes), "storage": dict(roles), "metadata": metadata_sizes(meta),
            "missing": missing, "refused": refused, "busy": busy, "expected": dict(expected)}


def metadata_sizes(meta):
    """Per route and storage (whole, trimmed, sidecar, marker): objects and their metadata bytes, p50, p95 and max,
    against headers.json's budget."""
    out = []
    for (route, role), xs in sorted(meta.items()):
        xs = sorted(xs)
        out.append({"route": route, "storage": role, "objects": len(xs), "p50": xs[len(xs) // 2],
                    "p95": xs[min(len(xs) - 1, int(0.95 * (len(xs) - 1) + 0.5))], "max": xs[-1], "budget": BUDGET})
    return out


def manifest(publish_id, commit, versions, tags, slices_answer, version, counts):
    return {"publish_id": publish_id, "published": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commit": commit, "versions": versions, "families": tags, "slices": slices_answer, "version": version,
            "counts": counts}


def with_revisions(slices_answer, state, tags, publish_id):
    """The slices answer with revisions: {family: {rev: "shard shard ..."}}, every shard whose pictures a publish to
    this target wrote over at the same key under the families' current tags, by the revision of the manifest that first
    named it (this one stamps the run's own). The page asks a picture in a revised shard with x=<rev> (the latest of its
    shards'): a new address for the browser, the same key for the Worker (keys.json drops x), so a browser holding the
    old picture for a year asks again, and every picture in a shard never written over keeps its address and its
    cached copy. Rides on /frames/slices.json, which the page asks once at load, so it costs no request."""
    ledger = Ledger(os.path.join(state, "ledger.sqlite"))
    ledger.stamp_rewrites(rev_of(publish_id))
    return dict(slices_answer, revisions=ledger.revisions(tags))


def published_slices(cache, versions, spans):
    """/frames/slices.json for what was published: what the cache covers (slices.covered) cut to the stretch asked."""
    import slices
    got = slices.covered(cache, versions)
    if spans:
        have = [tuple(s) for s in got["spans"]] if got["spans"] is not None else [(None, None)]
        cut = slices.intersect(slices.merge(have), slices.merge(spans))
        got["spans"] = [list(s) for s in cut]
    return got


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True)
    to = ap.add_mutually_exclusive_group(required=True)
    to.add_argument("--to-dir", help="write the mirror here")
    to.add_argument("--to-r2", action="store_true", help="upload to R2 (credentials from the environment)")
    ap.add_argument("--state", help="ledger and published.json (default <to-dir>.state, or ~/.cassini-publish/<bucket>)")
    ap.add_argument("--site", help="the page folder (data/highlights.json, version.json)")
    ap.add_argument("--tables", help="WP2's tables output (default <cache>/public-tables)")
    ap.add_argument("--years")
    ap.add_argument("--from", dest="since")
    ap.add_argument("--until")
    ap.add_argument("--families", default=",".join(FAMILIES))
    ap.add_argument("--jobs", "--workers", dest="jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--no-manifest", action="store_true", help="publish the objects only (a later --manifest-only "
                    "writes the manifest from the state's published.json)")
    ap.add_argument("--manifest-only", action="store_true", help="write only the manifest, from the last finished "
                    "run's published.json in --state")
    ap.add_argument("--add", action="store_true", help="a chunk added to what this target holds: the manifest's "
                    "timeline covers this stretch and every stretch earlier finished runs to the target published "
                    "(<state>/stretches.json), so a year published before stays on the timeline")
    ap.add_argument("--verify", action="store_true", help="ask the target for every object, past the ledger")
    ap.add_argument("--fresh", action="store_true", help="the target holds only what the ledger in --state records (a "
                    "first upload to an empty bucket): put what the ledger lacks without a HEAD first")
    ap.add_argument("--resolve-all", action="store_true", help="look every URL up in the cache again, also those the "
                    "ledger records as published from a cache file that has not changed since (by default they are "
                    "counted from the ledger: no lookup, read or hash)")
    ap.add_argument("--uploads", type=int, default=None, help="upload threads per process (default 16 for R2, 0 for a "
                    "mirror: puts run in the process itself)")
    ap.add_argument("--keep-held", default="", help="routes (comma separated) whose URLs the cache cannot answer may be "
                    "kept from an earlier publish (an --add run from a cache that has not run every phase); any other "
                    "such URL is a failure (kept_failure)")
    ap.add_argument("--keep-held-keys", default="", help="a file of keys (one a line) whose URLs may be kept from an "
                    "earlier publish: an exact allowance, where --keep-held's whole route is too much")
    ap.add_argument("--keep-held-max", type=int, default=0, help="how many URLs outside --keep-held may be kept from "
                    "an earlier publish before the run writes no manifest (default 0)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="at most this many units per family (a quick look)")
    args = ap.parse_args(argv)

    import prebuild
    import frame_server
    cache = os.path.abspath(args.cache)
    families = [f for f in args.families.split(",") if f]
    unknown = set(families) - set(FAMILIES)
    if unknown:
        ap.error(f"no such family: {', '.join(sorted(unknown))}")
    versions = frame_server.picture_versions()
    tags = keys.family_tags(versions)
    import slices
    asked = prebuild.spans_of(args)
    covered = slices.covered(cache, versions)["spans"]   # None: the cache holds the whole mission
    covered = slices.merge([tuple(s) for s in covered]) if covered is not None else None
    spans = (slices.intersect(slices.merge(asked), covered) if asked and covered is not None
             else asked or covered)
    if spans == []:
        raise SystemExit("the stretch asked holds nothing this cache's slices.json records under these versions")
    if args.to_r2:
        target_spec = "r2:"
        state = args.state or os.path.expanduser(f"~/.cassini-publish/{os.environ.get('R2_BUCKET', 'r2')}")
        make_target(target_spec)   # credentials checked before any work
    else:
        target_spec = "dir:" + os.path.abspath(args.to_dir)
        state = args.state or os.path.abspath(args.to_dir).rstrip("/") + ".state"
    os.makedirs(state, exist_ok=True)
    if args.uploads is None:
        args.uploads = 16 if args.to_r2 else 0
    commit = git_commit()
    publish_id = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + commit[:12]
    if args.manifest_only:
        return manifest_only(args, cache, state, target_spec, publish_id, commit, versions, tags)
    print(f"publish {publish_id}: cache {cache}, stretch {spans or 'the whole mission'}, to {target_spec}", flush=True)
    print("family tags: " + ", ".join(f"{f} {t}" for f, t in tags.items()), flush=True)
    args.code = code_stamp()
    if args.code is None:
        print("git cannot say what code this is: no URL is taken from the ledger, every one is looked up", flush=True)
    elif not (args.dry_run or args.verify or args.resolve_all):
        stale, other = Ledger(os.path.join(state, "ledger.sqlite")).other_code(args.code)
        if stale:
            print(f"the ledger holds {stale} answers recorded under other code ({str(other)[:12]}; this is "
                  f"{args.code[:12]}{'+changes' if '+' in args.code else ''}): each of those URLs is looked up once",
                  flush=True)

    started = time.monotonic()
    work = units(cache, spans, args.site, families, log=lambda m: print(m, flush=True))
    if args.limit:
        seen = collections.Counter()
        kept = []
        for u in work:
            seen[u["family"]] += 1
            if seen[u["family"]] <= args.limit:
                kept.append(u)
        work = kept
    print(f"{len(work)} units, {sum(len(u['urls']) for u in work)} URLs (before Auto center's as-is pictures) "
          f"in {time.monotonic() - started:.0f} s", flush=True)

    recs, checked, drift, asked = lookups(work, args, cache, target_spec, state, tags, publish_id,
                                          log=lambda m: print(m, flush=True))

    target = make_target(target_spec) if not args.dry_run else None
    ledger = Ledger(os.path.join(state, "ledger.sqlite")) if not args.dry_run else None
    if "table" in families:
        recs += publish_tables(args.tables or os.path.join(cache, "public-tables"), tags, target, ledger,
                               args.verify, args.dry_run, args.fresh,
                               Uploader(max(1, args.uploads) * max(1, args.jobs)) if args.uploads and not args.dry_run else None)

    s = summary(recs)
    site = os.path.abspath(args.site) if args.site else None
    on_timeline = stretches_with(state, spans, tags) if args.add else spans
    answer = published_slices(cache, versions, on_timeline)
    if not args.dry_run and not args.no_manifest:
        answer = with_revisions(answer, state, tags, publish_id)
    man = manifest(publish_id, commit, versions, tags, answer,
                   json.loads(json.dumps(frame_server.site_version(site), default=str)),
                   {"total": s["total"], "families": s["families"], "by_year": s["by_year"]})
    man_key = keys.KEYS["manifest"]["key_format"].format(publish_id=publish_id)
    report = dict(s, publish_id=publish_id, manifest_key=man_key, target=target_spec, cache=cache,
                  spans=spans, commit=commit, seconds=round(time.monotonic() - started), partial=False,
                  dry_run=args.dry_run, urls=sum(1 for r in recs if r.get("url")), tags=tags,
                  known=sum(1 for r in recs if r.get("known")), checked=checked, drift=drift[:200],
                  asked_again=dict(asked, changed=asked["changed"][:200], changed_count=len(asked["changed"])),
                  code=args.code)
    held, held_failed = kept_failure(recs, [r for r in args.keep_held.split(",") if r], args.keep_held_max,
                                     held_keys(args.keep_held_keys))
    report["kept"] = held
    if held["count"]:
        print(f"{'PUBLISH FAILURE' if held_failed else 'note'}: {held['count']} URLs the cache cannot answer were kept "
              f"from an earlier publish ({held['allowed']} allowed by --keep-held or --keep-held-keys, {held['unallowed']} "
              f"others, {held['most']} tolerated): by route {held['by_route']}; first passes "
              f"{dict(list(held['by_unit'].items())[:5])}; listed under \"kept\" in published.json", file=sys.stderr,
              flush=True)
    if held_failed:
        # (the objects this run put in the target stay, unserved; no manifest names them, so the site does not switch)
        report["manifest_key"] = None
        report["failed"] = "kept from an earlier publish: " + str(held["unallowed"])
    elif args.no_manifest:
        report["manifest_key"] = None
    elif not args.dry_run:
        store(target, None, [(man_key, json.dumps(man, indent=1).encode(), "application/json", {}, "manifest")])
    if not args.dry_run and not held_failed:
        # (a failed run's stretch is not recorded: a later --add chunk builds its timeline from these records, and
        # would put this stretch's kept pictures in its manifest)
        keep_stretches(state, spans, tags)
    write_json(os.path.join(state, "published.json"), report)
    print(f"done in {time.monotonic() - started:.0f} s: {s['total']['objects']} objects, {s['total']['bytes'] / 1e9:.2f} GB; "
          f"outcomes {s['outcomes']}; storage {s['storage']}; {len(s['missing'])} missing, {len(s['refused'])} refused, "
          f"{len(s['busy'])} still busy (listed in published.json); {report['known']} URLs known from the ledger, not "
          f"looked up again ({checked} more looked up as a check, {len(drift)} of them answered otherwise); "
          f"{asked['urls']} asked again, {len(asked['changed'])} of them answered otherwise the second time", flush=True)
    print(f"published.json: {os.path.join(state, 'published.json')}")
    if held_failed:
        print(f"no manifest written: {held['unallowed']} URLs the cache cannot answer would have gone on serving an "
              "earlier publish's pictures. Draw them, or name their routes with --keep-held (or raise --keep-held-max) "
              "if keeping them is meant", file=sys.stderr)
        return 2
    if args.no_manifest:
        print("no manifest written (--no-manifest): write it with --manifest-only")
        return 0
    if args.dry_run:
        print(f"(dry run, nothing written) the manifest would be {man_key}")
        return 0
    print(man_key)   # the last line: the manifest's key, which WP8 points MANIFEST_KEY at
    return 0


STRETCHES = "stretches.json"   # in the state folder: the stretches finished runs published to its target


def published_stretches(state, tags):
    """[(from, until)] every finished run to this target published under these family tags (None ends: the
    mission's), or [] when there is none (another version's stretches are pictures the manifest's tags do not name)."""
    try:
        with open(os.path.join(state, STRETCHES)) as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return []
    if got.get("tags") != tags:
        return []
    return [tuple(x) for x in got.get("spans", [])]


def keep_stretches(state, spans, tags):
    """Adds a finished run's stretch (spans; None: the whole mission) to the state's record of them."""
    import slices
    had = published_stretches(state, tags)
    write_json(os.path.join(state, STRETCHES),
               {"tags": tags, "spans": [list(x) for x in slices.merge(had + list(spans or [(None, None)]))]})


def stretches_with(state, spans, tags):
    """The timeline of an --add run: this run's stretch and every earlier one published under the same family tags
    (None: the whole mission). A stretch published under other versions is left off: its pictures have other keys."""
    import slices
    had = published_stretches(state, tags)
    merged = slices.merge(had + list(spans or [(None, None)]))
    return None if merged == [(None, None)] else merged


def manifest_only(args, cache, state, target_spec, publish_id, commit, versions, tags):
    """The manifest of the last finished run (its published.json in state), uploaded alone; prints its key last."""
    import frame_server
    try:
        with open(os.path.join(state, "published.json")) as fh:
            last = json.load(fh)
    except (OSError, ValueError):
        raise SystemExit(f"no published.json in {state}: run the publish first")
    if last.get("partial") or last.get("dry_run"):
        raise SystemExit(f"the last run in {state} did not finish (partial or dry run): no manifest for it")
    if last.get("failed"):
        raise SystemExit(f"the last run in {state} failed ({last['failed']}): no manifest for it")
    if last.get("target") != target_spec or last.get("cache") != cache:
        raise SystemExit(f"the last run in {state} published {last.get('cache')} to {last.get('target')}, not this")
    spans = [tuple(s) for s in last["spans"]] if last.get("spans") else None
    site = os.path.abspath(args.site) if args.site else None
    if last.get("tags") != tags:
        raise SystemExit("the picture versions (family tags) changed since the run: publish again first")
    man = manifest(publish_id, commit, versions, tags, with_revisions(published_slices(cache, versions, spans), state, tags,
                                                                      publish_id),
                   json.loads(json.dumps(frame_server.site_version(site), default=str)),
                   {"total": last["total"], "families": last["families"], "by_year": last["by_year"]})
    man_key = keys.KEYS["manifest"]["key_format"].format(publish_id=publish_id)
    store(make_target(target_spec), None, [(man_key, json.dumps(man, indent=1).encode(), "application/json", {}, "manifest")])
    last["manifest_key"] = man_key
    write_json(os.path.join(state, "published.json"), last)
    print(man_key)
    return 0


BUSY_BUDGETS = (30, 120)   # s: the work budgets the URLs resolve() answered busy are asked again with, in turn


def retry_busy(work, recs, args, cache, target_spec, state, tags, publish_id, log=print):
    """The URLs resolve() answered busy, asked again with each of BUSY_BUDGETS in turn (never more): a picture is
    published, a none counts none, and one still busy after the last stays "busy" (listed, nothing uploaded). A unit's
    as-is pictures already recorded are not asked again (they would count twice)."""
    for budget in BUSY_BUDGETS:
        busy = {r["url"] for r in recs if r["outcome"] == "busy"}
        if not busy:
            break
        log(f"{len(busy)} URLs answered busy: asked again with a work budget of {budget} s")
        done = {r["url"] for r in recs if r["outcome"] != "busy"}
        again = []
        for u in work:
            urls = [x for x in u["urls"] + (u.get("as_is") or []) if x in busy]
            if urls:
                again.append(dict(u, urls=urls, as_is=[x for x in (u.get("as_is") or []) if x not in busy and x not in done]))
        recs = [r for r in recs if r["outcome"] != "busy"] + run_units(again, args, cache, target_spec, state, tags,
                                                                      publish_id, budget, recs)
    return recs


def ask_again(work, recs, args, cache, target_spec, state, tags, publish_id, log=print):
    """A none is not believed on one asking. The URLs one() marked "_again" (a none that came within QUICK seconds at
    the usual work budget: a plain none, the server's own 404 for a key the target holds, a none for a URL the ledger
    knows or whose recorded cache file is still there) are asked once more, after everything else and in new worker processes (nothing a first worker remembered of a pass
    is used), each known one looked up and compared with the ledger (check 1). The second answer is the URL's record:
    a picture found now is published, a none stays what it was. A known URL whose check answered none ("drift") is no
    drift when its second answer is what the ledger recorded (compared again, or held: the target has those bytes and
    that report); any other second answer, busy too, leaves the drift standing. A check that answered something else
    than none (another picture, a marker) was written to the target the first time and is never asked again: that
    drift stands. As retry_busy: a unit's as-is pictures already recorded are not asked again; one asked for the
    first time here (the second answer is a marker) that answers none is asked once more in turn.
    On 12-02 six pictures of one pass read as none for a moment while their cache was being merged into: as checks
    they sent a 4 minute run to look up every URL of the year (12.5 minutes); as new pictures they would have been
    left out of the publish.
    Returns (records, {"urls": how many were asked again, "changed": [{url, key, first, then, cause}] of those that
    answered otherwise the second time}): a changed answer says the cache was changing while it was read, or a lookup
    failed in passing; cause is what resolve() said of the first none (resolve.none_why: the file that was not there,
    what the cache does not keep, the error), so the next one names itself."""
    said = lambda r: r["outcome"] + (f": {r['reason']}" if r.get("reason") else "")
    count, twice = {"urls": 0, "changed": []}, set()
    while True:
        # (a second round only for an as-is picture the first round asked for the first time, and got none for)
        doubt = {r["url"]: r for r in recs if r.get("url") and r.get("_again") and r["url"] not in twice}
        for r in recs:
            r.pop("_again", None)
        if not doubt:
            break
        log(f"{len(doubt)} URLs the cache answered none for: asked again")
        twice |= set(doubt)
        rest = [r for r in recs if r.get("url") not in doubt]
        done = {r["url"] for r in rest if r.get("url")}
        again = []
        for u in work:
            urls = [x for x in u["urls"] + (u.get("as_is") or []) if x in doubt]
            if urls:
                again.append(dict(u, urls=urls, as_is=[x for x in (u.get("as_is") or []) if x not in doubt and x not in done]))
        out, changed = [], []
        for r in run_units(again, args, cache, target_spec, state, tags, publish_id, before=rest, check=1):
            first = doubt.get(r["url"])
            if first is not None and first.get("drift") and r["outcome"] == "busy":
                r = first   # (not known this time: the first record stands, drift and all, and is not asked a third time)
            elif first is not None:
                if (r["outcome"], r["bytes"], r.get("reason")) != (first["outcome"], first["bytes"], first.get("reason")):
                    changed.append({"url": r["url"], "key": r["key"], "first": said(first), "then": said(r),
                                    **({"cause": first["cause"]} if first.get("cause") else {})})
                as_recorded = (r.get("checked") and not r.get("drift")) or (
                    r["outcome"] == "held" and r.get("reason") != KEPT and not r.get("known"))
                if first.get("drift") and not r.get("drift") and not as_recorded:
                    r["drift"] = first["drift"]   # (not seen to answer as the ledger recorded: the drift stands)
            out.append(r)
        if changed:
            log(f"{len(changed)} of them answered otherwise the second time (the first: {changed[0]['url']}: "
                f"{changed[0]['first']}{' (' + changed[0]['cause'] + ')' if changed[0].get('cause') else ''}, then "
                f"{changed[0]['then']}). The second answers are the ones published. The "
                "cache was changing while it was read, or a lookup failed in passing: to be sure of every answer this "
                "run looked up, publish again with --resolve-all from a cache nothing is writing to.")
        recs = rest + out
        count = {"urls": count["urls"] + len(doubt), "changed": count["changed"] + changed}
    return recs, count


def lookups(work, args, cache, target_spec, state, tags, publish_id, log=print):
    """Every unit's records as main() gets them: published (run_units), the busy ones asked again with larger budgets
    (retry_busy), the nones asked once more (ask_again); and when a known URL looked up as a check does not answer as
    the ledger recorded (a none: neither time), every URL looked up again, as with --resolve-all.
    Returns (records, how many known URLs were looked up as a check, the drift [{url, key, why}] that sent the run to
    look every URL up again, ask_again's count)."""
    def once():
        recs = run_units(work, args, cache, target_spec, state, tags, publish_id)
        recs = retry_busy(work, recs, args, cache, target_spec, state, tags, publish_id, log)
        recs, asked = ask_again(work, recs, args, cache, target_spec, state, tags, publish_id, log)
        recs = retry_busy(work, recs, args, cache, target_spec, state, tags, publish_id, log)
        for r in recs:
            r.pop("_again", None)   # (a busy round's none: what the work came to, not asked again)
        return recs, asked
    recs, asked = once()
    checked = sum(1 for r in recs if r.get("checked"))
    drift = [{"url": r["url"], "key": r["key"], "why": r["drift"]} for r in recs if r.get("drift")]
    if drift:
        # (a URL the ledger knows was looked up as a check and the cache answers otherwise: its other answers are not
        # taken on trust either. Every URL is looked up again, as with --resolve-all)
        log(f"{len(drift)} of {checked} known URLs looked up as a check do not answer as the ledger recorded "
            f"(the first: {drift[0]['url']}: {drift[0]['why']}). Looking every URL up again.")
        args.resolve_all = True
        recs, more = once()
        asked = {"urls": asked["urls"] + more["urls"], "changed": asked["changed"] + more["changed"]}
    return recs, checked, drift, asked


def run_units(work, args, cache, target_spec, state, tags, publish_id, budget=None, before=(), check=None):
    """Publishes the units year by year in a pool of --jobs processes; returns their records. check: the workers'
    check (one(); ask_again passes 1), CHECK when None."""
    recs, by_year = [], collections.defaultdict(list)
    for u in work:
        by_year[u["year"]].append(u)
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, args.jobs), initializer=_init,
                                                initargs=(cache, target_spec, state, tags, args.verify, args.dry_run,
                                                          budget, getattr(args, "fresh", False),
                                                          getattr(args, "uploads", 0) or 0,
                                                          not getattr(args, "resolve_all", False),
                                                          getattr(args, "code", None), check)) as pool:
        for y in sorted(by_year):
            us = by_year[y]
            size = max(1, min(200, len(us) // (args.jobs * 4) or 1))
            # (a pass's frames stay together in one batch, in order: a route that resolve() gives up on is not asked
            # again for the rest of the pass)
            passes = collections.OrderedDict()
            for u in us:
                passes.setdefault(u.get("pass") or id(u), []).append(u)
            batches, cur = [], []
            for group in passes.values():
                if len(group) > 1:
                    batches.append(group)
                    continue
                cur += group
                if len(cur) >= size:
                    batches.append(cur)
                    cur = []
            if cur:
                batches.append(cur)
            batches.sort(key=len, reverse=True)   # the longest passes first, so they do not finish last
            t0 = time.monotonic()
            for got in pool.map(_batch, batches):
                recs += got
            s = summary([r for r in recs if r["year"] == y])
            print(f"{y}: {s['total']['objects']} objects, {s['total']['bytes'] / 1e6:.1f} MB, "
                  f"outcomes {s['outcomes']} in {time.monotonic() - t0:.0f} s" + (f" (budget {budget} s)" if budget else "")
                  + (" (asked again)" if check is not None else ""), flush=True)
            write_json(os.path.join(state, "published.json"),
                       dict(summary([r for r in before if r["outcome"] != "busy"] + recs), publish_id=publish_id, partial=True))
    return recs


def write_json(path, obj):
    part = path + ".part"
    with open(part, "w") as fh:
        json.dump(obj, fh, indent=1, default=str)
    os.replace(part, path)


if __name__ == "__main__":
    sys.exit(main())
