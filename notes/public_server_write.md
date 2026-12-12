# Did the --public server write into the overlay? No. Correction to my 05:5xZ report

**Finding: the --public server did not write the plan and tiles. My own unguarded test script did.** My earlier report said the server wrote them; that was wrong.

## The server
- Port 8983 on the Mac Mini, started at 05:40:34Z 12-12 (Mini 00:40:34 EST) by `~/claude-scratch/runplan/serve8983c.sh`:
  `cd ~/claude-scratch/runplan/wt-deploy3` (83d1d8ed = wt-deploy2 d0050450 + PR 728), then
  `nice -n 19 sandbox-exec -f kit/guard.sb .venv/bin/python web/frames/frame_server.py --public --site ~/claude-scratch/runplan/public-8983b --host 0.0.0.0 --port 8983 --cache /Volumes/SAM_IAC_PHOTO/claude-scratch/redraw-1211/cache --usage off`
- CASSINI_* on the process:
  - CASSINI_DATA, CASSINI_KERNELS, CASSINI_SPICE_CACHE, CASSINI_CISSCAL, CASSINI_CISSCAL_FIX and CASSINI_INDEX_CACHE: under /Volumes/SAM_IAC_PHOTO/cassini-work/archives
  - CASSINI_KEEP_SPICE_CACHE=1
  - CASSINI_ORIGINALS=/Volumes/SAM_IAC_PHOTO/cassini-work/orig12
  - CASSINI_GEOMETRY_CACHE=~/claude-scratch/runplan/geometry-8983.sqlite (a private copy)
  - Nothing sets or clears cache_only. It is always on inside resolve.resolve().

## The folder that got plan and tiles
The folder is `obs-v174-q95/DIONE_ISS_188DI_ICYEXO001_UVIS_N_0_r16.5_c1_sp1`, now in `.aside/broken-dione-0541/`. It had been emptied by my own prep728 step (the trial job's file was still in the batch). Its contents, all with mtime Dec 12 00:41:48 2026 (Mini local):

    movie_footprint2-plan4.json (78 B), plan4.json (1556 B)
    tiles-c1703e81/{0,3,6,8,11,14}.{png,json,hdr.webp}

## Timeline (UTC; Mini local is UTC-5)
- 05:40:34: 8983 restarted.
- 05:41:22 and 05:41:27: my GETs of `/` and `/frames/movie/N1745867263_1.webp` (with and without size=1024). The movie GETs got 404 337 B.
- 05:41:34: I ran a direct Python check at wt-deploy3 *outside* resolve's guard. It called `obs_mosaic._record(u, C)`, `movie_ready(...)` and `movie_path(...)` on the overlay, and printed SPICE work while it ran.
- 05:41:48 (00:41:48 local): the files above were written, during that unguarded script.

## The check that clears the server
I ran a repro on a scratch cache holding only that pass's empty folder: `resolve.prepare()`, then `resolve.resolve("/frames/movie/N1745867263_1.webp", {"size": ["1024"]}, scratch)`, as --public does. I traced it with an audit hook on every write-mode open under the scratch path, from any thread.
- Answer: `none` (404).
- Zero files created and zero writes traced. The script is `kit/srvwrite_repro.py`.

A GET to the running 8983 server on the filled folder also changed nothing.

## So
- resolve.cache_only held. The 404 was right: the folder was empty because of my prep slip.
- Lesson: never call obs_mosaic's makers (`_record`, `movie_ready`) on a live cache outside `resolve.cache_only`. Use `resolve.resolve` or a scratch copy.
