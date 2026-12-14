# Fable 5.2 judgement (2026-12-11)

## Round 1 (commit caa34440)

Fable judged before/after pairs of the changed frames.

| Movie | Verdict | What Fable saw |
|---|---|---|
| fring080 | BETTER | Frames 14–26 go from black to Saturn's cloud tops. Frames 36–52 are an acceptable hold. The cloud frames are very bright. |
| diffrings057 | BETTER, with flicker | Real ring and shadow structure, but two black levels alternate. |
| ioeclipse-d | WORSE | Black frames became flat gray squares (held to their empty gray twins). |
| pallene139 | WORSE or MIXED | A lavender slab; Fable asked for a check against the raw frames. |
| fring_cause | BETTER | Raw, served and fixed agree on what the camera saw. |

**Overall: MIXED.**

Fixes made after this round (commit 020d92b4):
- A flat gray neighbour no longer counts as showing the scene (`flat_frame`). The Io eclipse frames and the flat-glow diffuse-ring frames now stay as on main.

## Round 2 (commit 020d92b4): Pallene checked against its raw frames

**Verdict: BETTER.**

- The raw frames show Saturn's cloud deck behind Pallene. Main drops it to a black frame with one bright speck. The fix shows the clouds.
- The dark disc is Pallene's unlit side against Saturn, consistent with the raw.

Fable listed these for a follow-up; none comes from this change:
- Flat contrast on the shared movie scale.
- A blue-violet cast from the colour set.
- The frame's size changing between frames (different image sizes in the pass).
- Edge artefacts on frame 15.

Its words: "ship-worthy as a fix for the blank frames".
