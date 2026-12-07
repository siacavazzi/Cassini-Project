"""Synthetic check of the blank rule (obs_mosaic.blank), which turns a mosaic picture into the server's 404 (the
window keeps its frame) and keeps a mark for it:

1. A small body on black sky is a picture: a crescent covering under 1% of the mosaic (153EN PLMMPMR001's Enceladus)
   left the 99th percentile black, so whole plume movies were kept as blank (2026-12-07).
2. Sky with only specks (stars, hot pixels, a cosmic-ray streak) at the pass's noise level stays blank.
3. The full view (up to 2048) gets the answer its 1024 gets: the same scene drawn twice as large is not called blank
   where the smaller one is a picture, nor the other way round.
4. Marks kept under the old rule are not read (BLANK_MARK changed), so those mosaics are measured again.
Run: python web/test_blank_body.py"""
import os
import sys
import tempfile
import atexit, shutil  # noqa: E401
tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import obs_mosaic as om  # noqa: E402


def canvas(side=1024, cover=0.45):
    a = np.zeros((side, side, 4), np.uint8)
    a[: int(side * cover * 2), :, 3] = 255   # (the placed tiles: part of the canvas)
    return a


def specks(a, n, rng, k=1):
    h = int(np.flatnonzero(a[:, 0, 3]).max()) + 1
    for _ in range(n):
        y, x = rng.integers(0, h - 4 * k), rng.integers(0, a.shape[1] - 4 * k)
        a[y:y + 2 * k, x:x + 2 * k, :3] = rng.integers(40, 256)
    return a


def crescent(a, cx, cy, r):
    m = np.zeros(a.shape[:2], np.uint8)
    cv2.circle(m, (cx, cy), r, 1, -1)
    cv2.circle(m, (cx - r // 3, cy), r, 0, -1)
    a[m > 0, :3] = 200
    return a


rng = np.random.default_rng(7)

# 1. a crescent of radius 40 on black (0.3% of the covered area): a picture, though the old rule called it blank
a = crescent(canvas(), 400, 300, 40)
cov = a[..., 3] > 0
assert np.percentile(a[..., :3].max(2)[cov], 99) <= om.BLANK_LEVEL, "the case the old rule got wrong"
assert not om.blank(Image.fromarray(a, "RGBA"))

# 2. star fields, hot pixels and a streak only: blank
star = specks(canvas(), 1500, rng)
assert om.blank(Image.fromarray(star, "RGBA"))
streak = canvas()
streak[100:400, 500:502, :3] = 255
assert om.blank(Image.fromarray(streak, "RGBA"))
assert om.blank(Image.fromarray(canvas(), "RGBA"))           # nothing above black
assert om.blank(Image.fromarray(np.zeros((64, 64, 4), np.uint8), "RGBA"))   # nothing placed

# 3. the same scenes at 2048 (a full view): the same answers
big = cv2.resize(crescent(canvas(), 400, 300, 40), (2048, 2048), interpolation=cv2.INTER_NEAREST)
assert not om.blank(Image.fromarray(big, "RGBA"))
big_star = cv2.resize(star, (2048, 2048), interpolation=cv2.INTER_NEAREST)
assert om.blank(Image.fromarray(big_star, "RGBA"))
# specks a 1024 picture holds just over the percentile line: at 2048 (each speck still 2 px, drawn finer) the old rule
# called it blank; brought down to OUT it is the picture its 1024 is
dense = specks(canvas(2048), 9000, rng)
small = cv2.resize(dense, (1024, 1024), interpolation=cv2.INTER_AREA)
assert om.blank(Image.fromarray(dense, "RGBA")) == om.blank(Image.fromarray(small, "RGBA"))

# 4. an old mark is not read; the new one is
d = tempfile.mkdtemp()
p = os.path.join(d, "lap-1-abc.webp")
open(os.path.join(d, "lap-1-abc.blank"), "w").close()
assert not om.is_blank(p), "a mark of the old rule is measured again"
open(p[:-len(".webp")] + om.BLANK_MARK, "w").close()
assert om.is_blank(p)
print("ok")
