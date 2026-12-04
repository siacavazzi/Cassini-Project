# Public site: detail off and movie-pass mosaics stay off

What the Worker does with each ask (keys.mjs, `pass/{tag}/frames/movie/` left out). Before, every form got an R2
key, and all but the plane were misses (cache completeness check 2026-12-04: about 1M detail=0 frames and 38 of 40
force=1 movie-pass mosaics missing). After, only the pre-built plane is offered; on a pass that is not filled, where
detail=0 draws the same picture, it falls back to the published plane without detail.

| ask | before | after |
|---|---|---|
| the page's plane (filled or not): `?size=1024&color=0&detail=0` | N1500060789_2.webp~color=0&detail=0&size=1024 | N1500060789_2.webp~color=0&detail=0&size=1024 · then ~color=0&size=1024 |
| detail off, colour: `?size=1024&detail=0` | N1500060789_2.webp~detail=0&size=1024 | refused (param color: 1 is not offered on the public site) |
| detail off, 512: `?size=512&detail=0` | N1500060789_2.webp~detail=0 | refused (param color: 1 is not offered on the public site) |
| detail off, 128: `?size=128&detail=0` | N1500060789_2.webp~detail=0&size=128 | refused (param color: 1 is not offered on the public site) |
| detail off, evened: `?size=1024&exposure=8&detail=0` | N1500060789_2.webp~detail=0&exposure=8&size=1024 | refused (param color: 1 is not offered on the public site) |
| detail off, Auto center off: `?size=1024&color=0&center=0&detail=0` | N1500060789_2.webp~center=0&color=0&detail=0&size=1024 | refused (param center: 0 is not offered on the public site) |
| default frame (unchanged): `?size=1024` | N1500060789_2.webp~size=1024 | N1500060789_2.webp~size=1024 |
| evened frame (unchanged): `?size=512&exposure=8` | N1500060789_2.webp~exposure=8 | N1500060789_2.webp~exposure=8 |

The camera windows (head-quiet.html): on the public site, "Open its mosaic" and a forced pass mosaic (force=1) are
offered only where the build stores that mosaic (a mosaic pass, or a toss-up's forced copy). A mosaic movie (which
rolls) and a plain movie pass keep playing their frames, as the server's own rule does without force. With the public
switch off nothing changes.

Tests: test_contracts.py all ok; test_keys.mjs 241/241; Worker npm test 18/18; test_public_film_urls 26884/26884;
test_public_published 32/32; test_public_cameras 227/230 (the same 3 failures as on public-release, not touched here);
test_publish, test_resolve ok.
