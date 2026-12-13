#!/usr/bin/env python3
"""
The radiation Cassini flew through, for the Geiger counter in Sound (sound.html): one byte per 10 minutes of the
Saturn tour, from NASA's archive of MIMI/LEMMS readings. Written once, committed, served as a static file.

  python web/cassini-os/src/make_radiation.py [--cache DIR] [--jobs 6]

Source: PDS Planetary Plasma Interactions node, bundle urn:nasa:pds:cassini-mimi-lemms-cal, collection
data-accumulation-rates-avg-1min (one CSV a day, 2004-01-01 .. 2017-09-15, ~6.8 GB in all). Each day is read and
dropped unless --cache keeps it.

The number: R = E4 x 3,960 keV + P7 x 46,801 keV, about the particles per cm^2 s sr of electrons at 0.79-4.75 MeV
and ions at 12-59 MeV: the penetrating particles that also strike the camera's CCD (evidence/geiger/summary.md: rank
correlation 0.79 with the specks in raw frames, 0.69 in the served pictures). A lone glitch (a minute over 1e5 and
more than 1000x both its neighbours) is dropped. Each 10-minute bin is the mean of its minutes.

Output web/cassini-os/radiation/lemms-10min.bin: byte i covers UTC start + i x 600 s; 0 = no reading,
1..255 = 1 + log10(R) / 6 x 254 (R under 1 is 1, over 1e6 is 255). And lemms-10min.json with start, step, count.
"""
import argparse, concurrent.futures as cf, datetime as dt, gzip, json, os, re, sys, urllib.request
import numpy as np

BASE = "https://pds-ppi.igpp.ucla.edu/data/cassini-mimi-lemms-cal/data-accumulation-rates-avg-1min/"
START = dt.datetime(2004, 1, 1, tzinfo=dt.timezone.utc)
END = dt.datetime(2017, 9, 16, tzinfo=dt.timezone.utc)
STEP = 600
WIDTH = {"E4": 4750 - 790, "P7": 58902 - 12101}       # keV: intensity x channel width ~ particles / cm^2 s sr
LOG_MAX = 6.0
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "radiation")
UA = {"User-Agent": "cassini-os radiation build (python urllib)"}


def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except Exception:
            if k == tries - 1:
                raise


def days():
    """{yyyyddd: url} of each day's newest version"""
    out = {}
    for y in range(START.year, END.year + 1):
        html = get(f"{BASE}{y}/").decode("utf-8", "replace")
        for name, d, v in re.findall(r'href="(?:[^"]*/)?(LACCAVG0_1MIN_(\d{7})_(\d\d)\.CSV)"', html):
            if d not in out or v > out[d][1]:
                out[d] = (f"{BASE}{y}/{name}", v)
    return {d: u for d, (u, _) in out.items()}


def minutes(text):
    """[(unix seconds, E4, P7)] of a day's CSV (fill and unreadable values as nan)"""
    lines = text.splitlines()
    head = lines[0].replace('"', "").split(",")
    iu, ie, ip = head.index("UTC"), head.index("E4"), head.index("P7")
    rows = []
    for line in lines[1:]:
        p = line.split(",")
        if not p[0].startswith('"sci'):
            continue
        try:
            t = dt.datetime.strptime(p[iu].strip('"')[:17], "%Y-%jT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp()
        except ValueError:
            continue
        v = []
        for i in (ie, ip):
            try:
                x = float(p[i])
            except ValueError:
                x = np.nan
            v.append(np.nan if x < -1e30 else x)
        rows.append((t, *v))
    return rows


def despike(x):
    """drop a lone glitch: over 1e5 and more than 1000x the larger of its two neighbours"""
    pad = np.pad(np.nan_to_num(x), 1, mode="edge")
    nb = np.maximum(pad[:-2], pad[2:])
    y = x.copy()
    y[(x > 1e5) & (x > 1000 * np.maximum(nb, 1.0))] = np.nan
    return y


def index(t, e4, p7):
    """R per minute (nan: no reading in either channel, or a glitch in one)"""
    e0, p0 = np.clip(e4, 0, None) * WIDTH["E4"], np.clip(p7, 0, None) * WIDTH["P7"]
    e, p = despike(e0), despike(p0)
    r = np.nan_to_num(e) + np.nan_to_num(p)
    r[(np.isnan(e) & np.isnan(p)) | (np.isnan(e) & ~np.isnan(e0)) | (np.isnan(p) & ~np.isnan(p0))] = np.nan
    return r


def encode(r):
    """bytes of R (nan = 0)"""
    b = np.zeros(len(r), np.uint8)
    ok = ~np.isnan(r)
    b[ok] = 1 + np.round(np.clip(np.log10(np.maximum(r[ok], 1.0)), 0, LOG_MAX) / LOG_MAX * 254).astype(np.uint8)
    return b


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    ap.add_argument("--cache", help="keep the day files here (and read them from here when present)")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    listing = days()
    print(f"{len(listing)} days listed", file=sys.stderr)

    def one(item):
        d, url = item
        path = a.cache and os.path.join(a.cache, os.path.basename(url))
        if path and os.path.exists(path):
            body = open(path, "rb").read()
        else:
            body = get(url)
            if path:
                os.makedirs(a.cache, exist_ok=True)
                open(path + ".part", "wb").write(body)
                os.replace(path + ".part", path)
        return minutes(body.decode("ascii", "replace"))

    rows, done = [], 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for got in ex.map(one, sorted(listing.items())):
            rows += got
            done += 1
            if done % 200 == 0:
                print(f"{done}/{len(listing)} days", file=sys.stderr)
    m = np.array(sorted(rows), dtype=np.float64)
    r = index(m[:, 0], m[:, 1], m[:, 2])
    n = int((END - START).total_seconds() // STEP)
    k = ((m[:, 0] - START.timestamp()) // STEP).astype(np.int64)
    use = (k >= 0) & (k < n) & ~np.isnan(r)
    total = np.bincount(k[use], weights=r[use], minlength=n)
    count = np.bincount(k[use], minlength=n)
    mean = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    b = encode(mean)
    os.makedirs(OUT, exist_ok=True)
    b.tofile(os.path.join(OUT, "lemms-10min.bin"))
    meta = {"start": START.strftime("%Y-%m-%dT%H:%M:%S"), "step": STEP, "count": n, "log10_max": LOG_MAX,
            "value": "0 = no reading; else 1 + log10(R)/log10_max*254, R = E4*3960 + P7*46801 (particles / cm2 s sr)",
            "source": "NASA PDS PPI, urn:nasa:pds:cassini-mimi-lemms-cal, data-accumulation-rates-avg-1min"}
    json.dump(meta, open(os.path.join(OUT, "lemms-10min.json"), "w"), indent=1)
    print(f"{n} bins, {int((b > 0).sum())} with readings, {len(b)} bytes raw, {len(gzip.compress(b.tobytes(), 9))} gzipped,"
          f" max R {np.nanmax(mean):.3g}", file=sys.stderr)


if __name__ == "__main__":
    main()
