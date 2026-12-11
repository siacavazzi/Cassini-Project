# Image benchmark: 541769430eb7 against 7681fe4052bc

**NEEDS EYES**. 6 items: 0 identical, 6 changed (2 outside the target), 0 not built.

- target items with a measure worse (look at them): transit141-dione-movie

Built in 6 min (base) and 7 min (candidate). Targets: mutual158-titan-movie, photom028-mimas-movie, transit141-dione-movie, wind138-saturn-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| storm13-night-movie | hard | changed | 10/10 | 2.76% | 28 |  | Only a movie's tinted frames of a colour set whose bodies the movie moves more than 10 px between its filters (_per_body_planes) change: they take one colour measured on the set registered as Full color registers it (color_image.load_aligned), or play grey where that registration fails, instead of a hue per pixel from channels that do not line up. |
| m-janus10-pass | hard | changed | 44/48 | 4.08% | 156 | evened023.webp: clipped 0.00% -> 6.71% | Only a movie's tinted frames of a colour set whose bodies the movie moves more than 10 px between its filters (_per_body_planes) change: they take one colour measured on the set registered as Full color registers it (color_image.load_aligned), or play grey where that registration fails, instead of a hue per pixel from channels that do not line up. odd_frame 6.0 -> 11.6: main flashes Janus red and green frame to frame (set_hue_streaks 6.04 -> 0.19, channel_registration 4.32 -> 0.16); with one colour the movie is neutral and its held frame 11 (N1648397624's set drawn under frame 11's own picture, a doubled limb main draws too, in red) stands out against neutral neighbours. |
| transit141-dione-movie | target | changed | 150/150 | 0.78% | 86 | evened041.webp: clipped 2.55% -> 3.68% |  |
| wind138-saturn-movie | target | changed | 28/72 | 47.39% | 52 |  |  |
| photom028-mimas-movie | target | changed | 30/40 | 1.76% | 21 |  |  |
| mutual158-titan-movie | target | changed | 60/60 | 6.32% | 46 |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

1 regressions, 2 fixed, 5 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| m-janus10-pass | channel_registration | known | 4.32 | 1.535 (limit 0.7) | red or blue channel off green: p90 1.53 px, largest 1.61 px (24 colour frames) |
| m-janus10-pass | odd_frame | REGRESSION | 6.026 | 11.6472 (limit 4.0) | worst 11.6 at frame011.webp (1 of 8 frames over 4.0) |
| m-janus10-pass | pointing_jitter | known | 26.5363 | 26.5272 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 26.5 px, largest 135.0 px (23 pairs) |
| transit141-dione-movie | pointing_jitter | known | 9.7169 | 9.5174 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 9.5 px, largest 24.4 px (74 pairs) |
| transit141-dione-movie | set_hue_streaks | fixed | 0.2849 | 0.0598 (limit 0.12) | hue spread on the lit body, worst 0.060 at frame071.webp (0 of 75 moved-set frames over 0.12) |
| photom028-mimas-movie | full_own_black | known | 3.92 | 3.92 (limit 3.0) | worst tile black 3.9x its sky's (tile 18); 1 of 20 tiles over 3.0x |
| mutual158-titan-movie | pointing_jitter | known | 78.7778 | 78.7642 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 78.8 px, largest 90.8 px (29 pairs) |
| mutual158-titan-movie | set_hue_streaks | fixed | 0.1998 | 0.0496 (limit 0.12) | hue spread on the lit body, worst 0.050 at frame017.webp (0 of 30 moved-set frames over 0.12) |
