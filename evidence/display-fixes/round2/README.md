# Round 2: 7f916e3b (255RI fix) vs public-release 3790d9c8

1. 255RI HRESCOLBC001 NAC 2017-01-01 14:29:02 / 14:56:46: colour mosaic 3 and 5 of 12 tiles, as today, in still and
   movie mode, 3 runs (02-255RI-today-734head-fixed.jpg).
2. 23 mosaic passes x still + movie, 5 jumps each: stand-in painted before the mosaic 0 (today 32 flags / 17 passes,
   187532c1 7 / 5); standin-left-up 0; aspect flips 0; transient stand-ins 0 (summary-flash-7f916e3b.txt).
3. Step-walk 18 non-mosaic stretches (334 steps): 0 differences vs PR 734 head 2656531e; older colour set back 0 on all
   (today: Jupiter 3, V2 flat fields 4, UVIS bright19001 2).
4. 9 colour mosaic passes opened / jumped onto the 2nd frame of the pass (first colour set still being taken), plus
   255RI 14:29:02: no blank window, no stuck Loading card. Mosaics 404: frame up 0.05-0.4 s. Mosaic slowed to 4 s:
   frame at ~1.54 s, mosaic at ~4.1 s (first-set-still-taken-checks.txt).
   New behaviour (03-second-frame-of-colour-mosaic-pass.jpg): on 7 of 9 passes the window now shows the pass's mosaic
   so far where today the single frame stays. At Earth Smiled's 2nd frame that mosaic is one dim tile in a mostly black
   window. 004SA 1X6MOVIEB003: the partial mosaic is a 404 (one extra request), the frame stays as today.
