# Display fixes test: 187532c1 (PR 734 + mosaic wait + film planner) vs public-release 3790d9c8

Both built with `web/cassini-os/src/build.py --public`, swapped in as the top-level document over the current-cache
copy on 8981 (read only). Tools: `web/cassini-os/bench/display_audit*` (new here: mchk.cjs, achk.py, export_final.cjs).

## 1. Mosaic first-jump flash (23 mosaic passes x still + movie mode, 5 jumps each)
- Stand-in painted before the mosaic: today 32 flags on 17 passes, fixed 7 flags on 5 passes (summary-flash-*.txt).
  Left in fixed: 64 C24RI RMOVOUT001 (still, 17 ms), 67 011SA 1X2WPH40005 (14-33 ms), 78 111TI M60R1CLD143 (~130 ms),
  84 255RI HRESCOLBC001 (movie mode, 132 ms), 85 269RI HIPHASEFB001 (movie mode, 42 ms).
- Phone profile (3 passes): flash 2 -> 0.
- Sheet: 01-mosaic-jump-today-vs-fixed.jpg (Saturn 2005-02-28 004SA 1X6MOVIEB003 NAC, Earth Smiled 195RI HIPHASEC001 WAC).
- REGRESSION (from PR 734, reproduces on its own head 2656531e, every run, desktop and phone): 255RI HRESCOLBC001 NAC
  2017-01-01 14:29:02 and 14:56:46 show a single grey frame where today shows the colour mosaic (3 and 5 of 12 tiles);
  the mosaic is never asked for. Cause seen in a traced run: update() calls mosaicOf only for want.tile || want.held;
  today the window held the earlier colour set (want.held), with 734 it takes the plain frame, which is not a tile
  (the frame is in a colour set still being taken: s set, want.set -1), so no mosaic request. Sheet: 02-regression-255RI-colour-mosaic-missing.jpg.

## Regression checks (regression-checks.txt; 5 mosaic passes 66, 5, 76, 81, 84)
- (a) fresh page opened paused inside the pass: mosaic up in 0.2-0.7 s on every pass, no blank window, no stuck Loading
  card, both builds. Still a colour/plain frame drawn first on 4 of 5 (both builds): the open path is not covered.
- (b) playback x600 and x3600: no blank states in fixed (today 1), mosaic builds in every run; first mosaic on screen
  within the same range as today (3 runs each); mosaic response to screen 3-73 ms fixed vs 5-53 ms today.
- (c) every /frames/mosaic answered 404: the frame is up 0.16-0.35 s after the jump. Mosaic slowed to 4 s: the frame
  goes up at 1.55-1.65 s (the 1.5 s cap), the mosaic at ~4.1 s. Meanwhile the window keeps what it had.
- (d) step-walk 18 non-mosaic stretches (held colour sets, cycles, movies, plain stills), 334 steps: 0 differences
  between fixed and PR 734's head (stepwalk-pr734-vs-fixed.json).
- (e) phone: open and x600 play on 3 passes, same as desktop.

## 2. Film planner (02-film-planner-table.md): 687/687 film pictures identical (address and bytes); mosaic 404s 114 -> 1.

## 3. PR 734 on this head: Jupiter 2001-01-25 20:36:06 (N1359146879_1) no longer brings back the older colour set
   (jupiter 3 -> 0, V2 flat fields 4 -> 0, UVIS bright19001 2 -> 0; stepwalk-today-vs-fixed.json).
