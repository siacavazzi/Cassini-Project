# 007RI AZSCNLOPH001 N_1: blown-white raw frame on the 8983 frame server (12-12)

- 007RI_today_707_fixed.jpg: today (8981, mosaic 6 of 7), PR 707 on 8983 (the raw frame), fixed (this code with PR 727 on a read-only
  public server, Mini 8963, on 8983's own cache and site). Fable 5.2, sides hidden: fixed better than today (today's mosaic has
  staircase seams and a saw-toothed wedge).
- Cause: 8983's server judged the pass while its colour sets loaded 2012/2013 kernels under color_image's own lock; the ring
  rule's SPICE call had no answer and the pass was judged as before 707 (mosaic). The published tables and the build say held
  movie, so the window asked for a steady table the server did not have (404) and showed the raw placed frame.
- race_before.txt / race_after.txt (race_probe.py): the held verdict judged 8 times quietly, 8 times while another thread swaps
  kernels the way colour sets do: before (two locks) 8/8 then 0/8 held; after (one lock, PR 727, plus the retry here) 8/8 and 8/8.
- catalog_kind_diff_8981_vs_8983.txt (catalog_kind_diff.py): every pass whose published kind or size differs between the two
  sites' tables. 707's: the 7 ring observations, as intended. CIRS C24/C25 JU (PR 726, Jupiter kernel) and IOSIC 063RI/107RI W
  (other commits on the 8983 deploy; the same with the held rule on or off) are not 707's.
- The separate cache drew every 707 held pass in its held folder (movie pictures at 128/512/1024); no old mosaic folder of those
  passes holds pictures. No redraw is needed for this change: it changes no picture, only which kind a busy server answers.
