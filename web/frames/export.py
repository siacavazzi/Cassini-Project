#!/usr/bin/env python3
"""
Movie export for the frame server: a stretch of the mission, picked on the Cassini OS timeline, made into an MP4.

Every picture in the film is one the pipeline already makes for the camera windows, chosen by the same rule as
movie mode (web/cassini-os/src/movie.html, choices): a frame that is a new tile of a mosaic pass shows the mosaic
so far (obs_mosaic.mosaic_webp, else the reel's rolling mosaic, reel.shot_webp), the frame that completes a filter
set shows the set's colour composite (color_image.load_aligned), and any other frame is processed on its own
(color_image.load_aligned with one frame: repeat exposures stacked, calibrated, on the pipeline's display scale).
Each try that the server cannot make moves on to the next; the archive frame as it is comes last. Filter sets are
reel.load_index's, the Python port of the camera windows' findSets.

The film shows one pane per camera (narrow-angle left, wide-angle right), each holding its last picture until the
next one arrives, as its window does, over a caption strip. Once a pane shows a mosaic it keeps it while that
observation goes on, so the pass builds without its other frames flashing in between tiles. Timing:
  fixed:    every new picture is one step at the chosen pictures per second
  adaptive: each picture stays for its gap to the next picture divided by one time compression C, held between
            HOLD_MIN and HOLD_MAX; C is chosen so the stretch's median gap lasts 1/8 s. Bursts flip fast, quiet
            spells linger, and longer gaps are cut (the caption says what was skipped)
The film never repeats a frame (Sam, 2026-11-17: "We should never, ever, ever, ever, ever be repeating frames like that"):
  fixed:    the video runs at the chosen rate itself (24 pictures a second is a 24 fps video), each picture one frame
  adaptive: the steps are 1/FPS s, and each picture is one frame of the video that lasts its whole hold (a
            variable frame rate video), not the same frame written again and again
and the encoder (Film) writes a frame only when the picture on screen changed (a frame held behind a mosaic, or a
picture the same as the one before it, makes the frame before it last longer instead). Holds are rounded to whole
steps of the film's rate (rate_of) with the rounding carried forward.

Picture size 2048 ("up to"; "up to 1536" went 2026-11-16): each mosaic and mosaic movie picture is drawn on the windows' own canvas
(obs_mosaic, CANVAS px) at the biggest of BUCKETS its pass has detail for (its native size, never more: a pass 1,400
px across stays at 1024), and the panes are the stretch's biggest such bucket; about the same work as 1024.

Picture size Full: the mosaics keep their own pixels. The panes are as big as the stretch's biggest mosaic pass at
native resolution (mosaic_native: one reference pixel a pixel, the save menu's "Full resolution mosaic"), at most
FULL_MAX px, and every mosaic and mosaic movie picture is drawn at that size from its tiles by the same layout,
seams and colour mix as the windows' (mosaic_native.movie_picture); the other pictures (a single frame is 1024 px
already) are made as at 1024 and enlarged to the pane. Pictures that big are not kept: the film is. It is extra work
made only when asked for (mosaic passes cost seconds a picture rather than a fraction of one), so it is meant for a
stretch already pre-processed (its tiles and plans made); its films are kept in the native mosaics' own cache
(mosaic_native.cache_dir, least recently used going first), not beside the 1024 px films.

Sound is made by the page, by the same synth as the live sound (sound.html, cassiniSound.render) from the plan's
picture list, and handed to the job as a WAV, which ffmpeg adds as AAC.

  CASSINI_DATA=... python web/frames/export.py 2006-09-15T14:32 2006-09-15T17:12 --cams W --out shadow.mp4
"""
import argparse
import bisect
import calendar
import hashlib
from collections import Counter
import contextvars
import io
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reel  # noqa: E402  (puts the repo on the path)
import calibration  # noqa: E402
import failures  # noqa: E402
import studio_look  # noqa: E402
import colour_smooth  # noqa: E402

# bumped whenever the way films are made changes, so older ones are not served again
VERSION = "export-v171"   # v171: a mosaic movie frame before its pass draws any tile is no picture of the film: the picture before lasts longer, never the raw tile (Jupiter 2000 ATM 2x2 first laps flashed grey tiles; #721, numbered past #722, #720)
# before: v170: a film's colour sets show as the catalog made them: the film-wide mix is chosen from true sets and applied only to sets with no true triple, and a remix the hub never drew falls back to the set as made (Jupiter 2000 and Saturn 2004 approach films drew grey; #720, numbered past #722)
# before: v169: the narrow-angle camera's CB1 stands in for RED in natural color (calibration.RED_STANDINS: CB1 / GRN / BL1 sets of Jupiter 2000 and Saturn 2004 were balanced as false color, lime-cream; approach movies 12-11)
# before: v168: a movie frame's whole-codes black is spread over the sky alone (NEAR_SKY, SMOOTH_SKY: structured light such as rings left out): 196SA COMPSIT003's rings, taken for sky, were drawn black in Full at 0.040 I/F over a sky of 0.0012 (Sam 12-01)
# before: a giant planet's C8 match has the turn taken off only when it followed the clouds (nearer the predicted turn than none); a match on the limb, the disk's edge or the rings stands (2008 Saturn wind movie 170SA WIND5HR005 hopped 105 px)
# before: v166: a giant planet's C8 match between frames whose clouds turn over REGISTER_SPIN px has the turn SPICE's spin predicts taken off (the rest is the pointing), and derotation draws the turn, and a movie frame showing another frame's picture shows it derotated to its own time (Jupiter 2000 C23JU FEATURE004's colour movie hop)
# before: v163: a frame the pictures do not place, in a sequence they place most of, goes between the pictures' places around it, not on SPICE's step (from_pictures: one pointing source end to end); numbered past the speck-veils branch
# before: v164: a frame of sky round a speck measured as sky (calibration._mostly_sky: distant-moon stills drew a gray banded panel); v160: a sequence the pictures place under half of goes whole on SPICE's smoothed path (STEADY_MIXED, one pointing source per sequence); v158: clouded bodies' movies matched on their pictures again (steady9's lit-edge matching off: every link failed, the movies hopped 4 to 21 px on SPICE's smoothed path, final spot check 11-22); stills keep their body centred (ctr12); numbered past #617; v154: a giant planet's derotated colour set eases its turn toward the frame's edges instead of cutting a black strip (films show colour composites through color_image.load_aligned; v153 is the lifted-skies branch's, numbered past it); v152: a balanced still or composite of Saturn's night side with no sky takes its black from the night side, the ringshine kept (calibration.night_black, taste call 31: 196SA STORMW014) (numbered past PRs 608, 610, 611 and the Titan tints PR)
# before: v161: a speck movie's gray veil frames (a mid-gray sky between frames whose sky is dark: Methone 2012 and Pallene 2017's 1 s frames, Mundilfari 2007's RED) are held (veiled_frame; tile reports keep each frame's sky); no hold from beyond HOLD_AGE (Io 2000, Jupiter 2001); a movie frame's saturated pixels white (Enceladus 2006)
# before: v160: a sequence the pictures place under half of goes whole on SPICE's smoothed path (STEADY_MIXED, one pointing source per sequence); v158: clouded bodies' movies matched on their pictures again (steady9's lit-edge matching off: every link failed, the movies hopped 4 to 21 px on SPICE's smoothed path, final spot check 11-22); stills keep their body centred (ctr12); numbered past #617; v154: a giant planet's derotated colour set eases its turn toward the frame's edges instead of cutting a black strip (films show colour composites through color_image.load_aligned; v153 is the lifted-skies branch's, numbered past it); v152: a balanced still or composite of Saturn's night side with no sky takes its black from the night side, the ringshine kept (calibration.night_black, taste call 31: 196SA STORMW014) (numbered past PRs 608, 610, 611 and the Titan tints PR)
# before: v151: a Titan colour mosaic mixes visits up to 4 h apart before the gray base is drawn (obs_mosaic.mix_span: 059TI GLOBMAP001's tinted gray patches) (numbered past PRs 608, 610 and 611)
# before: v150 (numbered past #608, #611, #614): a small target's square matched only where both pictures show it (Albiorix 129OT's star hops); a tinted movie frame's brightness matched over what is lit, not the sky (Jupiter C23JU W_10's white, gray and yellow flips); a frame unfit or of a held band with no set over it shows what the frame before shows (170SA WIND5HR005's 85 px hop back and near-black MT3); a movie's lone first or last frames at another pointing are passes of their own (289SA AURSTARE001's white flash); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v140) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v104 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do v139: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v140) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v104 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do
# before: v149: a giant planet's colour set as at one time: each channel redrawn as SPICE turns the body to the set's time (derotation: Saturn's 2011 storm fringes; numbered past #608, #611, #612, #615, #616); v148 (numbered past #610): a balanced mosaic's tiles (up to 120 a filter) solved together, not grown one at a time, and their gains the log solve (obs_mosaic.held_level, WHOLE_MOST: Dione 139DI REGMAP001's step and green band), a pixel clipped in every band kept neutral under the gains (mosaic.keep_clipped: ringsFA's cream block) (numbered past PR 610); v147 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v142: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v139: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v132) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v101 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do
# before: v148 (numbered past #610): a balanced mosaic's tiles (up to 120 a filter) solved together, not grown one at a time, and their gains the log solve (obs_mosaic.held_level, WHOLE_MOST: Dione 139DI REGMAP001's step and green band), a pixel clipped in every band kept neutral under the gains (mosaic.keep_clipped: ringsFA's cream block) (numbered past PR 610); v147 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v142: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v139: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v132) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v101 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do
# before: v147 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v142: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v139: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v132) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v101 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do
# before: v142: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v139: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v138 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v137: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v136: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v135: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v134: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v133: no frame repeated (a fixed rate film is a video at that rate, one frame a picture; an adaptive one a variable frame rate video, each picture one frame lasting its hold; a picture unchanged on screen makes the frame before it last longer) (#577, numbered past #574/#582/#594); v132: stills and composites with grain over 1.8 levels take a light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v129: the icy moons' colors measured in linear light (#570: Natural color (emulated), and Natural color's methane sets of those moons) (#570, numbered in merge order); v128: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v127: a raw frame whose lead match is not believed lands where it did without the lead (obs-v132) (#563, numbered in merge order); v126: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v125: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v123: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552's v121 and the lit-sky pass's v122) (#558, numbered in merge order); v122: Titan's stills drawn without fine sharpening (frame_server._sharpened skips hazy bodies, #551) (#557, numbered in merge order); v121: an IR-only wide-angle sequence whose bands, only through IRP0/IRP90, make a colour set, in false colour (sets_passes IR_POLARIZED_SHARE, taste call 9); v120: the Saturn look with a smooth terminator (DETAIL_LIT_MEAN, DETAIL_TERMINATOR) and Saturn's atmosphere with headroom and local contrast on its disk (obs_mosaic.SATURN_LOOK, #527, numbered past #536's v119); v119: a narrow-angle movie frame's own black measured without its lost pixels (obs-v131; #536, renumbered on the integration branch); v118: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v117: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v116: the rings' single-filter ride-along stares play as movies held on their own view (obs_mosaic._stare; v101 is #480's); v115: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v114: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v113: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v112: the wide-angle camera's filters each sit a fixed 2 to 3 px from the others' (color_image.WAC_FILTER_OFFSETS): SPICE's offset between a WAC set's channels carries it, so a channel placed by SPICE lands on the others (numbered past #480-#484); v111: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v110: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v109: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v108: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v107: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v106: tinted movie frames matched to their sets over every pixel they did not clip (obs-v120); v105: a movie with tinted frames evened on the pictures the windows show (exposure7: a Jupiter approach movie's every fourth frame was drawn at 0.43); v104: a Titan pass taking its CB3 pair once, among fewer than four frames of its grey filter, is in the pair's color (obs_mosaic._pair_colour; 580 passes, most 4-frame cloud watches); numbered past #481 and #483; v103: an observation taking BL2, GRN and CB1 only through the visible polarizers is in true colour (sets_passes.polarized_index: the 2004-2007 Saturn polarimetry mosaics); numbered past #481; v102: a movie whose SPICE places jump against its pictures is stabilized by default (obs_mosaic.auto_steady: 133TI CLOUD002); v101: the 2009 Equinox mosaic (116RI_EQXMOSAIC001) a mosaic again, not a ring strip played as a movie (obs_mosaic.STRIP_SIZED_WIDE); v100: a Titan movie whose pair frames all lost too many lines to be shown keeps its grey plan (046TI NIGHTWAC001, 158TI FIRNADCMP501); v99: a Titan movie whose set colours never play plays in its CB3 pair color (obs_mosaic.PLAYED_PAIR: 127TI CLOUD001 and 51 more no longer gray); v98: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v97: a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v96: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v95: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v94: the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v92: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v91: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v90: Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v89: a film's mosaic is the finished mosaic at its frame, never the part-built one a cold cache answers with first, nor the next try while it is still coming (Pictures.finished_mosaic); v88: a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v87: an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v86: a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v85: a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v83: a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v82: a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401; v81: a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack; v80: #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v79: #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v78: #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v77: a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack; v76: #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v75: the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v74: pictures face the nearest quarter turn to north up (obs_mosaic.pass_turn snaps the pass's axes to 0/90/180/270); v73: #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v72: no north-up tilt: every picture turned to its pass's own orientation (obs_mosaic.pass_turn); v71: #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color) reaches exported pictures; v70: #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones) reaches exported pictures; v69: #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks) reaches exported pictures; v68: #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile) reaches exported pictures; v67: #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione) reaches exported pictures; v66: #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body) reaches exported pictures; v65: #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies) reaches exported pictures; v64: #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself) reaches exported pictures; v63: #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI) reaches exported pictures; v62: #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan) reaches exported pictures; v61: #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body) reaches exported pictures; v60: #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray) reaches exported pictures; v59: the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets) reaches exported pictures; v58: #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray) reaches exported pictures; v57: #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo) reaches exported pictures; v56: #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost) reaches exported pictures; v55: the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge) reaches exported pictures; v54: the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks) reaches exported pictures; v53: #271 (movie stabilization held on the pass's target by SPICE) reaches exported pictures; v52: #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset) reaches exported pictures; v51: #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels) reaches exported pictures; v50: #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength) reaches exported pictures; v49: #294 (grey single-filter colour sets) reaches exported pictures; v48: #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes) reaches exported pictures; v47: the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels) reaches exported pictures; v46: the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py) reaches exported pictures; v45: the Day the Earth Smiled mosaic (#267) reaches exported pictures; v44: centred movies drawn as big as what the frames show (#269) reaches exported pictures; v43: the last picture holds the film's own step, no 1.5 s pause at the end, and Boomerang (boom=1); v42: movies use complete colour sets (#266) reaches exported pictures; v41: mosaic tile placement: slots inside disks, Titan hole, Iapetus white limb (#251) reaches exported pictures; v40: the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held) reaches exported pictures; v39: the classic look's black sky (a classic color set's sky off its body's disk, neutral near black) reaches exported pictures; v38: neutral black sky: a color set's sky off its body's disk and a neutral toe at black (#248) reaches exported pictures; v37: even brightness across a pass and dim tiles decided by each pointing's first tile (#253) reaches exported pictures; v36: natural colour emulation keeps today's brightness with methane belt detail at twice a band's share (#254) reaches exported pictures; v35: the colour-set alignment fixes, wild star and edge fits rejected and grey where a channel is not aligned (#236) reach exported pictures; v34: the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242) reach exported pictures; v33: the colour-set registration fixes (#235) and natural filters and palette for colour sets (#237) reach exported pictures; v32: the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232) reach exported pictures; v31: the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230) reach exported pictures; v30: the batch-4 fixes reach exported pictures (thin ringlets kept, gentler heavily compressed frames, Titan wind stares in color, movie long exposures held); v29: Mosaics Off (mos=off), every frame of a mosaic on its own; v28: Complete color pictures only (a color set once, at its last channel) and one color mix a camera and target through the film (movie audit); v27: the batch-3 fixes (Titan color, saturated white, movie strobe, small bright bodies, line holes, pass kinds) reach exported pictures; v26: the small artifact, edge registration and two-filter color fixes (groups I, H2, F) reach exported pictures; v25: the restart's calibration and tone fixes (groups G, C) reach exported pictures; v24: Whole mosaics keep a mosaic movie's whole laps only, its drifting tiles one copy each (obs_mosaic.slots); v23: a mosaic pass is its mosaic at every frame, and stays a mosaic (or mosaic movie) in Full color only; v22: the flat fielded, dark subtracted, hot pixel repaired pictures; v21: Auto center centres the pictures shown on their own too, as the windows do
FPS = 30                     # the adaptive film's step, 1/FPS s, and the fastest fixed rate
HOLD_MIN, HOLD_MAX = 1 / FPS, 0.5
TYPICAL = 1 / 8              # adaptive: how long the stretch's median gap lasts on screen
# the last picture stays as long as a picture of the film does (fixed: 1/fps; adaptive: its median hold), not a held
# pause at the end (Sam, 2026-11-04: "dead space at the end of the movie"; it was 1.5 s); a film of one picture
# stays ONLY seconds
ONLY = 1.5
# pictures in a film at most, 0 for no limit (the default: a film is drawn a picture at a time, so a month of pictures
# is only a longer film); a public site sets CASSINI_EXPORT_MAX. The Movie Editor's list (list=1) has no cap either way
MAX_PICTURES = int(os.environ.get("CASSINI_EXPORT_MAX", "0") or 0)
SIZES = (512, 1024)       # the pane sizes a film is made at: the sizes the pictures are kept at (768 went 2026-11-16: no
                          # picture is kept at it, so a film at 768 had every picture drawn on the request)
