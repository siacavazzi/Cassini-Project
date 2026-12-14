# Image benchmark: 0704b8e080ed against 55903d83df2f

**NEEDS EYES**. 9 items: 5 identical, 4 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): june2004-mosaic

Built in 7 min (base) and 7 min (candidate). Targets: approach-composite, june2004-mosaic, jupiter-cb1-composite, saturn-cb1-composite.

| item | group | status | pictures changed | moved >8 levels (worst) | largest change (levels) | worse by measure | note |
|---|---|---|---|---|---|---|---|
| saturn04-2x2-mosaicmovie | hard | identical | 0/6 | 0.00% |  |  |  |
| jupiter-atmos-mosaic | hard | identical | 0/1 | 0.00% |  |  |  |
| jupiter-portrait-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| approach-composite | target | changed | 1/1 | 5.18% | 123 |  | this item is itself a NAC CB1/GRN/BL1 set (N1455630813 CB1, N1455630847 GRN, N1455630732 BL1): pinkish-white to butterscotch, as intended |
| jupiter-cb1-composite | target | changed | 1/1 | 5.01% | 142 |  |  |
| saturn-cb1-composite | target | changed | 1/1 | 22.63% | 34 |  |  |
| storm-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| june2004-mosaic | target | changed | 2/2 | 39.05% | 77 | mosaic_full.webp: detail 0.054 -> 0.064 (+19%) | the 2004-06-17 polarized CB1/GRN/BL2 mosaic now takes CB1 as RED in natural colour (NAC BL2 matrix): greenish-yellow to butterscotch; the detail measure rises 19% with a slightly more visible tone step between tiles in the middle of the disk: needs eyes |
| saturn07-deck | hard | identical | 0/1 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 1 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| jupiter-cb1-composite | green_as_red | fixed | 0.9871 | 0.9296 (limit 0.96) | lit disk linear R:G:B 1.076:1:0.844 (green over red 0.930) |
