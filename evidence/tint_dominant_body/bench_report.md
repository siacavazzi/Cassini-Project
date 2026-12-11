# Image benchmark: 2e7dd68935ec against 55903d83df2f

**NEEDS EYES**. 5 items: 1 identical, 4 changed (0 outside the target), 0 not built.


Built in 9 min (base) and 7 min (candidate). Targets: mutual128-dione-titan-movie, mutual128-rhea-saturn-movie, mutual148-titan-saturn-movie, mutual162-titan-enceladus-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| transit141-dione-movie | hard | identical | 0/150 | 0.00% |  |  |  |
| mutual162-titan-enceladus-movie | target | changed | 46/48 | 13.41% | 25 |  |  |
| mutual128-dione-titan-movie | target | changed | 54/54 | 2.46% | 47 |  |  |
| mutual128-rhea-saturn-movie | target | changed | 54/54 | 79.19% | 35 |  |  |
| mutual148-titan-saturn-movie | target | changed | 26/26 | 66.21% | 24 |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 3 fixed, 6 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| transit141-dione-movie | pointing_jitter | known | 9.7063 | 9.7063 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.7 px, largest 24.3 px (74 pairs) |
| mutual162-titan-enceladus-movie | tint_off_body | fixed | 0.1274 | 0.0044 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.004 at frame005.webp (0 of 23 over 0.05) |
| mutual128-dione-titan-movie | odd_frame | known | 7.8441 | 7.6548 (limit 4.0) | worst 7.7 at frame005.webp (1 of 8 frames over 4.0) |
| mutual128-dione-titan-movie | pointing_jitter | known | 15.9504 | 15.9603 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 16.0 px, largest 57.9 px (25 pairs) |
| mutual128-dione-titan-movie | tint_off_body | known | 0.2549 | 0.0927 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.093 at frame014.webp (3 of 27 over 0.05) |
| mutual128-rhea-saturn-movie | full_banding | known | 1.679 | 1.621 (limit 1.0) | Full sky banding up to 1.62 levels where Processed has black sky (16 of 16 frames over 1.0) |
| mutual128-rhea-saturn-movie | tint_off_body | fixed | 0.138 | 0.0181 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.018 at frame000.webp (0 of 27 over 0.05) |
| mutual148-titan-saturn-movie | full_own_black | known | 4.18 | 4.18 (limit 3.0) | worst tile black 4.2x its sky's (tile 7); 5 of 13 tiles over 3.0x |
| mutual148-titan-saturn-movie | tint_off_body | fixed | 0.1159 | 0.0026 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.003 at frame009.webp (0 of 13 over 0.05) |
