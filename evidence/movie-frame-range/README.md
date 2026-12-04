Old (one brightness range per movie pass, main 5145dd6c) vs v2.3 (6f2d18a3): the pass's scale untouched (same frames,
same black, sky track and gentle blacks); only a frame the pass's white crushes gets a white of its own (its still's
top, at least the body's disk top), smoothed through time, inside the pass's range, never under half the pass's,
eased in across a deadband (within 20% of the pass's white: the pass's; 40% or more under: its own). Never mosaics,
mosaic movies, toss-ups or filled passes.

- pairs/: blind A/B for rings 137RI BMOVIE001, Enceladus 141EN PLMHPHR001 and Rhea 128RH (identical by design);
  key.json says which side is which; pairs.json lists frame id, time, Cassini OS link
- clips/: blind A/B clips, 30 frames at 6 fps (flicker); ref/: labelled before | after | still sheets and clips
- measures.json: per pass, side and exposure normalization (e 0 / 8): p90 and max frame-to-frame step of the lit
  median (log x100), median lit level (0-255), % of lit pixels at 255, % at 0
- bench/: the first image_bench run (on 0b11fd4f, FAIL) and, when done, the rerun on 6f2d18a3
- Earlier rounds: old/v2/v3 triples 61297814, v2.1 6c378259, v2.2 dfe47bff.
