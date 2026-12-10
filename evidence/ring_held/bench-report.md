# Image benchmark: 6467775538dc against 7993b3802360

**NEEDS EYES**. 12 items: 10 identical, 2 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): ringheld227-pass, ringheld282-pass

Built in 9 min (base) and 9 min (candidate). Targets: ringheld227-pass, ringheld282-pass.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| ringsFA-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| ringmosaic04-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| ringclose124-movie | hard | identical | 0/10 | 0.00% |  |  |  |
| ringmovie04-movie | hard | identical | 0/44 | 0.00% |  |  |  |
| tossup-ring-108ri | hard | identical | 0/62 | 0.00% |  |  |  |
| compsit003-rings-movie | hard | identical | 0/144 | 0.00% |  |  |  |
| ringlit115-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| ringshadow112-movie | plain | identical | 0/18 | 0.00% |  |  |  |
| ringlimb109-movie | target | identical | 0/74 | 0.00% |  |  |  |
| ringheld227-pass | target | changed | 30/30 | 0.00% |  | mosaic.webp: the candidate makes no such picture |  |
| ringheld282-pass | target | changed | 110/110 | 0.00% |  | mosaic.webp: the candidate makes no such picture |  |
| ringscan098-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 10 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ringmosaic04-mosaic | scene_dark | known | 0.818 | 0.818 (limit 0.25) | 9 of 11 sampled frames far darker than their stills; worst frame055.webp: top of the mosaic so far 75, its still's lit median 154 |
| ringmovie04-movie | full_black | known | 24.23 | 24.23 (limit 20.0) | black sky lost at Full: up to 24 points (81% of frame006.webp black at Processed, 57% at Full; 5 of 16 frames over 20) |
| ringmovie04-movie | pointing_jitter | known | 6.2303 | 6.2303 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 6.2 px, largest 7.7 px (37 pairs) |
| compsit003-rings-movie | full_own_black | known | 4.67 | 4.67 (limit 3.0) | worst tile black 4.7x its sky's (tile 70); 26 of 72 tiles over 3.0x |
| compsit003-rings-movie | scene_bright | known | 0.583 | 0.583 (limit 0.25) | 7 of 12 sampled frames far brighter than their stills; worst frame052.webp: lit median 166, its still's 88 |
| ringlit115-mosaic | scene_dark | known | 0.714 | 0.714 (limit 0.25) | 5 of 7 sampled frames far darker than their stills; worst frame004.webp: top of the mosaic so far 60, its still's lit median 196 |
| ringshadow112-movie | full_own_black | known | 12.6 | 12.6 (limit 3.0) | worst tile black 12.6x its sky's (tile 6); 6 of 9 tiles over 3.0x |
| ringlimb109-movie | full_black | known | 27.84 | 27.84 (limit 20.0) | black sky lost at Full: up to 28 points (43% of frame029.webp black at Processed, 15% at Full; 1 of 16 frames over 20) |
| ringlimb109-movie | odd_frame | known | 4.63 | 4.63 (limit 4.0) | worst 4.6 at frame029.webp (1 of 33 frames over 4.0) |
| ringlimb109-movie | pointing_jitter | known | 31.3761 | 31.3761 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 31.4 px, largest 34.3 px (6 pairs) |
| ringheld227-pass | missing_panel | not run | 0.0 |  (limit ) |  |
| ringheld227-pass | scene_step | not run | 1.0 |  (limit ) |  |
| ringheld282-pass | full_black | fail (no base) |  | 21.9 (limit 20.0) | black sky lost at Full: up to 22 points (44% of frame053.webp black at Processed, 22% at Full; 15 of 16 frames over 20) |
| ringheld282-pass | missing_panel | not run | 0.0 |  (limit ) |  |
| ringheld282-pass | scene_step | not run | 1.0 |  (limit ) |  |
