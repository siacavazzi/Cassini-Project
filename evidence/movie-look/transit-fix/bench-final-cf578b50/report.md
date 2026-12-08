# Image benchmark: cf578b50ce79 against 72b4deeb9352

**NEEDS EYES**. 6 items: 3 identical, 3 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): m-janus10-pass, transit141-dione-movie

Built in 6 min (base) and 4 min (candidate). Targets: m-janus10-pass, mutual158-titan-movie, transit141-dione-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| storm13-night-movie | hard | identical | 0/10 | 0.00% |  |  | Only a movie's tinted frames of a colour set whose bodies the movie moves more than 10 px between its filters (_per_body_planes) change: they take one colour measured on the set registered as Full color registers it (color_image.load_aligned), or play grey where that registration fails, instead of a hue per pixel from channels that do not line up. |
| m-janus10-pass | target | changed | 44/48 | 4.08% | 156 | evened023.webp: clipped 0.00% -> 1.37% | Only a movie's tinted frames of a true colour set whose bodies the movie moves more than 10 px between its filters change: one colour measured on the set registered as Full color registers it. odd_frame 6.0 -> 11.6: main flashes Janus red and green frame to frame (set_hue_streaks 6.0 -> 0.2); with one colour the movie is neutral and its held frame 11 (a doubled limb main draws too, in red) stands out against neutral neighbours. Clipped: evened023 0% -> ~2% of the lit picture, the warm set hue's limb after the movie look's sharpening (S2); the hue is held under TINT_TOP (0.80 linear) for it; main's own worst Janus frame clips 7.3%. |
| transit141-dione-movie | target | changed | 150/150 | 0.78% | 95 | evened041.webp: clipped 2.55% -> 2.96% |  Clipped on evened frames within main's own range (evened044: main 11.6%, this branch 10.5% of the lit picture). |
| wind138-saturn-movie | hard | identical | 0/72 | 0.00% |  |  |  |
| photom028-mimas-movie | hard | identical | 0/40 | 0.00% |  |  |  |
| mutual158-titan-movie | target | changed | 60/60 | 6.38% | 70 |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

1 regressions, 2 fixed, 5 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| m-janus10-pass | channel_registration | known | 4.32 | 1.531 (limit 0.7) | red or blue channel off green: p90 1.53 px, largest 1.60 px (24 colour frames) |
| m-janus10-pass | odd_frame | REGRESSION | 6.026 | 11.6472 (limit 4.0) | worst 11.6 at frame011.webp (2 of 8 frames over 4.0) |
| m-janus10-pass | pointing_jitter | known | 26.5363 | 26.5266 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 26.5 px, largest 135.0 px (23 pairs) |
| transit141-dione-movie | pointing_jitter | known | 9.7169 | 9.7063 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.7 px, largest 24.3 px (74 pairs) |
| transit141-dione-movie | set_hue_streaks | fixed | 0.2849 | 0.0653 (limit 0.12) | hue spread on the lit body, worst 0.065 at frame065.webp (0 of 75 moved-set frames over 0.12) |
| photom028-mimas-movie | full_own_black | known | 3.92 | 3.92 (limit 3.0) | worst tile black 3.9x its sky's (tile 18); 1 of 20 tiles over 3.0x |
| mutual158-titan-movie | pointing_jitter | known | 78.7778 | 78.739 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 78.7 px, largest 90.8 px (29 pairs) |
| mutual158-titan-movie | set_hue_streaks | fixed | 0.1998 | 0.1167 (limit 0.12) | hue spread on the lit body, worst 0.117 at frame017.webp (0 of 30 moved-set frames over 0.12) |
