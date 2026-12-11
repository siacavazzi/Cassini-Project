# A colour mosaic movie's first lap builds place by place

Sam 12-08: on staging, Jupiter 2000-12-29 03:52 (ISS_C23JU_PORTRAIT_PRIME, NAC pass 0) shows the mosaic all at once
instead of building as the frames come in.

Cause: `colour_start` (34abf604, Nov 3) opened a colour mosaic movie on the picture by which *every* place of its
first lap had a whole colour set, and every frame before it showed that picture. The published rolling pictures of
this pass are one object (etag f44c83e5) for frames 0-255 of 269; the page cannot build what is not there. Not
from the 12-08 page merges (686/682).

Rule now (`colour_opening`, `rolling_layout`): the film opens in colour on the first place's whole set, and until
every first-lap place is whole only places with a whole set are drawn, each coming in as its set completes. From
`colour_start` on, nothing changes (same tiles, same names, same bytes).

- `jupiter_portrait_before_after.png`: frames 101, 196, 221, 251; left as published, right with the rule (pictures
  made by `rolling_webp` from the hub cache's tiles, APFS clones in scratch). Frames 0-181 show the first place
  alone: the camera took 180 polarizer frames before its first colour set.
- `saturn_2x2movieB003_after.png`: 00ASA 2X2MOVIEB003, the pictures where it changes (frames 0, 37, 45, 53, 61, 69).
  Lap 1's places 1-3 each missed a colour filter, so they come in on lap 2.
- `survey.py` / `survey.json`: every mosaic movie of the hub cache (cache-half-93958f7, obs-v174): 481 mosaic movies,
  282 in colour, 245 affected; 5,920 frames (of their 39,517) showed the finished first lap ahead of time. Rows:
  (folder, frames, colour, first place whole, all first-lap places whole).

Redraw: only the affected frames' rolling pictures change (frames before `colour_start`); the runs file name moves
to r3 so every pass's runs are worked out again. Test: web/test_movie_complete_sets.py.

## Review round 1 (12-08)

- **Opening (Sam's pick pending, B built):** frames before the first place's whole colour set get no picture
  (rolling_layout None: the server's 404 "no tile placed yet", the public site's marker, the window shows the frame
  as taken). `jupiter-opening-A-vs-B.jpg`: A = first place held from frame 1 (taken at 183), B = the frames as taken.
- **Later frames byte for byte:** the first bench showed every picture after colour_start moved a few levels (grown
  from the building pictures instead of drawn whole at colour_start). Building pictures now grow apart (_roll's key
  carries "first_lap"), so the picture at colour_start is drawn whole as before: rolling.webp, rolling_at256/269
  (Jupiter), 054/062/087 (Saturn) and 036/080 (pole map) are identical in the bench, and storm143 is identical.
- **Bench** (`bench/`, image_bench.py run --base 4facfacd --candidate 82c7551c, scoped to 4 items): NEEDS EYES, 0
  outside the target, 0 check regressions. New item option `rolling_views` (a mosaic movie's rolling pictures at given
  frames) and three items. "Worse by measure" lines are the building pictures against the finished lap (a lit area of
  one place has its centre elsewhere and a larger clipped share of a smaller lit area), and rolling_at001 is "no such
  picture" by design.
- **Blind Fable 5.2** (`fable-blind/`, A/B order in key.json, round 2 pictures): the building version preferred on all
  three, high confidence; final frames the same. It noted building-only edges: a dark seam line between Saturn's two
  top tiles at 38-46 (a pale streak from 54 on, in both), a soft edge and a limb notch on Jupiter at 196-221, a black
  hole where a place is still to come (221-251); the pole map's frame-80 seam is in both.
- **Redraw:** `rebuild-keys.txt`, 17,664 rolling keys (512/1024/full) of the 5,920 frames worked out per frame by
  rolling layout name (names.py, lookup.py over the R2 ledger) and 733 table keys (kind.json, fade tables). 1,169 of
  the frames become markers. Overwrite and purge.
