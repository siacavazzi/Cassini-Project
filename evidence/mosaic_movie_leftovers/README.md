# Mosaic movies: leftover panels of earlier laps

Before/after sheets of rolling pictures (1024), drawn in frame order as the build draws them,
base = main 55903d83, after = this branch.

- `npole_0908_before_after.jpg`, `0908-before-after.jpg`: 2017-09-08 north pole (Sam's report). The
  staircase is strips of every earlier lap left when each picture grew from the one before.
- `npoledyn176-before-after.jpg`: 176SA NPOLEDYN001 W_1, the "three panels" whole mosaics (one panel's
  slot split in two because the view crept). Now a 2x2.
- `pearl151-before-after.jpg`, `npoledyn188-before-after.jpg`, `npolmov251-before-after.jpg`: other
  tracked-slot passes.
- `firmap049-before-after.jpg`: the known tradeoff. A ragged ride-along scan whose slot points a little
  differently each lap now shows only the newest copy, so its outline can change from lap to lap (frame 11).
- `redraw.json`: the passes whose rolling pictures get new names (all 206 mosaic movies, 18,297 frames).

Near-copy flicker (JUPITER C23RI RMOV001 N_0, IR1 frame 103 drawn alone vs CL frame 102 drawn in order):
base mean 2.14 / max 43, this branch 0 / 0.

## Bench (bench-report.md, bench-notes.json)

20 mosaic movie items, base 55903d83 against bc1d32a6: NEEDS EYES, 0 regressions, missing_panel fixed on
pearl151. The two new checks (`old_lap_strips`, `slots_apart`) have no base value in the report because the
base's own build has no collect hook for them. Run on the base's pipeline by hand (probe): old_lap_strips
27.1% on npole0908 (frame 160) and 32.4% on npoledyn176 (frame 224), limit 0.3%; slots_apart 1 of 3 slots
(104 lap-to-lap jumps) on npoledyn176. All 0 on this branch.

## What the strict rule loses (what-is-lost.jpg, three-way-options.jpg)

- plume139 (139EN PLMSCECL001): Enceladus was only in a strip of an earlier lap; the newest panels show the
  plume field without the moon.
- titan-s09 (S09 DOY 091 trigger): the long limb swath was all earlier laps; the newest lap is two panels.
- A second option was tried and dropped (three-way-options.jpg): keep an earlier copy when newer tiles cover
  under half of it. It brings the Titan swath back, does not bring the moon back, and puts an old panel back
  beside the 2017-09-08 north pole (frame 160).
