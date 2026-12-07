"""Synthetic check of the blank rule (obs_mosaic.blank), which turns a mosaic picture into the server's 404 (the
window keeps its frame) and keeps a mark for it:

1. A small moon on black sky is a picture: a body covering under 1% of the mosaic (Mimas 185MI MIPLUME001,
   Hyperion 025HY GEOLOG004) left the 99th percentile black, so those mosaics were kept as blank (2026-12-07).
2. Sky with only specks (stars, hot pixels, a cosmic-ray streak) stays blank, and so does a faint subject the pass's
   shared scale crushes (a dim glow or a thin dim crescent: plumes, the E ring, Titan's haze): the frame shows it.
3. The full view (up to 2048) finds the body its 1024 finds.
   A body blown out on the pass's scale (a flat white core over BODY_CLIP of its width: Mimas 015OT, Helene 027HE)
   stays blank; a moon with a small white highlight (Iapetus' nav frames) is a picture.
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

# 1. a lit moon of radius 30 on black (0.4% of the covered area): a picture, though the old rule called it blank
a = canvas()
cv2.circle(a, (400, 300), 30, (200, 200, 200, 255), -1)
cov = a[..., 3] > 0
assert np.percentile(a[..., :3].max(2)[cov], 99) <= om.BLANK_LEVEL, "the case the old rule got wrong"
assert not om.blank(Image.fromarray(a, "RGBA"))

# 2. star fields, hot pixels, a streak, a dim glow and a thin dim crescent: blank (the frame shows them better)
star = specks(canvas(), 1500, rng)
assert om.blank(Image.fromarray(star, "RGBA"))
streak = canvas()
streak[100:400, 500:502, :3] = 255
assert om.blank(Image.fromarray(streak, "RGBA"))
glow = canvas()
cv2.circle(glow, (500, 300), 25, (30, 30, 30, 255), -1)   # (below BODY_LEVEL: a plume's or the E ring's light)
assert om.blank(Image.fromarray(glow, "RGBA"))
assert om.blank(Image.fromarray(crescent(canvas(), 400, 300, 40), "RGBA"))   # (6 px thick: a faint limb)
assert om.blank(Image.fromarray(canvas(), "RGBA"))           # nothing above black
assert om.blank(Image.fromarray(np.zeros((64, 64, 4), np.uint8), "RGBA"))   # nothing placed

# 3. the same scenes at 2048 (a full view): the same answers
big = cv2.resize(a, (2048, 2048), interpolation=cv2.INTER_NEAREST)
assert not om.blank(Image.fromarray(big, "RGBA"))
big_star = cv2.resize(star, (2048, 2048), interpolation=cv2.INTER_NEAREST)
assert om.blank(Image.fromarray(big_star, "RGBA"))

# a blown-out body: a lit disk whose middle is flat white over half its radius (the camera saturated it, or its
# frames were brighter than the pass's white): blank, the frame shows it better
blown = canvas()
cv2.circle(blown, (400, 300), 30, (150, 150, 150, 255), -1)
cv2.circle(blown, (400, 300), 15, (255, 255, 255, 255), -1)
assert om.blank(Image.fromarray(blown, "RGBA"))
assert om.blank(Image.fromarray(cv2.resize(blown, (2048, 2048), interpolation=cv2.INTER_NEAREST), "RGBA"))
# a moon with a small white highlight (a fifth of its radius, near its limb): a picture
lit = canvas()
cv2.circle(lit, (400, 300), 30, (150, 150, 150, 255), -1)
cv2.circle(lit, (415, 300), 5, (255, 255, 255, 255), -1)
assert not om.blank(Image.fromarray(lit, "RGBA"))
assert not om.blank(Image.fromarray(cv2.resize(lit, (2048, 2048), interpolation=cv2.INTER_NEAREST), "RGBA"))

# 4. an old mark is not read; the new one is
d = tempfile.mkdtemp()
p = os.path.join(d, "lap-1-abc.webp")
open(os.path.join(d, "lap-1-abc.blank"), "w").close()
assert not om.is_blank(p), "a mark of the old rule is measured again"
open(p[:-len(".webp")] + om.BLANK_MARK, "w").close()
assert om.is_blank(p)
print("ok")