FULL = "full"               # Picture size Full: mosaics at native resolution (module notes)
BUCKETS = (1024, 1536, 2048)   # mosaic sizes up to the canvas: a pass is drawn at the biggest its native size fills
UP_TO = (2048,)             # the "up to" sizes a film is asked at, over SIZES ("up to 1536" went 2026-11-16, with 768)
FULL_MAX = int(os.environ.get("CASSINI_EXPORT_FULL_MAX", 4096))   # largest pane at Full, px (H.264 plays it)
FULL_WORKERS = 2            # pictures made at once at Full (each is a native mosaic, hundreds of MB while drawn)
CAPTION = 48                 # caption strip height at 1024 px panes (scaled with the pane)
SKIP_NOTE = 3 * 3600         # gaps longer than this are named in the caption
KIND = {"true": "true color", "false": "false color", "two": "two-filter color"}
FFMPEG = os.environ.get("CASSINI_FFMPEG") or shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def unix(iso):
    """Unix seconds of a UTC time like 2006-09-15T14:32 or 2006-09-15T14:32:00.5Z."""
    iso = iso.strip().rstrip("Z").replace(" ", "T").split(".")[0]
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return calendar.timegm(time.strptime(iso, fmt))
        except ValueError:
            continue
    raise ValueError(f"not a UTC time: {iso!r}")


def utc(t, seconds=True):
    return time.strftime("%Y-%m-%d %H:%M:%S" if seconds else "%Y-%m-%d-%H%M", time.gmtime(t))


PICTURES = ("movie", "color", "processed", "raw")
# the Movie Editor's exposure levels: a level point moves the film's exposure up to this many EV either way (the
# studio's exposure slider's range; with the look's own exposure the sum stays within it, studio_look.effective)
LEVEL_EV = 2.0
EVEN_MOST = 30               # pictures: the most Even out smooths over
LEVELS_SIDE = 160            # px: the pictures' brightness is measured on them this big (as movie mode's, obs_mosaic)
LEVELS_LIT = 0.04            # of the brightest: the pixels a brightness is measured on (the body, not the sky's noise)
LEVELS_VERSION = "levels-v125"   # v125: a movie frame's whole-codes black is spread over the sky alone (NEAR_SKY, SMOOTH_SKY: structured light such as rings left out): 196SA COMPSIT003's rings, taken for sky, were drawn black in Full at 0.040 I/F over a sky of 0.0012 (Sam 12-01)
# before: a giant planet's C8 match has the turn taken off only when it followed the clouds (nearer the predicted turn than none); a match on the limb, the disk's edge or the rings stands (2008 Saturn wind movie 170SA WIND5HR005 hopped 105 px)
# before: v123: a giant planet's C8 match between frames whose clouds turn over REGISTER_SPIN px has the turn SPICE's spin predicts taken off (the rest is the pointing), and derotation draws the turn, and a movie frame showing another frame's picture shows it derotated to its own time (Jupiter 2000 C23JU FEATURE004's colour movie hop)
# before: v120: a frame the pictures do not place, in a sequence they place most of, goes between the pictures' places around it, not on SPICE's step (from_pictures: one pointing source end to end); numbered past the speck-veils branch
# before: v121: a frame of sky round a speck measured as sky (calibration._mostly_sky: distant-moon stills drew a gray banded panel); v117: a sequence the pictures place under half of goes whole on SPICE's smoothed path (STEADY_MIXED, one pointing source per sequence); v115: clouded bodies' movies matched on their pictures again (steady9's lit-edge matching off: every link failed, the movies hopped 4 to 21 px on SPICE's smoothed path, final spot check 11-22); stills keep their body centred (ctr12); numbered past #617; v110: a Titan colour mosaic mixes visits up to 4 h apart before the gray base is drawn (obs_mosaic.mix_span: 059TI GLOBMAP001's tinted gray patches) (numbered past PRs 608, 610 and 611)
# before: v118: a speck movie's gray veil frames (a mid-gray sky between frames whose sky is dark: Methone 2012 and Pallene 2017's 1 s frames, Mundilfari 2007's RED) are held (veiled_frame; tile reports keep each frame's sky); no hold from beyond HOLD_AGE (Io 2000, Jupiter 2001); a movie frame's saturated pixels white (Enceladus 2006)
# before: v117: a sequence the pictures place under half of goes whole on SPICE's smoothed path (STEADY_MIXED, one pointing source per sequence); v115: clouded bodies' movies matched on their pictures again (steady9's lit-edge matching off: every link failed, the movies hopped 4 to 21 px on SPICE's smoothed path, final spot check 11-22); stills keep their body centred (ctr12); numbered past #617; v110: a Titan colour mosaic mixes visits up to 4 h apart before the gray base is drawn (obs_mosaic.mix_span: 059TI GLOBMAP001's tinted gray patches) (numbered past PRs 608, 610 and 611)
# before: v109 (numbered past #608, #611, #614): a small target's square matched only where both pictures show it (Albiorix 129OT's star hops); a tinted movie frame's brightness matched over what is lit, not the sky (Jupiter C23JU W_10's white, gray and yellow flips); a frame unfit or of a held band with no set over it shows what the frame before shows (170SA WIND5HR005's 85 px hop back and near-black MT3); a movie's lone first or last frames at another pointing are passes of their own (289SA AURSTARE001's white flash); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v140) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes v100: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v140) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes
# before: v108: a giant planet's colour set as at one time: each channel redrawn as SPICE turns the body to the set's time (derotation: Saturn's 2011 storm fringes; numbered past #608, #611, #612, #615, #616); v107 (numbered past #610): a balanced mosaic's tiles (up to 120 a filter) solved together, not grown one at a time, and their gains the log solve (obs_mosaic.held_level, WHOLE_MOST: Dione 139DI REGMAP001's step and green band); v106 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v103: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v100: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v132) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes
# before: v107 (numbered past #610): a balanced mosaic's tiles (up to 120 a filter) solved together, not grown one at a time, and their gains the log solve (obs_mosaic.held_level, WHOLE_MOST: Dione 139DI REGMAP001's step and green band); v106 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v103: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v100: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v132) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes
# before: v106 (numbered past #610): a still mosaic's tile of an airless body takes its own sky's black (measured off the disk), at most 1% of white over the pass's (obs_mosaic.mosaic_sky_tile: Enceladus 144EN PLMHPHR002's gray squares under the plume and round the disk); v103: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v100: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v132) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes
# before: v103: clouded bodies' movies steadied on their lit edges, not their drifting clouds (steady9, edge_shift); a colour set's channel the pictures placed keeps its own place, the camera's drift between exposures out (003SA 3X3MOVIEA003 doubled edges, #606), the others moving with it; a body at its frames' edge not centred when the square round it would be mostly empty (CENTRE_FILL, 127HE Helene); a filter's match stands where the limb is further off at SPICE's place (_limb_register, 236TI blue); numbered three past gentler blacks; v100: gentler blacks: the balanced black over the sky's grain, not its slow glow (calibration.sky_grain); a low-contrast close-up spread as far as its grain allows (calibration._flat_black); a movie frame's black follows its pass's sky through time, down as well as up (sky_track); v99 (numbered past #604, #605): a colour set in a stabilized movie moves as one, by the median of its channels' moves (#602's Daphnis fringe); v98: a filter's frame turned against its pointing's reference frame is turned back onto it before colour registration (Mimas 167MI's 1.4 to 3 degree colour fringes; numbered past #604); v97: a mosaic movie's tiles the camera steps between lap after lap are two slots, not one (#604, numbered past #602); v96: every movie stabilized by default, one pointing source per sequence (#602, numbered past #600); v95: a channel with nothing to fringe placed by SPICE when the channel being placed is flat (image_correction._match: 175SA NPOLVORT001's UV3, 145SA WIND5HR006's MT2); HAL in RED's place in natural color (calibration.RED_STANDINS: the 1999 Moon); a colour movie's frame with no gray-filter frame near shows the picture before its run (obs_mosaic.shown_of: 127TI CLOUD001's P60 and GRN flashes); v94: measured on stills with the light denoise (sharpen.light_denoise, taste call 15; #594, numbered past #582); v91: measured on pictures with the re-measured icy moons' colors (#570, emulated and natural methane sets) (#570, numbered in merge order); v90: a summed frame's calibrated picture enlarged smoothly from the camera's own pixels (calibration.enlarged, bicubic: taste call 23, C), not drawn as 2x2 or 4x4 blocks (#566, numbered in merge order); v89: measured on passes whose raw frames land as before the lead (obs-v132) (#563, numbered in merge order); v88: an empty sky's whole noise taken for sky where the sky test's cut ran through it (calibration._sky): black, not a gray floor with line stripes (numbered past #552, the lit-sky pass and #558) (#559, numbered in merge order); v87: a grey filter's exposure bracket draws its short frames under the long one at their place (bracket_shorts), not by dim_under's overlap ratio: 036RI DRING001's soft band and seam since #491 (numbered past #552, the lit-sky pass, #558 and #559) (#560, numbered in merge order); v85: a limb whose outlines' correlation peak falls short matched where the outlines differ least, a near-straight one placed along itself at SPICE's offset (image_correction.limb_shift; 200TI's CB2/RED/BL1 set and W1640522624_1 in colour again) (numbered past #552 and the lit-sky pass) (#558, numbered in merge order); v84: measured on Titan's stills drawn without fine sharpening (#551) (#557, numbered in merge order); v83: measured on the pictures of an IR-only wide-angle sequence, now in false colour (taste call 9); v82: measured on Saturn's pictures with the smooth-terminator Saturn look (#527); v81: measured on obs-v131's movie frames (#536); v80: summed frames' white guard and spike cleaning at the camera's own pixel size (finding 21; numbered past #491/#493/#532); v79: a lossy frame's compression blocks smoothed in full from 10 to 1, not 20 (calibration.LOSSY_RATIO): no ragged dark block patches on 103RI's dim rings; v78: measured on the rings' ride-along stares as movies held on their own view (obs_mosaic._stare; v63 is #480's); v77: sky smoothing measures a glow from each line's dark sky, not the line's median (calibration.SKY_LINE): no second darker limb inside Saturn's; v76: a colour set's channels lined up on a one-way ridge of shared edges (image_correction.ridge_shift: a ring edge across cloud tops) and a blank pair wholly on its target's disk as its even colour (_flat filled): gray sets in colour; v75: a filter's match onto its pointing's other filter is checked on the body's lit limb (_limb_register: the 2004 approach movies' doubled limbs and ring edges, audit finding 14); v74: measured on colour sets whose channels SPICE places with the WAC filter offsets (color_image.WAC_FILTER_OFFSETS; numbered past #480-#484); v73: a repeat find_shift can't line up is matched near SPICE's place first (guided_shift phase or centroid), else merged as taken where SPICE puts it here; frames wholly on the disk sized by the ground's range (repeats and colour sets); v72: a repeat exposure taken nearer or further is brought to the frame's range before it is merged (stacking.to_range): Phoebe 2004-06-11's crater shadows with three edges; v71: flat fields: NAC UV2/CL2 from the PDS slope file, fallback flats for pairs with no slope file (numbered past #491); v70: CISSCAL's bit weight step (calibration.bitweighted; numbered past #491/#493); v69: full-depth calibration input (calibration.depth_image: stored values, not the 0-254 display copy; stacked stills stacked at full depth too); v68: measured on obs-v120's tinted movie frames; v67: measured on movies with tinted frames evened by exposure7's chains; v66: measured on the pictures of a Titan pass taking its CB3 pair once, now in the pair's color (obs_mosaic._pair_colour); numbered past #481 and #483; v65: measured on the pictures of an observation taking BL2, GRN and CB1 only through the visible polarizers, now in true colour (sets_passes.polarized_index); numbered past #481; v64: measured on the pictures of movies stabilized by default (obs_mosaic.auto_steady); v63: measured on the 2009 Equinox mosaic drawn as a mosaic again (obs_mosaic.STRIP_SIZED_WIDE); v62: measured on the pictures of a Titan movie whose pair frames all lost too many lines to be shown, back on its grey plan; v61: measured on the pictures of a Titan movie whose set colours never play, now in its CB3 pair color (obs_mosaic.PLAYED_PAIR); v60: sky smoothing leaves a slope steeper than a glow's one-code steps as taken (calibration.SKY_GLOW_MOVE): no hard line along a crescent's terminator; v59: measured on the pictures of a Saturn ring pass's pointing the camera saturated, whose lit disk it drew white, stays as taken, not ring-redrawn (2004-10-28 COMPHIDRK001's disk brightened past white and cut by #457); v58: a saturated patch is drawn as its glow only when that glow is far under white (SAT_WHITE 64-96 of 255): clipped ringlets in long exposures white again (195RI); v57: an undrawn filter whose frames hold nothing over the drawn filters' lowest black gets that black (undrawn_blacks): Jupiter ATMOS02A's gray night-side panel; balanced look only; v56: measured on the pictures of the rings in a Saturn pass's tiles that show the disk redrawn as at the epoch too, the disk and the rings over it kept as taken (the Grand Finale HIPHASEFA/FB ring steps #449 left); numbered past #455/#456; v54: a pixel the camera saturated is drawn as bright as the light it saturated on (calibration.saturated_code), white only where that reaches white: the high-phase ring mosaics' cyan blob and white block; v53: a frame whose archive target is a dot is a picture of the body it shows (bootleg_autonav.shown_targets: its passes, centring and calibration); numbered past #449; v52: measured on the pictures of Saturn's ring passes redrawn as at the pass's epoch on SPICE's ring plane, ring pairs matched part by part (ISS_00ARI_COMPHIDRK001's 10 to 30 px ring steps); v51: measured on finished mosaics (a level kept from a part-built mosaic, or from the color composite standing in while the mosaic was still coming, is measured again); v50: measured on the pictures of a swept colour tile registration could not line up is left out of the colour (Iapetus' closest flyby's rainbow patch); numbered past #407/#409; v49: measured on the pictures of an airless body's disk is never its pass's dark sky (Iapetus' close flyby's dark material drew as black holes); numbered past #407; v48: measured on the pictures of a filter mosaic holding a long exposure taken again is composed whole, not grown (Day the Earth Smiled's lime patch by the limb); numbered past #403/#405; v47: measured on the pictures of a pass whose colour tiles were not surface-redrawn keeps one colour visit per place, as a clouded one (Phoebe's closest pass fringed green and purple); numbered past #396-#404; v45: measured on the pictures of a place every frame of which saturated is filled by its least saturated frame under everything when tiles lie all round it (039RI's black square on the disk); numbered past #396-#402; v44: measured on the pictures of the ring headroom (a ring pass's white has 1.4x headroom (RING_HEADROOM): rings back to their brightness before #153's defect repair raised them ~15%; numbered past #401); v43: measured on the pictures of the ring glow fix (a ring pass's movie frames keep the pass's black, never a glow's (124RI's rings half black); numbered past #400 and the #396-#398 stack); v42: measured on the pictures of #398 (movie frames steadied on links to the four frames before, solved together); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v41: measured on the pictures of #397 (ring and limb anchors in the global solve, a pointing's filters lined up on their ring profiles); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v40: measured on the pictures of #396 (mosaic tiles placed by one joint solve per pass, drawn at sub-pixel places); numbered past #400's obs-v99/v82/v69, reel-v76/v59/v54, export-v77, levels-v39, native-v36; v39: measured on the pictures of the speck fix (a moon of Saturn under a pixel keeps its rings (only SPECKS take the speck veil's black: Daphnis 115RI went black); numbered past the open #396-#398 stack); v38: measured on the pictures of #393 (a color set mixing long and short exposures drawn on one white; a long exposure among short ones gives way to its filter's short frame: 263RI pink rings); numbered past #392's obs-v94/v77/v64; v37: measured on the pictures of the batch of #383 (fill window, exposure6 chains), #384 (mosaic fixes), #385 (uncached frames), #388 (calibration filter table race), #389 (moon-finder sliver tile and behind-camera pointing) and #390 (reel wavelength race); v36: measured on the pictures of #379/#380/#381 (no sharpening on served pictures; Titan two-filter approximate color and tinted frames lined up on the frame; no north-up tilt); v35: measured on the pictures of #376/#377 (gentler floor black, FLOOR_SHARE 0.4 capped at FLOOR_GAIN 1.5; moved-body gray leaves dim light in color); v34: measured on the pictures of #372/#374 (movies: a limb coming into a dark frame plays; an edge strip lost in downlink plays; short exposures not blank against clipped long ones); v33: measured on the pictures of #369 (tinted movie frames: off-hue colors fade to the set's mean, dark sky takes no color, gray frame up to 10 min away; 259EP lime limb and sky specks); v32: measured on the pictures of #367 (one look per color movie: set frames drawn from the pass's gray filter too; 259EP Epimetheus, 117TI/147TI/00ATI haze-surface strobe; held frame's own tile); v31: measured on the pictures of #365 (transit movies: target found at its limb, limb zone on the body's local brightness, exposure gain after the color mix; 154RH halo and lime Rhea, 153DI Dione); v30: measured on the pictures of #359 (transit movies: target lined up per filter, limb zone mixed from both bodies' colors, ring lines not matched as a body); v29: measured on the pictures of #357 (movie per-body: another body in a color frame moved, in each filter's plane, to where the shown frame has it; no colored copies); v28: measured on the pictures of #355 (color-hold cap: tinted frames keep the set's mean hue where the body moved, no seams; a set still coming in shows itself); v27: measured on the pictures of #353 (limb matches only on frames that are at least 90 % picture: no colored rim round Titan on 153DI); v26: measured on the pictures of #351 (a hazy far body's limb ring filled in its own color under a transiting moon: no gray wedge across Titan); v25: measured on the pictures of #348 (storm-watch methane sets filed under a rider moon or UNK mixed as their observation's body); v24: measured on the pictures of #339 (no hard clipping at white or black in moon mosaics and movies), #345 (color-hold seam) and #346 (transits: per_body off for warped sets, hazy limb ring gray); v23: measured on the pictures of the gray color sets batch: #340 (featureless sets at SPICE's place, gray sets labeled black and white), #341 (limbs matched on their outline), #342 (movie frames far from their color set play their own picture in its color) and #343 (transits: far body filled in its own color, per_body on warped sets); v22: measured on the pictures of #336 (each body of a color set aligned on its own where it moved: transit Moments no longer gray); v21: measured on the pictures of #334 (movie skies: long exposures on their own white, skies stored in whole codes at their median: 155EN jets, 089MI veil, Pan Encke gap, Atlas halo); v20: measured on the pictures of #328 (a movie taken up again on its view after a pause is one movie) and #329 (frames the body fills keep the pass's black: the guard the #279 merge lost); v19: measured on the pictures of the batch of #323 (weak color-set matches checked on edges) and #325 (round-7 mosaic leftovers: Saturn 3x3 seams, 00BSA limb notches, Rhea 162RH wedge); v18: measured on the pictures of the batch of #275 (small-moon centering), #279 (movie glow sky), #286 (small-moon movie stabilization), #300 (white under gain), #301 (sky streaks), #302 (Phoebe dark box), #303 (Auto center for cruise bodies), #305 (color-set cover), #315 (long repeats) and #317 (lossy repeated blocks); v17: measured on the pictures of #271 (movie stabilization held on the pass's target by SPICE); v16: measured on the pictures of #304 (no detail sharpening on small centred moons), #306 (registration past SPICE's jumps), #307 (movie colour filters from its sets) and #308 (dark sky under an even offset); v15: measured on the pictures of #291 (registered tiles redrawn from their own frame: Rhea and Dione colour panels); v14: measured on the pictures of #288 (each colour filter registered among its pointing's colour frames, then nearest in wavelength); v13: measured on the pictures of #294 (grey single-filter colour sets); v12: measured on the pictures of #281 (planet colour mosaics from whole visits, colour frames of one pointing registered to each other, mixes by set_mask on the tiles' boxes); v11: measured on the pictures of the batch of #274 (080EN plume mosaic), #276 (plume sky smoothing), #277 (mosaic edge notch), #278 (Earth Smiled thin lines), #280 (panel registration limit), #282 (clip floor), #283 (blown filter), #284 (via-check as taken), #285 (lost lines) and #292 (hot pixels next to lost pixels); v10: measured on the pictures of the WAC's geometric distortion correction and per-filter focal length (CISSCAL step 11, geometric_correction.py); v9: measured on the pictures of the batch of #247 (summed and full-size colour sets), #239 (edge trim), #240 (pass layout), #252 (grey where a moving body can't register), #249 (light sharpening), #258 (classic black sky), #261 (dark sky: edge glow and column stripes), #262 (mosaic despike) and #263 (steady mosaic movie colour, 3x3 seams, saturated frames held); v8: measured on the pictures of the tone shoulder, shadow floor and saturated colour fill (#241) and the dark-sky row band fixes (#242); v7: measured on the pictures of the CISSCAL 4.1 dark current (#231) and the colour-set repeat and pointing rule (#232); v6: measured on the pictures of the CISSCAL 2 Hz noise, pixel pair and sky band steps (#230); v5: measured on the pictures of the batch-4 fixes; v4: measured on the pictures of the batch-3 fixes; v3: measured on the pictures of the small artifact and color fixes; v2: measured on the pictures of the restart's calibration and tone fixes
# and its framing: a crop of every picture (or a start and an end crop the film glides between), and a nudge of a
# single frame (parts of the picture)
CROP_LEAST = 0.05            # of the picture: the smallest crop's side
NUDGE_MOST = 0.5
STEADY_MOST = 0.25           # of the picture: the most Additional stabilization moves a picture (film_steady.MOST a step)
FRAME = {"crop": None, "crop2": None, "nudge": {}}
MOVIE = {"center": True, "trail": 0, "laps": 1, "fade": 0, "persist": 0}   # the movie style by default (a film named as before)


