# Image benchmark: 020d92b4500e against 55903d83df2f

**NEEDS EYES**. 16 items: 13 identical, 3 changed (1 outside the target), 0 not built.

- target items with a measure worse (look at them): fring080-movie, pallene139-movie

Built in 18 min (base) and 13 min (candidate). Targets: fring080-movie, pallene139-movie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| methone-movie | plain | identical | 0/30 | 0.00% |  |  |  |
| telesto-movie | plain | identical | 0/36 | 0.00% |  |  |  |
| daphnis17-movie | plain | identical | 0/64 | 0.00% |  |  |  |
| pan17-movie | plain | identical | 0/38 | 0.00% |  |  |  |
| mimas04-movie | hard | identical | 0/46 | 0.00% |  |  |  |
| albiorix129-movie | hard | identical | 0/39 | 0.00% |  |  |  |
| himalia00-movie | hard | identical | 0/40 | 0.00% |  |  |  |
| skathi11-veil-movie | hard | identical | 0/134 | 0.00% |  |  |  |
| ry-methone12-movie | hard | identical | 0/47 | 0.00% |  |  |  |
| hyperion025-movie | hard | identical | 0/141 | 0.00% |  |  |  |
| helene027-movie | hard | identical | 0/29 | 0.00% |  |  |  |
| fring080-movie | target | changed | 30/214 | 99.93% | 255 | frame014.webp: lit area's centre moved 357 px; frame036.webp: 76.47% of the base's light now black |  |
| pallene139-movie | target | changed | 42/42 | 100.02% | 255 | evened000.webp: lit area's centre moved 199 px; evened015.webp: 22.22% of the base's light now black | scene_dark: on main every sampled frame was black (under MIN_LIT lit pixels), so it measured nothing. Now Saturn's clouds behind Pallene show (raw frames confirm), and frames like frame020 (Pallene alone against the sky, 27 minutes later, drawn as on main) have tiny lit areas next to their stills' brighter own stretch. |
| ioeclipse-d-movie | hard | identical | 0/232 | 0.00% |  |  | Control: its black frames sit between empty colour frames drawn as flat gray squares (flat_frame), so they play as on main. Fable (12-11) judged holding them to the gray squares worse. |
| diffrings057-movie | hard | changed | 2/234 | 0.43% | 114 | evened033.webp: 100.00% of the base's light now black; evened033.webp: lit area's centre moved 185 px | Control now, not a target. 2 of 234 pictures change: evened033's colour set takes a held black frame of a channel where it took another black frame before; both are star fields on black. Its black frames between the diffuse-ring glow stay as on main, because that glow is drawn flat (sky 41, spread 3) and flat_frame cannot tell it from an empty gray square. |
| methone081-movie | hard | identical | 0/2 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

