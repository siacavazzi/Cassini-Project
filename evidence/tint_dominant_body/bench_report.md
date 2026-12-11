# Image benchmark: 4c0fe6776b27 against 55903d83df2f

**NEEDS EYES**. 5 items: 1 identical, 4 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): mutual128-rhea-saturn-movie

Built in 9 min (base) and 6 min (candidate). Targets: mutual128-dione-titan-movie, mutual128-rhea-saturn-movie, mutual148-titan-saturn-movie, mutual162-titan-enceladus-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| transit141-dione-movie | hard | identical | 0/150 | 0.00% |  |  |  |
| mutual162-titan-enceladus-movie | target | changed | 46/48 | 13.42% | 24 |  |  |
| mutual128-dione-titan-movie | target | changed | 54/54 | 2.44% | 50 |  |  |
| mutual128-rhea-saturn-movie | target | changed | 54/54 | 78.89% | 35 | evened000.webp: clipped 0.00% -> 4.27% |  |
| mutual148-titan-saturn-movie | target | changed | 26/26 | 65.75% | 25 |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 3 fixed, 6 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| transit141-dione-movie | pointing_jitter | known | 9.7063 | 9.7063 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.7 px, largest 24.3 px (74 pairs) |
| mutual162-titan-enceladus-movie | tint_off_body | fixed | 0.1274 | 0.0044 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.004 at frame005.webp (0 of 23 over 0.05) |
| mutual128-dione-titan-movie | odd_frame | known | 7.8441 | 7.7435 (limit 4.0) | worst 7.7 at frame005.webp (1 of 8 frames over 4.0) |
| mutual128-dione-titan-movie | pointing_jitter | known | 15.9504 | 15.9331 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 15.9 px, largest 57.8 px (25 pairs) |
| mutual128-dione-titan-movie | tint_off_body | known | 0.2549 | 0.0931 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.093 at frame014.webp (3 of 27 over 0.05) |
| mutual128-rhea-saturn-movie | full_banding | known | 1.679 | 1.613 (limit 1.0) | Full sky banding up to 1.61 levels where Processed has black sky (16 of 16 frames over 1.0) |
| mutual128-rhea-saturn-movie | tint_off_body | fixed | 0.138 | 0.0125 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.013 at frame002.webp (0 of 27 over 0.05) |
| mutual148-titan-saturn-movie | full_own_black | known | 4.18 | 4.18 (limit 3.0) | worst tile black 4.2x its sky's (tile 7); 5 of 13 tiles over 3.0x |
| mutual148-titan-saturn-movie | tint_off_body | fixed | 0.1159 | 0.0022 (limit 0.05) | drawn hue off the set's off-disk hue, worst 0.002 at frame009.webp (0 of 13 over 0.05) |
