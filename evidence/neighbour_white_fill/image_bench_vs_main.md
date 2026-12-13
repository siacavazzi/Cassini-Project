# Image benchmark: 0df6776cdbca against 55903d83df2f

**NEEDS EYES**. 3 items: 2 identical, 1 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): titan-tethys-composite

Built in 1 min (base) and 3 min (candidate). Targets: enceladus-fill-still, saturn-twice-composite, titan-tethys-composite.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| titan-tethys-composite | target | changed | 1/1 | 12.08% | 86 | composite.webp: clipped 0.00% -> 0.99% |  |
| enceladus-fill-still | target | identical | 0/1 | 0.00% |  |  |  |
| saturn-twice-composite | target | identical | 0/1 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| titan-tethys-composite | body_dimmed | fixed | 0.678 | 0.984 (limit 0.8) | main body's highlights at 98% of white |
