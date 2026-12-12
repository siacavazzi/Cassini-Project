# Jupiter for the rest of the cruise (2001-03-07 on)

`Jupiter_2001_spk.bsp`: Jupiter (599) and Io, Europa, Ganymede, Callisto (501-504) relative to the Jupiter barycentre
(5), from 2001-03-07T11:58 to 2002-01-01 and for the two Jupiter calibration frames of 2004-05-14 (02:00 to 08:00: Jupiter is placed where it was when the light left it, 45 minutes earlier),
as NAIF's `jup365.bsp` has them.

**Why.** The Cassini mission kernels have Jupiter's own body only in `co_1999312_01066_o_cru_v1.bsp`, which ends
2001-066T11:58:56. The next cruise SPK (`041014R_SCPSE_01066_04199.bsp`) carries the barycentre but not Jupiter, so
every Jupiter frame after that failed `find_target` with `SPICE(SPKINSUFFDATA)` and was published as taken, not
centred (1,335 frames, 2001-03-07 to 04-29), and the sky frames of those months could not be told whether Jupiter is
in them (`seen_body` skips a body SPICE cannot place).

**Scope.** `web/frames/kernel_coverage.py` found these the only frames without Jupiter in the mission kernels
(409,404 frames checked). The file starts a minute before the mission file ends, so no frame the mission kernels placed changes.
`frames.lis` lists the index frames inside its span; each is worked out once more with it loaded
(`bootleg_autonav.pointing_tag`, `refresh_stale`).

**Fresh setup.** The kernel is in the repo; nothing to download. To make it again (another NAIF release):

    curl -O https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/jup365.bsp   # 1.1 GB
    python spice_extra/jupiter/make_jupiter_spk.py /path/to/jup365.bsp                     # LSK beside it, or CASSINI_LSK
    python spice_extra/jupiter/make_jupiter_spk.py --frames                                # frames.lis from Image_index.csv

`CASSINI_JUPITER_SPK=0` leaves it out.
