# One-pair mosaics: the folder is named before the plan

**Cause.** A mosaic coloured by its one pair set (`_pair_colour`, Titan CB3 with MT1) is drawn in a folder that ends in `_o1` (`ONE_PAIR`). `folder()` read `one_pair` off the pass, but only `_filters` sets it, and `_filters` runs inside `plan()` after the plan's path has been worked out. So the build wrote `plan4.json` to the folder without `_o1`, and wrote everything after it (tiles, seams, the mosaic so far) to the `_o1` folder.

A server starting afresh found that plan where it looked. It never ran `_filters`, and it looked for every picture in the plan-only folder. The 2013 rehearsal found 181TI/185TI MIDIRTMAP002 CIRS with no mosaic-so-far pictures (for example `/frames/mosaic/N1739817990_3.webp`). A live server drew them again on request, into the wrong folder. A static publish had nothing.

**Fix.** `_one_paired(u)` works out a mosaic's filters when `folder()` needs the flag, the same way `_set_coloured` already does for movies.

**Scope.** The sweep (`all_passes`, whole mission, 2574 mosaic passes) found 9 passes whose folder changes:

- 6 are in the first-half cache, and all six `_o1` folders hold the built pictures (sheet below). No backfill is needed.
- 3 are not built yet: 028SC, 093TI and 102TI.

No other pass's folder changes. Only mosaics are affected; movies already worked out their flags.

| pass | main reads | fix reads | mosaics so far at 512 (main → fix) |
|---|---|---|---|
| 055SC DFPWBIAS005 N_0 | `_N_0` | `_N_0_o1` | 0 → 4 |
| 132TI REGMAP001 W_0 | `_g3` | `_g3_o1` | 4 → 4 (an older copy in both) |
| 133TI REGMAP002 N_1 | `_g6` | `_g6_o1` | 0 → 3 |
| 181TI MIDIRTMAP002 N_1 | `_sp1` | `_o1_sp1` | 0 → 4 |
| 181TI MIDIRTMAP002 N_2 | `_sp1` | `_o1_sp1` | 0 → 4 |
| 185TI MIDIRTMAP002 N_1 | `_sp1` | `_o1_sp1` | 0 → 4 |

**Pixels unchanged.** `/frames/mosaic/N1739817990_3.webp?size=512` was fetched from a server on main, which drew it live in 3.0 s, and from a server on the fix, which read the built file in 0.5 s. The two answers are byte-identical.

![before/after](before_after.jpg)
