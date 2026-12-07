# Image benchmark: 472e0df8dcca against 5566d8b59235

**NEEDS EYES**. 4 items: 0 identical, 4 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): halo024C-mosaicmovie, titan-s09-mosaicmovie

Built in 7 min (base) and 7 min (candidate). Targets: halo024C-mosaicmovie, halo024F-mosaicmovie, rpx048-mosaicmovie, titan-s09-mosaicmovie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| halo024F-mosaicmovie | target | changed | 1/1 | 4.63% | 231 |  | Target. The fifth place's GRN loses 3-5% of its lines on every lap after the first; base holds that place's lap-1 set to the end, candidate draws its newest set from lap 3 on (_overdue). The change is that place alone (the bottom panel), now at its newest lap. |
| halo024C-mosaicmovie | target | changed | 1/1 | 2.68% | 251 | rolling.webp: clipped 6.96% -> 7.27%; rolling.webp: 0.24% of the base's light now black | Target. The top place was frozen 9 laps behind by copies that lose lines every lap; candidate shows its newest set, so the ring's shadow line across it is where it is in the last lap. 'clipped 6.96% -> 7.27%' and '0.24% of the base's light now black' are that shadow line moving across the lit disk, not a level change. |
| rpx048-mosaicmovie | target | changed | 1/1 | 0.00% | 10 |  | Target pass: 5 of its 58 frames change (lossy copies past a lap); the last picture differs by at most 10 levels, 0.00% moved (it is grown from the frames before it, _roll). Its empty and unplaced copies still hold, as before. |
| titan-s09-mosaicmovie | target | changed | 1/1 | 19.16% | 255 | rolling.webp: lit area's centre moved 16 px; rolling.webp: lit share 88.8% -> 86.2% | Target. Place 1 lost 3-12% for laps 3-8; base held lap 2 there, candidate draws the newest lossy copy from lap 4 on. The last frame's layout is the same on both (the same two tiles), but a rolling picture is grown from the one before it (_roll): what an earlier copy drew outside the newest copy's footprint stays. Laps 4-8 now drew the drifting place's copies, so the gap the base left between the two panels is filled by them. Lit area and its centre move for that reason. |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
