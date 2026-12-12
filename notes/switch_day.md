# Switch day: picture-fix copy (redraw-1211 overlay) to staging

> **Condition:** Step 8 (overlay into the hub) and ANY deletion of replaced hub folders happen only after staging is confirmed AND Sam says so in his own words (12-11 20:25Z: don't replace the current cache). Until then publish and serve from the overlay as it is; keep manifest/20261210T204827Z-3d93fa41aa85.json ready for rollback.

Written 2026-12-12 13:50Z. Nothing here runs before Sam says so. Every step runs on the Mini (`ssh mini`). Heavy steps
go through `~/agents/bin/heavy`. Write-guarded steps use `sandbox-exec -f $K/guard.sb`. The live ledger is
`$T7/claude-scratch/cf-deploy/state-r2` (LEDGER_STATE in kit/config.sh when RUN=real).

```
T7=/Volumes/SAM_IAC_PHOTO; R=~/claude-scratch/runplan; K=$R/kit; PY=~/dev/Cassini-Project/.venv/bin/python
O=$T7/claude-scratch/redraw-1211/cache; HUB=$T7/cassini-work/cache-half-93958f7; L=$T7/claude-scratch/cf-deploy/state-r2
CF='set -a; source ~/.cassini-cloudflare.env; set +a'
```

Measured figures, for the time column: scoped publish dry run, whole mission, 1,375 s (12-12). Strict key check,
4 shards, 45–48 min. Upload list: about 288k objects, about 15 GB (plus 166,865 tables). Line speed 478 Mbit/s up.
Puts were 220 obj/s in an earlier run. The R2 rate itself was not measured (the 12-12 test put was refused).

## 0. Choice (Sam): keep 713 or remove 713
- keep-713: the overlay as it is.
- remove-713: on top of that, redraw the 51 passes that carry 713 plus another fix at the revert
  (`wt-no713`, branch claude/no713-trial 4c2487bd, local). Relink the 155 713-only passes to the hub (`.aside-713a`
  holds the links), then run a scoped key recheck. 1–2 h on Mini 4 + MacBook 6 slots.

## 1. Merges (review thread; not this kit). About 0.5–1 h
Order: 713, then 716 (716 is stacked on 713); 727 before 732; then the rest of the combined branch
(`claude/picture-fixes-combined-1211`, now 6b247609 = 720 + 721 + 727 on top of the 7xx fixes); and 730 (KEPT is a
counted failure: --keep-held-keys / --keep-held-max).
Then sync main into public-release and build the public page (`web/cassini-os`) at that commit.
- Check: `git -C <deploy checkout> log -1` equals the merged public-release head, and `git diff --quiet HEAD`.
- Picture code must equal what drew the overlay: e888ae6e + 727 (2cd1f879). Diff
  `web/frames/{obs_mosaic,frame_server,resolve,prebuild,reel,calibration}.py` of the deploy checkout against
  `wt-deploy4`. Any difference beyond page/publisher files: stop, and run the full key scan again (48 min) first.

## 2. Ledger backup (before anything writes it). About 2 min
```
pgrep -f "publish.py|publish_only" && echo STOP     # no publisher alive (and no spawn orphans, ppid 1)
cp -c $L/ledger.sqlite $L/ledger.sqlite.bak-$(date -u +%Y%m%dT%H%MZ); cp $L/published.json $L/stretches.json $L/../  # T7 clone: no space
```

## 3. Publish from the overlay (publish_only2, scoped). 0.5–0.75 h (bad 1.5 h)
The publisher reads the overlay; the ledger's src paths are relative to the cache root, so they are the same paths in
the hub after step 8. Inputs (made 12-12, in $R/scoped and $R/retire):
`frames_all2.txt` (87,994 frames: every frame with a changed key, or a marker row that now draws),
`frames_proc2.txt` (2,613: processed scope), `keep_held_keys.txt` (4,029 Raw-level markers: see 3b).
```
cd <deploy checkout> && source $K/env-mini.sh && export CASSINI_GEOMETRY_CACHE=$R/geometry-8983.sqlite \
  PUBLISH_ONLY_FRAME_IDS=$R/scoped/frames_proc2.txt
~/agents/bin/heavy -n 4 --name "switch: publish" -- bash -c "$CF; sandbox-exec -f $K/guard.sb $PY $K/publish_only2.py \
  --only $R/scoped/frames_all2.txt --cache $O --to-r2 --state $L --site web/cassini-os --jobs 4 --uploads 64 \
  --keep-held-keys $R/retire/keep_held_keys.txt --keep-held-max 0 --no-manifest" 2>&1 | tee $R/switch-publish.log
```
- 3a. Check published.json: `missing` should be only the 80 Hyperion force=1 mosaics (never on the site), `refused` 0,
  `busy` 0, and `kept.count` 4,029 with `kept.unallowed` 0. A `PUBLISH FAILURE ... kept` means a key outside the
  file: read `kept.listed`, draw it or explain it. Never raise --keep-held-max to get past it.
- 3b. 730's rule: the run fails when a kept URL is NOT in the file (beyond --keep-held-max). A file key that is not
  kept is no failure (the file may list more than is kept). So check equality yourself:
  `python3 -c` comparing the keys of published.json "kept.listed" (when count ≤ 200; else count vs 4,029) with the file.
- A failed run: run it again (it resumes from the ledger). Never `--manifest-only` after a failed run.
- Optional, to make kept 0: draw the 1,343 frames' Raw-placed pictures into the HUB after step 8
  (`prebuild.py rawplaced --only <frames of keep_held_keys.txt>`, about 5 core-min), then a scoped processed publish
  of those frames. They are 2001 Jupiter frames (1,335) that the Jupiter kernel fix (726) now centres; until then
  the Raw level shows them as taken, as today.

## 4. Tables, whole mission, --fresh. About 1–5 min (12-10: 52 s)
`RUN=real $K/finish.sh uptables` (with DEPLOY_WT and SITE pointed at the merged deploy checkout and its page). Run
`tables` first if the merges change any table.

## 5. Strict key check (read-only). About 45 min
`keydiff_all.py` over the hub+overlay union with the merged code: every held key resolves to the bytes R2 holds (ledger
held md5), with 4 shards through heavy. Expected: 0 changed, the 80 Hyperion keys none, the 4,029 kept, and the
retire rows (step 9) answering none. Anything else: stop.

## 6. Manifest. About 2 min
`RUN=real $K/finish.sh manifest` (the gates: no publisher alive, tables uploaded). Note the key in
$STATE_DIR/manifest.key.

## 7. Staging deploy. About 5–10 min
`touch $STATE_DIR/switch-ok; RUN=real DATA=<replay data built at the merged commit> $K/finish.sh switch`. This deploys
the staging page + Worker + MANIFEST_KEY, rewires the PR preview routes, and runs the preview check. Then open
staging signed in and check, with page screenshots against 8983: Jupiter 2000-12-02 NAC; 007RI; 262RI; one Hati
moment; the 2001-03-08 off-centre stretch.

## 8. Overlay into the hub (after staging is checked; Sam's word on replacing the cache)
> **Condition:** Step 8 (overlay into the hub) and ANY deletion of replaced hub folders happen only after staging is confirmed AND Sam says so in his own words (12-11 20:25Z: don't replace the current cache). Until then publish and serve from the overlay as it is; keep manifest/20261210T204827Z-3d93fa41aa85.json ready for rollback.

The overlay's clones and Mini copies replace the hub's pass folders. The replaced hub folders are set aside
(`$HUB/.aside/switch-<date>/`, not deleted) so a rollback is a rename. Lists: draw-a/added.tsv (374 overlay
folders), added-mb.tsv (25,757 files from the MacBook), draw-128 folders, draw-a/added-282.txt (42 processed files),
the Mini pass copies under ~/claude-scratch/redraw-1211/passes (76 overlay links). The T7 floor is 40 GB: the clones
cost nothing, but the 38 GB of Mini copies coming back to the T7 do (T7 had 48.5 GB container free on 12-12).
That does not fit with margin, so bring those passes back first and check df before each one.

## 9. Old ledger rows (no R2 deletes)
Nothing in this publish deletes from R2, and publish.py never does. Old objects at unchanged keys stay reachable (tags
unchanged). Rows: 555 held + 34,782 marker answers now resolve none (`retire/held_none.txt`, `retire/marker_none.txt`).
The recommendation is to leave them. If they are dropped later: after a ledger backup, a kit-only
`DELETE FROM answers WHERE key IN (...)` on exactly those keys, with the held table and R2 untouched.

## 10. Restore / cleanup
- Rollback before step 8: redeploy the previous manifest (manifest/20261210T204827Z-3d93fa41aa85.json) with
  `deploy.sh --env staging all --manifest <that key>`. Objects written by step 3 stay, unserved.
- After the switch is accepted: stop 8983 and delete wt-deploy3, wt-deploy4, wtd-* and wt-no713 (if 713 was kept),
  the overlay (after step 8), $R/pubdry, $R/scoped, $R/chg, $R/kdall*, lapsig, and the ledger backup once a week
  has passed. Keep 8981 until Sam says.
