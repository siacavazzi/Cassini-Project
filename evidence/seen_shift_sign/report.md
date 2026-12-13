# Image benchmark: 8920f4d64af7 against 55903d83df2f

**NEEDS EYES**. 2 items: 1 identical, 1 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): titan-shown-still

Built in 0 min (base) and 0 min (candidate). Targets: titan-shown-still.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| jupiter-portrait-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| titan-shown-still | target | changed | 1/1 | 67.02% | 255 | still.webp: 54.54% of the base's light now black; still.webp: lit area's centre moved 362 px |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 2 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| jupiter-portrait-composite | shown_place | fixed | 3415.0 | 0.0 (limit 0) | 0 frames placed on the body they show away from SPICE's shift for it |
| titan-shown-still | shown_place | fixed | 3415.0 | 0.0 (limit 0) | 0 frames placed on the body they show away from SPICE's shift for it |
