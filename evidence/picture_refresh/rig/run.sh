#!/bin/zsh
# Rig: for the page before (public-release) and after (this PR): visit 1 under publish A, then publish B overwrites
# one picture at its same key, the Worker switches to B's manifest, and the same browser profile visits again.
set -e
R=${0:A:h}; WT=$R/../rig-wt; PY=~/Development/Cassini-Project/.venv/bin/python
cd $R
pkill -f "http.server 8972" 2>/dev/null || true
$PY -m http.server 8972 --bind 127.0.0.1 --directory site >/dev/null 2>&1 &
SRV=$!
worker() {   # mirror manifest log
  (cd $WT/web/worker && node tools/dev.mjs --mirror $1 --port 8971 --manifest $2 >$3 2>&1) &
  WPID=$!
  for i in {1..60}; do curl -sf http://127.0.0.1:8971/health >/dev/null && return 0; sleep 1; done
  echo "worker did not start"; cat $3; return 1
}
stop_worker() { pkill -f "wrangler.*--port 8971" 2>/dev/null || true; kill $WPID 2>/dev/null || true; wait $WPID 2>/dev/null || true; sleep 1; }
for side in before after; do
  echo "== $side"
  rm -rf $R/run-$side; mkdir -p $R/run-$side; D=$R/run-$side
  rm -rf $WT/web/worker/.wrangler   # (a fresh local R2 and colo cache for each side)
  $PY publish_ab.py A $WT $D/mirror $D/state
  worker $D/mirror manifest/20261209T200000Z-aaaaaaa.json $D/worker-A.log
  node visit.mjs http://127.0.0.1:8972/$side.html $D/profile $D/visit1.png $D/visit1.json "Visit 1, publish A (v174)"
  stop_worker
  $PY publish_ab.py B $WT $D/mirror $D/state
  worker $D/mirror manifest/20261209T210000Z-bbbbbbb.json $D/worker-B.log
  node visit.mjs http://127.0.0.1:8972/$side.html $D/profile $D/visit2.png $D/visit2.json "Visit 2 (same browser), publish B: one picture redrawn at the same key"
  stop_worker
done
kill $SRV
