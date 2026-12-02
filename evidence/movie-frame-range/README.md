Old (one brightness range per movie pass, main 5145dd6c) vs v2.1 (each frame's own range, smoothed, inside the
pass's range; one black lift per colour set; filled passes keep the pass's range), 2010 movie passes.

- pairs/: blind A/B (key.json says which is which; pairs.json lists frame id, time, Cassini OS link)
- clips/: blind A/B clips, 30 frames at 6 fps (flicker); ref/: labelled before | after | still sheets and clips
- measures.json: per pass, side and exposure normalization (e 0 / 8): p90 and max frame-to-frame step of the lit
  median (log, x100), median lit level (0-255), % of lit pixels at 255, % of the picture at 0
- The earlier old/v2/v3 triples are in commit 61297814.
