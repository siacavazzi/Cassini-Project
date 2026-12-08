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