1 regressions, 3 fixed, 25 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| methone-movie | scene_dark | known | 1.0 | 1.0 (limit 0.25) | 1 of 1 sampled frames far darker than their stills; worst frame006.webp: lit median 22, its still's lit median 68 |
| telesto-movie | scene_bright | known | 0.333 | 0.333 (limit 0.25) | 4 of 12 sampled frames far brighter than their stills; worst frame000.webp: lit median 130, its still's 19 |
| daphnis17-movie | full_own_black | known | 7.62 | 7.62 (limit 3.0) | worst tile black 7.6x its sky's (tile 3); 6 of 32 tiles over 3.0x |
| mimas04-movie | odd_frame | known | 5.3802 | 5.3802 (limit 4.0) | worst 5.4 at frame018.webp (1 of 9 frames over 4.0) |
| skathi11-veil-movie | odd_frame | known | 5.8978 | 5.8978 (limit 4.0) | worst 5.9 at frame084.webp (1 of 97 frames over 4.0) |
| skathi11-veil-movie | pointing_jitter | known | 15.9916 | 15.9916 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 16.0 px, largest 35.2 px (109 pairs) |
| skathi11-veil-movie | scene_dark | known | 1.0 | 1.0 (limit 0.25) | 9 of 9 sampled frames far darker than their stills; worst frame133.webp: lit median 6, its still's lit median 130 |
| ry-methone12-movie | black_frames | known | 1.0 | 1.0 (limit 0) | 1 of 40 played pictures black between pictures that show the scene |
| ry-methone12-movie | full_black | known | 56.11 | 56.11 (limit 20.0) | black sky lost at Full: up to 56 points (100% of frame028.webp black at Processed, 44% at Full; 2 of 16 frames over 20) |
| ry-methone12-movie | full_own_black | known | 30.79 | 30.79 (limit 3.0) | worst tile black 30.8x its sky's (tile 0); 18 of 47 tiles over 3.0x |
| ry-methone12-movie | odd_frame | known | 14.9204 | 14.9204 (limit 4.0) | worst 14.9 at frame023.webp (9 of 38 frames over 4.0) |
| ry-methone12-movie | pointing_jitter | known | 10.3932 | 10.3932 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 10.4 px, largest 56.9 px (43 pairs) |
| fring080-movie | black_frames | fixed | 30.0 | 0.0 (limit 0) | 0 of 197 played pictures black between pictures that show the scene |
| fring080-movie | full_own_black | known | 116.97 | 8.49 (limit 3.0) | worst tile black 8.5x its sky's (tile 27); 34 of 214 tiles over 3.0x |
| fring080-movie | odd_frame | fixed | 6.9389 | 1.4277 (limit 4.0) | worst 1.4 at frame007.webp (0 of 195 frames over 4.0) |
| pallene139-movie | odd_frame | fixed | 7.4034 | 1.1693 (limit 4.0) | worst 1.2 at frame003.webp (0 of 3 frames over 4.0) |
| pallene139-movie | pointing_jitter | known | 4.2352 | 4.1665 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 4.2 px, largest 18.1 px (19 pairs) |
| pallene139-movie | scene_dark | REGRESSION | None | 0.333 (limit 0.25) | 4 of 12 sampled frames far darker than their stills; worst frame020.webp: lit median 3, its still's lit median 136 |
| ioeclipse-d-movie | black_frames | known | 2.0 | 2.0 (limit 0) | 2 of 60 played pictures black between pictures that show the scene |
| ioeclipse-d-movie | full_black | known | 96.72 | 96.72 (limit 20.0) | black sky lost at Full: up to 97 points (97% of frame054.webp black at Processed, 0% at Full; 8 of 16 frames over 20) |
| ioeclipse-d-movie | odd_frame | known | 55.8435 | 55.8435 (limit 4.0) | worst 55.8 at frame078.webp (28 of 58 frames over 4.0) |
| ioeclipse-d-movie | pointing_jitter | known | 21.1037 | 21.1037 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 21.1 px, largest 259.3 px (72 pairs) |
| ioeclipse-d-movie | scene_bright | known | 0.75 | 0.75 (limit 0.25) | 6 of 8 sampled frames far brighter than their stills; worst frame073.webp: lit median 52, its still's 5 |
| ioeclipse-d-movie | sets_played_grey | known | 4.0 | 4.0 (limit 0) | 4 colour sets of 2+ colour filters; 0 of 116 frames shown in colour |
| diffrings057-movie | channel_registration | known | 0.912 | 0.912 (limit 0.7) | red or blue channel off green: p90 0.91 px, largest 1.04 px (49 colour frames) |
| diffrings057-movie | full_black | known | 94.44 | 94.44 (limit 20.0) | black sky lost at Full: up to 94 points (94% of frame000.webp black at Processed, 0% at Full; 3 of 16 frames over 20) |
| diffrings057-movie | odd_frame | known | 17.5578 | 17.5578 (limit 4.0) | worst 17.6 at frame047.webp (3 of 33 frames over 4.0) |
| diffrings057-movie | pointing_jitter | known | 21.2066 | 21.2066 (limit 3.0) | frame-to-frame jump past the movie's own motion: p90 21.2 px, largest 179.6 px (97 pairs) |
| diffrings057-movie | view_hops | known | 7.0 | 7.0 (limit 1) | 7 views of 3+ frames; the camera comes back to a view it left 7 times in 13 moves between them |
