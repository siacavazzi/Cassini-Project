Follow-up to #625 (regressions found by the full bench and the regression round on main f4635e22).

- full_bench_a216b1ca_vs_6aa4c85f.md: 186 items vs pre-#625 main. wind170/rx-saturn12, june2004, tossup-ring-108ri, jupiter-tint, janus06, impact293 and prometheus07 are identical to 6aa4c85f again. The ring and Saturn mosaics still moved; e0ff2555 fixes those.
- targeted_bench_e0ff2555_vs_6aa4c85f.md: the 24 changed and key items. All the mosaics (ringmosaic04, photlit039, jupiter-atmos, rz-saturn04, npole0908) are identical to 6aa4c85f. The Jupiter 2000 pass2 target goes 14.98 -> 3.1 px jitter. adj-rz-saturn09-movie2-obs reads odd_frame 1.3 -> 10.1 at frame009, but its frames differ from main by 1.5 levels on average (mean colour within 0.6 levels), so it is not visible.
- Fable at 1:1 on the changed sheets vs 6aa4c85f: PASS. Saturn 2007 ring fringes are better, Jupiter fringes slightly better, the rest the same.
- New check pointing_creep (slide then snap back): 0 on all of these. It flags the f4635e22 builds (wind170 65 px, Saturn 2011 14.6, Saturn 2013 5.1).
- Mac gate: no new failures (Mini suite, MacBook page tests).
