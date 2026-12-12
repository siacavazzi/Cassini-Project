# Image benchmark: 0df6776cdbca against f3331aa6b838

**NEEDS EYES**. 15 items: 13 identical, 2 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): enceladus-fill-still, saturn-twice-composite

Built in 3 min (base) and 3 min (candidate). Targets: enceladus-fill-still, saturn-twice-composite.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| telesto-composite | hard | identical | 0/1 | 0.00% |  |  |  |
| moon99-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| jupiter-portrait-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| approach-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| titan04-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| rhea-glocol-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| iapetus-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| enceladus-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| storm-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| hexagon-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| titan17-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| saturn07-deck | hard | identical | 0/1 | 0.00% |  |  |  |
| titan-tethys-composite | hard | identical | 0/1 | 0.00% |  |  |  |
| enceladus-fill-still | target | changed | 1/1 | 29.92% | 165 | still.webp: detail 0.0133 -> 0.1868 (+1305%); still.webp: lit area's centre moved 12 px |  |
| saturn-twice-composite | target | changed | 1/1 | 56.13% | 213 | composite.webp: detail 0.0827 -> 0.1114 (+35%); composite.webp: lit area's centre moved 29 px |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 2 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| enceladus-fill-still | body_blown | fixed | 0.9927 | 0.0 (limit 0.5) | 0.0% of the biggest lit body at white |
| saturn-twice-composite | body_blown | fixed | 0.7729 | 0.0465 (limit 0.5) | 4.6% of the biggest lit body at white |
