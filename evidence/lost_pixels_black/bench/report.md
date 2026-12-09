# Image benchmark: 88667d900bd2 against ad9ea77b4826

**NEEDS EYES**. 26 items: 1 identical, 25 changed (21 outside the target), 0 not built.

- target items with a measure worse (look at them): satsearch00-mosaic, satsrchlb010-mosaic, diffusrng005-mosaic, appsatsrc003-mosaic

Built in 54 min (base) and 30 min (candidate). Targets: appsatsrc003-mosaic, diffusrng005-mosaic, satsearch00-mosaic, satsrchlb010-mosaic.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| ringsFA-mosaic | hard | changed | 2/2 | 21.57% | 235 | mosaic.webp: lit area's centre moved 13 px | Black up where tiles' lost pixels had pulled it under the rings' sky; blind Fable: better (pink tile patches and the blown block gone) |
| earthsmiled-mosaic | hard | changed | 2/2 | 4.60% | 249 |  | Black up a little (lost pixels under the sky out); blind Fable: better on the first run, the same on the rerun |
| ringmosaic04-mosaic | hard | changed | 2/2 | 41.89% | 255 | mosaic.webp: 4.68% of the base's light now black | Black up: ring gaps go black and the rings gain contrast; the 'light now black' is the lifted gaps. Blind Fable: better (faintest inner ring material close to crushed; noted) |
| storm143-mosaicmovie | hard | changed | 1/1 | 0.08% | 65 |  | Scale nudged; no visible difference (blind Fable: same) |
| shadow-mosaic | hard | changed | 2/2 | 0.00% | 19 |  | Scale nudged (largest change 19 levels); blind Fable: same |
| jupiter-atmos-mosaic | hard | changed | 1/1 | 0.05% | 62 |  | Scale nudged; blind Fable: same |
| iapetus-mosaic | plain | changed | 2/2 | 0.41% | 129 |  | Scale nudged; blind Fable: same |
| titan-cloud-mosaic | plain | changed | 2/2 | 99.10% | 80 | mosaic.webp: 0.68% of the base's light now black; mosaic.webp: lit area's centre moved 13 px; mosaic.webp: lit share 98.9% -> 96.2%; mosaic_full.webp: seam/texture 0.928 -> 1.117 | Black up to the disc's darkest real pixels: terminator shading and blue limb haze return; the left tiles fade near black (the dark side). Blind Fable: better |
| june2004-mosaic | hard | changed | 2/2 | 54.13% | 117 | mosaic.webp: 14.18% of the base's light now black; mosaic.webp: lit share 95.9% -> 77.6% | The green-tinted sky (GRN pass black pulled under by lost lines, the 'June 2004 green square') goes black; blind Fable: better |
| enceladus144-mosaic | hard | changed | 2/2 | 17.82% | 165 | mosaic_full.webp: 0.21% of the base's light now black | Scale nudged; plume kept; blind Fable: same |
| halo024F-mosaicmovie | hard | changed | 1/1 | 1.17% | 146 |  | Scale nudged; blind Fable: same |
| halo024C-mosaicmovie | hard | changed | 1/1 | 0.12% | 43 | rolling.webp: clipped 7.31% -> 7.63% | Scale nudged (clipped 7.31% -> 7.63%); blind Fable: same |
| rpx048-mosaicmovie | hard | changed | 1/1 | 0.04% | 63 |  | Tile backgrounds slightly darker; blind Fable: same / slightly better |
| titan-s09-mosaicmovie | hard | changed | 1/1 | 0.03% | 62 |  | Scale nudged; blind Fable: same |
| halo024D-mosaicmovie | hard | changed | 1/1 | 1.05% | 110 |  | Scale nudged; blind Fable: same |
| featrak238-mosaicmovie | hard | changed | 1/1 | 0.56% | 165 |  | Scale nudged; broken on both sides (blue/yellow block, a separate known defect); blind Fable: same |
| featmap238-mosaicmovie | hard | changed | 1/1 | 32.01% | 135 | rolling.webp: clipped 40.12% -> 46.42%; rolling.webp: 8.47% of the base's light now black; rolling.webp: lit share 89.2% -> 81.3% | Gray tile slab in the sky above Saturn goes black (the 'light now black'); rings were already blown on main; blind Fable: better |
| approach00A-mosaicmovie | hard | changed | 1/1 | 7.44% | 58 | rolling.webp: 2.81% of the base's light now black; rolling.webp: lit share 80.8% -> 76.0% | Greenish-gray slab in the sky below the limb goes black; blind Fable: better |
| npoledyn095-mosaicmovie | hard | changed | 1/1 | 64.22% | 73 | rolling.webp: 1.64% of the base's light now black; rolling.webp: detail 0.1834 -> 0.3302 (+80%); rolling.webp: lit area's centre moved 9 px; rolling.webp: lit share 97.0% -> 93.7% | Empty-sky squares: black up, white down; still gray squares either way. Blind Fable: better on the rerun, main on the first run (low confidence both times) |
| hyperion025-movie | hard | identical | 0/141 | 0.00% |  |  |  |
| iapetus025-mosaic | hard | changed | 2/2 | 0.10% | 49 |  | Known trade-off. The lost pixels had widened the sky-noise margin, setting black above the sky (sky drawn at 0). With them out, black is at the sky plus the true margin and the sky draws at 1-3 levels, showing the tiles' faint grid; blind Fable prefers main (high). scene_dark: base unjudged (an all-zero picture), candidate judged; the mosaic-as-it-builds is dark on both sides |
| mimas015-mosaic | hard | changed | 2/2 | 0.00% |  |  | Scale nudged; no pixel moved more than 8 levels |
| satsearch00-mosaic | target | changed | 2/2 | 99.87% | 203 | mosaic.webp: 48.25% of the base's light now black; mosaic.webp: detail 0.0199 -> 0.346 (+1639%); mosaic.webp: lit area's centre moved 307 px; mosaic.webp: lit share 99.3% -> 41.4%; mosaic_full.webp: seam/texture 0.208 -> 0.379 |  |
| satsrchlb010-mosaic | target | changed | 2/2 | 99.96% | 177 | mosaic.webp: detail 0.0076 -> 0.2268 (+2884%); mosaic_full.webp: seam/texture 1.042 -> 1.752 |  |
| diffusrng005-mosaic | target | changed | 2/2 | 99.95% | 255 | mosaic.webp: 2.61% of the base's light now black; mosaic.webp: detail 0.078 -> 0.8421 (+980%); mosaic.webp: lit area's centre moved 50 px; mosaic.webp: lit share 99.7% -> 95.1% |  |
| appsatsrc003-mosaic | target | changed | 1/1 | 99.00% | 255 | rolling.webp: 13.53% of the base's light now black; rolling.webp: detail 0.1171 -> 2.0703 (+1668%); rolling.webp: lit area's centre moved 148 px; rolling.webp: lit share 99.1% -> 66.0% |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

1 regressions, 0 fixed, 2 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ringmosaic04-mosaic | scene_dark | known | 0.818 | 0.818 (limit 0.25) | 9 of 11 sampled frames far darker than their stills; worst frame055.webp: top of the mosaic so far 75, its still's lit median 154 |
| shadow-mosaic | scene_dark | known | 0.333 | 0.333 (limit 0.25) | 2 of 6 sampled frames far darker than their stills; worst frame007.webp: top of the mosaic so far 29, its still's lit median 84 |
| iapetus025-mosaic | scene_dark | REGRESSION | None | 1.0 (limit 0.25) | 1 of 1 sampled frames far darker than their stills; worst frame076.webp: top of the mosaic so far 5, its still's lit median 69 |
