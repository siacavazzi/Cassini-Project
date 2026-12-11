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
