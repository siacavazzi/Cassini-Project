# panel_shift: turn down a degenerate shift before eroding by it

**Cause.** For ENCELADUS ISS_091EN_ENCELCA001_PRIME N_1 (2008-11), `cv2.phaseCorrelate` returned (69,565, 1,716,792) px at a response of -1.4e-07. `panel_shift` then eroded the overlap with `iterations = 1,716,793` before checking whether the shift was too far. OpenCV turns that into a single kernel of that size, and the process took all memory within about a second.

macOS jetsam then sent SIGKILL. There was no traceback; heavy reported exit 247. It also killed system daemons (`OS_REASON_JETSAM`, 12:40:14Z, MacBook).

This happened three times on the Mini (24 GB) and twice on the MacBook (48 GB), even as a single process. 2008b's mosaics phase finished 143 of 144 passes and was never recorded.

**How it was found.** `faulthandler.dump_traceback_later` every 0.3 s put the last stack in `panel_shift`, at the erode line. Wrapping `phaseCorrelate` printed the shift above.

**Fix.** `too_far(dx, dy, most)` rejects a shift that isn't finite or is further than the "too far" limit, plus 2 px for the corners' rounding. It runs before the erode in both `panel_shift` and `edge_shift`. Any shift it rejects would already have been rejected by the existing check after the erode, so no picture changes.

**After.** With the fix, N_1 was drawn in the first-half cache: 25 pictures with normal memory. The mosaic is in the sheet.

**Test.** `web/test_too_far.py` checks the limit. It also runs `panel_shift` with N_1's degenerate answer, and checks that it is turned down with under 200 MB of growth. The test stubs `cv2.erode` to refuse more than 5,000 iterations, so on older code it fails with an error instead of taking all memory (checked against main's obs_mosaic: `AssertionError: panel_shift eroded by 1716794 iterations`).

![before/after](before_after.jpg)
