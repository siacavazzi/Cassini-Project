# Image benchmark: 82c7551c6cf6 against 4facfacd6502

**NEEDS EYES**. 4 items: 1 identical, 3 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): jupiter-portrait-mosaicmovie, saturn04-2x2-mosaicmovie, polemap068-mosaicmovie

Built in 8 min (base) and 8 min (candidate). Targets: jupiter-portrait-mosaicmovie, polemap068-mosaicmovie, saturn04-2x2-mosaicmovie.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| jupiter-portrait-mosaicmovie | target | changed | 8/11 | 89.22% | 255 | rolling_at001.webp: the candidate makes no such picture; rolling_at183.webp: clipped 5.19% -> 10.88%; rolling_at183.webp: lit area's centre moved 214 px; rolling_at196.webp: detail 0.1124 -> 0.1442 (+28%); rolling_at196.webp: lit share 53.1% -> 48.5% |  |
| saturn04-2x2-mosaicmovie | target | changed | 4/8 | 50.00% | 255 | rolling_at001.webp: the candidate makes no such picture; rolling_at038.webp: detail 0.097 -> 0.1176 (+21%); rolling_at038.webp: lit area's centre moved 125 px |  |
| polemap068-mosaicmovie | target | changed | 5/8 | 55.50% | 255 | rolling_at001.webp: the candidate makes no such picture; rolling_at004.webp: lit area's centre moved 200 px; rolling_at004.webp: lit share 71.9% -> 66.2% |  |
| storm143-mosaicmovie | hard | identical | 0/1 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 0 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
