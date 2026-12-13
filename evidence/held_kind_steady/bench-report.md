# Image benchmark: 9d61c11029a9 against 55903d83df2f

**PASS (nothing changed)**. 10 items: 10 identical, 0 changed (0 outside the target), 0 not built.


Built in 6 min (base) and 6 min (candidate). Targets: none named.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| saturn05-movie | plain | identical | 0/54 | 0.00% |  |  |  |
| rhea-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| enceladus15-movie | plain | identical | 0/74 | 0.00% |  |  |  |
| daphnis17-movie | plain | identical | 0/64 | 0.00% |  |  |  |
| titan-cloud-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |
| ringshadow112-movie | plain | identical | 0/18 | 0.00% |  |  |  |
| ringheld227-pass | target | identical | 0/28 | 0.00% |  |  |  |
| ringheld282-pass | target | identical | 0/108 | 0.00% |  |  |  |
| ringheld007-pass | target | identical | 0/14 | 0.00% |  |  |  |
| ringscan098-mosaic | plain | identical | 0/2 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 3 fixed, 6 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| saturn05-movie | odd_frame | known | 6.8985 | 6.8985 (limit 4.0) | worst 6.9 at frame003.webp (5 of 7 frames over 4.0) |
| saturn05-movie | scene_bright | known | 0.417 | 0.417 (limit 0.25) | 5 of 12 sampled frames far brighter than their stills; worst frame017.webp: lit median 201, its still's 118 |
| enceladus15-movie | full_own_black | known | 6.04 | 6.04 (limit 3.0) | worst tile black 6.0x its sky's (tile 1); 8 of 37 tiles over 3.0x |
| daphnis17-movie | full_own_black | known | 7.62 | 7.62 (limit 3.0) | worst tile black 7.6x its sky's (tile 3); 6 of 32 tiles over 3.0x |
| ringshadow112-movie | full_own_black | known | 12.6 | 12.6 (limit 3.0) | worst tile black 12.6x its sky's (tile 6); 6 of 9 tiles over 3.0x |
| ringheld227-pass | kind_steady | fixed | 1.0 | 0.0 (limit 0) | 0 of 2 passes judged otherwise while another thread swapped SPICE kernels (15 loads meanwhile) |
| ringheld282-pass | full_black | known | 21.9 | 21.9 (limit 20.0) | black sky lost at Full: up to 22 points (44% of frame053.webp black at Processed, 22% at Full; 15 of 16 frames over 20) |
| ringheld282-pass | kind_steady | fixed | 3.0 | 0.0 (limit 0) | 0 of 1 passes judged otherwise while another thread swapped SPICE kernels (1 loads meanwhile) |
| ringheld007-pass | kind_steady | fixed | 1.0 | 0.0 (limit 0) | 0 of 2 passes judged otherwise while another thread swapped SPICE kernels (8 loads meanwhile) |
