# Geiger counter, live in the public page (PR 725 at b86ded33)

Public build of claude/geiger-sound (build.py --public), served with `wrangler pages dev` on the MacBook, pictures
from the staging Worker code reading R2 read-only (staging's manifest). Playwright Chromium (new headless, Metal GPU,
autoplay allowed), 1280x720, `?t=2008-06-30T08:00:00&view=follow&speed=600`, Sound on, Radiation counter 100 %.

Clicks are counted where the page starts them (an AudioBufferSourceNode whose buffer is 12 ms), by their audio
start time, per second of audio; "expected" is `cassiniSound.radiation.rate(state.et)` at the start of that second.
The audio in the clip is the page's own output, tapped where it reaches the speakers (MediaRecorder).

- Belts, 08:40-10:00 UTC (rate 40/s): 38.0 clicks/s on average over 8 seconds (Poisson spread 29-56).
- Drops under 1/s at 11:01 UTC (expected 1.3/s, heard 0); 11:00-15:00 UTC: 0-5 a second, expected 0.6-2.4.
- Paused 5 s: 0 clicks. Scrubbing back through the belts (09:30-09:38, timeline dragged) 5 s: 0 clicks.
- 2003 (before the readings): rate 0, 0 clicks.
- Console errors: 42 "Failed to load resource" 404s from the frames host, nothing else (no page errors). A 25 s probe of
  the opening caught one picture, frames/processed/W1593516433_1.webp (with its query), which the WAC window shows
  blank; picture-side, not sound.

Clip: geiger-live-pr725.mp4 (56 s, 1080x608, H.264 + AAC). Driver: drive.cjs.

| s | phase | mission time (UTC) | expected /s | heard /s |
|---|---|---|---|---|
| 0 | play | 2008-06-30 08:40 | 40.00 | 33.9 |
| 1 | play | 2008-06-30 08:50 | 40.00 | 55.9 |
| 2 | play | 2008-06-30 09:00 | 40.00 | 35.9 |
| 3 | play | 2008-06-30 09:10 | 40.00 | 34.9 |
| 4 | play | 2008-06-30 09:20 | 40.00 | 42.9 |
| 5 | play | 2008-06-30 09:30 | 40.00 | 31.9 |
| 6 | play | 2008-06-30 09:40 | 40.00 | 39.9 |
| 7 | play | 2008-06-30 09:50 | 40.00 | 28.9 |
| 8 | play | 2008-06-30 10:01 | 36.28 | 38.9 |
| 9 | play | 2008-06-30 10:11 | 31.66 | 34.9 |
| 10 | play | 2008-06-30 10:21 | 31.04 | 26.9 |
| 11 | play | 2008-06-30 10:31 | 20.54 | 12.0 |
| 12 | play | 2008-06-30 10:41 | 7.77 | 11.0 |
| 13 | play | 2008-06-30 10:51 | 2.84 | 3.9 |
| 14 | play | 2008-06-30 11:01 | 1.32 | 0.0 |
| 15 | play | 2008-06-30 11:11 | 0.84 | 1.0 |
| 16 | play | 2008-06-30 11:21 | 0.80 | 1.0 |
| 17 | play | 2008-06-30 11:31 | 0.63 | 0.0 |
| 18 | play | 2008-06-30 11:41 | 0.61 | 0.0 |
| 19 | play | 2008-06-30 11:51 | 0.64 | 1.0 |
| 20 | play | 2008-06-30 12:01 | 0.70 | 0.0 |
| 21 | play | 2008-06-30 12:11 | 0.57 | 0.0 |
| 22 | play | 2008-06-30 12:21 | 0.75 | 0.0 |
| 23 | play | 2008-06-30 12:31 | 0.66 | 0.0 |
| 24 | play | 2008-06-30 12:41 | 0.79 | 0.0 |
| 25 | play | 2008-06-30 12:51 | 0.96 | 3.0 |
| 26 | play | 2008-06-30 13:01 | 0.64 | 2.0 |
| 27 | play | 2008-06-30 13:11 | 0.66 | 0.0 |
| 28 | play | 2008-06-30 13:21 | 0.84 | 0.0 |
| 29 | play | 2008-06-30 13:31 | 0.80 | 1.0 |
| 30 | play | 2008-06-30 13:41 | 0.81 | 0.0 |
| 31 | play | 2008-06-30 13:51 | 1.03 | 2.0 |
| 32 | play | 2008-06-30 14:01 | 1.18 | 1.0 |
| 33 | play | 2008-06-30 14:12 | 1.97 | 2.0 |
| 34 | play | 2008-06-30 14:22 | 1.53 | 1.0 |
| 35 | play | 2008-06-30 14:32 | 1.11 | 2.0 |
| 36 | play | 2008-06-30 14:42 | 0.85 | 1.0 |
| 37 | play | 2008-06-30 14:52 | 1.66 | 5.0 |
| 38 | play | 2008-06-30 15:02 | 1.72 | 0.0 |
| 39 | play | 2008-06-30 15:12 | 2.41 | 3.6 |
| 40 | paused | 2008-06-30 15:22 | 2.20 | 0.0 |
| 41 | paused | 2008-06-30 15:22 | 2.20 | 0.0 |
| 42 | paused | 2008-06-30 15:22 | 2.20 | 0.0 |
| 43 | paused | 2008-06-30 15:22 | 2.20 | 0.0 |
| 44 | paused | 2008-06-30 15:22 | 2.20 | 0.0 |
| 45 | scrub | 2008-06-30 09:30 | 40.00 | 0.0 |
| 46 | scrub | 2008-06-30 09:32 | 40.00 | 0.0 |
| 47 | scrub | 2008-06-30 09:34 | 40.00 | 0.0 |
| 48 | scrub | 2008-06-30 09:36 | 40.00 | 0.0 |
| 49 | scrub | 2008-06-30 09:38 | 40.00 | 0.0 |
| 50 | 2003 | 2003-07-14 02:10 | 0.00 | 0.0 |
| 51 | 2003 | 2003-09-07 00:41 | 0.00 | 0.0 |
| 52 | 2003 | 2003-09-07 21:31 | 0.00 | 0.0 |
| 53 | 2003 | 2003-09-07 21:50 | 0.00 | 0.0 |
| 54 | 2003 | 2003-09-07 22:00 | 0.00 | 0.0 |
