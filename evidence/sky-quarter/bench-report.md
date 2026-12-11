# Image benchmark: 5048c44ab320 against 72b4deeb9352

**NEEDS EYES**. 4 items: 2 identical, 2 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): ringmovie04-movie

Built in 3 min (base) and 3 min (candidate). Targets: ringmovie04-movie, saturn08-fullblack-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| ringmovie04-movie | target | changed | 44/44 | 0.00% |  | frame000.webp: lit area's centre moved 285 px |  |
| saturn08-fullblack-movie | target | changed | 84/84 | 0.91% | 247 |  |  |
| mimas015-mosaic | hard | identical | 0/0 | 0.00% |  |  |  |
| helene027-movie | hard | identical | 0/29 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 3 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ringmovie04-movie | full_black | known | 25.18 | 24.23 (limit 20.0) | black sky lost at Full: up to 24 points (81% of frame006.webp black at Processed, 57% at Full; 5 of 16 frames over 20) |
| ringmovie04-movie | pointing_jitter | known | 5.3818 | 6.2763 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 6.3 px, largest 7.2 px (31 pairs) |
| saturn08-fullblack-movie | full_black | known | 21.43 | 20.11 (limit 20.0) | black sky lost at Full: up to 20 points (72% of frame025.webp black at Processed, 52% at Full; 1 of 16 frames over 20) |
