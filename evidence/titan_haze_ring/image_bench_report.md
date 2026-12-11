# Image benchmark: 6ee463932184 against 55903d83df2f

**NEEDS EYES**. 9 items: 8 identical, 1 changed (0 outside the target), 0 not built.


Built in 3 min (base) and 3 min (candidate). Targets: titan-dione-composite.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| telesto-composite | hard | identical | 0/1 | 0.00% |  |  |  |
| titan04-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| rhea-glocol-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| iapetus-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| enceladus-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| titan17-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| ry-dione17-movie | hard | identical | 0/30 | 0.00% |  |  |  |
| mutualeve189-movie | hard | identical | 0/53 | 0.00% |  |  |  |
| titan-dione-composite | target | changed | 1/1 | 7.41% | 135 |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 2 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| ry-dione17-movie | odd_frame | known | 9.6558 | 9.6558 (limit 4.0) | worst 9.7 at frame004.webp (3 of 10 frames over 4.0) |
| ry-dione17-movie | scene_bright | known | 1.0 | 1.0 (limit 0.25) | 2 of 2 sampled frames far brighter than their stills; worst frame011.webp: lit median 255, its still's 150 |
| titan-dione-composite | limb_fringe | fixed | 0.1824 | 0.0 (limit 0.05) | 0.0% of 86159 limb pixels strongly one colour |