def options(q):
    """The export's options from a query (dict of lists, as parse_qs gives), checked, with defaults."""
    get = lambda k, d: (q.get(k) or [d])[0]
    t0, t1 = unix(get("from", "")), unix(get("until", ""))
    if t1 <= t0:
        raise ValueError("until must be after from")
    cams = "".join(c for c in "NW" if c in get("cams", "NW").upper()) or "NW"
    fps = get("fps", "auto")
    fps = "auto" if fps == "auto" else max(1, min(FPS, int(float(fps))))
    size = get("size", "1024")
    size = FULL if size == FULL else min(SIZES + UP_TO, key=lambda s: (abs(s - int(size)), -s))   # (the larger of two as near: 768 is 1024, 1536 is 2048)
    look, colors = get("look", calibration.LOOKS[0]), get("colors", calibration.COLORS[0])
    # how movie passes look, as the camera windows play them (Settings > Movie; the page's cassiniMovieStyle)
    movie = {"center": get("center", "1") != "0", "trail": max(0, min(12, int(get("trail", "0") or 0))),
             "laps": max(1, min(12, int(get("laps", "1") or 1)))}
    # a mosaic movie's fade (Rolling), only when on, so a film made without it keeps its name
    fade = max(0, min(120, int(get("fade", "0") or 0)))
    movie.update({"fade": fade, "persist": max(0, min(100, int(get("persist", "35") or 0))) if fade else 0})
    # Whole mosaics (Settings > Movie > Mosaic movie frames): a mosaic movie shows a picture only at the end of each
    # lap, every place new, and its older tiles do not fade; only when on, so a film made without it keeps its name
    if get("whole", "0") == "1":
        movie.update({"whole": True, "fade": 0, "persist": 0})
    # Complete mosaics only (Settings > Playback): a mosaic pass shows once, its whole mosaic at its last frame (in the
    # stretch); only when on, the same way
    if get("complete", "0") == "1":
        movie["complete"] = True
    # Complete color pictures only (Settings > Playback, movie.completeFrames, with color composites on): of a color
    # set, only the frame that completes it is a picture of the film, as movie mode steps (head-quiet.html complete());
    # sets=0 (the setting off) shows every channel on its own as well, and only then is it in the film's name
    if get("sets", "1") == "0":
        movie["sets"] = False
    # the Background (Settings > Processing, cameras.background) where a picture's frame does not reach (a centred
    # body the frame caught at its edge): black by default, and only another color is in the film's name
    bg = get("bg", "000000").lstrip("#").lower()
    if len(bg) == 6 and all(c in "0123456789abcdef" for c in bg) and bg != "000000":
        movie["bg"] = bg
    # the Movie Editor's Mosaics, over both settings: whole (every mosaic whole: a pass once, finished; a mosaic movie a
    # lap at a time) or tiles (every mosaic built tile by tile)
    if get("mos", "") == "whole":
        movie.update({"whole": True, "complete": True, "fade": 0, "persist": 0})
    elif get("mos", "") == "tiles":
        movie.pop("whole", None); movie.pop("complete", None)
    elif get("mos", "") == "off":
        # no mosaics: every frame of a mosaic pass or a mosaic movie on its own (its color picture at each finished
        # set, else the frame), as a still pass shows (Sam, 2026-10-30: Tile by tile still drew the mosaic building up)
        movie.pop("whole", None); movie.pop("complete", None)
        movie["mosaics"] = False
    # image stabilization of movie passes (obs_mosaic.steady_places), smoothed over this many frames, only when on,
    # so a film made without it keeps its name
    steady = max(0, min(60, int(get("steady", "0") or 0)))
    if steady:
        movie["steady"] = steady
    # exposure normalization of movie passes (obs_mosaic.exposure_gains), the same way
    exposure = max(0, min(30, int(get("exposure", "0") or 0)))
    if exposure:
        movie["exposure"] = exposure
    # color smoothing (Settings > Processing; colour_smooth): its strength in percent, the same way
    cs = max(0, min(100, int(get("cs", "0") or 0)))
    if cs:
        movie["colour"] = cs
    off = ",".join(s for s in calibration.STEPS if s in get("off", "").split(","))   # Settings > Processing
    # the movie editor's cut (movieedit.html): frames taken out by hand, and only these targets and filter pairs kept
    words = lambda k: sorted({w.strip() for w in get(k, "").split(",") if w.strip()})
    kept = {"drop": words("drop"), "targets": sorted(w.upper() for w in words("targets")), "filters": words("filters")}
    # and its look on every picture: the color part of a Cassini Studio recipe
    look_edit = studio_look.parse(get("edit", ""))
    # its exposure levels: points (frame id: EV) the film's exposure goes through, straight lines between them, and
    # Even out over that many pictures (exposures)
    levels = {}
    for w in words("levels"):
        k, _, v = w.rpartition(":")
        try:
            levels[k] = round(max(-LEVEL_EV, min(LEVEL_EV, float(v))), 2)
        except ValueError:
            continue
    even = max(0, min(EVEN_MOST, int(float(get("even", "0") or 0))))
    # and single frames edited on their own (fedit=ID~ex:0.5,ct:0|ID~...): each such frame's look is the movie's with
    # these studio keys over it (studio_look.override); its level and framing still apply
    fedit = {}
    for w in get("fedit", "").split("|"):
        k, _, r = w.partition("~")
        r = studio_look.override(r)
        if k.strip() and r:
            fedit[k.strip()] = r
    # its framing: Auto center for the whole film (ctr, over the windows' setting), a crop of every picture (crop:
    # x0_y0_x1_y1, parts of the picture; crop2: the end crop the film glides to from crop), and a nudge (frame id: x, y,
    # parts of the picture) on single frames (framed)
    def box(k):
        try:
            x0, y0, x1, y1 = (max(0.0, min(1.0, round(float(v), 4))) for v in get(k, "").split("_"))
        except ValueError:
            return None
        if x1 - x0 < CROP_LEAST or y1 - y0 < CROP_LEAST or [x0, y0, x1, y1] == [0, 0, 1, 1]:
            return None
        return [x0, y0, x1, y1]
    crop, crop2 = box("crop"), box("crop2")
    if crop2 and not crop:
        crop = [0.0, 0.0, 1.0, 1.0]
    nudge = {}
    for w in words("nudge"):
        k, *xy = w.split(":")
        try:
            dx, dy = (round(max(-NUDGE_MOST, min(NUDGE_MOST, float(v))), 3) for v in xy)
        except ValueError:
            continue
        if dx or dy:
            nudge[k] = [dx, dy]
    # and the Movie Editor's Additional stabilization (film_steady: worked out by the page, which sends each frame's
    # move in POST /export's body, frame id: x, y in 1/100,000 of the picture), added to the frame's nudge
    for w in words("steadied"):
        k, *xy = w.split(":")
        try:
            sx, sy = (max(-STEADY_MOST, min(STEADY_MOST, int(v) / 1e5)) for v in xy)
        except ValueError:
            continue
        dx, dy = nudge.get(k, (0.0, 0.0))
        if sx or sy:
            nudge[k] = [round(dx + sx, 5), round(dy + sy, 5)]
    if get("ctr", "") in ("0", "1"):
        movie["center"] = get("ctr", "") == "1"
    # which picture each frame shows (the Movie Editor's Pictures): as the camera windows show it (movie), only the
    # full color pictures (color: the frames completing a colour set, three-filter or two-filter, each its composite), every frame on its
    # own made by the pipeline (processed: stacked and calibrated, never composited) or every frame as Cassini took it
    # (raw: the archive frame, nothing stacked)
    pictures = get("pictures", "movie") if get("pictures", "movie") in PICTURES else "movie"
    return {"off": off, "cut": {k: v for k, v in kept.items() if v}, "edit": studio_look.encode(look_edit),
            "levels": levels, "even": even, "fedit": fedit, "frame": {"crop": crop, "crop2": crop2, "nudge": nudge},
            "pictures": pictures, "list": get("list", "0") == "1", "hdr": get("hdr", "0") == "1",
            "from": t0, "until": t1, "cams": cams, "fps": fps, "size": size,
            "sound": get("sound", "1") != "0", "caption": get("caption", "1") != "0", "boom": get("boom", "0") == "1",
            "look": look if look in calibration.LOOKS else calibration.LOOKS[0],
            "colors": colors if colors in calibration.COLORS else calibration.COLORS[0], "movie": movie}


