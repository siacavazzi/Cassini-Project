# Image benchmark: 14cdc284d838 against 55903d83df2f

**NEEDS EYES**. 16 items: 14 identical, 2 changed (0 outside the target), 0 not built.

- target items with a measure worse (look at them): titan-lostline-composite, titan-lostgray-composite

Built in 1 min (base) and 1 min (candidate). Targets: titan-lostgray-composite, titan-lostline-composite.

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
| titan-lostline-composite | target | changed | 1/1 | 42.93% | 255 | composite.webp: 29.41% of the base's light now black; composite.webp: lit area's centre moved 206 px |  |
| titan-lostgray-composite | target | changed | 1/1 | 22.30% | 247 | composite.webp: 31.60% of the base's light now black; composite.webp: lit share 19.1% -> 12.2% |  |
| lostsky-composite | plain | identical | 0/1 | 0.00% |  |  |  |
| lostmost-composite | plain | identical | 0/1 | 0.00% |  |  |  |

Sheets: `sheets/<item>.jpg` (base | candidate | difference x4, with 1:1 crops of the place that changed most).

## Checks

0 regressions, 7 fixed, 0 known (failing on the base too), 0 errors. A known failure is a defect already on the base; it does not fail this run, and a fix should turn it into fixed.

| item | check | verdict | base | candidate | what |
|---|---|---|---|---|---|
| rhea-glocol-composite | lost_channel | fixed | 0.3609 | 0.0517 (limit 0.25) | most lost of a channel drawn: 5% |
| iapetus-composite | lost_channel | fixed | 0.5453 | 0.0191 (limit 0.25) | most lost of a channel drawn: 2% |
| titan-lostline-composite | lost_channel | fixed | 0.3465 | 0.0 (limit 0.25) | most lost of a channel drawn: 0%; left out: N1666107621_3 |
| titan-lostgray-composite | gray_colour | fixed | 1.0 | 0.0 (limit 0.0) | 0% of 1 pictures gray (median chroma 0.226) |
| titan-lostgray-composite | lost_channel | fixed | 0.8016 | 0.0 (limit 0.25) | most lost of a channel drawn: 0%; left out: N1666107461_3 |
| lostsky-composite | lost_channel | fixed | 0.4228 | 0.0057 (limit 0.25) | most lost of a channel drawn: 1% |
| lostmost-composite | lost_channel | fixed | 1.8378 | 0.999 (limit 0.25) | most lost of a channel drawn: 100% |
