#!/usr/bin/env python3
"""
A mosaic movie frame before its pass has drawn any tile (the 2000 Jupiter ATM 2x2s' first laps, the PORTRAIT's
polarizer frames) is no picture of an exported film: the film never falls back to that frame's raw tile (a full-size
grey tile flashing between whole-disk mosaics), and never repeats a frame for it (Sam, 2026-11-17). The picture
before it simply lasts longer, as for a frame whose tile changes nothing (rolling_same).

export.py's own render is run with a stand-in Pictures whose rolling tries answer "no tile yet" for some frames;
the film is decoded and checked: no such frame's raw tile in it, no frame the same as the one before, the frame
before each such run lasting through it, the film as long as the plan.

  python web/test_export_no_tile.py
"""
import atexit
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "frames"))
import export  # noqa: E402

SIZE = 128
T0 = 958000000   # 2000-05


def picture(seed, w=SIZE, h=SIZE):
    r = np.random.default_rng(seed)
    rgb = r.integers(0, 255, 3) * np.ones((h, w, 3)) * .6 + np.mgrid[0:h, 0:w][1][..., None] * (90 / w)
    return np.dstack([np.clip(rgb, 0, 255), np.full((h, w), 255)]).astype(np.uint8)


class Stand(export.Pictures):
    """Pictures with made-up pictures; rolling frames listed in empty have no tile placed yet."""

    def __init__(self, files, empty):
        super().__init__(None)
        self.files, self.empty, self.asked = files, empty, []

    def no_tile(self, arg):
        self.asked.append(arg)
        return arg in self.empty

    def make(self, kind, arg, size):
        src = export.source(kind, arg)
        if kind == "rolling" and arg in self.empty:   # the frame server's 404 "no tile placed yet"
            raise FileNotFoundError("no tile placed yet")
        if src not in self.files:
            return None
        out = io.BytesIO()
        Image.fromarray(self.files[src], "RGBA").save(out, "PNG")
        return out.getvalue(), {"rolling": "mosaic movie", "processed": "processed"}[kind]


if not (os.path.exists(export.FFMPEG) or shutil.which(export.FFMPEG)):
    print(f"skipped: no ffmpeg at {export.FFMPEG} (CASSINI_FFMPEG)")
    sys.exit(0)



def decoded(path, w, h):
    """Every frame of the video once, as stored, and each one's time (as test_export_no_repeats.decoded)."""
    raw = subprocess.run([export.FFMPEG, "-v", "error", "-i", path, "-fps_mode", "passthrough", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    probe = export.FFMPEG.replace("ffmpeg", "ffprobe")
    info = json.loads(subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "frame=pts_time:format=duration", "-of", "json", path],
                                     capture_output=True, text=True, check=True).stdout)
    return fr, info


def repeats(fr):
    return [k for k in range(1, len(fr)) if np.abs(fr[k].astype(np.int16) - fr[k - 1]).mean() < 1.0]


for fps in (24, "auto"):
    pics, files, empty, t = [], {}, set(), T0
    for n in range(24):
        fid = f"N{T0 + n}_1"
        t += [40, 12, 300, 25][n % 4]
        # frames 0-3: a plain pass; 4-19: a mosaic movie whose first lap (4-9) and a later run (14-15) place no tile
        mm = 4 <= n < 20
        tries = [("rolling", fid), ("processed", fid)] if mm else [("processed", fid)]
        if mm and (n < 10 or n in (14, 15)):
            empty.add(fid)
        files[export.source("rolling", fid)] = picture(n)
        files[export.source("processed", fid)] = picture(1000 + n)   # the raw tile: never in the film for an empty frame
        pics.append({"id": fid, "cam": "N", "t": float(t), "target": "JUPITER", "filters": "CL1/CL2",
                     "obs": "ISS_C23JU_ATM2X2" if mm else "ISS_C23JU_MAPPING", "nm": 650, "try": tries})
    export.timing(pics, fps)
    rate = export.rate_of(fps)
    opt = {"cams": "N", "size": SIZE, "caption": False, "fps": fps, "movie": {}, "sound": False}
    plan = {"pictures": pics, "count": len(pics), "seconds": round(sum(e["frames"] for e in pics) / rate, 2),
            "frames": sum(e["frames"] for e in pics), "rate": rate, "width": export.width(opt),
            "height": export.height(opt)}
    path = os.path.join(tempfile.mkdtemp(), "film.mp4")
    stand = Stand(files, empty)
    made = export.render(opt, plan, stand, path, workers=2)
    fr, info = decoded(path, plan["width"], plan["height"])
    times = [float(f["pts_time"]) for f in info["frames"]]
    length = float(info["format"]["duration"])
    shown = [e for e in pics if e["id"] not in empty]
    print(f"fps {fps}: {len(pics)} pictures ({len(empty)} with no tile), {len(fr)} frames in the video, "
          f"{length:.3f} s (plan {sum(e['frames'] for e in pics) / rate:.3f} s), made as {made}")
    assert made.get("no tile yet") == len(empty), made
    assert "processed" not in made or made["processed"] == 8, made          # only the plain passes' own frames (0-3, 20-23)
    assert not repeats(fr), repeats(fr)
    assert len(fr) == len(shown), (len(fr), len(shown))
    assert all(abs(a - e["at"]) < 0.5 / rate for a, e in zip(times, shown)), list(zip(times, [e["at"] for e in shown]))
    assert abs(length - plan["frames"] / rate) < 0.5 / rate, (length, plan["frames"] / rate)
    # no raw tile of an empty frame anywhere in the film
    raws = [np.asarray(Image.fromarray(files[export.source("processed", f)][..., :3]).convert("RGB"))
            for f in empty]
    for k, f in enumerate(fr):
        for r in raws:
            assert np.abs(f[:SIZE, :SIZE].astype(np.int16) - r).mean() > 4, f"frame {k} is a raw tile"
print("ok")
