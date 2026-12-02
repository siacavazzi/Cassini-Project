"""One alignment's repeats worked out once (image_correction._once): while align_with_masks matches, the edges of each
frame it was given and each _agreement of them are kept and handed back, and guided_shift works the edges out only when
the frames themselves did not match. The answers must be those of the forms this replaced, to the bit: the shifts,
how each was found, the moved frames and masks; and the frames given are never written to.
Synthetic frames through every fallback (phase, SPICE's guess, stars, edges, checked on edges, limb, ridge, as taken,
nothing to fringe, not aligned), as pairs (a stabilization chain's links, a mosaic's tiles) and as sets of three (a
colour set, _loop). Run: python web/test_align_once.py"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import numpy as np  # noqa: E402
import cv2  # noqa: E402
import image_correction as ic  # noqa: E402

N = 640
rng = np.random.default_rng(11)
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
RADII, WIDTHS, AMPS = rng.uniform(900, 2600, 90), rng.uniform(2, 10, 90), rng.uniform(-0.3, 0.4, 90)
STARS = rng.uniform(20, N - 20, (60, 2))
SPOTS = [(rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(0.03, 0.12), rng.uniform(-0.25, 0.25))
         for _ in range(40)]


def bgr(img):
    return cv2.cvtColor(np.clip(img * 160, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def rings(dx, dy, band, noise=0.02):
    """Ringlets at a low opening angle (their detail runs one way), brighter in one band, another glow in each"""
    r = np.hypot(xx - N / 2 - dx, (yy - 1.5 * N - dy) * 2.5)
    img = 0.5 + sum(a * np.exp(-((r - c) / w) ** 2) for c, w, a in zip(RADII, WIDTHS, AMPS))
    img = img * (1.0 if band else 0.7) + (0.15 * xx / N if band else 0.15 * (1 - yy / N))
    return bgr(img + rng.normal(0, noise, img.shape))


def disk(dx, dy, band, radius=0.3, noise=0.01):
    """A moon on a black sky: spots on it in one band, a bare shaded disk in the other (only its limb is alike)"""
    cx, cy, r = N / 2 + dx, N / 2 + dy, radius * N
    d = np.hypot(xx - cx, yy - cy)
    img = np.clip((r - d) / 2, 0, 1) * (0.9 - 0.4 * (xx - cx) / r * (1 if band else -1))
    if band == 0:
        for sx, sy, sr, a in SPOTS:
            img += a * np.exp(-(((xx - cx - sx * r) ** 2 + (yy - cy - sy * r) ** 2) / (sr * r) ** 2)) * (d < r)
    return bgr(img + rng.normal(0, noise, img.shape))


def stars(dx, dy, noise=0.01):
    img = np.zeros((N, N), np.float32)
    for x, y in STARS:
        img += 1.2 * np.exp(-((xx - x - dx) ** 2 + (yy - y - dy) ** 2) / 1.5)
    return bgr(img + 0.08 + rng.normal(0, noise, img.shape))


def haze(level, noise=0.004):
    """A frame-filling featureless haze (nothing a few pixels' error would fringe)"""
    return bgr(level + 0.05 * xx / N + rng.normal(0, noise, (N, N)))


def edge(dx, dy, band, noise=0.01):
    """One straight ring edge across cloud tops (ridge_shift's case): sharp across, nothing along"""
    across = np.clip((xx * 0.3 + yy - 0.6 * N - dy - 0.3 * dx) / 1.5, -50, 50)
    img = 0.35 + 0.4 / (1 + np.exp(-across)) * (1.0 if band else 0.6) + (0.1 * yy / N if band else 0)
    return bgr(img + rng.normal(0, noise, img.shape))


def glow(dx, dy, striped):
    """A soft glow on a black sky, and the same place striped: phase correlation and the edges find nothing, and the
    sky's noise passes for stars (a star fit, believed or thrown out by the edges)"""
    d = np.hypot(xx - N / 2 - dx, yy - N / 2 - dy)
    img = 0.9 * np.exp(-(d / 60) ** 4) * (0.6 + 0.4 * np.sin(xx / 3.0)) if striped else 0.9 * np.exp(-(d / 60) ** 2)
    return bgr(img + rng.normal(0, 0.01, img.shape))


FULL = np.ones((N, N), bool)
CUT = FULL.copy()
CUT[:, :40] = False   # (a frame with truncated columns)

sky = bgr(np.clip(rng.normal(0.12, 0.02, (N, N)), 0, 1))
# (frames, masks, guess, within, on_disk)
CASES = {
    "rings, weak": ([rings(0, 0, 0), rings(9, -8, 1)], [FULL, FULL], None, None, None),
    "rings, weak, SPICE near": ([rings(0, 0, 0), rings(9, -8, 1)], [FULL, FULL], [None, (13.0, -4.0)], None, None),
    "rings, SPICE far": ([rings(0, 0, 0), rings(9, -8, 1)], [FULL, CUT], [None, (60.0, 40.0)], None, None),
    "rings, lined up": ([rings(0, 0, 0), rings(0, 0, 1)], [FULL, FULL], None, None, None),
    "rings against sky": ([rings(0, 0, 0), sky], [FULL, FULL], None, None, None),
    "rings against sky, SPICE": ([rings(0, 0, 0), sky], [FULL, FULL], [None, ic.Guess(6.0, 2.0, (5.0, 2.0))], None, None),
    "moon, same band": ([disk(0, 0, 0), disk(14, -6, 0)], [FULL, FULL], None, None, None),
    "moon, limb only": ([disk(0, 0, 0), disk(11, 7, 1)], [FULL, FULL], None, None, None),
    "moon, limb only, SPICE": ([disk(0, 0, 0), disk(11, 7, 1)], [CUT, FULL], [None, (9.0, 9.0)], None, None),
    "moon cut by the frame": ([disk(-0.42 * N, 0, 0), disk(-0.42 * N + 9, 5, 1)], [FULL, FULL], [None, (8.0, 4.0)], None, None),
    "stars": ([stars(0, 0), stars(7, -12)], [FULL, FULL], None, None, None),
    "stars, SPICE": ([stars(0, 0), stars(7, -12)], [FULL, FULL], [None, (5.0, -10.0)], None, None),
    "haze": ([haze(0.5), haze(0.4)], [FULL, FULL], [None, (3.0, 1.0)], None, [True, True]),
    "haze off the disk": ([haze(0.5), haze(0.4)], [FULL, FULL], None, None, None),
    "ring edge": ([edge(0, 0, 0), edge(4, 9, 1)], [FULL, FULL], [None, (5.0, 8.0)], None, None),
    "ring edge, no SPICE": ([edge(0, 0, 0), edge(4, 9, 1)], [FULL, FULL], None, None, None),
    "ring edge, SPICE says none": ([edge(0, 0, 0), edge(4, 9, 1)], [FULL, FULL], [None, (0.0, 0.0)], None, None),
    "glow, a star fit": ([glow(0, 0, 0), glow(40, 35, 1)], [FULL, FULL], None, None, None),
    "glow, a star fit thrown out": ([glow(0, 0, 0), glow(20, -15, 1)], [FULL, FULL], None, None, None),
    "tiles, 12 px": ([rings(0, 0, 0), rings(4, -3, 0)], [FULL, CUT], None, 12, None),
    "tiles, 12 px, edges only": ([disk(0, 0, 0), disk(5, 4, 1)], [FULL, FULL], None, 12, None),
    "tiles, 12 px, nothing": ([rings(0, 0, 0), sky], [FULL, FULL], None, 12, None),
    "set of three, moon": ([disk(0, 0, 0), disk(11, 7, 1), disk(-6, 9, 0)], [FULL, FULL, FULL],
                           [None, (10.0, 8.0), (-5.0, 8.0)], None, None),
    "set of three, rings": ([rings(0, 0, 0), rings(9, -8, 1), rings(-5, 6, 1)], [FULL, CUT, FULL], None, None, None),
    "set of three, one sky": ([rings(0, 0, 0), rings(9, -8, 1), sky], [FULL, FULL, FULL],
                              [None, (8.0, -7.0), (2.0, 2.0)], None, None),
    "set of three, loop open": ([disk(0, 0, 0), disk(11, 7, 1), stars(3, 3)], [FULL, FULL, FULL],
                                [None, (30.0, -20.0), (0.0, 0.0)], None, None),
    "set of three, haze": ([haze(0.5), haze(0.4), rings(0, 0, 1)], [FULL, FULL, FULL],
                           [None, (3.0, 1.0), (1.0, 1.0)], None, [True, True, True]),
}


# ---- the forms this replaced (main c89fb634), kept here to compare with -------------------------------------------
def edges_before(im):
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im
    gray = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 1.5)
    mag = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    mag = np.clip(mag * 255.0 / max(np.percentile(mag, 99.5), 1e-6), 0, 255).astype(np.uint8)
    return cv2.cvtColor(mag, cv2.COLOR_GRAY2BGR)


