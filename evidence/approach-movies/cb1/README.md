# CB1 as RED on the NAC (natural colour)

- `cb1_before_after_wac.jpg`: NAC CB1/GRN/BL1 sets before (false balance) | after (CB1 as RED) | the WAC's RED/GRN/BL1 set within 20 minutes.
- `changed_passes.tsv`: the redraw list. It has 302 NAC passes holding a CB1/GRN/BL1 set (1,114) or a CB1/GRN/BL2 set (41), 10,386 frames in those passes, taken from the replay catalogs. Targets: Saturn 223, Jupiter 51, sky 17, Titan 11.
- `bench/`: the scoped image bench report (base main 55903d83 against 0704b8e0), **NEEDS EYES** for `june2004-mosaic`. That polarized CB1/GRN/BL2 mosaic goes from greenish-yellow to butterscotch, and its detail measure rises 19%, with a slightly more visible tone step between tiles in the middle. The check `green_as_red` is **fixed** on `jupiter-cb1-composite`, going from 0.987 to 0.930 against a limit of 0.96.

## Against the WAC (34 sets picked at random from 429 with a WAC natural set within 20 min)
Median hue difference from the WAC set, as the larger of |ln| for R/G and B/G, linear, over the lit disk:

| | sets | before | after |
|---|---|---|---|
| Saturn 2004 | 12 | 0.166 | 0.058 |
| Saturn 2006 | 2 | 0.057 | 0.019 |
| Saturn 2017 | 6 | 0.154 | 0.104 |
| Jupiter 2000 | 14 | 0.128 | 0.183 |

For Jupiter 2000 the WAC disks are only a few pixels across, and they read red below green: 0.27 off Jupiter's eye colour (255,237,206). Against that eye colour, the before is 0.148 off and the after 0.135. The after is cream with tan belts instead of lime-cream.

## Fable 5.2 blind (12 A/B pairs, sides at random)
It preferred the new rendering in 11 of 12 pairs: it called the old Jupiters lime/green-yellow and most of the old Saturns pink. On some 2017 Saturn limb close-ups the new rendering shows a thin blue fringe along the limb.

## The check's proof (all 34 probe renders)
`green_as_red` passes 18 of 34 old renders and 31 of 34 new renders. Jupiter N1349183688: old 0.987 (fails), new 0.930 (passes).
