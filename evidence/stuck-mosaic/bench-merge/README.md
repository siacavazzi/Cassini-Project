# Merge-time image bench for PR 674

Base: main 1dba1b82 (with #676 mosaic grey edge). Candidate: 3ee444da, a local merge of 630a2f72 (this branch, Rolling
only, the Automatic whole-lap commits reverted) into 1dba1b82. The merge was clean and is not pushed. Same 9 targets and
the same notes.json as round 1 (`../bench/`). Run through heavy, 4 slots, 28.9 min on the MacBook.

**NEEDS EYES: 5 changed, 4 identical, 0 outside the target, 0 not built, 0 check regressions.** The same 5 changed as
in round 1. `report.md` is the bench's own report, and `sheets/` holds the bench's sheets.

## Against round 1's sheets (`../bench/sheets`, base 5566d8b5 vs c0c6341e)
- titan-s09: byte-identical sheet. That pass is single-filter, so #676 does not touch it.
- halo024F / C / D: the PR's own change (column 3) is the same. The only differences from round 1 are thin lines
  along the mosaic's outer footprint, on base and candidate alike. That is #676's sliver rule, and it is not visible
  at sheet scale (>16 levels on 0.16-0.74% of the sheet's pixels, all on edges).
- featmap238: visibly different from round 1 on both sides. #676 fills the ragged dark left and bottom edge of the
  colour mosaic. The PR's own change (frame 59's CB2 filling the notch at the planet's right edge and bottom) is the
  same as in round 1.

## Blind Fable look (featmap238, last rolling picture, sides randomized, key kept apart)
Fable preferred the candidate at about 80% confidence. Its words on the base: a "broken belt" where a stale panel steps
the bands by several pixels at the planet's right, extra vertical seam lines, and a dark notch biting into the bright
ring edge at the bottom. It named no artefact the candidate has that the base lacks, apart from a softer feathered lip
at the bottom edge.

## Tests on the merge commit
web/test_mosaic_stuck_place.py: all ok. web/test_mosaic_grey_edge.py: ok.
