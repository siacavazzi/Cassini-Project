# Blank black frames in movies

## What was wrong

I looked at every movie picture in the hub cache (287,583 pictures in 10,236 passes) and sorted the black ones by cause:

| Cause | Pictures | Passes | What this PR does |
|---|---|---|---|
| A. A good picture drawn black: Saturn or the rings fill a small moon's frame, the "stray-light veil" rule takes that bright background for a veil and lifts the black above the white | 58 | 21 | fixed: light as bright as a sunlit surface (median over `GLOW_IOF[1]`) and far over its pixel noise (`LIT_SNR` 30) is never a veil |
| B. A black picture between pictures that show the scene: faint content under the pass black, and the blank rule only looks at the picture just before and after | 126 | 29 | fixed: `dark_frame` holds a picture with under 0.1% of its pixels lit, that does not draw its small moon (`disk_lit`), when the nearest pictures of the same filter on both sides show the scene: at least 1% lit and not one flat gray square (`flat_frame`) |
| C. Dark because the scene is dark (a moon fading in a light curve, an eclipse, a faint target) | 2,453 | 261 | left alone, on purpose |
| Already held (plays the picture before it) | 2,053 | 139 | unchanged |

A held picture is skipped, not repeated: it plays the last good picture's slot, so `repeat_frames` stays clean.

## Before / after

- `fring080-before-after.jpg`: 080RF FRSTRCHAN001 (F ring and Prometheus, 2008-08-09). Each row is the raw frame with its own stretch, then main (served now), then with the fix.
  - Top row: frames 14 to 26, Saturn's cloud tops behind the ring, are black on main and show with the fix (cause A).
  - Bottom row: frames 36 to 52, a few codes over noise, are black on main and held to frame 35 with the fix (cause B).
- `pallene139-before-after.jpg`: 139PL (Pallene, 2011-10-16), as raw | main | fix. Saturn's clouds behind Pallene were black on main and show with the fix. Pallene's dark side is a silhouette against them, as in the raw.
- `bench/`: the final scoped image bench (16 movie items: the targets plus every small-moon and speck movie the rules could touch). The verdict is **NEEDS EYES**: 13 identical, F ring and Pallene changed as intended, diffuse rings 2 star-field pictures. The report, the sheets and the notes are there.

What the bench and Fable 5.2 found along the way, and what changed because of it:

| Run | Found | Change |
|---|---|---|
| 1 (60 items) | Mimas 2004's noisy UV1 frame (0.017 I/F at 7 times its noise) was taken for real light | real light must also be `LIT_SNR` 30 times its pixel noise |
| 1 | Methone 2012 frame029 (Methone on black) was held because its neighbours' sky noise counted as drawn | a frame that draws its small moon (`disk_lit`) is never dark |
| 2, Fable | Io eclipse black frames were held to their empty gray twins: a second gray square | a flat gray neighbour is no measure of the scene (`flat_frame`), in the rule and in the bench check |

Left as on main, on purpose:
- The Io eclipse black frames: their neighbours are empty gray squares.
- The diffuse-ring black frames (057RI): their glow is drawn as flat as an empty frame, and the pipeline cannot yet tell the two apart.

Fable also noted that the F ring cloud frames come out very bright. They are drawn on the pass's white of 0.079 I/F, and the clouds are 0.076 I/F. That is the pass's brightness range, a separate question from this fix.

## Redraw

`redraw.tsv` lists 255 passes and 5,057 movie pictures. This is an upper bound: it also counts every small-moon pass whose tile black is over 0.005 I/F, because the veil rule could change there too.

- 21 passes / 902 pictures: good picture drawn black
- 29 passes / 2,089 pictures: black picture between lit pictures
- 209 passes / 2,733 pictures: small-moon pass with a high black (may change)

Cost, from the hub's 080RF pass (214 frames: 99 MB tiles, 101 MB movies, about 0.93 MB a frame) and the bench's build rate: about 4.7 GB rewritten in place (not added), and roughly 8 to 15 core-hours for tiles plus the three movie sizes.

The tiles must be remade, not just the movies, because the new hold reads `drawn` from the tile report. Old reports lack it, and then the rule does nothing.
