# A redrawn picture reaches a returning browser; unchanged pictures stay in its cache

Rig (`rig/`): two publishes into one mirror through the real publisher code (`publish.store`, the ledger,
`with_revisions`, `manifest`), served by the real Worker under `wrangler dev` (this branch with PR 699 merged in, a
local scratch merge that was never pushed), and a page made of the built `index.html`'s own code (the steady-local script with
`cassiniPublicUrl`, and head-quiet's `slices.json` line, extracted word for word by `make_harness.mjs`). Chromium
keeps one profile between the two visits, so its disk cache is a returning visitor's.

- Publish A ("v174"): four pictures.
- Publish B: the same picture versions (no tag change). One movie frame, `N1500060789_2`, is redrawn and written over
  at its same R2 key. The other three are written again with the same bytes, which the publisher skips.
  B's `slices.json` carries `revisions: {"pass": {"hmyc0": "N15000"}}`.

| Visit 2 (after publish B) | before (public-release page) | after (this PR) |
|---|---|---|
| redrawn movie frame (pass, shard N15000) | browser cache: **old picture** | network, `?x=hmyc0`: **new picture** |
| movie frame of another pass (N16000) | browser cache | browser cache |
| plain frame, same frame id (frame family) | browser cache | browser cache |
| other movie frame in the same shard N15000 | browser cache | network, `?x=hmyc0` (same bytes: the shard is the grain) |

Screenshots: `before_visit2.jpg` and `after_visit2.jpg`. Visit 1 is the same on both sides: all four fetched over the
network (`*_visit1.jpg`). "From the browser's cache" means Chrome made no request (CDP `requestServedFromCache` /
`fromDiskCache`).

Run: `rig/run.sh` (needs the rig worktree at `../rig-wt` with `web/worker/node_modules`, Playwright, and the venv).
