# Movie passes flipping to the plain frame (left-out repeat exposures)

Sam, 2026-12-07: at 2010-12-20T15:37:05 (60x) and 2017-04-27T20:48:42 (600x) on pr673.cassinios.com the NAC window
flipped between the movie and a plain picture frame to frame.

Cause: a pass leaves its repeat exposures (same filter again within REPEAT_GAP, same pointing) out of its frames;
the pipeline stacks each into the frame before it and the frame server answers its movie address with that frame's
picture (unit_of). publish.pass_units publishes a pass's own frames only, so on the public site the page's request
for a left-out frame was a 404: the window showed the plain frame ("STEADYING MOVIE…") and held the pass cold 2 s.

Survey of every pass (main 72b4deeb): 755 movie / mosaic-movie passes, 6,408 left-out frames (Saturn 3,755, Titan
953, Enceladus 532, Jupiter 294, ...); 95 passes alternate nearly every frame.

Check web/cassini-os/bench/left_out_frames.cjs (proxy answers 404 as the public site; Mini 8972 frame server on the
v174 hub cache upstream). Pictures asked for a left-out frame / movie frames shown plain:

| moment | today | after this PR |
|---|---|---|
| 2010-12-20T15:30:00 60x 142EN PLMHPHR001 | 13 / 2 | 0 / 0 |
| 2010-12-20T15:37:05 60x (Sam's time) | 8 / 2 | 0 / 0 |
| 2017-04-27T20:48:42 600x 271EN PLUME001 (Sam's link) | 45 / 59 | 0 / 0 |
| 2017-04-27T20:39:30 600x (opens on a left-out frame) | 27 / 17 | 0 / 0 |
| 2006-04-17T06:05 60x Saturn 1X2PLRNCQ mosaic movie | 7 / 3 | 0 / 0 |
| 2015-04-13T23:20 60x 214EN plume | 21 / 6 | 0 / 0 |
| 2017-04-27T20:48:42 600x, movie mode | 35 / 59 | 0 / 0 |
| landing moment "The plumes of Enceladus" 2010-12-20T15:17:49 60x | 21 / 10 | 0 / 0 |
| the other 11 landing moments | 0 / 0 | 0 / 0 |

Clips: plume2010_today_vs_after.mp4, plume2017_today_vs_after.mp4 (project files). Stills here.
No picture changes: image_bench not run, nothing to redraw or publish again.
