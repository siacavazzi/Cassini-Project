"""Mosaic colour pictures (obs_mosaic.colour_picture) with a band clipped where another is not: the clipped band is
filled from the bands that are not (calibration.fill_saturated, read near each pixel), so a patch where red clipped
and green did not keeps the colour round it instead of turning pink (North Pole map movie, 175SA NPOLMAP001, red
saturated over 70% of the disk). A picture of frames the camera saturated (camera_clipped) is never held at the white
its tile draws a saturated patch at, and reads its ratio only where every band has the picture. Bands that do not
clip are drawn as before, byte for byte. Synthetic planes.
Run: python web/test_clipped_colour.py"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import obs_mosaic as om  # noqa: E402

u = {"key": ("SATURN", "TEST", "W", 0)}
p = {"display_scale": {"gamma": 1.5}}


def planes(r, g, b):
    return [np.dstack([np.full((200, 200), v, np.uint8) if np.isscalar(v) else v.astype(np.uint8)] * 3
                      + [np.full((200, 200), 255, np.uint8)]) for v in (r, g, b)]


# nothing clipped: as before
r = np.full((200, 200), 230.0); g = np.full((200, 200), 180.0); b = np.full((200, 200), 120.0)
def without(ps):
    keep, om.CLIP_FROM = om.CLIP_FROM, 256
    try:
        return om.colour_picture(u, p, ["RED", "GRN", "BL1"], ps)
    finally:
        om.CLIP_FROM = keep
assert np.array_equal(om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r, g, b)), without(planes(r, g, b)))

# the right half a quarter brighter: red clips there, green and blue do not; the right half keeps the left's colour
r2, g2, b2 = r.copy(), g.copy(), b.copy()
r2[:, 100:] = 255; g2[:, 100:] = 209; b2[:, 100:] = 139   # 1.25 times as bright: red past white
a = om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r2, g2, b2)).astype(float)
left, right = a[100, 30, :3], a[100, 170, :3]
hue = lambda c: c / c.max()
old = without(planes(r2, g2, b2)).astype(float)[100, 170, :3]
now, then = np.abs(hue(left) - hue(right)).max(), np.abs(hue(left) - hue(old)).max()
assert now < then / 2 and now < 0.06, (left, right, old)
print("a band clipped where another is not keeps the colour round it (%s, %s; before %s); ok" % (left, right, old))

# a third of the picture clipped (Saturn 2011, 150SA NHEMMOVIE001): the only place every band reads is the dim part,
# so the ratio the fill reads there drew the clipped part under the bands' own clipped values, green where red alone
# clipped. A clipped band is never drawn under what it read: the bright part stays warm, as bright as its red and
# green read, and meets green's clipping edge without a step
r3 = np.full((200, 200), 150.0); g3 = np.full((200, 200), 150.0); b3 = np.full((200, 200), 165.0)
r3[:, 140:] = 255; g3[:, 140:] = 255; b3[:, 140:] = 215
g3[:, 140:170] = 235   # green just under its clipping here
a = om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r3, g3, b3)).astype(int)
for x in (150, 160, 190):
    c = a[100, x, :3]
    assert c[0] >= 240 and c[0] >= c[1] >= c[2], (x, c)
assert np.abs(a[100, 168, :3] - a[100, 172, :3]).max() < 25, (a[100, 168, :3], a[100, 172, :3])
print("a picture partly clipped stays as bright as its clipped bands read (%s, %s); ok" % (a[100, 150, :3], a[100, 190, :3]))

# most of the picture clipped (the North Pole map movie, 175SA NPOLMAP001: RED saturated over about 70% of the disk):
# too little of red is left to say how bright it was, so its fill takes the colour round it whole, as before the floor
r4 = r3.copy(); g4 = g3.copy(); b4 = b3.copy()
r4[:, 60:] = 255; g4[:, 60:] = 255; b4[:, 60:] = 215; g4[:, 60:110] = 235
a = om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r4, g4, b4)).astype(int)
c = a[100, 100, :3]
assert c[0] < c[1], c
print("a band clipped over most of the picture is filled from the others alone (%s); ok" % (c,))

# a picture of frames the camera saturated (camera_clipped, saturated=True): red saturated over the bright side of a disk (its tile draws that white): the fill is not held at that
# white, so the bright side keeps the dim side's colour, warm and red over green, not a pink patch along red's clipping
# (2014-09-14 NREGMOV001: RED saturated over 40% of every frame, the patch drawn 255/205/155 beside 222/200/151)
r5 = np.tile(np.linspace(150, 222, 200), (200, 1)); g5 = r5 * 0.9; b5 = r5 * 0.68
r5[:, 140:] = 255
g5[:, 140:] = np.linspace(205, 215, 60); b5[:, 140:] = np.linspace(155, 162, 60)
a = om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r5, g5, b5), saturated=True).astype(int)
old = om.colour_picture(u, p, ["RED", "GRN", "BL1"], planes(r5, g5, b5)).astype(int)   # (as drawn before: held)
for x in (150, 170, 190):
    c, o, d = a[100, x, :3], old[100, x, :3], a[100, 130, :3]
    # (the hue of the unclipped side next to it, within 3%; before, red held at white over it)
    assert c[0] >= c[1] >= c[2] and np.abs(hue(c) - hue(d)).max() < 0.03, (x, c, d)
    assert np.abs(hue(o) - hue(d)).max() > 0.06, (x, o, d)
print("a band the camera saturated is filled in the colour round it (%s beside %s; before %s); ok" % (a[100, 170, :3], a[100, 130, :3], old[100, 170, :3]))

# a tile edge beside the clipped band: past the edge red's tile is not there (alpha 0, every band reads 0 there); the
# ratio is read only where every band has the picture, so the clipped band is not filled black (the vivid green stripe
# of the 2012 north storm map movie, 176SA NORSTRM001)
ps = planes(np.where(np.arange(200)[None, :] < 140, 200, 255) + np.zeros((200, 200)), np.full((200, 200), 180.0), np.full((200, 200), 130.0))
ps[0][:, :40, :] = 0   # red's tile does not reach the left fifth
a = om.colour_picture(u, p, ["RED", "GRN", "BL1"], ps, saturated=True).astype(int)
c = a[100, 170, :3]
assert c[0] >= c[1] >= c[2], c
print("a band's missing edge is not read as a ratio of 0 (%s); ok" % (c,))

# which pictures: those of a colour frame the camera saturated over SAT_FILL_LEAST of it or more
assert om.camera_clipped([{"filter": "RED", "saturated": 0.38}, {"filter": "GRN"}], ["RED", "GRN", "BL1"])
assert not om.camera_clipped([{"filter": "RED", "saturated": 0.003}, {"filter": "CL1", "saturated": 0.9}], ["RED", "GRN", "BL1"])
print("pictures of frames the camera saturated are the ones filled unheld; ok")

# two filters (CB3, MT1: green is their mean): one saturated over the bright side of Titan's haze. Green is the mean of
# the filled bands, so the bright side is no greener than its neighbours (it came out mint green: 159TI HIGHRES001)
c1 = np.full((200, 200), 150.0); c2 = np.full((200, 200), 200.0)
c1[:, 100:] = 255; c2[:, 100:] = 215
two = [planes(c1, c1, c1)[0], planes(c2, c2, c2)[0]]
ut = {"key": ("TITAN", "TEST", "N", 0)}
a = om.colour_picture(ut, p, ["CB3", "MT1"], two, saturated=True).astype(int)
l, rr = a[100, 30, :3], a[100, 170, :3]
share = lambda px: px[1] / (px[0] + px[2])
assert abs(share(rr) - share(l)) < 0.03 * share(l), ("bright side greener than its neighbours", l, rr)
print(f"two filters: the middle band is the mean of the filled ones ({a[100, 30, :3]} beside {a[100, 170, :3]}); ok")