def job_id(opt):
    """Films are named by what they show, so the same stretch and options give the same file and link."""
    key = {k: opt[k] for k in ("from", "until", "cams", "fps", "size", "sound", "caption")}
    if opt.get("look", "balanced") != "balanced":
        key["look"] = opt["look"]
    if opt.get("colors", "natural") != "natural":
        key["colors"] = opt["colors"]
    if opt.get("movie", MOVIE) != MOVIE:
        key["movie"] = opt["movie"]
    if opt.get("off"):
        key["off"] = opt["off"]
    if opt.get("cut"):
        key["cut"] = opt["cut"]
    if opt.get("edit"):
        key["edit"] = opt["edit"]
    if opt.get("levels"):
        key["levels"] = opt["levels"]
    if opt.get("even"):
        key["even"] = opt["even"]
    if opt.get("fedit"):
        key["fedit"] = opt["fedit"]
    if opt.get("frame", FRAME) != FRAME:
        key["frame"] = opt["frame"]
    if opt.get("pictures", "movie") != "movie":
        key["pictures"] = opt["pictures"]
    if opt.get("boom"):
        key["boom"] = True
    if opt.get("hdr"):
        key["hdr"] = True
    return hashlib.sha1(json.dumps([VERSION, key], sort_keys=True).encode()).hexdigest()[:16]


# ---------- the plan: which picture shows when ----------

def pass_kind(frame_id):
    """How the server plays frame_id's pass: "mosaic", "movie", "mosaic_movie" or None (obs_mosaic's call)."""
    import obs_mosaic
    try:
        found = obs_mosaic.unit_of(frame_id)
    except Exception:
        return None
    if not found:
        return None
    u = found[0]
    return u.get("kind") or ("movie" if u.get("movie") else "mosaic" if u.get("mosaic") else None)


def _tossup(frame_id):
    """Whether frame_id's pass is a toss-up between a movie and a mosaic (a ring strip played as a movie, its mosaic
    the windows' other choice: obs_mosaic's tossup)."""
    import obs_mosaic
    try:
        found = obs_mosaic.unit_of(frame_id)
    except Exception:
        return False
    return bool(found and found[0].get("tossup"))


def _lap_end(frame_id):
    """Whether frame_id finishes a lap of its mosaic movie (obs_mosaic.lap_end); True when that cannot be told."""
    import obs_mosaic
    try:
        return obs_mosaic.lap_end(frame_id) is not False
    except Exception:
        return True


def _unit(frame_id):
    """The mosaic movie pass (obs_mosaic's unit) frame_id is in, or None."""
    import obs_mosaic
    try:
        found = obs_mosaic.unit_of(frame_id)
    except Exception:
        return None
    return found[0] if found and found[0].get("kind") == "mosaic_movie" else None


def obs_mosaic_lap_ends(u):
    """obs_mosaic.lap_ends(u): the frames (indices) of mosaic movie u that finish a lap; [] when it cannot be told."""
    import obs_mosaic
    try:
        return obs_mosaic.lap_ends(u)
    except Exception:
        return []


def _pass_of(frame_id):
    """The mosaic pass frame_id is in (obs_mosaic's unit key, as text), or None."""
    import obs_mosaic
    try:
        found = obs_mosaic.unit_of(frame_id)
    except Exception:
        return None
    return "|".join(map(str, found[0]["key"])) if found else None


def complete_mosaics(pics):
    """Complete mosaics only: of each mosaic pass, only its last picture in the stretch, showing the pass's whole
    mosaic (its last frame's /frames/mosaic picture: every tile and filter), as a camera window shows a pass with
    Settings > Playback > Complete mosaics only. The film's timing then holds the picture before the pass over it."""
    last = {}
    for i, e in enumerate(pics):
        if e.get("pass"):
            last[(e["cam"], e["pass"])] = i
    out = []
    for i, e in enumerate(pics):
        if e.get("pass"):
            if last[(e["cam"], e["pass"])] != i:
                continue
            e["try"] = [("mosaic", e["id"])] + [x for x in e["try"] if x[0] != "mosaic"]
        out.append(e)
    return out


PROGRESS_EVERY = 100   # raw frames between a plan's progress reports


def plan(opt, cache=None, work=False, progress=None):
    """The film's pictures in time order, each {id, cam, t, target, filters, try, kind, at (film seconds), hold,
    frames, nm, set_nm?, tile?, skipped?}, and the film's length. try = the pictures to make, best first. At Picture
    size Full (cache given) also the panes' size, opt["pane"], and what sets it (full_size; work: passes whose plan
    is not worked out yet are worked out now, else left out and counted). progress(done, total, step) hears how far
    it is ("frames": the stretch's raw frames looked at; "sizes": Full's passes), for the Movie Editor's loading window."""
    tell = progress or (lambda done, total, step: None)
    idx, sets = reel.load_index()
    t = idx["seconds_1970"].to_numpy()
    lo, hi = np.searchsorted(t, opt["from"], "left"), np.searchsorted(t, opt["until"], "right")
    ids, insts, targets, obs = idx["id"].tolist(), idx["INSTRUMENT_ID"].tolist(), idx["TARGET_NAME"].tolist(), idx["OBSERVATION_ID"].tolist()
    f1s, f2s, set_of = idx["filter1"].astype(str).tolist(), idx["filter2"].astype(str).tolist(), idx["set"].to_numpy()
    cam_of = lambda q: "N" if insts[q] == "ISSNA" else "W"
    last = {}   # each camera's frame before, as movie mode looks it up (up to 64 frames back)
    for q in range(lo - 1, max(-1, lo - 65), -1):
        last.setdefault(cam_of(q), q)
    # One color mix for each camera and target through the film: its most common set of three filters in the stretch.
    # The one rule (sets_passes.channels) gives a set its widest spread of filters, so a run of four (Saturn's stare
    # of 2005-07-03: MT2, CB2, MT3 and BL1 at one pointing in five) mixes MT3/MT2/BL1 where the others mix
    # MT3/CB2/MT2, and its composite came up in other colors between them (the film flickered, 2026-10-30). A set
    # that has the film's mix among its frames is made of those (the newest of each filter), in the mix's order.
    # A true color set is never remade: it is its own picture (2026-12-11: Jupiter Oct-Nov 2000's 2x2 mosaics' false
    # CB2/BL1/UV1 was the most common mix and remade 363 of the 364 true CB1/GRN/BL1 sets into false color pictures
    # the cache never held, so the film showed them gray; each 2004 Saturn APPRMOV pass's one RED/GRN/BL1 set went the
    # same way). The film's mix is the most common of its true sets' mixes, or with none, of its other sets' (the
    # 2005-07-03 stare); a remade set keeps the set as made as its next try (set_tries), the picture the cache holds.
    def mix_of(st):
        return tuple(st["filters"][st["rows"].index(u)] for u in st["use"])
    seen = {}
    for s in {int(v) for v in set_of[lo:hi] if v >= 0}:
        if len(sets[s]["use"]) >= 3:
            k = (cam_of(sets[s]["use"][0]), targets[sets[s]["use"][0]])
            seen.setdefault(k, (Counter(), Counter()))[0 if sets[s]["kind"] == "true" else 1][mix_of(sets[s])] += 1
    film_mix = {k: (c[0] or c[1]).most_common(1)[0][0] for k, c in seen.items()}

    def mix(st):
        want = film_mix.get((cam_of(st["use"][0]), targets[st["use"][0]]))
        if not want or len(st["use"]) < 3 or st["kind"] == "true" or mix_of(st) == want:
            return st["use"]
        newest = {f: r for f, r in sorted(zip(st["filters"], st["rows"]), key=lambda fr: t[fr[1]])}
        return [newest[f] for f in want] if all(f in newest for f in want) else st["use"]

    def set_tries(st):
        # the film's mix, then the set as made when that is another picture
        made = list(mix(st))
        return [("color", [ids[u] for u in made])] + ([("color", [ids[u] for u in st["use"]])] if made != list(st["use"]) else [])
    out = []
    whole = {}   # Whole mosaics: each mosaic movie pass with frames in the stretch -> (unit, a lap end of it kept)

    def picture(q, prev, lap_end=False):
        """The film's picture for row q (prev: its camera's frame before), or None when it is not one. lap_end: q is
        known to finish a lap of its mosaic movie (whole_laps)."""
        cam = cam_of(q)
        s = int(set_of[q])
        st = sets[s] if s >= 0 else None
        # the frame that completes its set: the set's last channel (the composite exists once it is taken)
        comp = st is not None and q in st["use"] and q == max(st["use"], key=lambda u: t[u])
        tile = prev is not None and targets[prev] == targets[q] and obs[prev] == obs[q] and (st is None or comp)
        tries = []
        # a pass the server calls a movie plays as steady movie frames, a mosaic movie as its rolling mosaic, as
        # the camera windows play them on Auto (obs_mosaic.movie_webp, rolling_webp)
        # (Full color only keeps a mosaic pass and a mosaic movie mosaics, in color; its movie passes are color
        # pictures)
        how = opt.get("pictures", "movie")
        kind = pass_kind(ids[q]) if how in ("movie", "color") else None
        if how == "color" and kind == "movie":
            kind = None
        # Mosaics Off: a mosaic pass, a mosaic movie and a ring strip played as a movie (its mosaic the windows'
        # other choice, the window following the frame across a canvas) are every frame on its own
        if not opt["movie"].get("mosaics", True) and (kind in ("mosaic", "mosaic_movie") or kind == "movie" and _tossup(ids[q])):
            kind, tile = None, False
        # Complete color pictures only: a channel of a color set on the way to its last one is not a picture of its
        # own, outside a mosaic (movie mode's complete(): the black-and-white channels between the composites made a
        # film flicker from grey to color, and a color movie pass held each set for three or four frames)
        if how == "movie" and st is not None and opt["movie"].get("sets", True) and kind not in ("mosaic", "mosaic_movie") \
                and t[q] != st["ready"]:
            return None
        if kind == "movie":
            tries.append(("movie", ids[q]))
        elif kind == "mosaic_movie":
            # Whole mosaics: the frames inside a lap are left out, the lap's last frame shows the whole new mosaic
            if opt["movie"].get("whole") and not lap_end:
                u = _unit(ids[q])
                if u is not None:
                    k = tuple(u["key"])
                    got = whole.get(k, (u, False))[1]
                    end = _lap_end(ids[q])
                    whole[k] = (u, got or end)
                    if not end:
                        return None
                elif not _lap_end(ids[q]):
                    return None
            tries.append(("rolling", ids[q]))
        elif kind == "mosaic":
            # every frame of a mosaic pass shows the pass's mosaic so far, as the camera windows play it
            tries.append(("mosaic", ids[q]))
        elif tile and opt["movie"].get("mosaics", True):
            tries.append(("mosaic", ids[st["use"][0]] if comp else ids[q]))
        if comp:
            tries += set_tries(st)
        tries += [("processed", ids[q]), ("frame", ids[q])]
        if how == "color":
            # a mosaic pass stays its mosaic and a mosaic movie its rolling mosaic (in color, every tile and filter
            # so far), as in the movie, not each pointing's own color picture on its own: at each finished color set,
            # or with Whole mosaics at each lap's end (only those got here; a lap's end is often a frame of no color
            # set, a polarizer or methane frame, and was left out: Full color only with Whole found no picture in a
            # mosaic movie such as Saturn's 059SA 1X2WPH25001, Sam 12-12)
            # (every colour set: two-filter colour too, Sam 12-01, which this left out, 16,100 sets)
            full = comp and len(st["use"]) >= 2
            lap = kind == "mosaic_movie" and opt["movie"].get("whole")
            if not full and not lap:
                return None
            lead = [tries[0]] if kind in ("mosaic", "mosaic_movie") and tries[0][0] in ("mosaic", "rolling") else []
            tries = lead + (set_tries(st) if full else []) + [("processed", ids[q]), ("frame", ids[q])]
        elif how == "processed":
            tries = [("processed", ids[q]), ("frame", ids[q])]
        elif how == "raw":
            tries = [("frame", ids[q])]
        e = {"id": ids[q], "cam": cam, "t": float(t[q]), "target": targets[q] if isinstance(targets[q], str) else "",
             "filters": f"{f1s[q]}/{f2s[q]}", "obs": obs[q] if isinstance(obs[q], str) else "", "try": tries,
             "nm": reel.wavelength(insts[q], f1s[q] + f2s[q])}
        if comp:
            e["set"] = st["kind"]
            e["set_nm"] = [reel.wavelength(insts[u], f1s[u] + f2s[u]) for u in mix(st)]
        if kind == "mosaic":
            e["pass"] = _pass_of(ids[q])
        return e

    tell(0, int(hi - lo), "frames")
    for q in range(lo, hi):
        if (q - lo) % PROGRESS_EVERY == 0 and q > lo:
            tell(int(q - lo), int(hi - lo), "frames")
        cam = cam_of(q)
        prev, last[cam] = last.get(cam), q
        if cam not in opt["cams"]:
            continue
        e = picture(q, prev)
        if e is not None:
            out.append(e)
    # Whole mosaics: a mosaic movie whose lap ends all fall outside the stretch (a stretch inside one lap) still shows
    # a whole mosaic: the end of the lap the stretch is in (the pass's first lap end after the stretch), or for a
    # stretch after the pass's last whole lap, that lap's end (Sam 12-12: Whole on a stretch of Saturn's 059SA
    # 1X2WPH25001, 13:21 to 13:40 of a lap ending 13:41:49, found no frames at all)
    for u, got in whole.values():
        if got:
            continue
        ends = [u["frames"][j] for j in obs_mosaic_lap_ends(u)]
        if not ends:
            continue
        fr = next((f for f in ends if f[3] >= opt["from"]), ends[-1])
        try:
            qq = ids.index(fr[1])
        except ValueError:
            continue
        e = picture(qq, None, lap_end=True)
        if e is not None:
            out.insert(int(np.searchsorted([x["t"] for x in out], e["t"], "right")), e)
    if opt["movie"].get("complete"):
        out = complete_mosaics(out)
    # a frame that plays as the picture before is not a picture of its own, in the film nor in the Movie Editor's list
    # (Sam 12-10: stepping a mosaic movie in the editor showed the same picture again and again, Jupiter's approach
    # movie 373 frames for 66 pictures); folded before the cut, so taking a picture out takes its folded frames too
    out = shown_once(out, opt, cache)
    out = cut(out, opt)
    if MAX_PICTURES and len(out) > MAX_PICTURES and not opt.get("list"):
        raise OverflowError(f"{len(out):,} pictures: an export holds at most {MAX_PICTURES:,}; pick a shorter stretch")
    tell(int(hi - lo), int(hi - lo), "frames")
    timing(out, opt["fps"])
    forward = len(out)
    if opt.get("boom") and not opt.get("list") and forward >= 3:
        out = boomerang(out, rate_of(opt["fps"]))
    else:
        forward = 0
    if big(opt):
        tell(0, 1, "sizes")
    full = full_size(opt, out, cache, work) if big(opt) else None
    rate = rate_of(opt["fps"])
    return dict({"pictures": out, "count": len(out), "seconds": round(sum(e["frames"] for e in out) / rate, 2),
                 "frames": sum(e["frames"] for e in out), "rate": rate, "width": width(opt), "height": height(opt)},
                **({"full": full} if full else {}), **({"boomerang": forward} if forward else {}))


