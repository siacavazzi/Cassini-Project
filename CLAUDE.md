# Notes for agents working on this repo

## Showing Sam a moment: send a link

When you want to show Sam something at a specific moment of the mission (a picture, a flyby, a bug, a before/after),
send a Cassini OS link that opens on that moment and view, not just a date. The page keeps these query
parameters in its address bar at all times (`web/cassini-os/src/link.html`; README section "Shareable links"):

```
http://192.168.68.52:8765/?t=2005-02-17T05:46:09&view=enceladus&speed=3600&play=0
```

| parameter | value |
|---|---|
| `t` | mission time, UTC, to the second (`2005-02-17T05:46:09`; no `Z`) |
| `view` | `follow` (Cassini with the follow camera), `cassini` (Cassini, free camera) or a body in lower case (`saturn`, `titan`, `enceladus`, ...) |
| `cam` | optional free-camera position `x,y,z` around the view's target; only copy it from a real address bar, leave it out otherwise |
| `speed` | mission seconds per second of playback (`60`, `600`, `3600`, `86400`) |
| `play=0` | open paused, which is usually what you want for showing a single picture |
| `movie=1` | open in movie mode |
| `ambient=1` | open in ambient mode (or a mode: `live`, `60`, `600`, `3600`, `pictures`, `highlights`); `live` ignores `t` and runs ten years behind today |

Other parameters keep working alongside them (`?finale`, `?frames=`, `?tex=`).

- The host is the live site, `http://192.168.68.52:8765/` (or a preview port when the change is not merged yet).
  When Sam is away from home Wi-Fi, use the Tailscale address `http://100.76.189.126:<port>/` instead. Never link
  `/replay/`.
- Use a frame's own time for `t` (from the catalog, `web/replay/data/catalog`, or the frame's label) and pause it,
  so the camera windows show that picture when the page opens.
- To share a link you got from the page itself (a Playwright run, a flag in `/flags/`), copy `location.href` as it
  is: it already holds the time, view, camera and speed. In page code, `window.cassiniLink.href()` returns the same
  link.
- Put the link in the message next to the screenshot or video, so Sam can open the same moment and look around.

## Compute on the viewer's computer

Sam's rule (2026-10-27): the site must stay runnable on the one Mac Mini plus Cloudflare storage. So work that
depends on a viewer's settings (slider values, looks, smoothing, gains, mixes) runs in the page, on pictures and
small JSON the pre-build already holds. The server measures once per pass in the pre-build, draws only the one
default variant, and handles cold passes and exports. A page-side step is a line-for-line port with a test against
the Python (`web/test_steady_local.py`, `web/frames/test_studio_look.py`), never a second implementation. Read
`docs/compute-on-viewer.md` before adding a setting that changes pictures.

## Scratch zone: where Claude's working data goes

Sam's rule (2026-11-29): everything a thread generates for its own work lives under one root per drive, in a
subfolder named for the thread (`<root>/<thread>/`), so cleanup never waits on a permission prompt:

| Drive | Root |
| --- | --- |
| MacBook | `/Users/samiacavazzi/claude-scratch` (`~/claude-scratch`) |
| Mac Mini | `/Users/lazarus/claude-scratch` (`~/claude-scratch`) |
| T7, on the Mini | `/Volumes/SAM_IAC_PHOTO/claude-scratch` |
| LaCie, on the Mini | `/Volumes/LaCie/claude-scratch` (nearly full: use the T7 first) |

- **What goes there**: worktrees and scratch checkouts, caches built for a test or preview, benchmark worktrees,
  results and reports (`image_bench.py` defaults to `~/claude-scratch/image-bench`, or `$CASSINI_SCRATCH`), renders,
  logs, experiments and old builds. Not in `~`, `~/cassini-build`, `~/dev/scratch` or loose on a drive.
- **Anything under those roots is disposable and may be deleted without asking**, by any thread, and the Claude
  settings on both Macs pre-approve it. Before deleting another thread's folder, check that no running job uses it
  (`heavy --status`, `tmux ls`, `lsof +D`); a bench base result someone deletes is just rebuilt.
- **Evidence still linked** from an open PR, a review or the taste page does not live in the zone: it goes in the
  PR's `evidence/` folder or the project's shared folder (`/mnt/project-files`), where it stays until the PR is
  merged or closed or the taste call is answered.
- **Never outside those roots.** Deliverables stay out of it: the full-build and live caches (`8765`/`8899`, the farm's
  `build-cache`), the mission zips, 12-bit originals, `cisscal`, sparsebundles, and Sam's own files.