def agreement_before(im1, im2, mask1, mask2, shift):
    a = ic.edges(im1)[..., 0].astype(np.float32)
    b = ic.edges(ic.shift_image(im2, *shift))[..., 0].astype(np.float32)
    both = mask1 & (ic.shift_image(mask2.astype(np.float32), *shift) > 0.99)
    both = cv2.erode(both.astype(np.uint8), np.ones((9, 9), np.uint8), borderValue=0) > 0
    if both.sum() < 100:
        return -1.0
    a, b = a[both] - a[both].mean(), b[both] - b[both].mean()
    return float((a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def guided_before(im1, im2, guess, window=ic.GUESS_WINDOW, weak=False):
    gx, gy = float(guess[0]), float(guess[1])
    if np.hypot(gx, gy) > ic.GUESS_MAX:
        return None, "not aligned"
    moved = ic.shift_image(im2, gx, gy)
    for how, a, b in (("phase", im1, moved), ("edges", ic.edges(im1), ic.edges(moved))):
        found = ic.find_shift(a, b, window, ic.GUESS_RESPONSE)
        if found is not None:
            dx, dy = gx + found[0], gy + found[1]
            if how == "edges" and abs(dx) < 0.25 and abs(dy) < 0.25:
                continue
            return (dx, dy), how + " near SPICE"
    found = ic.centroid_shift(im1, im2)
    if found is not None and np.hypot(found[0] - gx, found[1] - gy) <= window:
        return found, "centroid near SPICE"
    if weak:
        pa = ic.find_shift(im1, moved, window, ic.GUESS_WEAK)
        pe = ic.find_shift(ic.edges(im1), ic.edges(moved), window, ic.GUESS_WEAK) if pa is not None else None
        if pe is not None and np.hypot(pa[0] - pe[0], pa[1] - pe[1]) <= ic.WEAK_AGREE:
            return (gx + (pa[0] + pe[0]) / 2, gy + (pa[1] + pe[1]) / 2), "phase and edges near SPICE"
    return None, "not aligned"


NOW = {"edges": ic.edges, "_agreement": ic._agreement, "guided_shift": ic.guided_shift}
BEFORE = {"edges": edges_before, "_agreement": agreement_before, "guided_shift": guided_before}
sha = lambda a: hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
made = []   # one entry per edge picture really worked out (edges' own cv2.magnitude: nothing else here calls it)
magnitude = cv2.magnitude


def counted(*a, **k):
    made.append(1)
    return magnitude(*a, **k)


def run(case, forms, locked=False):
    """One align_with_masks through forms (the three functions above), on copies of the case's frames (locked:
    read-only, so anything writing to them fails): what it answers, as bytes and text, and how many edge pictures and
    agreements it worked out"""
    frames, masks, guess, within, on_disk = CASES[case]
    frames, masks = [f.copy() for f in frames], [m.copy() for m in masks]
    for a in frames + masks:
        a.flags.writeable = not locked
    seen = [sha(a) for a in frames + masks]
    for name, f in forms.items():
        setattr(ic, name, f)
    agreed = []
    inner = "_agreement_of" if forms is NOW else "_agreement"
    whole = getattr(ic, inner)
    setattr(ic, inner, lambda *a: (agreed.append(1), whole(*a))[1])
    del made[:]
    cv2.magnitude = counted
    out = sys.stdout
    sys.stdout = open(os.devnull, "w")   # (find_shift says each failure aloud)
    try:
        how, found = [], []
        imgs, moved = ic.align_with_masks(list(frames), list(masks), 0, how, found=found, guess=guess, within=within,
                                          on_disk=on_disk)
    finally:
        sys.stdout.close()
        sys.stdout = out
        cv2.magnitude = magnitude
        setattr(ic, inner, whole)
        for name, f in NOW.items():
            setattr(ic, name, f)
    assert getattr(ic._ONCE, "keep", None) is None, "the keep outlived its alignment"
    assert seen == [sha(a) for a in frames + masks], f"{case}: a frame or mask given was written to"
    return {"how": how, "found": repr(found), "imgs": [sha(i) for i in imgs], "masks": [sha(m) for m in moved],
            "edges": len(made), "agreements": len(agreed)}


ways, total = set(), {"before": [0, 0], "now": [0, 0]}
for case in CASES:
    before, now, locked = run(case, BEFORE), run(case, NOW), run(case, NOW, locked=True)
    for key in ("how", "found", "imgs", "masks"):
        assert before[key] == now[key] == locked[key], f"{case}: {key} differs: {before[key]} / {now[key]}"
    assert (now["edges"], now["agreements"]) == (locked["edges"], locked["agreements"])
    assert now["edges"] <= before["edges"] and now["agreements"] <= before["agreements"], (case, before, now)
    total["before"][0] += before["edges"]; total["before"][1] += before["agreements"]   # noqa: E702
    total["now"][0] += now["edges"]; total["now"][1] += now["agreements"]               # noqa: E702
    for h in now["how"][1:]:
        ways.add(h.split(" (")[0].rstrip(" +-0123456789.,") + (": a fit rejected" if "rejected" in h else ""))
    print(f"{case}: {'; '.join(now['how'][1:])}  [edge pictures {before['edges']} -> {now['edges']}, "
          f"agreements {before['agreements']} -> {now['agreements']}]")
print(f"edge pictures {total['before'][0]} -> {total['now'][0]}, agreements {total['before'][1]} -> {total['now'][1]}")
assert total["now"][0] < 0.7 * total["before"][0], total
# (the cases must really go down the fallbacks, or the comparison says nothing)
assert len(ways) >= 9 and {"phase", "not aligned", "limb", "stars", "as taken"} <= ways, sorted(ways)
print(f"{len(ways)} ways of matching: {sorted(ways)}")

# inside one alignment a frame's edges are the one read-only picture each time; a frame moved for a try is not kept
a, b = CASES["rings, weak"][0]
keep = ic._keep([a, b], [FULL, FULL])
with ic._once(keep):
    e = ic.edges(a)
    assert ic.edges(a) is e and not e.flags.writeable and sha(e) == sha(edges_before(a))
    assert ic.edges(a.copy()) is not e and ic.edges(a.copy()).flags.writeable
    first = ic._agreement(a, b, FULL, FULL, (9.0, -8.0))
    assert first == agreement_before(a, b, FULL, FULL, (9.0, -8.0)) and len(keep["agree"]) == 1
    assert ic._agreement(a, b, FULL, FULL, (np.float64(9.0), -8)) == first and len(keep["agree"]) == 1
    assert ic._agreement(a, b, FULL, FULL, (9.0, -8.5)) != first and len(keep["agree"]) == 2
    assert ic._agreement(b, a, FULL, FULL, (9.0, -8.0)) != first and len(keep["agree"]) == 3
    # (another mask of the same frames is not this alignment's: worked out, not kept)
    assert ic._agreement(a, b, CUT, FULL, (9.0, -8.0)) == agreement_before(a, b, CUT, FULL, (9.0, -8.0))
    assert len(keep["agree"]) == 3
    # (an alignment inside another keeps its own, and the outer one is back after it)
    with ic._once(ic._keep([b], [])):
        assert ic.edges(a) is not e and ic.edges(b) is ic.edges(b)
    assert ic.edges(a) is e
# outside an alignment nothing is kept
assert getattr(ic._ONCE, "keep", None) is None
assert ic.edges(a) is not ic.edges(a) and ic.edges(a).flags.writeable
# ... and a failed alignment leaves no keep behind
try:
    with ic._once(keep):
        raise KeyError("x")
except KeyError:
    pass
assert getattr(ic._ONCE, "keep", None) is None
print("ok")
