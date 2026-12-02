Old (one brightness range per movie pass, main 5145dd6c) vs v2.2 (0b11fd4f): each frame's own range, smoothed,
inside the pass's range, one black lift per colour set, filled passes on the pass's range, and a deadband: a frame
whose own white is within 20% of the pass's keeps the pass's range, 40% under or more takes its own, eased between.

- pairs/: blind A/B for the passes v2.2 changes (rings 137RI BMOVIE001, Enceladus 141EN PLMHPHR001) and Rhea 128RH
  (unchanged by design); key.json says which side is which; pairs.json lists frame id, time, Cassini OS link
- clips/: blind A/B clips, 30 frames at 6 fps (flicker); ref/: labelled before | after | still sheets and clips
- measures.json (old vs v2.2, all 6 passes): per pass, side and exposure normalization (e 0 / 8): p90 and max
  frame-to-frame step of the lit median (log x100), median lit level (0-255), % of lit pixels at 255, % at 0.
  Saturn 135SA, Hyperion 141HY, Rhea 128RH and Titan 125TI come out as old within noise.
- Earlier rounds: old/v2/v3 triples in 61297814, v2.1 pairs in 6c378259.
