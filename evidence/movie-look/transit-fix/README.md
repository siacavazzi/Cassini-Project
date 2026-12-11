# Movie colour sets whose bodies moved between filters

Sam 2026-12-07, Dione with Tethys passing (2010-12-06 07:03, ISS_141DI_MUTUALEVE002 NAC pass 0): in movie mode the moons "turn yellow a little bit" with "weird artifacting", which colour mode does not show.

The rule: only a movie's tinted frames of a **true colour** set (3 filters, GRN in the middle, a true blue last) whose bodies the movie moves more than 10 px between its filters change. They take one colour, measured on the target's disc in the set as Full color registers it (color_image.load_aligned), or in the nearest set within 3 cycles that registers; grey where none does. False colour sets (methane, CB2/MT2, IR1/UV3) stay as main draws them. Where one hue would take a channel past TINT_TOP (0.80 linear), the pixel fades toward its own grey, so the movie look's sharpening does not clip the limb.

Top-level sheets (final code): main 72b4deeb | this branch cf578b50 | colour mode's own still of the same set (8981, the v174 cache; framed as the still, not the movie).

- transit141-dione-movie.jpg: frames 30-34. Main: pink with green streaks (frame 30), cream/yellow (32-34). Fix: one neutral colour, like colour mode.
- mutual158-titan-movie.jpg: Titan with a small moon. Main paints the moon as orange as Titan and blotches Titan's upper limb pink and green (frame 20); the fix keeps one hue.
- m-janus10-pass.jpg: main flashes Janus yellow-green and magenta-red frame to frame; the fix is neutral.
- wind138-saturn-movie.jpg, photom028-mimas-movie.jpg: older code. Under the true-colour rule these false colour sets are byte-identical to main (as is storm13-night-movie).

## Final bench: bench-final-cf578b50/ (main 72b4deeb vs cf578b50)

NEEDS EYES, 6 items: 3 identical (storm13, Saturn wind138, Mimas photom028), 3 changed, all targets, 0 outside the target.

- set_hue_streaks fixed on Dione (0.285 -> 0.065) and Titan (0.200 -> 0.117, limit 0.12).
- **Titan 0.117** (it was 0.050 before the clipping fix): this is the TINT_TOP fade. Titan's brightest orange limb pixels fade toward grey so they don't clip, which widens the measured hue spread. A probe build with the fade switched off measured 0.050 again, but clipped evened008 on 6.1% of the lit picture instead of 0.9%. All three blind Titan pairs favour the fix (below).
- m-janus10 odd_frame 6.0 -> 11.6: main flashes Janus red and green; with one colour the movie is neutral, and its held frame 11 (a doubled limb main draws too, in red) stands out against neutral neighbours.
- Janus evened023 clipped 0% -> 1.4% of the lit picture (6.7% before TINT_TOP; main's own worst Janus frame clips 7.3%).
- Dione evened frames clip within main's own range (evened044: main 11.6%, this branch 10.5%).

## Blind judging (Fable 5.2)

- blind-final/: final code, 10 pairs (Dione, Titan, Janus): **fix 7, main 0, tie 3**; Titan 3 of 3 for the fix.
- blind-merged/ (6 pairs, fix 4, main 0, tie 2) and blind/ (14 pairs, fix 12, main 0, tie 2): earlier commits.

## Redraw

rebuild-keys.txt: the 108 movie passes (2,304 frames) with a tinted frame of a true colour set whose bodies move over 10 px, read from main's 1024 movie reports. This PR has no version bump, so these passes' movie keys must be overwritten (or purged on Cloudflare) in the combined upload.

Older: bench-1e200cae/ and bench-merged-7681fe40/ (before the true-colour rule and TINT_TOP).
