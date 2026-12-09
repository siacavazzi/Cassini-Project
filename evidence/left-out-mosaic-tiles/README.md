# Left-out frames: no mosaic tile asked (public site)

Earth Smiled, 2013-07-19T22:38:55, WAC pass SATURN_ISS_195RI_HIPHASEC001_VIMS_W_0, landing paused on
W1752968082_1. That frame repeats W1752968049_1 (RED, 33 s later), so obs_mosaic.units stacks it into W1752968049_1
and the pre-build publishes no tile at it. Before this change, the page asked
`/frames/mosaic/W1752968082_1.webp` at 1024 and 512 (and at full size in full view, as staging saw) the moment the window opened, because the pass's list had
not arrived yet. Both requests 404. The main frame server answers the kept frame's tile instead (unit_of), so main is
unaffected.

Check: `web/cassini-os/bench/left_out_frames.cjs <public build> <frame server>`. Its proxy now also answers 404 for a
left-out frame's `/frames/mosaic/<id>.webp`. Results, public builds on the Mac Mini, frame server 8972
(cache-half-93958f7):

| Moment | today | after |
|---|---|---|
| 2013-07-19 22:38:55 paused on W1752968082_1 | 2 left-out tiles asked (1024, 512) | 0 |
| 2013-07-19 22:37:30 playing 60x | 0 | 0 |
| 4 plume moments (#682) | 0 | 0 |
