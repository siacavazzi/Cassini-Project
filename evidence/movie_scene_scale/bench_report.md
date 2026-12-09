# Image benchmark: a7fd81e6d84c against 72b4deeb9352

**FAIL**. 34 items: 34 identical, 0 changed (0 outside the target), 0 not built.

- target items that did not change (the rule needs the target better): iapetus049-wac-mosaic, ringlit115-mosaic

Built in 32 min (base) and 33 min (candidate). Targets: iapetus049-wac-mosaic, ringlit115-mosaic.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| ringsFA-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| earthsmiled-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| ringmosaic04-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| shadow-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| photlit039-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| jupiter-atmos-mosaic | hard | identical | 0/1 | 0.00% |  |  |  |
| enceladus-spol-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| ringclose124-movie | hard | identical | 0/10 | 0.00% |  |  |  |
| plume279-movie | hard | identical | 0/288 | 0.00% |  |  |  |
| approach-movie | hard | identical | 0/96 | 0.00% |  |  |  |
| phoebe-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| hyperion-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| rhea-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| titan-globmap-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| iapetus-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| mimas-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| dione-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| titan-cloud-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| june2004-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| mimas167-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| storm13-night-movie | hard | identical | 0/10 | 0.00% |  |  |  |
| dione139-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| titan059-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| enceladus144-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| adj-ry-saturn04-mosaic-obs | hard | identical | 0/124 | 0.00% |  |  |  |
| mimas185-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| iapetus025-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| iapetusnav009-mosaic | hard | identical | 0/0 | 0.00% |  |  |  |
| mimas015-mosaic | hard | identical | 0/0 | 0.00% |  |  |  |
| iapetus049-wac-mosaic | target | identical | 0/2 | 0.00% |  |  |  |
| ringlit115-mosaic | target | identical | 0/2 | 0.00% |  |  |  |
| ringshadow112-movie | plain | identical | 0/18 | 0.00% |  |  |  |
| saturn027-movie | plain | identical | 0/18 | 0.00% |  |  |  |
| aurora071-movie | plain | identical | 0/8 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 11 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ringmosaic04-mosaic | scene_dark | known | 0.818 | 0.818 (limit 0.25) | 9 of 11 sampled frames far darker than their stills; worst frame055.webp: top of the mosaic so far 76, its still's lit median 154 |
| shadow-mosaic | scene_dark | known | 0.333 | 0.333 (limit 0.25) | 2 of 6 sampled frames far darker than their stills; worst frame007.webp: top of the mosaic so far 29, its still's lit median 84 |
| plume279-movie | odd_frame | known | 12.5711 | 12.5711 (limit 4.0) | worst 12.6 at frame282.webp (104 of 284 frames over 4.0) |
| storm13-night-movie | scene_bright | known | 0.6 | 0.6 (limit 0.25) | 3 of 5 sampled frames far brighter than their stills; worst frame003.webp: lit median 156, its still's 84 |
| adj-ry-saturn04-mosaic-obs | channel_registration | known | 1.02 | 1.02 (limit 0.7) | red or blue channel off green: p90 1.02 px, largest 1.03 px (62 colour frames) |
| adj-ry-saturn04-mosaic-obs | full_own_black | known | 3.3 | 3.3 (limit 3.0) | worst tile black 3.3x its sky's (tile 58); 5 of 62 tiles over 3.0x |
| iapetus049-wac-mosaic | scene_dark | fixed | 0.833 | 0.0 (limit 0.25) | 0 of 12 sampled frames far darker than their stills |
| ringlit115-mosaic | scene_dark | known | 0.714 | 0.714 (limit 0.25) | 5 of 7 sampled frames far darker than their stills; worst frame004.webp: top of the mosaic so far 60, its still's lit median 196 |
| ringshadow112-movie | full_own_black | known | 12.6 | 12.6 (limit 3.0) | worst tile black 12.6x its sky's (tile 6); 6 of 9 tiles over 3.0x |
| saturn027-movie | channel_registration | known | 1.64 | 1.64 (limit 0.7) | red or blue channel off green: p90 1.64 px, largest 1.64 px (9 colour frames) |
| aurora071-movie | odd_frame | known | 20.109 | 20.109 (limit 4.0) | worst 20.1 at frame004.webp (3 of 6 frames over 4.0) |
| aurora071-movie | scene_dark | known | 0.5 | 0.5 (limit 0.25) | 4 of 8 sampled frames far darker than their stills; worst frame004.webp: lit median 14, its still's lit median 241 |
