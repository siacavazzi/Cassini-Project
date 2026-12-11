# Image benchmark: b5b49cf55f48 against 55903d83df2f

**NEEDS EYES**. 14 items: 13 identical, 1 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): titan-tethys-composite

Built in 1 min (base) and 3 min (candidate). Targets: titan-tethys-composite.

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
| titan17-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| saturn07-deck | hard | identical | 0/1 | 0.00% |  |  |  |
| ry-dione17-movie | hard | identical | 0/30 | 0.00% |  |  |  |
| mutualeve189-movie | hard | identical | 0/53 | 0.00% |  |  |  |
| titan-tethys-composite | target | changed | 1/1 | 12.08% | 86 | composite.webp: clipped 0.00% -> 0.99% |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 2 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ry-dione17-movie | odd_frame | known | 9.6558 | 9.6558 (limit 4.0) | worst 9.7 at frame004.webp (3 of 10 frames over 4.0) |
| ry-dione17-movie | scene_bright | known | 1.0 | 1.0 (limit 0.25) | 2 of 2 sampled frames far brighter than their stills; worst frame011.webp: lit median 255, its still's 150 |
| titan-tethys-composite | body_dimmed | fixed | 0.678 | 0.984 (limit 0.8) | main body's highlights at 98% of white |