NO_TILE = "no tile yet"   # Pictures.picture's what for a mosaic movie frame before its pass draws a tile: the picture before holds
NATIVE_KINDS = ("mosaic", "rolling")   # the tries drawn at native resolution at Full (Pictures.picture)


def big(opt):
    """Whether the film's mosaics are drawn bigger than 1024: Full, or an "up to" size (2048)."""
    return opt["size"] == FULL or opt["size"] > max(SIZES)


def bucket(native, cap):
    """The size a pass native px across is drawn at for an "up to cap" film: the biggest of BUCKETS it fills."""
    return max([b for b in BUCKETS if b <= max(native, BUCKETS[0]) and b <= cap] or [BUCKETS[0]])


def full_size(opt, pics, cache, work=False):
    """Picture size Full or up to 2048: the panes' side (opt["pane"]) and what it is made of: {pane, native
    (the biggest pass's own side, px), passes [{obs, cam, side, drawn}], mosaic_pictures (pictures drawn bigger than
    1024 can hold), pending (passes whose size is not known yet: not pre-processed, work False)}. At Full the pane
    is the biggest pass at native resolution (at least 1024, at most FULL_MAX, even for the video's colour planes);
    up to a size, it is the biggest pass's bucket, each pass drawn at its own (bucket)."""
    import mosaic_native
    passes, seen, pending, count = [], set(), 0, 0
    for e in pics:
        first = e["try"][0]
        if first[0] not in NATIVE_KINDS:
            continue
        count += 1
        if (e["cam"], e["obs"]) in seen:
            continue
        seen.add((e["cam"], e["obs"]))
        try:
            side = mosaic_native.native_side(first[1], cache, work) if cache else None
        except Exception as err:   # a pass the pipeline cannot plan: drawn as at 1024
            print(f"export: native size of {first[1]}: {type(err).__name__}: {err}", flush=True)
            side = None
        if side is None:
            pending += 1
            continue
        drawn = min(FULL_MAX, max(1024, side)) if opt["size"] == FULL else bucket(side, opt["size"])
        passes.append({"obs": e["obs"], "cam": e["cam"], "side": side, "drawn": drawn})
    native = max([p["side"] for p in passes] or [1024])
    opt["pane"] = 2 * (max([p["drawn"] for p in passes] or [1024]) // 2)
    return {"pane": opt["pane"], "native": native, "passes": passes, "mosaic_pictures": count, "pending": pending}


def pane(opt):
    """A camera's pane in the film, px: the size asked for, or the one full_size worked out (Full, up to a size)."""
    return opt.get("pane", 1024) if big(opt) else opt["size"]


def shown_once(pics, opt, cache):
    """The plan's pictures without a movie frame that plays as the same picture as the camera's picture before it (a
    pass playing in colour shows each colour set at every frame until the next set is complete, so its other
    filters' frames between, a polarizer triple or an IR frame, are that set again; a frame not fit to show shows the
    one before it): it is not a picture of its own, and the film's timing closes over it as over a frame cut by hand
    (Sam, 2026-11-17: "We should never, ever, ever, ever, ever be repeating frames like that"). Known from the reports
    the cache keeps beside the movie pictures (obs_mosaic.movie_shown); a frame whose picture is not made yet stays,
    and render shows a picture its pane already shows by holding it, never again. A mosaic pass played tile by tile steps as movie mode does (obs_mosaic.mosaic_steps), and a mosaic movie
    passes over a frame whose tile changes nothing on screen (obs_mosaic.rolling_runs). The Movie Editor's list folds
    the same frames (Sam 12-10: stepping a mosaic movie showed one picture again and again); a kept frame names the
    frames folded into it ("same"), which the film never shows apart from it."""
    if cache is None:
        return pics
    import obs_mosaic
    m = {**MOVIE, **opt.get("movie", {})}
    size = max(SIZES) if big(opt) else min(opt["size"], max(SIZES))
    out, last, steps_of, kept = [], {}, {}, {}
    tiles = not (m.get("complete") or m.get("whole"))

    def fold(e):
        # the frame plays as its camera's picture before: named on that picture's entry
        k = kept.get(e["cam"])
        if k is not None:
            k.setdefault("same", []).append(e["id"])
            # (its target and filters too, so the editor's cut keeps the picture when a frame folded into it is of a
            # kept target and filter pair: cut, which drops this note)
            k.setdefault("_kinds", []).append((e.get("target"), e.get("filters")))
    for e in pics:
        kind, arg = e["try"][0]
        shown = None
        if kind == "mosaic" and tiles and e.get("pass"):
            # a mosaic pass played tile by tile steps as movie mode does (obs_mosaic.mosaic_steps, by the pass's plan
            # when the cache holds it): over a frame whose mosaic is the picture before's (a polarizer, a colour
            # filter before the pass's colour is whole) and one whose pointing's next frames add another filter to
            # it, so a step is a new place of the mosaic, finished; never the pass's first picture in the film
            try:
                found = obs_mosaic.unit_of(arg)
                if found and found[1] >= 0 and found[0].get("mosaic") and not found[0].get("movie") \
                        and found[0].get("kind") != "mosaic_movie":
                    u = found[0]
                    k = tuple(u["key"])
                    if k not in steps_of:
                        p = obs_mosaic._plan_if_made(u, cache)
                        steps_of[k] = set(obs_mosaic.mosaic_steps(u, p)) if p is not None else None
                    shown = (k, "mosaic")
                    # (a repeat exposure the pass leaves out, stacked into the frame before: the mosaic of its pass's
                    # newest listed frame, found[1], again; never a step)
                    own = u["frames"][found[1]][1] == arg
                    if steps_of[k] is not None and (not own or found[1] not in steps_of[k]) and last.get(e["cam"]) == shown:
                        fold(e)
                        continue
            except Exception as err:   # a pass the cache cannot answer for: the frame stays
                print(f"export: mosaic steps of {arg}: {type(err).__name__}: {err}", flush=True)
        elif kind == "rolling":
            # a mosaic movie's frame whose tile changes nothing on screen (obs_mosaic.rolling_runs: the same layout,
            # so the same picture, as the frame before)
            try:
                found = obs_mosaic.unit_of(arg)
                if found and found[1] >= 0:
                    k = ("rolling", tuple(found[0]["key"]))
                    if k not in steps_of:
                        steps_of[k] = obs_mosaic.rolling_runs(found[0], cache, m["laps"], (m.get("fade", 0), m.get("persist", 0)))
                    # (a repeat exposure the pass leaves out plays as the pass's newest listed frame, found[1]: the
                    # rolling picture the frame server draws for it, obs_mosaic.rolling_webp by unit_of)
                    run = steps_of[k].get(arg)
                    if run is None:
                        run = steps_of[k].get(found[0]["frames"][found[1]][1])
                    if run is not None:
                        shown = (k, run)
                        if last.get(e["cam"]) == shown:
                            fold(e)
                            continue
            except Exception as err:   # a pass the cache cannot answer for: the frame stays
                print(f"export: rolling runs of {arg}: {type(err).__name__}: {err}", flush=True)
        elif kind == "movie":
            try:
                shown = obs_mosaic.movie_shown(arg, size, cache, m["trail"], centre=m["center"], steady=m.get("steady", 0),
                                               exposure=m.get("exposure", 0))
            except Exception as err:   # a pass the cache cannot answer for: the frame stays
                print(f"export: shown picture of {arg}: {type(err).__name__}: {err}", flush=True)
            if shown is not None and last.get(e["cam"]) == shown:
                fold(e)
                continue
        last[e["cam"]] = shown
        kept[e["cam"]] = e
        out.append(e)
    return out


def cut(pics, opt):
    """The plan's pictures the movie editor keeps: not dropped by hand, of a kept target and filter pair. Taking a
    frame out never changes how the others are made (a mosaic still has every tile, a composite every channel); its
    picture is only not shown, and the film's timing closes over the gap. A picture with frames folded into it
    (shown_once's "same") stays when it or any of those frames is of a kept target and filter pair, since they play as
    it; dropping it by name drops them with it."""
    c = opt.get("cut") or {}
    drop, targets, filters = set(c.get("drop", ())), set(c.get("targets", ())), set(c.get("filters", ()))
    out = []
    gone = dropped(drop) if drop else (lambda _id: False)
    for e in pics:
        kinds = [(e.get("target"), e.get("filters"))] + e.pop("_kinds", [])
        if gone(e["id"]):
            continue
        if any((not targets or (t or "UNKNOWN") in targets) and (not filters or f in filters) for t, f in kinds):
            out.append(e)
    return out


def dropped(words):
    """Whether a frame is one the cut removed by hand, from the cut's words: a frame's name, or a run FIRST..LAST,
    which is every frame of that camera (the name's first letter) named from FIRST to LAST as text compares, the order
    the frames were taken in. The Movie Editor writes three or more removed frames in a row as a run: Keep only on a
    long stretch removes thousands, and their names one by one made an address no server opens (200 kept of 24,830: a
    294,000-character cut; 2026-12-08). A run whose two names are of different cameras, or the wrong way round, means
    nothing. plan-local.js reads the words the same way."""
    ids, runs = set(), {}
    for w in words:
        a, sep, b = w.partition("..")
        if not sep:
            ids.add(w)
        elif a and b and a[0] == b[0] and a <= b:
            runs.setdefault(a[0], []).append((a, b))
    first, last = {}, {}
    for cam, rs in runs.items():        # (runs that overlap, as a hand-written address may have them: joined)
        rs.sort()
        joined = []
        for a, b in rs:
            if joined and a <= joined[-1][1]:
                joined[-1] = (joined[-1][0], max(joined[-1][1], b))
            else:
                joined.append((a, b))
        first[cam], last[cam] = [a for a, _ in joined], [b for _, b in joined]

    def gone(i):
        if i in ids:
            return True
        f = first.get(i[:1])
        if not f:
            return False
        k = bisect.bisect_right(f, i) - 1
        return k >= 0 and i <= last[i[:1]][k]
    return gone


def rate_of(fps):
    """The steps a second a film's holds are counted in: a fixed rate's own (each picture one step, one frame of the
    video), else FPS."""
    return FPS if fps == "auto" else int(fps)


def timing(pics, fps):
    """Each picture's hold, start in the film and whole steps (frames, at rate_of(fps)), by the fixed or adaptive
    rule. The last picture holds for the film's own step (the fixed rate's, or the adaptive holds' median), so the
    film ends as it plays."""
    gaps = [b["t"] - a["t"] for a, b in zip(pics, pics[1:])]
    if fps == "auto":
        c = max(1e-3, float(np.median([g for g in gaps if g > 0] or [1]))) / TYPICAL
        holds = [min(HOLD_MAX, max(HOLD_MIN, g / c)) for g in gaps]
        for e, g, h in zip(pics, gaps, holds):
            if g > SKIP_NOTE and g / c > HOLD_MAX:
                e["skipped"] = g
        holds.append(float(np.median(holds)) if holds else ONLY)
    else:
        holds = [1 / fps] * len(gaps)
        holds.append(1 / fps if gaps else ONLY)
    for e, h in zip(pics, holds):
        e["hold"] = h
    frames(pics, rate_of(fps))


def frames(pics, rate=FPS):
    """Each picture's start in the film and whole steps of 1/rate s from its hold, the rounding carried forward."""
    at = carry = 0.0
    for e in pics:
        h = e["hold"]
        n = max(1, round(h * rate + carry))
        carry += h * rate - n
        e["at"], e["hold"], e["frames"] = round(at, 4), round(h, 4), n
        at += n / rate


def boomerang(pics, rate=FPS):
    """Boomerang (the export's choice, Sam 2026-11-04): the film plays forward, then back to its first picture. The
    pictures after the last one are the ones before it in reverse, each a copy marked back (the film's picture it
    mirrors is mirror(n, forward)), each held as long as it was going forward; the last forward picture holds its
    own step once, at the turn. Fewer than three pictures stay as they are."""
    if len(pics) < 3:
        return pics
    out = pics + [dict(e, back=True) for e in reversed(pics[:-1])]
    for e in out:
        e.pop("at", None)
    frames(out, rate)
    return out


def mirror(n, forward):
    """The forward picture a boomerang film's picture n shows (n itself on the way out)."""
    return n if not forward or n < forward else 2 * (forward - 1) - n


# ---------- the Movie Editor's exposure levels and framing ----------

def evener():
    """Movie mode's exposure normalization math (obs_mosaic.evened_gains: log brightnesses of pictures in order in,
    each one's gain out, flashes taken out and steps spread), which Even out uses as it is; None on a server
    without it."""
    import obs_mosaic
    return getattr(obs_mosaic, "evened_gains", None)


def brightness(im):
    """How bright a finished picture is (RGB, black where it has nothing): the natural log of the median gray (0..1,
    the picture's display values) of its lit pixels, as movie mode measures a movie frame's, or None when too few
    are lit. An exposure change of x EV (studio_look) moves it by x ln 2."""
    k = LEVELS_SIDE / max(im.size)
    if k < 1:
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.BILINEAR)
    v = np.asarray(im.convert("L"), np.float32).ravel() / 255
    v = v[v > 1 / 255]
    if v.size < 64:
        return None
    lit = v[v > LEVELS_LIT * max(float(np.percentile(v, 99.5)), 1e-6)]
    return float(np.log(np.median(lit))) if lit.size >= 64 else None


