"""
Black pictures in a movie (blank-movie-frames thread, 2026-12-10: the F ring + Prometheus movie of 2008-08-09 went black
for 13 frames of Saturn's cloud tops and 17 of faint sky, the Io eclipse movies flashed black between pictures).

  black_frames   the movie's played frames (movies.played: a held frame plays the picture before it, not again) whose
                 picture draws nothing, under BLACK_DRAWN of it at LIT_LEVEL or brighter, between played frames that
                 show the scene (SHOWS or more drawn so), the nearest on each side that draw anything, past a run of
                 black ones. A picture one flat gray all over (median LIT_LEVEL or more, 10th to 90th percentile within
                 FLAT levels: the Io eclipse movies' empty colour frames) is no measure of the scene, and a black one
                 beside it passes. A good frame drawn black, or an empty one played as black instead of skipped, fails. A
                 movie whose pictures all draw little (a speck's light curve) or that goes dark and stays dark (an
                 eclipse to the movie's end) is what the camera saw, and passes.
"""
from bench_checks import Result, check
from bench_checks.movies import played

LIT_LEVEL = 16       # levels: a pixel this bright or more is drawn (obs_mosaic.LIT_LEVEL)
BLACK_DRAWN = 0.001  # of a picture: under this share drawn, the picture is black (obs_mosaic.DARK_DRAWN)
SHOWS = 0.01         # of a picture: this share drawn or more, it shows the scene (obs_mosaic.DARK_SHOWS)
FLAT = 10            # levels: a picture whose 10th to 90th percentile spans no more, lit, is flat (obs_mosaic.DARK_FLAT)


def drawn_share(rgba):
    """The share of a picture (inside its alpha) drawn LIT_LEVEL or brighter in any channel."""
    import numpy as np
    inside = rgba[..., 3] > 0
    if not inside.any():
        return 0.0
    return float((rgba[..., :3].max(axis=2)[inside] >= LIT_LEVEL).mean())


def is_flat(rgba):
    """True when a picture is one flat gray all over (obs_mosaic.flat_frame): median LIT_LEVEL or more, its 10th to
    90th percentile within FLAT levels."""
    import numpy as np
    inside = rgba[..., 3] > 0
    if not inside.any():
        return False
    lo, mid, hi = np.percentile(rgba[..., :3].max(axis=2)[inside], [10, 50, 90])
    return mid >= LIT_LEVEL and hi - lo <= FLAT


def black_between(shares, black=BLACK_DRAWN, shows=SHOWS, flat=None):
    """The indexes of shares (one per played picture, in order) that are black between pictures that show the scene:
    the nearest picture on each side drawn black or more is drawn shows or more, and not flat (flat: one bool per
    picture, or None)."""
    out = []
    for j, s in enumerate(shares):
        if s >= black:
            continue
        sides = []
        for rng in (range(j - 1, -1, -1), range(j + 1, len(shares))):
            k = next((k for k in rng if shares[k] >= black), None)
            sides.append(k is not None and shares[k] >= shows and not (flat and flat[k]))
        if all(sides):
            out.append(j)
    return out


@check("black_frames", kinds=("movie",), default=True, owner="blank-movie-frames thread", worse_by=0.0,
       about="a movie flashes a black picture between pictures that show the scene (Sam 12-10: the best runs broken)")
def black_frames(p, limit=0):
    shown, _ = played(p)
    if not shown:
        return Result(None, limit, True, "no frames")
    pics = [p.load(f) for f in shown]
    shares = [drawn_share(a) for a in pics]
    bad = black_between(shares, flat=[is_flat(a) for a in pics])
    return Result(len(bad), limit, len(bad) <= limit,
                  f"{len(bad)} of {len(shown)} played pictures black between pictures that show the scene",
                  where=[shown[j] for j in bad[:6]] or None, values={shown[j]: round(shares[j], 5) for j in bad[:40]} or None,
                  judged=len(shown))
