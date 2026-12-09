# Blind look (Fable 5.2), 14 sampled passes

Each row in `blind/` shows the pass before, the changed pass, and the pass after, drawn by both versions.
Which version is A and which is B was drawn at random per row (`blind/key.json`). The question: does the
middle picture face the same way as its neighbours?

| row | group | pass | A is | verdict, decoded |
|---|---|---|---|---|
| 01 | near 45° | SATURN 206RI FNTLPLE001 | after | after better (medium) |
| 02 | near 45° | PROMETHEUS 175SA STORMW003 | today | after better (high) |
| 03 | turn 180° | TITAN 234SA STORMW001 | today | after better (high) |
| 04 | turn 180° | SATURN 164RI EG60PHASE001 | today | same, both consistent |
| 05 | Saturn sky | SATURN 081RI EGPHASE101 | after | same, both consistent |
| 06 | Saturn sky | SATURN 000ST ALPVIR003 | after | can't tell (star field) |
| 07 | Saturn sky | SATURN C44RI DIFRNGAPR003 | today | can't tell (glow) |
| 08 | Titan | TITAN 170SA STORMW014 | today | after better (high) |
| 09 | Titan | TITAN 217SA STORMW001 | today | after better (high) |
| 10 | Sun | SUN 231ST EPSORI001 | today | today better (medium), judged on a featureless glare gradient |
| 11 | Jupiter | JUPITER C23RI RPHASE94L | today | can't tell (glare) |
| 12 | small moon | EPIMETHEUS 229SA STORMW006 | today | after better (medium) |
| 13 | near 45° | JANUS 187SA STORMW002 | today | same (unchanged by design) |
| 14 | near 45° | CALYPSO 207SA STORMW010 | today | same: both 90° off the next pass |

After this PR is better in 7 rows, today in 1, and 6 are equal or can't be judged.

Row 10: the Sun pass now gets the same quarter as the Titan pass after it (camera axes -150.6° and -146.5°),
so the two are turned alike by construction; the brightness gradient is scattered light, not a shared feature.

Row 14 (the near-45° flip): the Calypso rider now matches the Saturn pass 32 minutes before it (axes -136.4°,
quarter 2). The Saturn pass after it (axes -134.6°) is drawn a quarter further round (quarter 3) by the
existing body rule, so the two Saturn neighbours already disagree with each other today. That is the body
passes' own near-45° snap, untouched by this PR. General handling proposed as a follow-up: when a pass's
axes sit within a few degrees of a 45° boundary, keep the quarter of the nearest earlier pass of the same
camera (hysteresis), for body and sky passes alike.
