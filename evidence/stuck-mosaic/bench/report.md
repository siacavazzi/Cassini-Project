# Image benchmark: c0c6341e6e7b against 5566d8b59235

**NEEDS EYES**. 9 items: 4 identical, 5 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): halo024C-mosaicmovie, titan-s09-mosaicmovie

Built in 15 min (base) and 15 min (candidate). Targets: approach00A-mosaicmovie, featmap238-mosaicmovie, featrak238-mosaicmovie, halo024C-mosaicmovie, halo024D-mosaicmovie, halo024F-mosaicmovie, npoledyn095-mosaicmovie, rpx048-mosaicmovie, titan-s09-mosaicmovie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| halo024F-mosaicmovie | target | changed | 1/1 | 4.63% | 231 |  | Target. The fifth place's GRN loses 3-5% of its lines on every lap after the first, as a strip along one edge (0.3-0.7% inside); main holds that place's lap-1 set to the end, this branch draws its newest set from lap 3 on (_overdue). The change is that place alone (the bottom panel). Softer look there: the scene at lap 15, not the copy (tiles' high-pass detail within 4% of lap 1, channels aligned to 0.5 px); the small tab at its corner is a 2-3 px sliver of lap 14's set left by the rolling picture, SPICE placing lap 15 16 px higher (evidence 8). |
| halo024C-mosaicmovie | target | changed | 1/1 | 2.68% | 251 | rolling.webp: clipped 6.96% -> 7.27%; rolling.webp: 0.24% of the base's light now black | Target. The top place was frozen 9 laps behind by copies that lose lines (a strip along an edge) every lap; this branch shows its newest set, so the ring's shadow line across it is where it is in the last lap. 'clipped 6.96% -> 7.27%' and '0.24% of the base's light now black' are that shadow line moving across the lit disk, not a level change. |
| rpx048-mosaicmovie | target | identical | 0/1 | 0.00% |  |  | Target, identical on purpose. Its one overdue copy lost 27% (past MOVIE_HOLD_LOST), which a movie holds too (lost_held); with c0c6341e it holds here as on main. |
| titan-s09-mosaicmovie | target | changed | 1/1 | 19.16% | 255 | rolling.webp: lit area's centre moved 16 px; rolling.webp: lit share 88.8% -> 86.2% | Target. Place 1 lost 3-12% (as a strip, 0.7% inside) for laps 3-8; main held lap 2 there, this branch draws the newest lossy copy from lap 4 on. The last frame's layout is the same on both (the same two tiles), but a rolling picture is grown from the one before it (_roll): what an earlier copy drew outside the newest copy's footprint stays, so the gap main left between the two panels is filled. Lit area and its centre move for that reason. |
| halo024D-mosaicmovie | target | changed | 1/1 | 1.36% | 246 |  | Target. One strip-lossy GRN copy (frame 45, 3.2% lost, 0.1% inside) held its place's set past a lap; drawn now, the middle place's limb meets its neighbours' instead of stepping 1-2 px (the bright arc in the difference). Frames 46-50 change. |
| featrak238-mosaicmovie | target | identical | 0/1 | 0.00% |  |  | Target, identical on purpose. Its two late copies lost lines across the picture (7-9% inside); the first run drew them as stripes, c0c6341e holds them as main does (lost_held). |
| featmap238-mosaicmovie | target | changed | 1/1 | 5.13% | 196 |  | Target. Frame 59's CB2 (13.9% lost as a strip, 0.6% inside) is drawn; it fills the black notch the held copy left at the planet's right edge. Frames 59-62 change. Its other lossy copies (lines lost across the picture, 7-42% inside) still hold: the first run of this bench drew them as stripes, which c0c6341e stops (lost_held). |
| approach00A-mosaicmovie | target | identical | 0/1 | 0.00% |  |  | Target, identical on purpose. Saturn approach 2004, not Jupiter. Its four late copies lost lines across the picture (5-17% inside); held as on main (lost_held). |
| npoledyn095-mosaicmovie | target | identical | 0/1 | 0.00% |  |  | Target, identical on purpose. Its last three frames lost 19-29% with 14-21% inside: the first run drew them as combs of black bars (detail +34%, centre moved 27 px); c0c6341e holds them as main does (lost_held). |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
