# Movie look: why movies show less detail than stills

Branch claude/project-thread-mnsfn4-look. Three env switches in web/frames/obs_mosaic.py, all off by default (main, 5145dd6c, exactly):

- `MOVIE_LOOK_TONE=still` (T): a movie pass's gamma starts at the stills' 2.2 and eases toward the stills' highlight gamma (EASE_GAMMA 1.6), not 3.0 easing to no lower than 2.2. Filled passes unchanged.
- `MOVIE_LOOK_VIEW=frame` (V): a movie pass's reference distance is its nearest frame's (no frame drawn smaller than taken), and each frame's view is the frame's own (centred passes: one frame across at the frame's own scale round the body by SPICE, as the still's view; others: the frame's own box), smoothed over 4 frames (Gaussian), so it pans and zooms gently.
- `MOVIE_LOOK_SHARP=still` (S): the still's last steps (detail_on_disk on a centred body, then adaptive_sharpen with its denoise) in place of the movie's detail(); Saturn and Titan skipped as the still skips them.

Passes (2010): 137RI BMOVIE001 rings, 141EN PLMHPHR001 Enceladus, 128RH MUTUALEVE003 Rhea, 125TI CLOUD002 Titan, 135SA WIND2HR001 Saturn, 141HY FLYBY001 pass 2 Hyperion. All pictures 1024 px from the pipeline (movie_webp after prebuild.make_pass; still = frame_server.processed_webp centred as the window asks, or color_webp of the frame's colour set).

Per variant folder (`TVS/`, `T/`, `V/`, `S/`):
- `pairs/`: 3 frames a pass, blind A | B (main vs variant, order random) | still (reference). `key.json` says which side is which. `pairs.json` lists frame ids.
- `clips/`: up to 40 frames from the pass's middle at 8 fps, blind A | B (in key.json).
- `measures.json`: means over every frame of the pass (main, variant, and the 3 stills): clip % (covered px at 254+), crush % (covered px at 2 or under), lit % (covered px over 25), lit_median, detail (std of lum minus its 2 px blur, on lit px), lap (mean |Laplacian| on lit px), covered % of the picture. detail and lap are per output pixel, so a view zoomed in (V) reads lower for the same ground detail: compare them only at equal framing.

## V2fS2: the branch's default (12-03)

`V2fS2/`: V2 reworked after the blind round, plus S2 (the still's sharpening only on passes main doesn't end in detail()). Both are on by default on this branch (`MOVIE_LOOK_VIEW=main` / `MOVIE_LOOK_SHARP=main` turn them off; folder tag `_lkV2fS2`, so no cache mixes with main's).
- Main's reference distance is kept. On the nearest frame's, the stabilization chain (its reaches are in reference pixels) moved 141EN's first frame 1045 px.
- Main's view is worked out as on main. Each frame is drawn on it at the zoom of the frame's own view, then cut to that view, so every colour, tint and brightness rule reads main's picture. The set's hue had been measured on the plume once the disc was cut off: 141EN's purple plume.
- A pass main does not centre is cut into stays at every repointing (the frame's middle moves over 0.2 frame between frames). A stay that holds still keeps one view, what all its frames show, 1.5% in from the edges (no wandering frame edge: 135SA). A stay that drifts (137RI's ring scan) follows its frame, smoothed, 1.5% in from its edges. The view is the shown frame's (held sets).
- Centred passes: a square round the body at least one frame (the still's scale) and the body's disk with margin, never wider than main's view, zoom smoothed over 10 frames. Titan 125TI and Saturn's summed frames: see measures. Titan's framing is identical to main's (the disk with margin needs main's view).