_measuring, _measured = {}, {}   # levels key -> the measuring under way ({done, total, logs}), the last few measured


def levels_key(opt):
    """What a stretch's measured brightnesses depend on: its pictures and how they are drawn, not the cut, look,
    levels or framing (one measuring serves every edit of the stretch)."""
    key = {k: opt.get(k) for k in ("from", "until", "pictures", "look", "colors", "off", "movie")}
    return hashlib.sha1(json.dumps([LEVELS_VERSION, key], sort_keys=True).encode()).hexdigest()[:16]


STAND_IN_AGAIN = 1800   # s: a stretch measured on a stand-in (a picture given up on, Pictures.timed_out) is measured again after this


def measure(opt, cache, pictures, wait=False):
    """The brightness (brightness) of the picture every frame of opt's stretch shows, both cameras, nothing cut:
    {done, total, logs: {frame id: log or None}} so far. Measured once on a thread of its own on the pictures the
    film draws (the frame server's makers and cache, at 512 px), kept in the cache. wait: until every one is."""
    key = levels_key(opt)
    path = os.path.join(cache, LEVELS_VERSION, key + ".json")
    with _lock:
        held = _measured.get(key)
        if held and held.get("again_at") and time.monotonic() >= held["again_at"]:
            _measured.pop(key)   # measured on a stand-in a while ago: measured again
        got = _measured.get(key) or _measuring.get(key)
        if got is None and os.path.exists(path):
            try:
                with open(path) as fh:
                    logs = json.load(fh)
                got = _measured[key] = {"done": len(logs), "total": len(logs), "logs": logs}
            except (OSError, ValueError):
                got = None
        if got is None:
            got = _measuring[key] = {"done": 0, "total": None, "logs": {}}
            got["thread"] = threading.Thread(target=contextvars.copy_context().run, args=(_measure, opt, key, path, pictures, got), daemon=True)
            got["thread"].start()
    if wait and got.get("thread"):
        got["thread"].join()
    return {k: (dict(v) if k == "logs" else v) for k, v in got.items() if k not in ("thread", "again_at")}


def _measure(opt, key, path, pictures, got):
    try:
        with calibration.looking(opt.get("look", "balanced")), calibration.coloring(opt.get("colors", "natural")), \
                calibration.stepping(opt.get("off", "")):
            pictures = Pictures(pictures.cache, pictures._color, pictures._processed, pictures._frame, pictures.slots)
            pictures.movie = {**MOVIE, **opt.get("movie", {})}
            pics = plan(dict(opt, cams="NW", cut={}, list=True))["pictures"]
            got["total"] = len(pics)

            def one(e):
                im, _ = pictures.picture(e, 512)
                return e["id"], brightness(im) if im is not None else None
            with ThreadPoolExecutor(3) as pool:
                for fid, lv in pool.map(lambda e: contextvars.copy_context().run(one, e), pics):
                    got["logs"][fid] = None if lv is None else round(lv, 5)
                    got["done"] += 1
        if pictures.timed_out:
            # measured on a stand-in for a picture that took too long: answered for now, never kept on disk, and
            # measured again after STAND_IN_AGAIN s (measure), when the picture is likely made
            got["stand_in"] = sorted(pictures.timed_out)
            got["again_at"] = time.monotonic() + STAND_IN_AGAIN
            print(f"export levels {key}: {len(got['stand_in'])} measured on a stand-in, not kept", flush=True)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".part", "w") as fh:
                json.dump(got["logs"], fh)
            os.replace(path + ".part", path)
    except Exception as e:
        got["error"] = f"{type(e).__name__}: {e}"
        print(f"export levels {key}: {got['error']}", flush=True)
    with _lock:
        _measuring.pop(key, None)
        if "error" not in got:
            _measured[key] = {k: v for k, v in got.items() if k != "thread"}
            while len(_measured) > 8:
                _measured.pop(next(iter(_measured)))


def stretches(pics):
    """The film's pictures (indexes) Even out evens on their own, as movie mode evens a pass (exposure_gains): one
    camera's pictures in a row of one kind (mosaic, movie pass, color, processed or raw frame), in color or gray, of
    one target. A change of any of those is the picture changing, not its exposure. In color: what the picture shows,
    a color composite or a mosaic at a finished color set; a processed, raw or movie frame that completes a set is that
    frame (a movie frame of a color pass is in color all through), so it stays in its neighbours' stretch (the set's
    frames once split every color set's last frame off on its own, and Even out left them and the run between them
    as they were, 2026-10-30)."""
    out, last = [], {}
    for i, e in enumerate(pics):
        first = e.get("first") or (e["try"][0][0] if e.get("try") else "frame")
        k = (first, first == "color" or (first == "mosaic" and bool(e.get("set"))), e.get("target"))
        run = last.get(e["cam"])
        if run is None or run[0] != k:
            run = last[e["cam"]] = (k, [])
            out.append(run[1])
        run[1].append(i)
    return out


def exposures(opt, pics, logs=None):
    """Each of the film's pictures' (pics, in order) exposure change in EV, and its two parts: the levels' line
    (straight between its points, flat before the first and after the last) and Even out's (obs_mosaic.evened_gains
    over each stretch of the pictures' brightnesses logs; a stretch shorter than a flash, or a picture with too
    little lit, keeps its own). (total, line, even)."""
    n = len(pics)
    pts = [(i, opt["levels"][e["id"]]) for i, e in enumerate(pics) if e["id"] in (opt.get("levels") or {})]
    line = np.interp(np.arange(n), [i for i, _ in pts], [v for _, v in pts]) if pts else np.zeros(n)
    even = np.zeros(n)
    fn = evener() if opt.get("even") and logs else None
    if fn:
        import obs_mosaic
        flash = getattr(obs_mosaic, "EXPOSURE_FLASH", 3)
        for run in stretches(pics):
            run = [i for i in run if logs.get(pics[i]["id"]) is not None]
            if len(run) >= flash:
                for i, g in zip(run, fn([logs[pics[i]["id"]] for i in run], opt["even"])):
                    even[i] = math.log2(g)
    total = np.clip(line + even, -2 * LEVEL_EV, 2 * LEVEL_EV)
    return [round(float(v), 4) for v in total], [round(float(v), 4) for v in line], [round(float(v), 4) for v in even]


def levels(opt, cache, pictures):
    """The Movie Editor's exposure graph (/export/levels.json): each frame's brightness in EV (log2, None when it
    has too little lit), measured so far, and for the film the edit makes (its cameras and cut) each picture's Even
    out change in EV, once every picture is measured."""
    m = measure(opt, cache, pictures)
    done = m["total"] is not None and m["done"] >= m["total"]
    out = {"done": m["done"], "total": m["total"], "even_ready": evener() is not None, "error": m.get("error"),
           "level": {k: None if v is None else round(v / math.log(2), 4) for k, v in m["logs"].items()}}
    if done and opt.get("even") and evener():
        pics = plan(dict(opt, list=True))["pictures"]
        for e in pics:
            e["first"] = e["try"][0][0]
        out["even"] = {e["id"]: v for e, v in zip(pics, exposures(opt, pics, m["logs"])[2]) if v}
    return out


def crop_at(fr, n, count):
    """The crop of the film's picture n of count (x0, y0, x1, y1, parts of the picture), or None: the film's crop, or
    with an end crop the way from the start crop to it, eased in and out over the film (movieedit.html cropAt)."""
    a, b = fr.get("crop"), fr.get("crop2")
    if not b or count < 2:
        return a
    t = n / (count - 1)
    t = t * t * (3 - 2 * t)
    return [u + (v - u) * t for u, v in zip(a, b)]


def framed(im, crop, nudge):
    """Picture im moved by nudge (x, y, parts of the picture) and cut to crop (x0, y0, x1, y1, parts of the picture;
    None the whole), drawn as big as the picture was on its longer side, black where it has nothing: the Movie Editor's
    framing (movieedit.html framedOf draws it the same way)."""
    dx, dy = nudge
    if not crop and not dx and not dy:
        return im
    x0, y0, x1, y1 = crop or (0, 0, 1, 1)
    W, H = im.size
    cw, ch = (x1 - x0) * W, (y1 - y0) * H
    k = max(W, H) / max(cw, ch)
    # a film pixel at (x, y) shows the picture's (x / k + x0 - d)
    return im.transform((max(1, round(cw * k)), max(1, round(ch * k))), Image.AFFINE,
                        (1 / k, 0, (x0 - dx) * W, 0, 1 / k, (y0 - dy) * H), Image.BICUBIC, fillcolor=(0, 0, 0))


def width(opt):
    return pane(opt) * len(opt["cams"])


def caption_h(opt):
    return 2 * round(CAPTION * pane(opt) / 1024 / 2) if opt["caption"] else 0


def height(opt):
    return pane(opt) + caption_h(opt)


# ---------- pictures ----------

def _served_map():
    """The HDR recovery map of the picture the maker just served (calibration.hdr_served), an L image, or None"""
    picture, stops = calibration.hdr_served()
    if not stops or not os.path.exists(stops):
        return None
    try:
        return Image.open(stops).convert("L")
    except Exception:
        return None


def hdr_map_like(stops, size, alpha=None):
    """A recovery map (L image) at size, 0 stops where alpha (the picture's, at size) has nothing"""
    m = stops.resize(size, Image.BILINEAR) if stops.size != size else stops
    if alpha is not None:
        zero = Image.new("L", size, calibration.HDR_ZERO)
        zero.paste(m, mask=alpha.point(lambda v: 255 if v else 0))
        m = zero
    return m


def framed_map(m, size, crop, nudge):
    """framed for a picture's recovery map (L image at the picture's size): the same move and cut, 0 stops where the
    picture has nothing"""
    dx, dy = nudge
    if not crop and not dx and not dy:
        return m
    x0, y0, x1, y1 = crop or (0, 0, 1, 1)
    W, H = size
    cw, ch = (x1 - x0) * W, (y1 - y0) * H
    k = max(W, H) / max(cw, ch)
    return m.transform((max(1, round(cw * k)), max(1, round(ch * k))), Image.AFFINE,
                       (1 / k, 0, (x0 - dx) * W, 0, 1 / k, (y0 - dy) * H), Image.BILINEAR, fillcolor=calibration.HDR_ZERO)


MOSAIC_WAIT = 900   # s: the longest a film waits for a mosaic's tiles up to its frame (Pictures.finished_mosaic)


