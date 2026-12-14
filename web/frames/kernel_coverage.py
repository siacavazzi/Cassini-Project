"""
Kernel coverage test (Sam 2026-12-12: 1,335 Jupiter pictures of 2001 shipped uncentred because the kernel set had no
Jupiter after 03-07 12:00, and nothing checked that it covers every picture). For every frame of Image_index.csv whose
archive target SPICE can name, with each year's kernels loaded as the pipeline loads them (bootleg_autonav.load_kernels,
extra kernels included): the target's place seen from Cassini at the frame's time (spkpos) and the camera's pointing
(pxform, or the exposure's pointing as find_target looks for it). Prints the gaps by year, target and kind and exits 1
when there is any: run before a build on a new kernel set.

    python web/frames/kernel_coverage.py [--years 2001] [--out gaps.json]
"""
import argparse
import collections
import contextlib
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def main():
    import pandas as pd
    import spiceypy as sp
    import bootleg_autonav as ba
    ap = argparse.ArgumentParser()
    ap.add_argument("--years")
    ap.add_argument("--out")
    args = ap.parse_args()
    index = pd.read_csv(os.path.join(ROOT, "Image_index.csv"), usecols=["path", "IMAGE_MID_TIME", "INSTRUMENT_ID", "TARGET_NAME"],
                        low_memory=False).dropna(subset=["path", "IMAGE_MID_TIME"])
    index["year"] = index["IMAGE_MID_TIME"].str[:4].astype(int)
    years = None
    if args.years:
        a, _, b = args.years.partition("-")
        years = set(range(int(a), int(b or a) + 1))
    gaps, checked = collections.Counter(), 0
    examples = collections.defaultdict(list)
    for year, rows in index.groupby("year"):
        if years and year not in years:
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            ba.unload_kernels()
            ba.load_kernels(year, year)
        for path, mid, inst, target in zip(rows["path"], rows["IMAGE_MID_TIME"], rows["INSTRUMENT_ID"], rows["TARGET_NAME"]):
            try:
                sp.bodn2c(target)
            except Exception:
                continue   # (SKY, UNK: no body to place; the seen rule's business)
            frame = path.rsplit("/", 1)[-1].split(".")[0]
            cam = ba.CAMERA_FRAMES["WAC" if inst == "ISSWA" else "NAC"]
            et = sp.str2et(mid.rstrip("Z"))
            checked += 1
            kind = None
            try:
                sp.spkpos(target, et, "J2000", ba.ABCORR, "CASSINI")
            except Exception as e:
                kind = f"ephemeris: {str(e).split('--')[0].strip().splitlines()[-1] if str(e).strip() else type(e).__name__}"
            if kind is None:
                try:
                    sp.pxform("J2000", cam, et)
                except Exception:
                    if ba.exposure_pointing(et, cam, 1.0) is None:
                        kind = "pointing: no CK at the frame's time"
            if kind:
                key = (year, target, kind[:80])
                gaps[key] += 1
                if len(examples[key]) < 3:
                    examples[key].append(frame)
        print(f"{year}: {sum(v for k, v in gaps.items() if k[0] == year)} gaps", flush=True)
    ba.unload_kernels()
    for (y, t, k), v in sorted(gaps.items()):
        print(f"{y} {t:12s} {v:6d}  {k}  e.g. {', '.join(examples[(y, t, k)])}")
    print(f"{checked} frames checked, {sum(gaps.values())} without coverage")
    if args.out:
        json.dump([{"year": y, "target": t, "kind": k, "frames": v, "examples": examples[(y, t, k)]}
                   for (y, t, k), v in sorted(gaps.items())], open(args.out, "w"), indent=1)
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
