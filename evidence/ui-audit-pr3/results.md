# UI audit fix set 3 try-out: Export stale film (c) and hand-picked camera (a)

BEFORE = claude/project-thread-sksett 5688fca4 as is. AFTER = 5688fca4 + the six export.html edits, applied by hand
(scratch commit e8b5313a, not pushed). Both on the LAN rig (Mini frame server, cached pictures only, moment_pictures-patched data).

## (c) old film after a new stretch: FIXED
- Film of 2005-06-11 15:04 (NAC only, "cassini-2005-06-11-1504-hyperion.mp4", "Done here in 2 s").
- Changing only Captions, then only Picture size: the film stays shown on BEFORE and AFTER (as wanted).
- Clearing the highlight: the film stays shown on both (as wanted).
- Highlighting 2005-06-21 06:00-09:00 and opening Export: BEFORE still shows the old film, its Download / Add to Gallery /
  Copy link and "Done here in 2 s"; AFTER hides them, the state line is empty, Export is enabled (62 pictures). c1.
- Making the new film: "Done here in 3 s", "3.5 MB · cassini-2005-06-21-0600-saturn.mp4" on both. c2.

## (a) hand-picked camera on the next stretch: FIXED, one regression found
- NAC by hand on 06-21 06:00-09:00, then a WAC-only stretch (2005-06-01 04:49): BEFORE keeps NAC, "No pictures in this
  stretch.", Export off; AFTER switches to WAC, "2 pictures (NAC 0, WAC 2)", Export on. a1.
- WAC by hand, then an NAC-only stretch (2005-06-11 15:04): BEFORE keeps WAC, "No pictures"; AFTER switches to NAC,
  "8 pictures (NAC 8, WAC 0)", Export on. a2.
- NAC by hand on the WAC-only stretch itself: "No pictures in this stretch.", Export off, still NAC 4 s later (no flip,
  no loop) on both. a3.
- NAC by hand on 06-21, then the NAC-only stretch: NAC carries over, 8 pictures, Export on, on both.
- Movie Editor on 06-21 06:00-09:00, WAC tab, Save movie...: in a fresh page Export films the editor's camera on both
  (cams=W, 31 WAC pictures; NAC tab -> cams=N, 31 NAC).
- REGRESSION (AFTER only, 3 of 3 runs): after the sequence above that includes "NAC by hand on the WAC-only stretch"
  (No pictures), then NAC by hand on 06-21 and the NAC-only stretch, opening Export from the Movie Editor on 06-21 with
  the WAC tab gives cams=NW, "62 pictures (NAC 31, WAC 31)" instead of the editor's WAC. BEFORE with the same
  sequence gives cams=W. Without the "NAC on the WAC-only stretch" step, AFTER gives cams=W. Export state at that point:
  hand = auto span = 06-21 06:00-09:00, auto.cams = NW.

## Tests on AFTER
- web/test_ui_state_bugs.cjs: all PASS (the expected synthetic-pointer setPointerCapture PAGEERROR only).
- web/test_ui_windows_keys.cjs: all PASS, no page errors.
- No page errors in any try-out run.

## Follow-up: hand pick clears the automatic pick (X.auto = null in the excams listener)
AFTER2 = e8b5313a + that one edit (scratch commit be8de8cc, not pushed). Same rig.

1. Regression sequence, 3 of 3 runs: Movie Editor WAC tab -> Save movie... now gives cams=W, "31 pictures (NAC 0, WAC 31)"
   (Export state: hand = 06-21 06:00-09:00, auto = null). FIXED.
2. (a) cases, 3 of 3 runs, unchanged from AFTER: NAC by hand -> WAC-only stretch switches to W (2 pictures, Export on);
   WAC by hand -> NAC-only switches to N (8 pictures); NAC by hand on the WAC-only stretch stays N, "No pictures in this
   stretch.", Export off, no flip 4 s later; NAC by hand -> NAC-only stretch carries over (8 pictures).
3. Fresh page, 06-21 06:00-09:00 picks Both by itself, Both clicked by hand, then the WAC-only stretch: Both stays selected
   (cams=NW), "2 pictures (NAC 0, WAC 2) · film 0 s at 2048×1072", Export on; the film is made ("Done here in 2 s",
   cassini-2005-06-01-0449-saturn.mp4, 2 frames). Note: it is planned at 2048×1072 (the two-camera width), where an
   automatic WAC pick on the same stretch plans 1024×1072. a4.
4. Fresh page, no hand picks: WAC-only -> cams=W; 06-21 two-camera -> cams=NW (62 pictures); NAC-only -> cams=N (8 pictures).
5. web/test_ui_state_bugs.cjs all 14 PASS (expected setPointerCapture PAGEERROR only); web/test_ui_windows_keys.cjs all 7
   PASS, no page errors. No page errors in any try-out run. Logs *-after-fix2.log.
