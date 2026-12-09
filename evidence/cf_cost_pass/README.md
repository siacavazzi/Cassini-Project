# Fewer frames-host requests (Cloudflare cost pass, 2026-12-08)

Every request the page sends to the frames host is one billed Worker request ($0.30 per million past 10 million a
month) and, unless the edge cache holds the object, one R2 read ($0.36 per million past 10 million). Pages (the
page, replay data) is free. Prices checked on developers.cloudflare.com on 2026-12-08.

## How it was measured

- The page built with `build.py --public` from public-release 70b7ea2d (before) and from this branch (after), the
  replay data of staging's commit 55689fca.
- The Worker of this branch (`web/worker/src`, unchanged) under `wrangler dev`, its R2 binding `remote = true`, so it
  answers from the real `cassini-os` bucket under staging's manifest (`manifest/20261205T014515Z-55689fca9ea1.json`).
- `serve.mjs` puts both on one host the way staging's routes do (Worker prefixes to the Worker, the rest as Pages).
- `rec.mjs` plays nine sessions of 3 minutes each in Chrome (Mac Mini) and records every request with Chrome's own word
  (DevTools Network events) on whether it went to the network or came from the browser's cache. Only network
  requests to the Worker's routes are counted as billed. `analyze.mjs` sorts them; `cost.py` weighs the mix and
  prices it.

Sessions: `landing` (a new visitor on the front door, "Just explore", play), `play60`, `play600`, `play3600` (normal
playback at 1, 10 and 60 min/s from 2013-07-19 20:00), `movie` (movie mode at 10 min/s, 2017-04-26 north polar
laps), `mosaic` (Earth Smiled building at 1 min/s), `jump` (a jump every 6 s, every fifth one back to the start),
`windows` (camera windows closed and opened every 15 s), `phone` (390 x 844, 10 min/s). Real-time playback, so two
runs of a session differ a little; the per-pass table counts are exact.

## Billed requests per viewer-minute

| session | before | after | steady tables before | after | 404s before | after |
|---|---|---|---|---|---|---|
| landing | 143 | 102 | 9 | 2 | 14.9 | 0.0 |
| play60 | 47 | 43 | 3 | 1 | 0.3 | 0.0 |
| play600 | 195 | 192 | 6 | 2 | 0.3 | 0.0 |
| play3600 | 567 | 558 | 45 | 10 | 0.6 | 0.0 |
| movie | 1075 | 759 | 151 | 10 | 27.2 | 23.1 |
| mosaic | 100 | 95 | 3 | 1 | 0.3 | 0.0 |
| jump | 134 | 147 | 2 | 1 | 2.5 | 1.9 |
| windows | 73 | 65 | 9 | 2 | 0.3 | 0.0 |
| phone | 192 | 141 | 4 | 2 | 0.6 | 0.0 |

Viewer mix (`cost.py`: landing 25%, play60 15%, play600 15%, phone 20%, the others 5% each): **208 -> 170** billed
requests per viewer-minute. Filmstrip 128 px requests 32.8 -> 11.1 a minute, channel tiles at 256 px 31.4 -> 0.1
(now asked at the window's size, so a channel the window showed costs nothing), steady tables 15.1 -> 2.3.

## Pictures

- `film-compare.jpg`: the WAC window in movie mode after 40 s at 10 min/s, before (top) and after (bottom): the
  filmstrip shows the same frames; 128 px requests over those 40 s 318 -> 137.
- `phone-full-compare.jpg`: phone, a colour set in full view, before (left) and after (right): the channel tiles fill in
  as before, although the small window no longer fetches them.
