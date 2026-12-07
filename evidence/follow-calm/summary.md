# Follow camera: calm by design, before/after

BEFORE = origin/public-release (f91593a5); AFTER = origin/claude/project-thread-qpm8w0 (f64af46f).
Both serve web/cassini-os as committed, with web/replay/data linked to the replay data the live Cloudflare site was
deployed from (Mini, cf-deploy worktree, built 12-04). Headless Chromium 1280x800, scale 1, ~115 frames/s (median frame 8.3-8.6 ms),
so the per-frame numbers are for a ~8.5 ms frame. Links add `welcome=0&tour=0` and the floating windows are hidden
so the drag lands on the 3D view. Turn = angle between the camera's view direction on consecutive animation frames.

## Headline

- **A, paused orbit:** BEFORE turns the view back by itself **51.8° in one frame**, 2.3 s after release (paused). AFTER keeps the user's view: 0.15° total over the 5.5 s after release (the orbit controls' own glide), 0° during the snap-back window. Paused settle before the drag: BEFORE drifts 1.2° in 3 s, AFTER 0°.
- **B, zoom while playing:** BEFORE jumps **6.4°** in one frame on the first wheel notch (follow lets go) and **6.5°** again 3.1 s later (follow takes back). AFTER: no frame over 0.29°; zooming does not let go.
- **C, clock moved while paused:** both swing to the new pointing (~119° over 6 s). BEFORE starts at full speed (0.83° per frame, 22° in the first 0.25 s); AFTER starts gently (6.1° in the first 0.25 s, peak 0.65° per frame). Paused before the jump: BEFORE drifts 0.9° in 3 s, AFTER 0°.

## Numbers

| Scenario | Window | Build | Max turn / frame | Total turn | Frames |
|---|---|---|---|---|---|
| A | paused settle, 3 s before drag | before | 0.010° | 1.21° | 361 |
| A | after release (+0.5 s → +6 s), paused | before | 51.765° | 51.90° | 631 |
| A |   of which +2 s → +3.5 s (snap-back time) | before | 51.765° | 51.83° | 179 |
| A | paused settle, 3 s before drag | after | 0.000° | 0.00° | 360 |
| A | after release (+0.5 s → +6 s), paused | after | 0.012° | 0.15° | 528 |
| A |   of which +2 s → +3.5 s (snap-back time) | after | 0.000° | 0.00° | 128 |
| B | playing, 2 s before zoom | before | 0.094° | 11.07° | 235 |
| B | zoom + 5 s after (playing) | before | 6.466° | 74.31° | 694 |
| B | playing, 2 s before zoom | after | 0.402° | 14.77° | 164 |
| B | zoom + 5 s after (playing) | after | 0.288° | 73.03° | 669 |
| C | paused, 3 s before jump | before | 0.007° | 0.93° | 363 |
| C | swing: first 0.25 s after jump | before | 0.833° | 22.11° | 30 |
| C | swing: whole 6 s after jump | before | 0.836° | 118.63° | 719 |
| C | paused, 3 s before jump | after | 0.000° | 0.00° | 360 |
| C | swing: first 0.25 s after jump | after | 0.401° | 6.10° | 30 |
| C | swing: whole 6 s after jump | after | 0.645° | 118.96° | 722 |

Files: follow-before.mp4, follow-after.mp4 (A, B, C one after another, 44 s each), follow-side-by-side.mp4
(BEFORE left, AFTER right, 48 s); json/<build>-<scenario>.json has every frame as [performance.now ms, turn deg, playing, et] plus the marks.
