# Image benchmark: 87ec72d69e2b against bc1d32a6006c

**NEEDS EYES**. 17 items: 5 identical, 12 changed (9 outside the target), 0 not built.

- target items with a measure worse (look at them): nregmov208-mosaicmovie, norstrm176-mosaicmovie

Built in 35 min (base) and 14 min (candidate). Targets: norstrm176-mosaicmovie, nregmov208-mosaicmovie, regmap178-mosaicmovie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| ringsFA-mosaic | hard | changed | 2/2 | 0.03% | 99 |  | Saturated limb line: held at its reading next to dark sky as before; a few pixels change where the limb crosses the lit rings (two tiny dark specks at 1:1, Fable: same at viewing size). |
| earthsmiled-mosaic | hard | changed | 1/2 | 0.00% | 8 |  | A few saturated limb/ring-edge pixels; Fable: same. |
| ringmosaic04-mosaic | hard | changed | 2/2 | 0.40% | 160 |  | Faint change over the saturated Saturn panel; Fable: same. |
| shadow-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| photlit039-mosaic | hard | changed | 2/2 | 0.88% | 48 |  | Over-exposed globe filled in the colour round it instead of held white; Fable: same, no new defect. |
| phoebe-mosaic | plain | changed | 1/2 | 0.00% | 6 |  | Gray pass; at most a few levels, Fable: same. |
| saturn05-movie | plain | changed | 54/54 | 0.15% | 162 |  | Saturated ring band edges filled from their neighbours; detail measure moves on the ring edge only; Fable: same. |
| impact293-movie | hard | identical | 0/24 | 0.00% |  |  |  |
| enceladus144-mosaic | hard | identical | 0/2 | 0.00% |  |  |  |
| rx-saturn05-movie | hard | changed | 54/54 | 0.34% | 45 |  | Same frames as saturn05-movie; faint change on the disc, Fable: same. |
| featmap238-mosaicmovie | hard | changed | 1/1 | 0.42% | 119 |  | Hairlines along saturated ring edges; Fable: same. |
| ringshadow112-movie | plain | identical | 0/18 | 0.00% |  |  |  |
| nregmov208-mosaicmovie | target | changed | 2/2 | 22.13% | 38 | rolling.webp: clipped 5.11% -> 6.69% |  |
| norstrm176-mosaicmovie | target | changed | 2/2 | 38.80% | 170 | rolling.webp: clipped 4.42% -> 7.00% |  |
| regmap178-mosaicmovie | target | changed | 2/2 | 19.89% | 53 |  |  |
| npoledyn176-mosaicmovie | hard | changed | 4/5 | 0.32% | 86 |  | Blue/lavender wedge on the saturated top limb mostly gone; Fable: better. |
| hexagon199-movie | hard | identical | 0/54 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 2 fixed, 9 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ringmosaic04-mosaic | scene_dark | known | 0.818 | 0.818 (limit 0.25) | 9 of 11 sampled frames far darker than their stills; worst frame055.webp: top of the mosaic so far 75, its still's lit median 154 |
| shadow-mosaic | scene_dark | known | 0.333 | 0.333 (limit 0.25) | 2 of 6 sampled frames far darker than their stills; worst frame007.webp: top of the mosaic so far 29, its still's lit median 84 |
| saturn05-movie | odd_frame | known | 6.8985 | 6.8575 (limit 4.0) | worst 6.9 at frame003.webp (5 of 7 frames over 4.0) |
| saturn05-movie | scene_bright | known | 0.417 | 0.417 (limit 0.25) | 5 of 12 sampled frames far brighter than their stills; worst frame017.webp: lit median 201, its still's 118 |
| impact293-movie | scene_bright | known | 0.333 | 0.333 (limit 0.25) | 4 of 12 sampled frames far brighter than their stills; worst frame004.webp: lit median 181, its still's 31 |
| rx-saturn05-movie | odd_frame | known | 6.4006 | 6.3667 (limit 4.0) | worst 6.4 at frame012.webp (4 of 7 frames over 4.0) |
| rx-saturn05-movie | scene_bright | known | 0.417 | 0.417 (limit 0.25) | 5 of 12 sampled frames far brighter than their stills; worst frame026.webp: lit median 188, its still's 22 |
| ringshadow112-movie | full_own_black | known | 12.6 | 12.6 (limit 3.0) | worst tile black 12.6x its sky's (tile 6); 6 of 9 tiles over 3.0x |
| nregmov208-mosaicmovie | colour_patch | fixed | 11.02 | 0.0 (limit 5.0) | hue-only edges 0.0 px per side of the lit picture on rolling.webp (2 pictures) |
| norstrm176-mosaicmovie | colour_patch | fixed | 53.21 | 2.85 (limit 5.0) | hue-only edges 2.9 px per side of the lit picture on rolling_at157.webp (2 pictures) |
| hexagon199-movie | full_own_black | known | 9.99 | 9.99 (limit 3.0) | worst tile black 10.0x its sky's (tile 14); 25 of 27 tiles over 3.0x |