class Pictures:
    """How the film gets each picture: the frame server's own makers (so its cache is shared), or the pipeline
    called here. Each make(...) returns WebP or PNG bytes, or None when it has no such picture."""

    def __init__(self, cache, color=None, processed=None, frame=None, slots=None):
        self.cache, self.slots, self.movie = cache, slots, dict(MOVIE)
        self._color, self._processed, self._frame = color, processed, frame
        # the frames whose first choice of picture was given up on for taking too long (a mosaic not finished in
        # MOSAIC_WAIT): another try stood in, which a later asking may not need
        self.timed_out = set()

    def finished_mosaic(self, frame_id, size, **kw):
        """obs_mosaic.mosaic_webp's mosaic at frame_id with every tile up to that frame made, as the film shows it, or
        None when its pass is no mosaic. mosaic_webp never waits: on a cold cache it answers with the tiles made so
        far (report "behind") or nothing yet, and makes the rest in the background; a film (and /export/levels.json,
        which keeps what it measured) waits for the finished one instead of taking a part-built mosaic or falling
        through to the next try. TimeoutError after MOSAIC_WAIT s."""
        import obs_mosaic
        end, wait = time.monotonic() + MOSAIC_WAIT, 0.25
        while True:
            made = obs_mosaic.mosaic_webp(frame_id, size, self.cache, self.slots, ahead=0, **kw)
            if made and made[0] and not made[1].get("behind"):
                return made
            found = obs_mosaic.unit_of(frame_id)
            if not made and not (found and found[0].get("mosaic") and found[1] >= 0):
                return None
            if time.monotonic() > end:
                raise TimeoutError(f"the mosaic at {frame_id} was not finished in {MOSAIC_WAIT} s")
            time.sleep(wait)
            wait = min(2.0, wait * 1.5)

    def make(self, kind, arg, size):
        import obs_mosaic
        if kind == "mosaic":
            made = self.finished_mosaic(arg, size)
            if made:
                return made[0], "mosaic"
            found = reel.mosaic_of(arg, wait=True)
            return (reel.shot_webp(*found, size, self.cache, True, self.slots)[0], "mosaic") if found else None
        if kind == "movie":
            made = obs_mosaic.movie_webp(arg, size, self.cache, self.movie["trail"], wait=True, ahead=0,
                                         centre=self.movie["center"], steady=self.movie.get("steady", 0),
                                         exposure=self.movie.get("exposure", 0))
            return (made[0], "movie") if made and made[0] else None
        if kind == "rolling":
            made = obs_mosaic.rolling_webp(arg, size, self.cache, self.movie["laps"], slots=self.slots, wait=True,
                                           fade=(self.movie.get("fade", 0), self.movie.get("persist", 0)))
            return (made[0], "mosaic movie") if made and made[0] else None
        if kind == "color":
            if self._color:
                return self._centred(self._color, arg, arg[-1], size), "colour"
            return self._pipeline(arg), "colour"
        if kind == "processed":
            if self._processed:
                return self._centred(self._processed, arg, arg, size), "processed"
            return self._pipeline([arg]), "processed"
        if self._frame:
            return self._frame(arg, size, self.cache), "frame"
        return reel.data_source.read_bytes(f"{reel.FOLDERS[arg[0]]}/{arg}.png"), "frame"

    def _centred(self, maker, arg, frame_id, size):
        """A picture shown on its own (a color composite or a processed frame) made by the frame server's maker, with
        Auto center as the camera windows draw it when the film's movie style has it on (obs_mosaic.centre_view, the
        server's center=1): centred on the body or turned north up, else as it is."""
        if self.movie.get("center"):
            import obs_mosaic
            try:
                view = obs_mosaic.centre_view(frame_id)
            except Exception:
                view = {}
            if obs_mosaic.view_shown(view):
                try:
                    return maker(arg, size, self.cache, centre=view)[0]
                except LookupError:   # SPICE cannot place the frame: as it is, as in the window
                    pass
        return maker(arg, size, self.cache)[0]

    @staticmethod
    def _pipeline(ids):
        """The frames ids made by the pipeline's colour path (color_image.load_aligned), as the frame server's
        composite route makes them: one id the frame alone, two a two-filter picture, three R,G,B."""
        import color_image
        imgs, valid, _, _ = color_image.load_aligned([f"{reel.FOLDERS[i[0]]}/{i}.png" for i in ids])
        chans = [img[..., 0] if img.ndim == 3 else img for img in imgs]
        if len(chans) == 2:
            chans = [chans[0], ((chans[0].astype(np.uint16) + chans[1]) // 2).astype(np.uint8), chans[1]]
        alpha = np.where(valid, 255, 0).astype(np.uint8)
        rgba = np.dstack([chans[0]] * 3 + [alpha] if len(chans) == 1 else chans + [alpha])
        out = io.BytesIO()
        Image.fromarray(rgba, "RGBA").save(out, "PNG", compress_level=1)
        return out.getvalue()

    def native(self, kind, arg, size):
        """Picture size Full: the mosaic (kind "mosaic") or mosaic movie picture ("rolling") of arg at native
        resolution, size px at most, as an RGBA image (mosaic_native.movie_picture), or None."""
        import mosaic_native
        im = mosaic_native.movie_picture(arg, self.cache, size, rolling=kind == "rolling", laps=self.movie["laps"],
                                         fade=(self.movie.get("fade", 0), self.movie.get("persist", 0)), slots=self.slots)
        return (im, "mosaic movie" if kind == "rolling" else "mosaic") if im is not None else None

    def canvas(self, kind, arg, cap):
        """Up to a size: the mosaic or mosaic movie picture of arg on the windows' canvas, at the bucket its pass has
        detail for (at most cap), WebP bytes, as the full view's route makes it (size "full", out px)."""
        import mosaic_native
        import obs_mosaic
        out = bucket(mosaic_native.native_side(arg, self.cache) or BUCKETS[0], cap)
        if kind == "mosaic":
            made = self.finished_mosaic(arg, "full", out=out)
            return (made[0], "mosaic") if made and made[0] else None
        made = obs_mosaic.rolling_webp(arg, "full", self.cache, self.movie["laps"], slots=self.slots, wait=True, out=out,
                                       fade=(self.movie.get("fade", 0), self.movie.get("persist", 0)))
        return (made[0], "mosaic movie") if made and made[0] else None

    def no_tile(self, arg):
        """Whether mosaic movie frame arg comes before its pass draws any tile (obs_mosaic.rolling_layout: a colour
        pass's first place's set not whole yet; the frame server's 404 "no tile placed yet", resolve._no_tile). Such a
        frame is no picture of a film: shown as taken it was a full-size grey tile between whole-disk mosaics (the
        2000 Jupiter ATM 2x2s' first laps and the PORTRAIT's 180 polarizer frames: 361 of a 2,093-picture film)."""
        import obs_mosaic
        try:
            found = obs_mosaic.unit_of(arg)
            if not found or found[1] < 0 or found[0].get("kind") != "mosaic_movie":
                return False
            u, n = found
            if obs_mosaic._plan_if_made(u, self.cache) is None:
                obs_mosaic.plan(u, self.cache)
            skipped = []
            made = obs_mosaic.rolling_layout(u, n, self.cache, self.movie["laps"], made_only=True, skipped=skipped,
                                             fade=(self.movie.get("fade", 0), self.movie.get("persist", 0)))
            return not made and not skipped
        except Exception as err:   # a pass the cache cannot answer for: the frame's tries as before
            print(f"export: no tile check of {arg}: {type(err).__name__}: {err}", flush=True)
            return False

    def picture(self, e, size, full=False, cap=None):
        """The picture for plan entry e as RGB over black, size px on its longest side, and what it is. full: a
        mosaic is drawn at native resolution (native); cap: up to that size, at its pass's bucket (canvas); any
        other picture made at 1024 and enlarged. A mosaic movie's frame before its pass has drawn any tile has no
        picture (None, NO_TILE): the film holds the picture before it, never the raw tile (Pictures.no_tile)."""
        for kind, arg in e["try"]:
            try:
                calibration.hdr_note_served(None, None)
                if kind == "rolling" and self.no_tile(arg):
                    return None, NO_TILE
                if (full or cap) and kind in NATIVE_KINDS:
                    made = self.native(kind, arg, size) if full else self.canvas(kind, arg, cap)
                    if made:
                        return self._on_black(made[0] if full else Image.open(io.BytesIO(made[0])), size,
                                              None if full else _served_map()), made[1]
                    continue
                calibration.hdr_note_served(None, None)
                made = self.make(kind, arg, min(size, max(SIZES)))
            except FileNotFoundError:
                continue
            except Exception as err:   # a picture the pipeline cannot make: the next try stands in
                print(f"export: {kind} {arg}: {type(err).__name__}: {err}", flush=True)
                failures.record("export", err, [str(e.get("id", ""))], f"the next try stands in for the {kind} picture")
                if isinstance(err, TimeoutError):
                    self.timed_out.add(e["id"])
                continue
            if not made or not made[0]:
                continue
            return self._on_black(Image.open(io.BytesIO(made[0])), size, _served_map()), made[1]
        return None, ""

    def _on_black(self, im, size, stops=None):
        """im (any mode) size px on its longest side, as RGB over black (or the film's Background, bg). stops: its HDR
        recovery map (an L image), sized with it into the picture's info["hdr"] (an HDR film's)."""
        im = im.convert("RGBA")
        if max(im.size) != size:
            s = size / max(im.size)
            im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        black = Image.new("RGB", im.size, background(self.movie))
        black.paste(im, mask=im.getchannel("A"))
        if stops is not None:
            black.info["hdr"] = hdr_map_like(stops, black.size, im.getchannel("A"))
        return black


# ---------- drawing and encoding ----------

def _font(px):
    for path in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, px)
    try:
        return ImageFont.load_default(px)
    except TypeError:
        return ImageFont.load_default()


def label(e, what):
    """The caption under a pane: when, what, which camera and filters, and how the picture was made."""
    kind = KIND.get(e.get("set"), "color") if what == "colour" else what if what in ("mosaic", "movie", "mosaic movie") else ""
    target = (e["target"] or "Unknown").replace("_", " ").title()
    return " · ".join(x for x in (f"{utc(e['t'])} UTC", target, f"{'NAC' if e['cam'] == 'N' else 'WAC'} {e['filters']}", kind) if x)


def background(movie):
    """The film's Background (options' bg) as an RGB tuple: black unless asked."""
    bg = (movie or {}).get("bg", "000000")
    return tuple(int(bg[i:i + 2], 16) for i in (0, 2, 4))


# ---------- the film's frames, each once, with its own duration ----------
# ffmpeg is handed the frames as a Matroska stream of raw pictures (V_UNCOMPRESSED), each a block with its time and
# duration, so a picture held for a second is one frame a second long, not 30 copies of it (a raw pipe has no times:
# every step of a hold had to be written again). Times in milliseconds, which the MP4's own timescale (the film's
# rate) rounds back to whole steps exactly.
MKV_TAG = {"rgb24": b"RGB\x18", "rgb48le": b"RGB\x30"}   # the raw pixel formats' FourCCs (libavformat's raw tags)
_UNKNOWN = b"\x01\xff\xff\xff\xff\xff\xff\xff"   # a Segment or Cluster of unknown size (written as it goes)


def _vint(n):
    for k in range(1, 8):
        if n < (1 << (7 * k)) - 1:
            return ((1 << (7 * k)) | n).to_bytes(k, "big")
    return b"\x01" + n.to_bytes(7, "big")


def _el(eid, data):
    return eid + _vint(len(data)) + data


def _uint(eid, v):
    return _el(eid, int(v).to_bytes(max(1, (int(v).bit_length() + 7) // 8), "big"))


def mkv_header(w, h, pix_fmt):
    """The start of a Matroska stream of one track of raw w x h pictures (pix_fmt rgb24 or rgb48le), ms times."""
    ebml = _el(b"\x1a\x45\xdf\xa3", _uint(b"\x42\x86", 1) + _uint(b"\x42\xf7", 1) + _uint(b"\x42\xf2", 4)
               + _uint(b"\x42\xf3", 8) + _el(b"\x42\x82", b"matroska") + _uint(b"\x42\x87", 4) + _uint(b"\x42\x85", 2))
    info = _el(b"\x15\x49\xa9\x66", _uint(b"\x2a\xd7\xb1", 1_000_000))
    video = _el(b"\xe0", _uint(b"\xb0", w) + _uint(b"\xba", h) + _el(b"\x2e\xb5\x24", MKV_TAG[pix_fmt]))
    track = _el(b"\xae", _uint(b"\xd7", 1) + _uint(b"\x73\xc5", 1) + _uint(b"\x83", 1)
                + _el(b"\x86", b"V_UNCOMPRESSED") + video)
    return ebml + b"\x18\x53\x80\x67" + _UNKNOWN + info + _el(b"\x16\x54\xae\x6b", track)


def mkv_frame(ms, dur_ms, data):
    """One picture shown from ms for dur_ms: a Cluster at its time holding a BlockGroup with its duration."""
    block = _el(b"\xa1", b"\x81\x00\x00\x00" + data)
    return b"\x1f\x43\xb6\x75" + _UNKNOWN + _uint(b"\xe7", ms) + _el(b"\xa0", block + _uint(b"\x9b", dur_ms))


class Film:
    """Draws the panes and caption and hands ffmpeg each different picture once, with how long it stays (module
    notes: the film never repeats a frame)."""

    def __init__(self, opt, path, rate=None):
        self.opt, self.size = opt, pane(opt)
        self.rate = rate or rate_of(opt.get("fps", "auto"))
        self.at = 0            # steps of the film written or held so far
        self.shown = None      # the frame on screen, not written yet: [data, start step, steps]
        self.changed = True    # the canvas changed since that frame
        self.written = 0       # frames handed to ffmpeg
        self.w, self.h, self.ch = width(opt), height(opt), caption_h(opt)
        self.canvas = Image.new("RGB", (self.w, self.h))
        self.font = _font(max(10, round(self.ch * 0.36))) if self.ch else None
        self.small = _font(max(9, round(self.ch * 0.3))) if self.ch else None
        self.captions = {c: "" for c in opt["cams"]}
        # an HDR film (hdr=1): HEVC Main10, PQ, Rec.2020 (HDR10), from each picture and its recovery map
        # (hdr_still.pq_rgb: the HDR stills' curve); the caption stays at SDR white
        self.hdr = bool(opt.get("hdr"))
        self.stops = Image.new("L", (self.w, self.h), calibration.HDR_ZERO) if self.hdr else None
        self.frame = None
        # each frame once, at its own time (-fps_mode vfr), on the MP4 timescale of the film's rate; no B-frames, so
        # every frame's duration in the MP4 is its own (with them the last picture's hold was cut to one step)
        # (-enc_time_base: the encoder counts in the film's steps; left to itself ffmpeg guesses a frame rate from the
        # first frames' times and snaps every frame to it, and an adaptive film's holds came out wrong)
        timed = ["-f", "matroska", "-i", "-", "-fps_mode", "vfr", "-enc_time_base", f"1:{self.rate}",
                 "-video_track_timescale", str(self.rate)]
        if self.hdr:
            import hdr_still
            self.proc = subprocess.Popen(
                [FFMPEG, "-y", "-loglevel", "error", *timed, "-vf", "scale=out_color_matrix=bt2020:out_range=tv,format=yuv420p10le",
                 "-c:v", "libx265", "-preset", "fast", "-crf", "18", "-x265-params", hdr_still.x265_params() + ":bframes=0",
                 "-tag:v", "hvc1", *hdr_still.HDR_TAGS, "-movflags", "+faststart", path],
                stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        else:
            self.proc = subprocess.Popen(
                [FFMPEG, "-y", "-loglevel", "error", *timed, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                 "-bf", "0", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE)
        self.proc.stdin.write(mkv_header(self.w, self.h, "rgb48le" if self.hdr else "rgb24"))

    def put(self, e, im, what):
        """Picture im of entry e goes up in its camera's pane (which keeps it until the next)."""
        x0 = self.opt["cams"].index(e["cam"]) * self.size
        pane = Image.new("RGB", (self.size, self.size), background(self.opt["movie"]))
        if im is not None:
            pane.paste(im, ((self.size - im.width) // 2, (self.size - im.height) // 2))
        self.canvas.paste(pane, (x0, 0))
        if self.hdr:
            stops = Image.new("L", (self.size, self.size), calibration.HDR_ZERO)
            m = im.info.get("hdr") if im is not None else None
            if m is not None:
                stops.paste(m if m.size == im.size else m.resize(im.size, Image.BILINEAR),
                            ((self.size - im.width) // 2, (self.size - im.height) // 2))
            self.stops.paste(stops, (x0, 0))
            self.frame = None
        self.changed = True
        self.captions[e["cam"]] = label(e, what)
        if self.ch:
            d = ImageDraw.Draw(self.canvas)
            d.rectangle((x0, self.size, x0 + self.size - 1, self.h), fill=(8, 10, 14))
            d.text((x0 + self.ch * 0.35, self.size + self.ch / 2), self.captions[e["cam"]], font=self.font,
                   fill=(222, 228, 236), anchor="lm")
            if e.get("skipped"):
                d.text((x0 + self.size - self.ch * 0.35, self.size + self.ch / 2), f"skipped {dur(e['skipped'])}",
                       font=self.small, fill=(138, 182, 255), anchor="rm")

    def hold(self, frames):
        """The picture on screen stays frames more steps: the frame before it lasts longer when nothing changed (a
        frame held behind a mosaic, a picture the same as the one before), else it is a new frame."""
        if self.shown is not None and not self.changed:
            self.shown[2] += frames
            self.at += frames
            return
        if self.hdr:
            if self.frame is None:
                import hdr_still
                linear = calibration.recover(np.asarray(self.canvas), np.asarray(self.stops))
                self.frame = (np.clip(hdr_still.pq_rgb(linear), 0, 1) * 65535 + 0.5).astype("<u2").tobytes()
            data = self.frame
        else:
            data = self.canvas.tobytes()
        self.changed = False
        if self.shown is not None and self.shown[0] == data:
            self.shown[2] += frames
        else:
            self._write()
            self.shown = [data, self.at, frames]
        self.at += frames

    def _write(self):
        if self.shown is None:
            return
        data, start, steps = self.shown
        ms, end = round(start * 1000 / self.rate), round((start + steps) * 1000 / self.rate)
        self.proc.stdin.write(mkv_frame(ms, end - ms, data))
        self.written += 1
        self.shown = None

    def close(self):
        try:
            self._write()
        finally:
            self.proc.stdin.close()
        if self.proc.wait():
            raise RuntimeError(f"ffmpeg failed ({self.proc.returncode})")


def dur(s):
    return f"{s / 86400:.0f} d" if s >= 2 * 86400 else f"{s / 3600:.0f} h" if s >= 3600 else f"{s / 60:.0f} min"


def render(opt, p, pictures, path, progress=lambda done, total: None, workers=3):
    """Makes the film of plan p at path: pictures made a few ahead on worker threads, drawn and encoded in order."""
    film = Film(opt, path, p.get("rate"))
    pictures.movie = {**MOVIE, **opt.get("movie", {})}   # movie passes as the windows showed them
    full = opt["size"] == FULL
    if full:
        workers = min(workers, FULL_WORKERS)
    pics, ahead = p["pictures"], max(2, workers * (2 if full else 3))
    look = studio_look.parse(opt.get("edit", ""))
    # the Movie Editor's exposure levels (Even out measures the stretch's pictures first) and framing
    logs = measure(opt, pictures.cache, pictures, wait=True)["logs"] if opt.get("even") and evener() else None
    # a Boomerang film's way back shows its forward pictures again, each with its forward exposure and crop
    fwd = p.get("boomerang") or 0
    evs = exposures(opt, pics[:fwd] if fwd else pics, logs)[0]
    evs = [evs[mirror(n, fwd)] for n in range(len(pics))]
    fr = opt.get("frame") or FRAME
    # a frame edited on its own: the movie's look with its own keys over it
    own = {k: studio_look.parse(f"{opt.get('edit', '')},{r}") for k, r in (opt.get("fedit") or {}).items()}
    kinds, building, shown = Counter(), {}, {}
    # color smoothing (colour_smooth, as the page's windows and its own film do it): each picture's palette measured
    # as it comes in, each color picture moved toward the palette of the film's pictures round it of its camera and
    # target, colour_smooth's SPAN either side (fetched ahead of it)
    cs = pictures.movie.get("colour", 0) / 100
    span = colour_smooth.SPAN
    past, measured = deque(maxlen=4 * span), {}

    def palette_of(i, got):
        if i not in measured:
            im = got[0]
            st = colour_smooth.palette(np.asarray(im.convert("RGBA"))) if im is not None else None
            measured[i] = (f"{pics[i]['cam']}|{pics[i].get('target') or ''}", st)
        return measured[i]
    try:
        with ThreadPoolExecutor(workers) as pool:
            todo = deque()
            nxt = 0
            for n, e in enumerate(pics):
                while nxt < len(pics) and nxt < n + ahead:
                    # in the film's look (the pool's threads don't share the caller's)
                    todo.append(pool.submit(contextvars.copy_context().run, pictures.picture, pics[nxt], film.size, full,
                                            opt["size"] if big(opt) and not full else None))
                    nxt += 1
                im, what = todo.popleft().result()
                # the picture as made (before color smoothing, the editor's look, level and framing, which move a
                # picture shown again a little): what says whether it is the picture its pane already shows
                key = (im.size, hashlib.blake2b(im.tobytes(), digest_size=16).digest()) if im is not None else "blank"
                stops = im.info.get("hdr") if im is not None and opt.get("hdr") else None
                if cs and im is not None:
                    group, st = palette_of(n, (im, what))
                    later = [palette_of(n + 1 + q, todo[q].result()) for q in range(min(span, len(todo)))]
                    run = [x for x in [*past, (group, st), *later] if x[0] == group]
                    i = len([x for x in past if x[0] == group])
                    want = colour_smooth.wanted([x[1] for x in run], i, span)
                    if st is not None and want is not None:
                        a = np.asarray(im.convert("RGBA"))
                        b = colour_smooth.smoothed(a, st, want, cs)
                        if b is not a:
                            im = Image.fromarray(b, "RGBA").convert(im.mode) if im.mode != "RGBA" else Image.fromarray(b, "RGBA")
                    past.append((group, st))
                    measured.pop(n, None)
                kinds[what or "none"] += 1
                if im is not None:
                    at = crop_at(fr, mirror(n, fwd), fwd or len(pics)), fr["nudge"].get(e["id"], (0, 0))
                    if stops is not None:
                        stops = framed_map(stops, im.size, *at)
                    im = framed(im, *at)
                its = own[e["id"]] if e["id"] in own else look
                if im is not None and (its or evs[n]):
                    # the movie editor's look (or the frame's own), as Cassini Studio draws it, at this picture's
                    # exposure level
                    im = studio_look.apply(im, its, evs[n])
                if im is not None and stops is not None:
                    im.info["hdr"] = stops
                # a mosaic movie's frame before its pass has drawn a tile: the picture up stays longer (as a frame
                # whose tile changes nothing, rolling_runs), never the raw tile in its place
                if what == NO_TILE:
                    film.hold(e["frames"])
                    progress(n + 1, len(pics))
                    continue
                # a mosaic stays up while its observation goes on: the pass's other frames (another filter, a frame
                # that is not a tile) would otherwise flash in and out between its tiles
                if what in ("mosaic", "mosaic movie"):
                    building[e["cam"]] = e["obs"]
                elif building.get(e["cam"]) == e["obs"] and e["obs"]:
                    kinds["held behind mosaic"] += 1
                    film.hold(e["frames"])
                    progress(n + 1, len(pics))
                    continue
                else:
                    building.pop(e["cam"], None)
                # a picture the same as the one its pane shows (a movie pass playing in colour shows each colour set at
                # every frame until the next set is complete; a frame not fit to show shows the one before it) is not
                # shown again: the one up stays longer, so the film never shows a picture twice in a row
                if shown.get(e["cam"]) == key:
                    kinds["same picture as before"] += 1
                    film.hold(e["frames"])
                    progress(n + 1, len(pics))
                    continue
                shown[e["cam"]] = key
                film.put(e, im, what)
                film.hold(e["frames"])
                progress(n + 1, len(pics))
    finally:
        film.close()
    return dict(kinds)


def _hevc(video):
    """Whether a film's video is HEVC (an HDR film's)"""
    try:
        got = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=codec_name", "-of", "csv=p=0", video], capture_output=True, text=True, timeout=30)
        return got.stdout.strip() == "hevc"
    except Exception:
        return False


def mux(video, wav, out):
    """The film with the soundtrack added as AAC (cut to the film's length)."""
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-tag:v", "hvc1" if _hevc(video) else "avc1",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)


# ---------- jobs: one film made at a time, the rest wait their turn ----------

_jobs = {}
_lock = threading.Lock()
_queue = queue.Queue()
_worker = None
SOUND_WAIT = 90   # seconds a finished video waits for its soundtrack before it is kept silent
SOUND_MOST = 30 * 60   # seconds of film the page makes a soundtrack for (export.html SOUND_MOST): a longer one is silent, not waited for


def folder(cache, jid, full=None):
    """Where job jid's film is kept: beside the frame server's cache, or (full: a Picture size Full film, hundreds
    of MB) in the native mosaics' cache, which keeps its size in check (mosaic_native.trim). full None: wherever it
    is (the Full one when neither is there yet)."""
    import mosaic_native
    big = os.path.join(mosaic_native.cache_dir(cache), VERSION, jid)
    if full is None:
        return os.path.join(cache, VERSION, jid) if os.path.isdir(os.path.join(cache, VERSION, jid)) else big
    return big if full else os.path.join(cache, VERSION, jid)


def name(opt, p):
    """The file name a download gets: cassini-2006-09-15-1432-saturn.mp4."""
    main = Counter(e["target"] for e in p["pictures"] if e["target"]).most_common(1)
    full = f"-full{pane(opt)}" if opt["size"] == FULL else f"-{pane(opt)}" if big(opt) else ""
    return f"cassini-{utc(opt['from'], False)}-{(main[0][0] if main else 'mission').lower().replace('_', '-')}{full}.mp4"


def _save(job):
    os.makedirs(job["dir"], exist_ok=True)
    keep = {k: v for k, v in job.items() if k not in ("plan", "dir")}
    tmp = os.path.join(job["dir"], f"job.json.{threading.get_ident()}.part")
    with open(tmp, "w") as fh:
        json.dump(keep, fh)
    os.replace(tmp, os.path.join(job["dir"], "job.json"))


def status(cache, jid):
    """What the job is doing: {state queued|making|encoding|sound|done|failed, done, total, eta, ...}, or None."""
    with _lock:
        job = _jobs.get(jid)
        if job:
            return {k: v for k, v in job.items() if k not in ("plan", "dir")}
    d = folder(cache, jid)
    try:
        with open(os.path.join(d, "job.json")) as fh:
            job = json.load(fh)
    except (OSError, ValueError):
        return None
    # a Full film the native mosaics' cache let go of (mosaic_native.trim) is made again when asked for
    return None if job.get("state") == "done" and not os.path.exists(os.path.join(d, "film.mp4")) else job


def submit(opt, cache, pictures):
    """Starts the film (or finds it made or on its way) and says where it stands."""
    global _worker
    jid = job_id(opt)
    found = status(cache, jid)
    if found and found.get("state") != "failed":
        return found
    p = plan(opt, cache, work=True)
    if not p["count"]:
        raise LookupError("no pictures in that stretch")
    job = {"id": jid, "state": "queued", "done": 0, "total": p["count"], "seconds": p["seconds"], "options": opt,
           "name": name(opt, p), "width": p["width"], "height": p["height"], "created": time.time(),
           "plan": p, "dir": folder(cache, jid, opt["size"] == FULL)}
    with _lock:
        _jobs[jid] = job
        _save(job)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, args=(pictures,), daemon=True)
            _worker.start()
    _queue.put(jid)
    return status(cache, jid)


def sound(cache, jid, wav):
    """The page's soundtrack for the job (WAV bytes). Added once the video is made, or now if it already is."""
    d = folder(cache, jid)
    if not os.path.isdir(d):
        raise LookupError("no such export")
    tmp = os.path.join(d, "sound.wav.part")
    with open(tmp, "wb") as fh:
        fh.write(wav)
    os.replace(tmp, os.path.join(d, "sound.wav"))
    job = status(cache, jid)
    if job and job.get("state") == "done" and not job.get("audio") and os.path.exists(os.path.join(d, "video.mp4")):
        threading.Thread(target=_add_sound, args=(cache, jid), daemon=True).start()


def _add_sound(cache, jid):
    d = folder(cache, jid)
    try:
        mux(os.path.join(d, "video.mp4"), os.path.join(d, "sound.wav"), os.path.join(d, "film.part.mp4"))
        os.replace(os.path.join(d, "film.part.mp4"), os.path.join(d, "film.mp4"))
        job = status(cache, jid)
        job.update(audio=True, dir=d)
        with _lock:
            if jid in _jobs:
                _jobs[jid]["audio"] = True
        _save(job)
    except Exception as e:
        print(f"export {jid}: adding sound failed: {e}", flush=True)


def _work(pictures):
    while True:
        jid = _queue.get()
        with _lock:
            job = _jobs.get(jid)
        if not job or job["state"] != "queued":
            continue
        d, opt, started = job["dir"], job["options"], time.time()

        def progress(done, total):
            rate = done / max(time.time() - started, 1e-6)
            with _lock:
                job.update(state="making", done=done, eta=round((total - done) / rate) if rate else None)
                if done % 25 == 0 or done == total:
                    _save(job)

        try:
            job["state"] = "making"
            video = os.path.join(d, "video.mp4")
            with calibration.looking(opt.get("look", "balanced")), calibration.coloring(opt.get("colors", "natural")), \
                    calibration.stepping(opt.get("off", "")):
                job["made_as"] = render(opt, job["plan"], pictures, video + ".part.mp4", progress)
            os.replace(video + ".part.mp4", video)
            wav = os.path.join(d, "sound.wav")
            if opt["sound"] and job["plan"]["seconds"] <= SOUND_MOST:
                with _lock:
                    job.update(state="sound", eta=None)
                waited = time.time()
                while not os.path.exists(wav) and time.time() - waited < SOUND_WAIT:
                    time.sleep(0.5)
            if opt["sound"] and os.path.exists(wav):
                mux(video, wav, os.path.join(d, "film.part.mp4"))
                os.replace(os.path.join(d, "film.part.mp4"), os.path.join(d, "film.mp4"))
                job["audio"] = True
            else:
                shutil.copyfile(video, os.path.join(d, "film.part.mp4"))
                os.replace(os.path.join(d, "film.part.mp4"), os.path.join(d, "film.mp4"))
                job["audio"] = False
            with _lock:
                job.update(state="done", done=job["total"], eta=0, took=round(time.time() - started, 1),
                           bytes=os.path.getsize(os.path.join(d, "film.mp4")))
                _save(job)
            print(f"export {jid}: {job['total']} pictures, {job['seconds']} s film, {job['took']} s, {job['made_as']}", flush=True)
            if opt["size"] == FULL:
                import mosaic_native
                mosaic_native.trim(os.path.dirname(os.path.dirname(d)))
        except Exception as e:
            with _lock:
                job.update(state="failed", error=f"{type(e).__name__}: {e}")
                _save(job)
            print(f"export {jid} failed: {type(e).__name__}: {e}", flush=True)


def film_path(cache, jid):
    path = os.path.join(folder(cache, jid), "film.mp4")
    return path if os.path.exists(path) else None


def public_plan(p):
    """The plan as the page gets it: what shows when, and the best picture each may be (mosaic, color or
    processed); tries: every picture to make, best first, as [kind, address], which the page follows when it makes
    the film itself (export.html: a film made on this computer)."""
    keep = ("id", "cam", "t", "target", "filters", "obs", "nm", "set", "set_nm", "at", "hold", "frames", "skipped", "pass", "back",
            "same")
    pics = [dict({k: e[k] for k in keep if k in e}, first=e["try"][0][0], src=source(*e["try"][0]),
                 tries=[[k, source(k, a)] for k, a in e["try"]]) for e in p["pictures"]]
    return dict(p, pictures=pics)


def source(kind, arg):
    """The frame server's address of a plan entry's best picture (its first try), without size or look: what the
    movie editor shows and downloads for that frame."""
    if kind == "movie":
        return f"/frames/movie/{arg}.webp"
    if kind == "rolling":
        return f"/frames/movie/{arg}.webp?mode=rolling"
    if kind == "mosaic":
        return f"/frames/mosaic/{arg}.webp"
    if kind == "color":
        return f"/frames/color.webp?ids={','.join(arg)}"
    if kind == "processed":
        return f"/frames/processed/{arg}.webp"
    return f"/frames/{arg}.webp"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("start", help="UTC, e.g. 2006-09-15T14:32")
    ap.add_argument("end")
    ap.add_argument("--cams", default="NW")
    ap.add_argument("--fps", default="auto")
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--no-caption", action="store_true")
    ap.add_argument("--cache", default=os.path.join(os.getcwd(), "frame_cache"))
    ap.add_argument("--plan", action="store_true", help="only print the plan")
    ap.add_argument("--out", default="export.mp4")
    ap.add_argument("--hdr", action="store_true", help="an HDR film (HDR10), the pictures made by the frame server's makers")
    a = ap.parse_args()
    opt = options({"from": [a.start], "until": [a.end], "cams": [a.cams], "fps": [a.fps], "size": [str(a.size)],
                   "caption": ["0" if a.no_caption else "1"], "sound": ["0"], "hdr": ["1" if a.hdr else "0"]})
    p = plan(opt)
    print(f"{p['count']} pictures, {p['seconds']} s of film, {p['width']}x{p['height']}", flush=True)
    if a.plan:
        for e in p["pictures"]:
            print(f"{e['at']:8.3f} {e['frames']:3d}f {utc(e['t'])} {e['cam']} {e['id']} {e['target']} {e['filters']} {e['try'][0][0]}")
        return
    reel.data_source.KEEP_SPICE_CACHE = True
    started = time.time()
    if a.hdr:
        # the frame server's makers keep each picture's recovery map (as the server's own films are made)
        import frame_server
        pictures = Pictures(a.cache, color=frame_server.color_webp, processed=frame_server.processed_webp,
                            frame=frame_server.webp, slots=frame_server._color_slots)
    else:
        pictures = Pictures(a.cache)
    made = render(opt, p, pictures, a.out,
                  lambda d, t: print(f"{d}/{t} pictures, {time.time() - started:.0f} s", flush=True) if d % 50 == 0 or d == t else None)
    print(f"{a.out}: {made}, {time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
