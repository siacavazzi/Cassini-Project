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
