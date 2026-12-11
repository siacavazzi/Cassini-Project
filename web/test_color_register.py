"""Colour registration and two-filter colour (group F): a colour set's channels whose own match fails are aligned near
SPICE's offset (image_correction.guided_shift, color_image.load_aligned's guess=), mosaic registration is unchanged
(no guess), two-filter sets are balanced like false colour (calibration.color_mix, two_bands) and a false colour set
with no table for its target is balanced on its own bands as fully as with one. Synthetic frames.
Run: python web/test_color_register.py"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import atexit, shutil  # noqa: E402
# every temporary folder and file this test makes goes in one folder of its own, removed when the test ends, passed
# or failed (test runs left GBs of folders in TMPDIR, and the Mini's boot drive filled, 2026-11-13)
tempfile.tempdir = tempfile.mkdtemp(prefix="cassini-test-")
atexit.register(shutil.rmtree, tempfile.tempdir, True)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import numpy as np  # noqa: E402
import cv2  # noqa: E402
import calibration as cal  # noqa: E402
import image_correction as ic  # noqa: E402

rng = np.random.default_rng(3)
N = 1024
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
CRATERS = [(200, 500, 30), (400, 600, 50), (600, 300, 40), (100, 800, 60), (500, 900, 35), (750, 650, 45)]


def limb(dx, dy, band):
    """A moon filling most of the frame (its lit area runs off two edges, so the centroid refuses it), its craters
    where they are in every filter but bright in one band and dark in the other, so phase correlation is weak"""
    r = np.hypot(xx - 300 - dx, yy - 700 - dy)
    tex = sum(np.exp(-((xx - cx - dx) ** 2 + (yy - cy - dy) ** 2) / (2 * s ** 2)) for cx, cy, s in CRATERS)
    img = (r < 650) * (0.6 + (0.3 if band else -0.25) * tex) * (0.8 + 0.2 * (xx / N) * (1 if band else -1))
    img = img + rng.normal(0, 0.01, img.shape)
    return cv2.cvtColor(np.clip(img * 220, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def align(ref, img, guess):
    report, found = [], []
    masks = [np.ones((N, N), bool), np.ones((N, N), bool)]
    ic.align_with_masks([ref.copy(), img.copy()], masks, 0, report, found=found, guess=guess)
    return report[1], found[1]


# ---------- the camera moved 105 px between the filters (Rhea, N1711682068_1): past phase correlation's reach ----------
true = (-0.3, 105.5)
ref, img = limb(0, 0, 0), limb(*true, 1)
how, shift = align(ref, img, None)
assert shift is None, (how, shift)                      # as before: not aligned, a quarter disk of fringes
how, shift = align(ref, img, [None, (true[0] + 5, true[1] - 6)])   # SPICE a few pixels off
assert "near SPICE" in how and np.hypot(shift[0] - true[0], shift[1] - true[1]) < 0.5, (how, shift)
print("105 px:", how)

# a match phase correlation finds alone stays as it was, whatever SPICE says
small = limb(3, 2, 1)
assert align(ref, small, None) == align(ref, small, [None, (9.0, -4.0)])
print("phase match kept:", align(ref, small, [None, (9.0, -4.0)])[0])

# nothing to match (a featureless band against a textured one): SPICE's offset stands when it lines the edges up better
# than no shift, and not otherwise
flat = cv2.cvtColor(np.clip((np.hypot(xx - 300 - 20, yy - 700 - 30) < 650) * 140 + rng.normal(0, 2, (N, N)), 0, 255)
                    .astype(np.uint8), cv2.COLOR_GRAY2BGR)
shift, how = ic.guided_shift(ref, flat, (20.0, 30.0))
assert shift is not None and np.hypot(shift[0] - 20, shift[1] - 30) < 2, (how, shift)
blank = cv2.cvtColor(rng.normal(20, 2, (N, N)).clip(0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
print("flat band:", how)
shift, how = ic.spice_shift(ref, blank, np.ones((N, N), bool), np.ones((N, N), bool), (40.0, -50.0))
print("blank:", how, shift)
assert shift is None
# a guess past GUESS_MAX (the frames show different parts of the scene) is no help
assert ic.guided_shift(ref, img, (5.0, 834.0)) == (None, "not aligned")
assert ic.spice_shift(ref, img, np.ones((N, N), bool), np.ones((N, N), bool), (5.0, 834.0)) == (None, "not aligned")

# ---------- without guess=, align_with_masks is the one on main, byte for byte (mosaic registration passes none) ----------
def module_from_main(name, ref="origin/main"):
    src = subprocess.run(["git", "show", f"{ref}:{name}.py"], cwd=os.path.join(HERE, ".."), capture_output=True,
                         text=True)
    if src.returncode:
        return None
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, f"{name}_main.py")
    with open(path, "w") as f:
        f.write(src.stdout)
    for data in ("color_matrices.json", "false_color_bodies.json", "filter_calibration.csv", "eye_colors.json"):   # the tables it reads beside itself
        with open(os.path.join(folder, data), "w") as f:
            f.write(subprocess.run(["git", "show", f"{ref}:{data}"], cwd=os.path.join(HERE, ".."),
                                   capture_output=True, text=True).stdout)
    spec = importlib.util.spec_from_file_location(f"{name}_main", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def false_colors(mod):
    """mod's False color (colors=false, the false color balance of every false color set: Natural color before fix
    plan C), or Natural color in a calibration that has no False color yet"""
    return mod.coloring("false" if "false" in mod.COLORS else "natural")


old_ic = module_from_main("image_correction")
if old_ic is None:
    print("(no origin/main to compare with: skipped)")
else:
    for a, b in ((ref, img), (ref, small), (ref, flat), (ref, blank)):
        got = []
        for mod in (ic, old_ic):
            masks = [np.ones((N, N), bool), (rng.random((N, N)) > 0.01)]
            masks[1] = np.ones((N, N), bool)
            rep, found = [], []
            out, ms = mod.align_with_masks([a.copy(), b.copy()], masks, 0, rep, found=found)
            got.append((rep, found, out[1].tobytes(), ms[1].tobytes()))
        assert got[0] == got[1], (got[0][0], got[1][0])
    import inspect
    sys.path.insert(0, os.path.join(HERE, "frames"))
    import obs_mosaic
    # a WAC mosaic's tiles are searched only near SPICE's place (REGISTER_NEAR), their borders left out; the NAC's whole
    # (the match is _register_match_to, the tile onto one reference, which _register_match tries for the lead and its
    # fallback; _register adds the limb check after it)
    assert "REGISTER_NEAR.get(u[\"key\"][2])" in inspect.getsource(obs_mosaic._register_match_to).replace("'", '"')
    assert "N" not in obs_mosaic.REGISTER_NEAR and obs_mosaic.REGISTER_MAX == 0.04
    print("no guess, two frames: same as main")

# ---------- colour mixes ----------
assert cal.color_mix("N", ["RED", "BL1"], "SATURN") is None          # visible pairs stay straight (N1542600445_1)
assert cal.color_mix("W", ["RED", "VIO"], "SATURN") is None
two = cal.color_mix("W", ["IR3", "VIO"], "SATURN", own=True)
assert isinstance(two, cal.FalseMix) and two.shape == (3, 3)
# a set with a methane band: natural color emulation (fix plan C), the false balance under colors=false
assert np.allclose(cal.color_mix("N", ["MT3", "BL1"], "TITAN", own=True), cal.eye_mix("N", ["MT3", "BL1"], "TITAN"))
with cal.coloring("false"):
    assert isinstance(cal.color_mix("N", ["MT3", "BL1"], "TITAN", own=True), cal.FalseMix)
    assert isinstance(cal.color_mix("N", ["CB3", "MT1", "UV3"], "TITAN", own=True), cal.FalseMix)
# Titan's CB3 (its surface window) with another band is never false color balanced: its surface shows as the bands'
# difference, which the balance flattened into one orange (042TI_GLOBMAP001, N1687507569_1). It is drawn in approximate
# color (pair_mix): each band against Titan's typical level in it, straight, times Titan's measured color (it was drawn
# straight, cream to gray: Sam 11-08, "two-filter Titan renders black and white")
def hue(v):
    v = np.asarray(v, float)
    return v / v.sum()
for cam, bands in (("N", ["CB3", "MT1"]), ("W", ["CB3", "IR1"]), ("W", ["CB3", "RED"]), ("N", ["CB3", "MT3"])):
    m = cal.color_mix(cam, bands, "TITAN", own=True)
    assert not isinstance(m, cal.FalseMix) and m.shape == (3, 3) and np.allclose(m, np.diag(np.diagonal(m))), bands
    typ = [cal.body_level("TITAN", b, cam) for b in bands]
    # at its typical levels Titan comes out in its true color sets' color, as bright as the bands' mean
    out = m @ np.asarray(cal.two_bands(typ))
    assert np.allclose(hue(out), hue(cal.eye_tint("TITAN")), atol=1e-4) and abs(out.mean() / np.mean(typ) - 1) < 0.01, bands
    # a darker marking in the longer band (the surface in CB3) leans bluer, by the straight pair's own amount
    dark = m @ np.asarray(cal.two_bands([typ[0] * 0.8, typ[1]]))
    assert dark[0] / dark[2] < 0.81 * out[0] / out[2], bands
# a band the table lacks (WAC IR2/IR1): both bands at the set's own lit levels, so the ratio is still one picture's
assert cal.body_level("TITAN", "IR2/IR1", "W") is None
assert cal.color_mix("W", ["CB3", "IR2/IR1"], "TITAN", own=True) is None   # nothing to go on: straight, as before
m = cal.color_mix("W", ["CB3", "IR2/IR1"], "TITAN", own=True, levels=[0.3, 0.2])
assert np.allclose(hue(m @ np.asarray(cal.two_bands([0.3, 0.2]))), hue(cal.eye_tint("TITAN")), atol=1e-4)
# a mosaic pass's own gains (pass_scale: each band to the pair's mean) stand in for levels the same way
g = cal.color_mix("W", ["CB3", "IR2/IR1"], "TITAN", gains=[0.25 / 0.3, 0.25 / 0.2])
assert np.allclose(hue(g @ np.asarray(cal.two_bands([0.3, 0.2]))), hue(cal.eye_tint("TITAN")), atol=1e-4)
# no measured color (Phoebe is not in eye_colors.json): pair_mix has nothing to go on
assert cal.pair_mix("N", ["CB3", "MT1"], "PHOEBE") is None
assert isinstance(cal.color_mix("N", ["BL1", "UV3"], "TITAN", own=True), cal.FalseMix)
assert isinstance(cal.color_mix("W", ["CB3", "VIO"], "SATURN", own=True), cal.FalseMix)
assert not isinstance(cal.color_mix("N", ["CB3", "MT1", "UV3"], "TITAN", own=True), cal.FalseMix)
assert cal.two_bands([4.0, 2.0]) == [4.0, 3.0, 2.0] and cal.two_bands([1, 2, 3]) == [1, 2, 3]
with cal.coloring("raw"):
    assert cal.color_mix("W", ["IR3", "VIO"], "SATURN", own=True) is None

old_cal = module_from_main("calibration")
if old_cal is not None:
    # three-band sets (every mosaic, movie and composite of three filters) mix as they did on main, under False color
    # (main's Natural color; Natural color now draws methane sets as natural color emulation, test_color_eye.py)
    for cam in ("N", "W"):
        for target in ("SATURN", "TITAN", "JUPITER", "ENCELADUS", "RHEA", "DIONE", "PAN"):
            for bands in (["RED", "GRN", "BL1"], ["MT3", "CB2", "MT2"], ["IR3", "GRN", "UV3"], ["CB3", "MT3", "CB2"],
                          ["IR1", "GRN", "VIO"], ["IR3", "MT2", "UV1"]):
                for gains in (None, [1.3, 0.9, 1.7]):
                    for own in (False, True):
                        with cal.coloring("false"):
                            a = cal.color_mix(cam, bands, target, gains, own)
                        with false_colors(old_cal):
                            b = old_cal.color_mix(cam, bands, target, gains, own)
                        assert (a is None) == (b is None) and (a is None or np.array_equal(np.asarray(a), np.asarray(b))), \
                            (cam, target, bands, a, b)
                        assert (a is None) or (getattr(a, "tint", None) == getattr(b, "tint", None))
    for levels in ([0.0236, 0.40, 0.135], [0.2, 0.3, 0.25], [0.01, 0.5, 0.2]):
        assert cal.balance(levels, cal.tint_of("SATURN")) == old_cal.balance(levels, old_cal.tint_of("SATURN"))
    x = rng.random((3, 64, 64)).astype(np.float32)
    m = np.diag([2.0, 1.0, 0.7]).astype(np.float32)
    a, b = m.view(cal.FalseMix), m.view(old_cal.FalseMix)
    a.tint = b.tint = cal.tint_of("SATURN")
    assert np.array_equal(cal.apply_mix(a, x), old_cal.apply_mix(b, x))
    print("three-band mixes: same as main")


# ---------- composites drawn (load_linear, tone) ----------
H = 200
disk = (np.mgrid[:H, :H][0] - 100) ** 2 + (np.mgrid[:H, :H][1] - 100) ** 2 < 70 ** 2


class Label:
    def __init__(self, band, target, cam="ISSWA"):
        self.info = {"INSTRUMENT_ID": cam, "FILTER_NAME": f"({band},CL2)", "TARGET_NAME": target}

    def get_info(self):
        return self.info


def drawn(bands, levels, target, cam="ISSWA"):
    iofs = [(np.where(disk, v, 0) + rng.normal(0, 0.0005, (H, H))).astype(np.float32) for v in levels]
    chans, margin, mix, _ = cal.load_linear([Label(b, target, cam) for b in bands], [np.zeros((H, H, 3), np.uint8)] * len(bands), iofs)
    return [float(c[disk][:, 0].mean()) for c in cal.tone(chans, margin, mix)]


# an IR3+VIO Saturn four times brighter in IR3 (W1477675247_1): was solid orange (red 249, blue 132), now near Saturn's cream
r, g, b = drawn(["IR3", "VIO"], [0.4, 0.1], "SATURN")
print("IR3+VIO Saturn", round(r), round(g), round(b))
assert r / b < 1.5 and r >= g >= b
# a UV2+UV1 sky-blue pair comes out near gray too
r, g, b = drawn(["UV2", "UV1"], [0.05, 0.2], "SATURN", "ISSNA")
print("UV2+UV1 Saturn", round(r), round(g), round(b))
assert b / r < 1.1
# a visible pair is drawn straight, green the mean, as before
pair = drawn(["RED", "BL1"], [0.3, 0.2], "SATURN", "ISSNA")
assert len(pair) == 2
# three-filter sets are drawn as before #188 (its own balance standing in for a missing table made the bright zones
# of methane Saturn pink-white, W1694956960_1 and 17 more): load_linear and tone, byte for byte
old_cal = module_from_main("calibration", "069c6ee^1")
if old_cal is not None:
    # the floor black changed since (round 3: darkest real feature, small dim bodies), not what #188 is about
    old_cal._floor = cal._floor
    # nor the neutral toe (fix plan D, calibration.TOE_NEUTRAL): the sky's last tint fading to gray is not either
    cal.TOE_NEUTRAL = False
    # nor the floor's share and cap (calibration.FLOOR_SHARE, FLOOR_GAIN, 11-08): at #193's share the floor black is past
    # the toe's blend (calibration.TOE), where the toe is the same as then
    keep = cal.FLOOR_SHARE, cal.FLOOR_GAIN
    cal.FLOOR_SHARE, cal.FLOOR_GAIN = 0.8, 1e6
    for bands, levels, target in ((["MT3", "CB2", "MT2"], [0.0236, 0.40, 0.135], "DIONE"),
                                  (["MT3", "CB2", "MT2"], [0.0236, 0.40, 0.135], "SATURN"),
                                  (["MT3", "MT2", "BL1"], [0.03, 0.2, 0.35], "SATURN"), (["IR3", "GRN", "UV3"], [0.3, 0.2, 0.1], "TITAN")):
        iofs = [(np.where(disk, v, 0) + rng.normal(0, 0.0005, (H, H))).astype(np.float32) for v in levels]
        got = []
        for mod in (cal, old_cal):
            labels = [Label(b, target) for b in bands]
            # (under False color: Natural color now draws methane sets as natural color emulation, fix plan C)
            with false_colors(mod):
                chans, margin, mix = mod.load_linear(labels, [np.zeros((H, H, 3), np.uint8)] * 3, [i.copy() for i in iofs])[:3]
                got.append((np.asarray(mix).tobytes(), [c.tobytes() for c in mod.tone(chans, margin, mix)]))
        assert got[0] == got[1], (bands, target)
    cal.TOE_NEUTRAL = True
    cal.FLOOR_SHARE, cal.FLOOR_GAIN = keep
    print("three-band composites: as before #188")

# ---------- two-filter passes play and mosaic in colour (obs_mosaic.colour_of, colour_picture) ----------
# the WAC's CB2 + MT2 Saturn movie of ISS_003SA_3X3MOVIEB001_PRIME (2005-02-05) was drawn grey: colour_of wanted three
import json  # noqa: E402
from PIL import Image  # noqa: E402
import obs_mosaic as om  # noqa: E402
NMS = {"CB2": 750, "MT2": 727, "RED": 649, "GRN": 568, "BL1": 451, "CL1/CL2": 611, "MT3": 889, "CB3": 938}
assert om.colour_of({"CB2": 9, "MT2": 9}, NMS) == ["CB2", "MT2"]
assert om.colour_of({"BL1": 4, "RED": 5}, NMS) == ["RED", "BL1"]
assert om.colour_of({"CL1/CL2": 9, "RED": 9}, NMS) is None          # a clear frame is no colour
assert om.colour_of({"CB2": 9, "MT2": 2}, NMS) is None               # one filter at most tiles: grey, as before
assert om.colour_of({"RED": 6, "GRN": 6, "BL1": 6}, NMS) == ["RED", "GRN", "BL1"]
assert om.colour_of({"MT3": 6, "CB2": 6, "MT2": 6}, NMS) == ["MT3", "CB2", "MT2"]
assert om.colour_of({"CL1/CL2": 6, "CB2": 6, "MT2": 6}, NMS) == ["CB2", "MT2", "CL1/CL2"]   # (as on main)

# a movie whose tile counts make it grey still plays in colour when it takes colour sets of three or more filters
# (_set_colour): the NAC Titan wind stare ISS_009TI_1X1WND10001_PRIME (2005-06-04) takes CB3 three times a cycle
WND = {"CB3": 937.9, "MT3": 889.2, "IR3": 925.9, "CB1": 619.5, "MT1": 619.0, "UV1": 266.7, "UV3": 343.1}
wnd = [(f"p{i}", f"N{1496546246 + dt}_1", f, 1496546246.0 + dt, WND[f], 0, 0, 1e6) for i, (f, dt) in enumerate(
    zip(["CB3", "MT3", "IR3", "CB3", "CB3", "CB1", "MT1", "UV1", "UV3"], [0, 174, 244, 1232, 2220, 2275, 2307, 2507, 2579]))]
assert om.colour_of({"CB3": 3, "MT3": 1, "IR3": 1, "CB1": 1, "MT1": 1, "UV1": 1, "UV3": 1}, WND) is None
# (its sets' three nearest the visible, methane last, fix plan C: CB3 + CB1 + UV3, was CB3 + MT1 + UV1)
assert om._filters({"key": ("TITAN", "X", "N", 0), "frames": wnd, "z": 1e6, "kind": "movie"})[3] == ["CB3", "CB1", "UV3"]
assert om._filters({"key": ("TITAN", "X", "N", 0), "frames": wnd, "z": 1e6, "kind": "mosaic"})[3] is None   # mosaics: as before
# a Titan movie whose visits take different colour sets, each once, with CB3 and MT1 in both (199TI CLOUD001's second
# pass, Sam 12-01): no mix plays, no set is the pair alone, so the pair inside the larger sets plays (movies only)
CLD = {"MT1": 619.0, "CB3": 937.9, "CB1": 619.5, "CB2": 750.0, "MT2": 727.0, "RED": 649.0, "GRN": 568.0, "BL1": 451.0}
cld = [(f"p{i}", f"N{1764402689 + dt}_1", f, 1764402689.0 + dt, CLD[f], 0, 0, 1e6) for i, (f, dt) in enumerate(zip(
    ["MT1", "CB3", "CB3", "CB3", "CB1", "CB2", "MT2", "MT1", "CB3", "CB3", "CB3", "RED", "GRN", "BL1"],
    [0, 72, 182, 292, 354, 424, 518, 3600, 3672, 3782, 3892, 3948, 4003, 4073]))]
assert om._filters({"key": ("TITAN", "X", "N", 0), "frames": cld, "z": 1e6, "kind": "movie"})[3] == ["CB3", "MT1"]
assert om._filters({"key": ("TITAN", "X", "N", 0), "frames": cld[:7], "z": 1e6, "kind": "movie"})[3] != ["CB3", "MT1"]   # one set: as before
two = [(f"p{i}", f"W{1486330000 + i}_1", ["CB2", "CB2", "CB2", "MT2"][i % 4], 1000.0 + 37 * i, NMS["CB2"], 0, 0, 1e6) for i in range(9)]
assert om._filters({"key": ("SATURN", "X", "W", 0), "frames": two, "z": 1e6, "kind": "movie"})[3] is None     # two-filter sets: grey
# a movie whose counts make it true colour, though no set of its takes RED, GRN and BL1 together, plays its sets' colours:
# Janus ISS_059JA_GEOLOG001_PRIME (2008-02-20) takes RED and BL1 once, side by side, and GRN in its UV3/GRN/IR1/IR3 sets
JNM = {"CL1/CL2": 651, "UV3": 338, "GRN": 568, "IR1": 750, "IR3": 928, "P0/GRN": 568, "P60/GRN": 568, "P120/GRN": 568,
       "BL1": 451, "RED": 650, "IR2": 862, "IR4": 1002, "UV1": 258, "UV2": 298}
jan = [("CL1/CL2", 0), ("UV3", 32), ("GRN", 88), ("IR1", 121), ("IR3", 153), ("P0/GRN", 188), ("P60/GRN", 221),
       ("P120/GRN", 254), ("BL1", 498), ("RED", 531), ("IR2", 564), ("IR4", 602), ("CL1/CL2", 659), ("UV1", 745),
       ("UV2", 844), ("CL1/CL2", 2070), ("UV3", 2102), ("GRN", 2158), ("IR1", 2191), ("IR3", 2223), ("P0/GRN", 2258)]
jan = [(f"p{i}", f"N{1582238183 + dt}_1", f, 1582238183.0 + dt, JNM[f], 0, 0, 1e6) for i, (f, dt) in enumerate(jan)]
jc = {f: sum(fr[2] == f for fr in jan) for f in JNM}
assert om.colour_of({f: c for f, c in jc.items() if c}, JNM) == ["RED", "GRN", "BL1"]   # its counts alone: true colour
ju = {"key": ("JANUS", "X", "N", 0), "frames": jan, "z": 1e6, "kind": "movie"}
got = om._filters(ju)[3]
assert got == ["IR1", "GRN", "UV3"] and ju["set_colour"], got
assert om.plays_colour(dict(ju, _sets=om.colour_sets(jan)), got, "CL1/CL2")
assert om._filters(dict(ju, kind="mosaic"))[3] == ["RED", "GRN", "BL1"]   # mosaics: as before
print("Janus: a movie plays the colours its sets take,", got)
# a movie whose sets' colours would not play (one CB3, MT1, BL2 set among 31 CB3 frames) plays in its pair's color
# when the pair's sets do play: Titan's 127TI_CLOUD001 (2010-03-05) takes CB3 with MT1 in 8 of its 9 sets (Sam 11-14)
CNM = {"CB3": 937.9, "MT1": 619.0, "BL2": 440.0, "CB1": 619.5}
cyc = [["CB3", "MT1"]] * 4 + [["CB3", "MT1", "BL2"], ["CB3", "CB1", "MT1"]] + [["CB3", "MT1"]] * 2
cl = [(f, 2000.0 * k + 150.0 * j) for k, c in enumerate(cyc) for j, f in enumerate(c + ["", "", "CB3", "", "", "", "CB3"]) if f]
cl = [(f"p{i}", f"N{1646512613 + i}_1", f, t, CNM[f], 0, 0, 1e6) for i, (f, t) in enumerate(cl)]
cu = {"key": ("TITAN", "X", "N", 0), "frames": cl, "z": 1e6, "kind": "movie"}
got = om._filters(cu)[3]
assert cal.approximate_pair("N", ["CB3", "MT1"], "TITAN")
assert got == ["CB3", "MT1"] and cu["set_colour"] and cu["played_pair"], got
assert om.plays_colour(dict(cu, _sets=om.colour_sets(cl)), got, "CB3")
assert om.folder(cu, "/c").endswith("_c2"), om.folder(cu, "/c")
print("Titan cloud watch: a set colour that does not play gives way to the pair,", got)
# ... a movie whose set colours do play keeps them (the wind stare above, Janus), and mosaics are as before
assert om._filters(dict(cu, kind="mosaic"))[3] is None or om._filters(dict(cu, kind="mosaic"))[3] != ["CB3", "MT1", "BL2"]
assert not ju.get("played_pair")
# ... but not when the pair's frames can never be shown: CB3 frames that each lost a quarter of their lines in downlink
# are held (MOVIE_HOLD_LOST), no set plays, and the movie keeps its grey plan (046TI NIGHTWAC001, Sam 11-15)
om.lost_share("")   # (the index's lost lines, loaded once)
was = dict(om._lost_lines)
om._lost_lines.update({fr[1]: 264.0 for fr in cl if fr[2] == "CB3"})
lu = {"key": ("TITAN", "X", "N", 0), "frames": cl, "z": 1e6, "kind": "movie"}
got = om._filters(lu)[3]
assert not lu["played_pair"] and got == ["CB3", "MT1", "BL2"], (got, lu["played_pair"])
assert not om.folder(lu, "/c").endswith("_c2")
om._lost_lines.clear(); om._lost_lines.update(was)
# ... and the lone filters' cosmic rays (no frame of their filter either side to take them out against) are cleaned
# from the set's planes as a still composite's channels are (_despiked): only the hits change, a star in every filter stays
sp_rng = np.random.default_rng(1)
yy, xx = np.mgrid[:300, :300]
on = (yy - 150) ** 2 + (xx - 150) ** 2 < 80 ** 2
sp = []
for lvl in (180, 150, 90):
    a = np.zeros((300, 300, 4), np.uint8)
    a[..., :3] = np.clip(np.where(on, lvl, 0) + sp_rng.normal(0, 2, (300, 300)) * on, 0, 255)[..., None]
    a[..., 3] = 255
    sp.append(a)
hits = [(20, 30), (150, 140), (200, 260), (100, 120)]
for y, x in hits:
    sp[2][y, x:x + 2, :3] = 250
for a in sp:
    a[40, 250, :3] = 230
clean = om._despiked(sp, 2.2)
assert all(clean[2][y, x, 0] < 100 for y, x in hits) and all(c[40, 250, 0] == 230 for c in clean)
assert [int((c[..., 0] != a[..., 0]).sum()) for c, a in zip(clean, sp)] == [0, 0, 2 * len(hits)]

cache = tempfile.mkdtemp()
levels = {"CB2": 160, "MT2": 60}          # Saturn's methane band dark against its continuum, on the grey scale
scale = {"blacks": {}, "white": 1, "gamma": 2.2, "balance": {"CB2": 110 / 160, "MT2": 110 / 60}}
fr = [(f"p{i}", f"W{1486330000 + i}_1", ["MT2", "CB2"][i % 2], 1000.0 + 37 * i, 727, 0, 0, 1e6) for i in range(6)]
u = {"key": ("SATURN", "ISS_003SA_3X3MOVIEB001_PRIME", "W", 0), "frames": fr, "z": 1e6, "movie": True, "mosaic": False,
     "last": 1400}
d, TD = om.folder(u, cache), om._tiles(u, cache, scale)
os.makedirs(TD, exist_ok=True)
for i, (_, fid, f, t, *_r) in enumerate(fr):
    im = np.zeros((1448, 1448, 4), np.uint8)
    im[..., 3] = 255
    im[400:1000, 400:1000, :3] = levels[f]
    Image.fromarray(im).save(f"{TD}/{i}.png")
    json.dump({"n": i, "id": fid, "filter": f, "t": t, "offset": [0.0, 0.0], "box": [-724, -724, 1448, 1448]},
              open(f"{TD}/{i}.json", "w"))
json.dump({"key": list(u["key"]), "display_scale": scale, "angle": 0, "footprint": [-724, -724, 724, 724], "fixed": True,
           "view": [1448, 1448], "k": 1, "colour": ["CB2", "MT2"], "grey": "CB2", "whole": False},
          open(os.path.join(d, om.PLAN_FILE), "w"))
om.movie_footprint = lambda u, cache, p=None: [-724, -724, 724, 724]
mid = lambda a: a[a.shape[0] // 3:2 * a.shape[0] // 3, a.shape[1] // 3:2 * a.shape[1] // 3, :3].reshape(-1, 3).astype(float).mean(axis=0)
with cal.looking("balanced"):
    im, rep = om.movie_frame(u, 5, cache, centre=False)
    assert rep.get("color") == ["CB2", "MT2"], rep
    r, g, b = got = mid(np.asarray(im))
    print("CB2+MT2 Saturn movie", got.round(1))
    assert r / b < 1.5 and r >= g >= b and r - b > 3, got     # toward Saturn's cream (drawn straight: 160 / 60), not grey
    p = om.plan(u, cache)
    rect = om.movie_rect(om.movie_footprint(u, cache, p), om.tile(u, 5, cache, scale))
    k = om.OUT / max(rect[2], rect[3])
    W, H = max(1, int(np.ceil(rect[2] * k))), max(1, int(np.ceil(rect[3] * k)))
    planes = [om._place(u, om.tile(u, j, cache, scale), rect, k, W, H, cache, scale) for j in (5, 4)]
    assert np.allclose(got, mid(om.colour_picture(u, p, ["CB2", "MT2"], planes)), atol=1)
    assert om._colour_recipes(u, p, cache, [4, 5], {}) is None          # the server draws it
with cal.coloring("raw"):
    # no balance in the raw look: the two bands straight, green their mean (in linear light), as a composite draws
    r, g, b = mid(om.colour_picture(u, p, ["CB2", "MT2"], planes))
    lin = lambda v: (v / 255) ** 2.2
    assert (r, b) == (160, 60) and abs(lin(g) - (lin(160) + lin(60)) / 2) < 0.005, (r, g, b)

# ---------- Titan's CB3 + MT1 in approximate color: the markings show, in Titan's color ----------
# CB3 sees the surface (dark markings 8% under the bright terrain), MT1 a featureless haze over the same disk
H = 200
yy2, xx2 = np.mgrid[:H, :H]
disk = np.hypot(yy2 - 100, xx2 - 100) < 70
marks = (np.sin(xx2 / 6.0) > 0.3) & disk
cb3 = np.where(disk, 0.10 * np.where(marks, 0.92, 1.0), 0).astype(np.float32)
mt1 = np.where(disk, 0.20, 0).astype(np.float32)
chans, margin, mix, _ = cal.load_linear([Label("CB3", "TITAN", "ISSNA"), Label("MT1", "TITAN", "ISSNA")],
                                     [np.zeros((H, H, 3), np.uint8)] * 2, [cb3 + 0, mt1 + 0])
assert np.allclose(mix, cal.pair_mix("N", ["CB3", "MT1"], "TITAN"))
out = np.stack([c[..., 0] for c in cal.tone(chans, margin, mix)]).astype(float)   # red, green, blue
inner = disk & (np.hypot(yy2 - 100, xx2 - 100) < 55)
dark, bright = out[:, inner & marks].mean(axis=1), out[:, inner & ~marks].mean(axis=1)
print("Titan CB3+MT1 approximate color: terrain", bright.round(1), "markings", dark.round(1))
assert bright[0] - dark[0] >= 4 and dark[0] / dark[2] < bright[0] / bright[2] - 0.01   # the markings darker, bluer
print("ok")
