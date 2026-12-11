# Remake plan for PR 676 (no version bump)

PR 676 changes no version tag, so the frozen cache (cache-half-93958f7) and the site keep serving the old pictures until the
affected ones are remade, re-uploaded and purged. Nothing here runs without Sam's word. It deletes files in the hub and
writes to the live bucket.

## What changes
Only pictures that `so_far` drew in colour over the gray base, which is where `over_grey` runs. Tiles, plans, seams,
the filter mosaics (`filters-level/`), single frames, composites and stares are untouched. The bench agrees: 118 of
134 items are identical.

`remake_scan.py` (here) on the Mini, read only, over `cache-half-93958f7/obs-v174-q95`, 2026-12-07:

| | count |
|---|---|
| pass pictures with a report | 215,958 |
| drawn in colour over the gray base (can change) | **81,159** |
| files (webp, hdr.webp, png beside each report) | **122,773**, 5.42 GB |
| passes | **1,672** (`remake_passes.tsv`: folder, files) |
| by picture kind (passes) | mosaic 1,148 · movie 355 · mosaic_movie 169 |
| by size folder (files) | 1024: 40,931 · 512: 40,935 · full2048: 30,794 · full1536: 3,385 · 128: 6,728 |

This is an upper bound. A picture really changes only where the base reached past the colour or its match hit the old 4x
cap. The bench changed 16 of the ~20 colour mosaics it holds, so the plan remakes all of them rather than diffing first.
`cache-view-half-93958f7-fullres` is native-v104 (older than main's v105). If it is served, it needs the same treatment
for its colour natives. Check before step 2.

## Steps (after Sam's "merge" and his word to remake)
1. **Code.** Pull main with #676 on the Mini, and stop the 8981 server, or point it at a copy, while the files are being replaced.
2. **List.** Run `python3 remake_scan.py .../cache-half-93958f7/obs-v174-q95 ~/claude-scratch/remake676/files.txt`
   again (read only, ~25 min at nice 19). Map each pass folder to one of its frames (obs_mosaic.units over Image_index)
   for `only.txt`.
3. **Delete the old pictures.** This is needed because `prebuild --only` never remakes a file that exists. Delete each
   path in `files.txt` and its `.json` report. Also delete the 169 mosaic movies' `rolling-runs-*.json`: runs join
   byte-identical pictures (`keep_rolling_runs`), so they must be worked out again. Keep `tiles-*`, `plan*.json`,
   `seams*`, and `filters-level/`. Optionally move them to `/Volumes/SAM_IAC_PHOTO/claude-scratch/remake676/old/` first
   (5.4 GB, T7 has ~59 GB free) so it can be rolled back.
4. **Remake** through the heavy limiter on both Macs:
   `heavy -n 7 -- python web/frames/prebuild.py mosaics --cache <cache> --only only.txt --procs 7`, then the same for
   `movies` and `tables` (the steady and fade tables of the 169 mosaic movies). Run `--sample 50` first to time it.
   Re-composing from the kept filter mosaics, the estimate is roughly 1-3 s per picture: 25-70 core-hours, about
   3-7 h on the Mini plus the MacBook.
5. **Check.** Run `prebuild.py count` / the cache-completeness replay (zero-render rule) over `only.txt`, then spot-check
   the storm movie, dione, titan-cloud, earthsmiled and shadow at 8981.
6. **Re-upload.** Run `publish.py --to-r2 --cache <cache> --state ~/.cassini-publish/<bucket>` with the same families
   and stretch as the launch upload. The ledger keys each object by digest, so only changed objects are put. Its run
   log, or the ledger rows newer than the start time, give the changed keys.
7. **Purge.** Picture answers are `public, max-age=31536000, immutable`, so edge copies never expire. Purge the changed
   keys' URLs with the Cloudflare cache purge API, by URL (`purge_cache` `files`, batched), built from the changed keys
   with keys.json. If the batches are impractical (tens of thousands of URLs), purge by prefix for the families
   `/frames/mosaic/` and `/frames/movie/`, or as a last resort purge everything (costs one cold read from R2 per
   object, no data loss). Browsers that cached a picture keep it until their own cache drops it. Only a key change
   (version bump) would reach them.
8. **Clean up.** Delete `remake676/old/` once the site checks out.
