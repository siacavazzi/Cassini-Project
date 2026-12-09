"""A patch the camera saturated at the top of a smooth lit surface (calibration.climbing: the light round it within
CLIMB_NEAR of its clip) is drawn as that light, not white; a clipped disc on black sky stays white (T-93 Titan WAC limb,
Sam 12-01). Covers climbing, draw_saturated (one frame) and tone's every-band-clipped white. Run:
python web/test_clipped_climb.py"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "frames")); sys.path.insert(0, os.path.join(here, ".."))
import numpy as np
import calibration as cal

n = 256
yy, xx = np.mgrid[:n, :n].astype(np.float32)
r = np.hypot(yy - n / 2, xx - n / 2)
# a lit body whose light rises smoothly to a bright limb arc the camera clipped at 0.3, with specks along its edge
body = r < 100
light = np.where(body, 0.12 + 0.2 * np.clip(1 - np.abs(r - 80) / 80, 0, 1), 0.0).astype(np.float32)
clip = 0.3
full = body & (light >= clip)
rng = np.random.default_rng(1)
specks = body & (light >= clip - 0.01) & (rng.random((n, n)) < 0.2) & ~full
full |= specks
light = np.where(full, clip, light).astype(np.float32)
climb = cal.climbing(light, full)
assert climb[full].mean() > 0.99, climb[full].mean()

# a disc saturated all over on black sky: not climbing
disc = r < 40
sky = np.where(disc, 0.5, 0.001).astype(np.float32)
assert not cal.climbing(sky, disc).any()
# a lone hot pixel is left alone
hot = np.zeros((n, n), bool); hot[10, 10] = True
assert not cal.climbing(light, hot).any()

# draw_saturated: the climbing patch keeps its light, the disc is pushed past white
c1, c2 = light.copy(), sky.copy()
cal.draw_saturated([c1, c2], 0.0, [full, disc])
assert np.allclose(c1[full], clip), c1[full].max()
assert (c2[disc] >= cal.SATURATED).all()

# tone: every band clipped on the smooth limb is not painted white
chans = [light * 2.5, light * 2.0, light * 1.5]
drawn = cal.tone([c.copy() for c in chans], 0.0, saturated=[full, full, full])
rgb = np.dstack([d[..., 0] for d in drawn])
assert rgb[full].min(axis=1).max() < 250, "the clipped limb was painted white"
drawn = cal.tone([np.where(disc, 1.0, 0.0).astype(np.float32)] * 3, 0.0, saturated=[disc] * 3)
assert (np.dstack([d[..., 0] for d in drawn])[disc] == 255).all()
print("clipped climb ok")
