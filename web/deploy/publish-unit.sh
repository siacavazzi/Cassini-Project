#!/usr/bin/env bash
# Adds one finished chunk of the cache build (a year, or a farm unit's stretch such as 2008a) to the site, without
# touching the cache the build is writing: an APFS clone of it, the publish-only phases for the chunk on the clone
# (tables, fullview, evened, rawplaced, frames: the farm's per-unit phases leave them out), then the publisher for the
# chunk with --add, whose manifest keeps every chunk published before on the timeline. It prints the manifest key for
# `deploy.sh --env staging switch --manifest KEY`; it never switches the Worker itself.
#
#   web/deploy/publish-unit.sh --live CACHE --work DIR (--years 2013 | --from 2008-01-01 --until 2008-07-01)
#        [--to-dir MIRROR] [--site PAGE_DIR] [-n PROCS] [--uploads N] [--python PY] [--dry-run]
#        [--keep-held ROUTES] [--keep-held-keys FILE] [--keep-held-max N]
#
# --live    the cache the build writes (read only here: it is cloned, never written)
# --work    this script's own folder (a scratch-zone folder): the clone (cache-<stamp>), the tables that grow with
#           every chunk (public-tables: a chunk's alias shards keep the frames of chunks before it), a mirror's
#           state. Clones an earlier run left there are deleted once this one's publish finishes; nothing else is
# --to-dir  publish to a local mirror (the rehearsal) instead of R2; the default is R2 with the key pair from
#           ~/.cassini-cloudflare.env, its state in the publisher's own ~/.cassini-publish/<bucket>
# --site    the page folder with its replay data (data/highlights.json: the highlight thumbnails; version.json)
# -n        processes for each step (default 2), asked of the limiter ($HEAVY, default ~/agents/bin/heavy); every
#           step runs through it, so it waits for room in memory, disk and slots like any heavy job
# --uploads R2 upload threads per publish process (default 64): a PUT waits ~0.37 s on the network, and 16 in flight
#           (publish.py's default) used ~25 of the Mini's 419 Mbit/s up for 2013; the uploader backs off on 429 and 5xx
# --python  the interpreter with the pipeline's requirements (default python3)
# --keep-held, --keep-held-keys, --keep-held-max  passed to publish.py: URLs the clone cannot answer that may go on
#           serving an earlier publish's pictures (by default none may: the publish writes no manifest, and this stops)
# The archive environment (CASSINI_DATA, CASSINI_KERNELS, ...) must be exported as for the build.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
LIVE="" WORK="" TODIR="" SITE="" N=2 UPLOADS=64 PY=python3 DRY=0 STRETCH=() LABEL="" HELD=()
while [ $# -gt 0 ]; do case "$1" in
  --live) LIVE="$2"; shift ;; --work) WORK="$2"; shift ;; --to-dir) TODIR="$2"; shift ;; --site) SITE="$2"; shift ;;
  -n) N="$2"; shift ;; --uploads) UPLOADS="$2"; shift ;; --python) PY="$2"; shift ;; --dry-run) DRY=1 ;;
  --keep-held|--keep-held-keys|--keep-held-max) HELD+=("$1" "$2"); shift ;;
  --years) STRETCH+=(--years "$2"); LABEL="$LABEL$2"; shift ;;
  --from) STRETCH+=(--from "$2"); LABEL="${LABEL}from$2"; shift ;;
  --until) STRETCH+=(--until "$2"); LABEL="${LABEL}until$2"; shift ;;
  *) echo "unknown $1" >&2; exit 2 ;; esac; shift; done
[ -n "$LIVE" ] && [ -n "$WORK" ] || { echo "--live and --work are needed" >&2; exit 2; }
[ ${#STRETCH[@]} -gt 0 ] || { echo "the chunk is needed: --years, or --from and --until" >&2; exit 2; }
LIVE="$(cd "$LIVE" && pwd)"
case "$WORK/" in "$LIVE"/*) echo "--work must be outside the live cache" >&2; exit 2 ;; esac
HEAVY="${HEAVY-$HOME/agents/bin/heavy}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CLONE="$WORK/cache-$STAMP"
TABLES="$WORK/public-tables"

run() {  # name, command...: through the limiter (HEAVY="" runs it directly: the tests)
  local name="$1"; shift
  if [ "$DRY" = 1 ]; then echo "$*"; return; fi
  if [ -n "$HEAVY" ]; then "$HEAVY" -n "$N" --name "publish-unit $LABEL: $name" -- "$@"; else "$@"; fi
}

mkdir -p "$WORK"
# 1. the clone: APFS shares the blocks, so it costs only the files' entries (8.5 min for the half cache on the T7)
if [ "$(uname)" = Darwin ]; then run clone cp -c -R "$LIVE" "$CLONE"; else run clone cp -a --reflink=auto "$LIVE" "$CLONE"; fi

# 2. the publish-only phases for the chunk, on the clone
cd "$ROOT"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for phase in tables fullview evened rawplaced frames; do
  extra=()
  [ "$phase" = tables ] && extra=(--tables-out "$TABLES")
  run "$phase" "$PY" web/frames/prebuild.py "$phase" --cache "$CLONE" "${STRETCH[@]}" --live '' --procs "$N" "${extra[@]}"
done

# 3. the publish: the chunk's pictures and every table, then the manifest naming every chunk published so far
if [ -n "$TODIR" ]; then
  DEST=(--to-dir "$TODIR" --state "$WORK/state-mirror")
else
  CREDS="${CASSINI_CLOUDFLARE_ENV:-$HOME/.cassini-cloudflare.env}"
  if [ "$DRY" = 0 ]; then
    [ -f "$CREDS" ] || { echo "no $CREDS (R2 key pair)" >&2; exit 2; }
    set -a; . "$CREDS"; set +a
  fi
  DEST=(--to-r2 --uploads "$UPLOADS")
fi
SITEARG=()
[ -n "$SITE" ] && SITEARG=(--site "$SITE")
LOG="$WORK/publish-$STAMP.log"
if [ "$DRY" = 1 ]; then
  run publish "$PY" web/frames/publish.py --cache "$CLONE" "${STRETCH[@]}" --tables "$TABLES" --add --jobs "$N" "${SITEARG[@]}" ${HELD[@]+"${HELD[@]}"} "${DEST[@]}"
  exit 0
fi
run publish "$PY" web/frames/publish.py --cache "$CLONE" "${STRETCH[@]}" --tables "$TABLES" --add --jobs "$N" \
  "${SITEARG[@]}" ${HELD[@]+"${HELD[@]}"} "${DEST[@]}" | tee "$LOG"
KEY="$(tail -1 "$LOG")"
case "$KEY" in manifest/*.json) ;; *) echo "the publish wrote no manifest (last line: $KEY); clones kept" >&2; exit 1 ;; esac

# 4. the clones earlier runs left (this script's own): the chunk's pictures are published, the next run clones afresh
for old in "$WORK"/cache-*; do
  [ "$old" = "$CLONE" ] || [ ! -d "$old" ] || rm -rf "$old"
done
echo "published $LABEL; switch with: web/deploy/deploy.sh --env staging switch --manifest $KEY"
