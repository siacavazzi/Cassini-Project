# Image benchmark: cc6731094ebe against 1dba1b82687f

Run on the Mini, 2026-12-07: `image_bench.py run --base 1dba1b82 --candidate cc673109 --items <the six>
--target mimas185-mosaic,hyperion025-movie,iapetus025-mosaic --notes <the three kept blank>`.

Scoped to the six passes this change can affect (Sam's rule: a bench run tests only the items a change can
touch). `blank()` decides nothing on a picture whose 99th percentile is above 2 levels, so no other item can
change. Why the tool still prints **FAIL**: its verdict fails any item not built on both commits, and a scoped
run leaves the other 135 unbuilt, so it can never read NEEDS EYES. That is the only failure listed below.

Why `sheets/` is empty: the tool draws a sheet only where both sides have a picture, and the base side of every
changed item is the server's 404 (the window showed its frame). See `3-clip-rule-before-after.jpg` beside this
report for the labelled before/after of all six passes.

- Changed as meant (no picture, then the mosaic): Mimas 185MI, Hyperion 025HY (Mosaic view at frames 3, 40, 69),
  Iapetus 025IA.
- Identical on purpose (notes): Mimas 015OT and Iapetus 009SK nav stay blank by the clip rule; Helene 027HE's
  Mosaic view is already a picture on main (follow-up with the small-bright-body clipping fix).
- Checks: 0 regressions; one known failure on both sides (Helene's pointing jitter).

**FAIL**. 141 items: 3 identical, 3 changed (0 outside the target), 135 not built.

- 135 items not built on both commits (scoped run: only the six above were built)

Built in 5 min (base) and 5 min (candidate). Targets: hyperion025-movie, iapetus025-mosaic, mimas185-mosaic.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| mimas185-mosaic | target | changed | 2/2 | 0.00% |  |  |  |
| hyperion025-movie | target | changed | 3/141 | 0.00% |  |  |  |
| iapetus025-mosaic | target | changed | 2/2 | 0.00% |  |  |  |
| iapetusnav009-mosaic | hard | identical | 0/0 | 0.00% |  |  | kept blank on purpose by the clip rule: a flat white cap over the disc (0.17 to 0.19 of the body's width); the window keeps its frame |
| mimas015-mosaic | hard | identical | 0/0 | 0.00% |  |  | kept blank on purpose by the clip rule: the camera saturated 65% of the moon (white patch 0.37 of the body's width); the window keeps its frame |
| helene027-movie | hard | identical | 0/29 | 0.00% |  |  | unchanged on purpose: its Mosaic view at frame 14 is already a picture on main (sky 5 levels after #676), so the blank rule does not apply; the clipped crescent is a separate follow-up |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 1 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| helene027-movie | pointing_jitter | known | 9.9449 | 9.9449 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.9 px, largest 37.3 px (12 pairs) |
