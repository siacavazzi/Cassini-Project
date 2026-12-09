# Combined bench, 12-01: integ-1201 vs main e0e86329

**Candidate:** claude/integ-1201 at 25e87a0c (main e0e86329 plus the branches below). MacBook, one run.

**Scope (Sam: "only test changes"):** 26 items chosen by code path. These are each branch's targets plus the movies their code can touch. The other 107 items are out of scope; image_bench counts them as "not built", which is the only reason its verdict line reads FAIL.

**Result:** 0 regressions, 8 checks fixed, 25 known (also failing on main), 0 errors. 18 items changed and 8 are identical. Every change outside the targets is noted.

## Branches in it

| Branch | Head benched | What it does |
|---|---|---|
| claude/movie-still-black (rings) | 3516c621 | A movie frame's whole-codes black is measured over the sky alone, so the rings are no longer taken for sky (Sam's 2013-08-12 Saturn) |
| claude/movie-grain-spread (T-93 NAC) | e4d2c081 | A filled pass's stretch is capped at 2.5x its contrast; every filter is lowered by the same cut |
| claude/titan-clipped-limb (Titan WAC, PR 646) | 37e67ccd | Clipped Titan limbs climb instead of showing a plateau |
| claude/alternating-views-2 (includes PR 632) | dcc55092 | Fixed-view alternating passes become mosaic movies; Titan colour sets play in colour |
| PR 633 whole sub-movies | b4203d22 | Whole mosaics show their sub-movies (the final head cbe3e5a7, selection-only, was not benched) |
| speed: outline search | 5a0257a4 | Movie step about 12% faster; a separate run shows it bit-identical (26 of 26 items identical vs the head before it) |

## Changed items and which PR changed them

| Item | Changed | Check | PR |
|---|---|---|---|
| compsit003-rings-movie | 144/144 frames | full_own_black 18.3x down to 3.2x | rings |
| featrak191w-movie | 432/432 | full_own_black 21.8x down to 16.9x | rings |
| lrmonitor197-movie | 262/262 | full_own_black 5.1x down to 4.5x | rings |
| tea181-movie | 158/158 | full_own_black 7.3x down to 3.5x | rings |
| mutualeve189-movie | 53/53 | full_own_black fixed (8.9x to 0) | rings |
| approach-movie | 96/96, 0.4% of pixels | full_own_black fixed | rings |
| plume279-movie | 6% of pixels | — | rings (Fable: same as main) |
| aurstare289-movie, skathi11-veil-movie | 0.03-0.06% of pixels | — | rings |
| regmap195-titan-movie | 8/8 | — | grain |
| titan127-movie | 0.6% of pixels | full_own_black fixed (3.9x to 2.5x) | grain + rings |
| titancloud264-movie | 0.8% of pixels | full_own_black fixed (3.0x to 2.6x) | grain + rings |
| titan16-methane-movie | 32/32 | sets_played_grey fixed | 632 + grain |
| titancloud199-movie | 28/28 | sets_played_grey fixed | 632 |
| titanwac195 composite / movie / still | changed | clipped_plateau fixed (composite, movie) | Titan clipped limb |
| hexagon199-movie | 55/55, 0.00% | — | alternating views |

**Unchanged:** methone, mimas04, saturn07-fullblack, m-himalia00, ry-methone12, fring039, npole0908-mosaicmovie, spokemov183. Spoke movies reach their black another way; that's left for later.

## Fable 5.2, per frame on strips

- **compsit003:** candidate better at both Processed and Full. The rings are back, the sky is black, there's no veil.
- **featrak191w, lrmonitor197, mutualeve189:** same as main. tea181 is the same, leaning slightly better (a little more limb haze).
- **plume279:** same as main. The scattered-light wedge in frames 0-1 is in main too.
- **titancloud199 and titan16-methane:** candidate better. They play in colour, and titan16-methane's Full is no longer black.
- **titanwac195:** candidate better. The limb plateau and its colour flicker are gone. A faint rim tint changes hue across frames.
- **titan127 and titancloud264:** same as main. titancloud264's Full frame 8 is harsh on both sides.
- **regmap195:**
  - Processed: candidate better. Grain and banding are down, the black corner is gone, and the dark feature is kept at lower contrast.
  - Full: mixed. It has the same gains, but frame 1 has a faint pink smudge in the top-left (vignetted) corner that main doesn't have. This is a one-frame colour flicker and the one open residual.

## Open

- **regmap195 Full frame 1 pink corner** (grain branch): the vignetted corner now sits above black in one band. To fix as a follow-up, or to accept.
- **full_own_black still over 3x** on featrak191w (34 of 216 tiles), lrmonitor197 (65 of 131), tea181 (1) and compsit003 (9 of 72). Fable sees no crushed content there. The rule now leaves out only structured light.
- **spokemov183:** its own black is set another way and is unchanged.
