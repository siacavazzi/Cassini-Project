"""A degenerate phase correlation (a shift of millions of pixels, or not finite) is turned down before the overlap is
eroded by it (obs_mosaic.too_far): eroding by 1,716,792 iterations took all memory in a second (091EN ENCELCA001 N_1)."""
import math
import os
import sys
import resource

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames"))
import obs_mosaic as om  # noqa: E402

most = om.PANEL_MAX * om.FRAME
assert hasattr(om, "too_far"), "obs_mosaic has no too_far: the degenerate-shift guard is missing"
assert om.too_far(69564.8, 1716792.3, most) and om.too_far(float("nan"), 0, most) and om.too_far(0, float("inf"), most)
assert not om.too_far(0.4, -1.2, most) and not om.too_far(most, 0, most) and om.too_far(most + 3, 0, most)

# panel_shift itself, with phaseCorrelate answering as it did on N_1: turned down at once, memory untouched
real = om.cv2.phaseCorrelate


def safe_erode(src, kernel, *a, iterations=1, **k):
    """cv2.erode, refusing what would take all memory: on code without too_far (an older base in a bisect or a gate)
    the test then fails with an error instead of taking the Mac down."""
    if iterations > 5000:
        raise AssertionError(f"panel_shift eroded by {iterations} iterations: the degenerate shift was not turned down")
    return om.cv2_real.erode(src, kernel, *a, iterations=iterations, **k)


class CV:
    def __getattr__(self, k):
        if k == "phaseCorrelate":
            return lambda a, b, *x: ((69564.79966044829, 1716792.3022073004), -1.37e-07)
        if k == "erode":
            return safe_erode
        return getattr(om.cv2_real, k)


om.cv2_real, om.cv2 = om.cv2, CV()
try:
    rng = np.random.default_rng(1)
    im = np.zeros((256, 256, 4), np.uint8)
    im[..., :3] = (rng.random((256, 256, 1)) * 255).astype(np.uint8)
    im[..., 3] = 255
    q = t = {"box": [0, 0, 256, 256]}
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    shift, why = om.panel_shift(q, im, (0, 0), t, im.copy(), (8, 8))
    grew = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before
    assert shift is None and why.startswith("too far"), (shift, why)
    assert grew < 200 * 2 ** 20, grew   # (ru_maxrss is in bytes on macOS)
finally:
    om.cv2 = om.cv2_real
print("too far before eroding: ok")
