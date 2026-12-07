# Image benchmark: 129208900a4e against 1dba1b82687f

Run on the Mini, 2026-12-07: `image_bench.py run --base 1dba1b82 --candidate 12920890 --items <the six> --target <the six>`.
The tool says FAIL for two reasons, both expected: only the six targets were built (the other 135 items show as
"not built"; this change touches only `blank()`, which says nothing on a picture whose 99th percentile is above
2 levels), and three targets are identical on purpose, kept blank by the clip rule (the window keeps its frame):

- mimas015-mosaic: the camera saturated 65% of the moon (white patch 0.37 of the body's width).
- iapetusnav009-mosaic: a flat white cap over the top of the disc (0.17 to 0.19).
- helene027-movie: its Mosaic view at frame 14 is a picture on main already, not a blank (its sky is 5 levels
  after PR 676's gray base, so the blank rule never applies). It draws the same clipped crescent (0.56); a follow-up.

The three changed targets go from no picture (the window kept its frame) to a mosaic: Mimas 185MI, Hyperion 025HY
(Mosaic view at frames 3, 40, 69), Iapetus 025IA. Checks: 0 regressions; one known failure on both sides
(Helene's pointing jitter).


- target items that did not change (the rule needs the target better): iapetusnav009-mosaic, mimas015-mosaic, helene027-movie

Built in 5 min (base) and 5 min (candidate). Targets: helene027-movie, hyperion025-movie, iapetus025-mosaic, iapetusnav009-mosaic, mimas015-mosaic, mimas185-mosaic.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| mimas185-mosaic | target | changed | 2/2 | 0.00% |  |  |  |
| hyperion025-movie | target | changed | 3/141 | 0.00% |  |  |  |
| iapetus025-mosaic | target | changed | 2/2 | 0.00% |  |  |  |
| iapetusnav009-mosaic | target | identical | 0/0 | 0.00% |  |  |  |
| mimas015-mosaic | target | identical | 0/0 | 0.00% |  |  |  |
| helene027-movie | target | identical | 0/29 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 1 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| helene027-movie | pointing_jitter | known | 9.9449 | 9.9449 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.9 px, largest 37.3 px (12 pairs) |