- Folders from before the zone (`~/cassini-build/*`, `/Volumes/LaCie/claude_scratch_spk`, the T7's `cassini-work`
  scratch) keep the old rule: a thread deletes only what it made there.

## Heavy jobs go through the limiter; clean up after yourself

On 2026-11-16 the MacBook hard-crashed: more than 100 benchmark processes filled its 48 GB of memory, and with
the disk full there was no room left for swap. Since then:

- **Every heavy job runs through `~/agents/bin/heavy`**, on both Macs: renders, evidence batches, benchmarks,
  test sweeps and builds. Use `heavy -n <processes> --name "<thread>: <job>" -- <command>`, and `heavy --status`
  shows who holds what. The limiter sets the slot count and the per-thread cap (`~/agents/heavy.max`,
  `~/agents/heavy.cap`) and caps each job's worker counts at its slots. It also waits for disk and memory room: no
  job starts under 60 GB free on the MacBook (50 GB on the Mini) or without about 2.5 GB of memory per slot, and
  `heavy-guard` pauses running jobs when either gets low. A job gets its own `TMPDIR`, which is deleted when the
  job ends. Don't start parallel work outside it.
- **Each thread deletes what it created as soon as it is done with it**: experiment folders, scratch checkouts and
  clones, benchmark worktrees, its scratch caches and results, temp files and old evidence. New working data goes
  in the scratch zone above, where any thread may delete it; linked evidence stays outside it (see above).
  Outside the zone the old rule holds: that is approved in advance (Sam, 2026-11-16), but for a thread's own files
  only, and evidence an open PR, a review or the taste page still links stays until the PR is merged or closed or
  the taste call is answered. Never delete what
  another thread or Sam created outside the zone, and a cache or result there that another thread may reuse stays (the
  SPICE cache, `geometry.sqlite`, the replay data, the attitude folders). Benchmark base results now live in the
  zone (`~/claude-scratch/image-bench`, `/Volumes/SAM_IAC_PHOTO/claude-scratch/image-bench`) and are disposable:
  deleting them only costs a rebuild. Never delete the mission zips, the 12-bit
  originals, `cisscal`, the full-build or live caches, sparsebundles, or Sam's own files. Push or bundle any
  unpushed commits first.
- **Evidence is kept only as small final files**: on the PR (committed under `evidence/`) or in the project's
  shared folder. Working renders and intermediate caches go once the evidence exists.
- **When a thread finishes, it says what it deleted and how much disk is free** on each Mac it used
  (`df -h /System/Volumes/Data`).

## Image changes need the benchmark report

Sam's rule (2026-11-13): a pull request that can change a served picture (a picture version bump, or a change to the
pipeline, calibration, `obs_mosaic`, `reel`, `color_image`, `mosaic`, `stacking` or `frame_server`'s makers) runs the
image regression benchmark against the `main` it merges into, and attaches its report: the verdict, the table and the
sheet of every changed item.

```
python web/frames/image_bench.py run --base origin/main --candidate HEAD --target <items it means to change> \
    --notes notes.json --hosts local,mini
```

Runs are scoped (Sam, 2026-12-01): the tool builds only the items the change can affect (by each item's code trace,
kept from earlier builds), the targets always, plus two spot checks of the rest, and the report says why each item is
in. Do not pass `--items` to save time any more, and use `--full` only when the scope is in doubt (a change to
packages, C code or inputs outside the repo; see "Scope" in `docs/image-benchmark.md`). The first run on a new tool
version or new inputs builds everything once, which leaves the traces.

It merges only when every item in the run's scope builds on both commits, the target items look better, and nothing outside the target
is worse, by the measures (clipped, crushed, lit, detail, seams, centre) or by eye. Every change outside the target
must be explained in `--notes`, and the report must show no new over-processing. A `FAIL` verdict blocks the merge.
`NEEDS EYES` means the reviewer looks at every changed sheet before approving. A defect a PR fixes that is not in the
set goes into `web/frames/image_bench_items.json` in the same PR. The full rule and how the measures work are in
`docs/image-benchmark.md`.

The benchmark also runs defect checks (`web/frames/bench_checks/`) on both commits' pictures: repeated or odd movie
frames, colour drawn gray, a colour cast, blown white, a halo past a limb, and the checks other threads add. A check
the candidate fails where the base passed fails the run. A check that fails on both sides is a known defect, listed in
the report. A new kind of defect gets a check (its own module there) with a small item that shows it, and proof that
it fails on the old bad output and passes on good output.
