# Image benchmark: c5053e10a27c against 55903d83df2f

**NEEDS EYES**. 3 items: 1 identical, 2 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): jupiter-departure-still, jupiter-departure-composite

Built in 1 min (base) and 1 min (candidate). Targets: jupiter-departure-composite, jupiter-departure-still.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| jupiter-portrait-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| jupiter-departure-still | target | changed | 1/1 | 20.66% | 255 | still.webp: 21.15% of the base's light now black; still.webp: lit area's centre moved 62 px |  |
| jupiter-departure-composite | target | changed | 1/1 | 27.96% | 255 | composite.webp: 38.46% of the base's light now black; composite.webp: lit area's centre moved 104 px |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 1 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| jupiter-departure-still | spice_place | known | 1342.0 | 6.0 (limit 0) | 0 of this item's frames and 6 of the mission's SPICE could not place for want of kernel coverage (JANUS 3, PROMETHEUS 3) |
| jupiter-departure-composite | spice_place | fixed | 3.0 | 0.0 (limit 0) | 0 of this item's frames and 6 of the mission's SPICE could not place for want of kernel coverage (JANUS 3, PROMETHEUS 3) |
