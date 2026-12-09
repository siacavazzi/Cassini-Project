# Cassini OS

The mission replay dressed as a small desktop OS: a menu bar, windows you can move, minimize into the
menu-bar tray or zoom, and a Camera window that shows the real frame Cassini took at each moment.

| Page | What it is |
| --- | --- |
| `index.html` | Smoked Mac OS X style panels, the camera feed as the main window, the interface fades when the pointer rests (the camera picture stays), window layout remembered per browser. Narrow-angle and wide-angle frames each have their own camera window; frames that make a filter set are shown as a colour composite with their channels underneath. |
| `replay/` | Link to the plain replay viewer (`web/replay`), so one server shows both. |

## Time warp

Beside the play button, a row of arrows is a ladder of fixed speeds: real time, 10×, 1 min/s, 10 min/s, 1 h/s,
6 h/s, 1 day/s, 1 week/s and 1 month/s, filled up to the one the clock runs at. Period (`.`) warps a step faster,
comma (`,`) a step slower, and a click on an arrow jumps to it. A speed between two steps (a `?speed=` link, a
moment's own speed) fills up to the step below and the read-out shows the speed itself. Arrows past the speed where
pictures stop loading are dimmer. In movie mode the same arrows step pictures a second (1 to 30). The keys do nothing
while typing in a text field, with a modifier held (⌘, still opens Settings), in a cutscene or in ambient mode.
Settings > Playback > Speed control switches to the speed slider, or shows both.

## Movie mode

The film button next to the moment arrows (or `M`, or Go > Movie mode) plays the camera frames one after another,
in time order, at 2 to 24 frames per second, starting from the frame the camera last took. Every frame plays,
whatever the target, camera or filter. The mission clock jumps from frame to frame, so the stretches without
pictures drop out (a "skipped" tag says how long) and the 3D view moves with the film. Space pauses, the arrow keys
step, scrubbing the timeline carries the film on from the new time, and Escape (or the window's close button or the
main play button) leaves. Frames are fetched ahead of the play head; a frame that has not arrived holds the film
rather than being skipped.

## Ambient mode

The non-interactive Cassini OS, for a screen nobody touches: a wallpaper, a screen saver, a TV, a 24/7 stream
(`src/ambient.html`). `?ambient=1` opens in it, Go > Ambient Mode (A) starts it, Escape or the Leave button that shows
when the pointer moves ends it. No menus, windows or dock: the 3D view fills the screen, centered on Cassini, and
slowly turns to look past it at the most interesting thing around it. One rule picks it: each body scores by how big
it looks from Cassini, plus a bonus when Cassini photographs it next (more the sooner; the look-ahead grows with the
speed) and a smaller one when it was just photographed. So a Saturn filling the sky wins, and a picture of Enceladus
coming up turns the view to Enceladus as Cassini closes in. A new subject has to win for a few seconds and each one
holds at least half a minute. Framing keeps Cassini and its subject both in the picture: the camera stands off the line
from Cassini to the subject by the subject's apparent radius plus a spacing (Spacing, 22° by default, kept inside the
screen), and looks halfway between the spacecraft and the subject's near edge. A small moon is seen past Cassini; a big
planet close by is seen from beside the spacecraft, or from between the two looking back at Cassini with the limb
alongside. The camera circles slowly around that line (Camera drift). Framing > Past Cassini keeps the earlier view
over the spacecraft's shoulder. The narrow-angle and wide-angle pictures stay on as two
frameless panels in the bottom corners. They are the camera windows themselves, restyled, so every picture comes
through the same pipeline as in Cassini OS, with every processing switch; through a quiet stretch each panel keeps its
last picture, and the caption counts down to the next one.

Modes (Settings > Ambient, or `?ambient=<mode>`): `live`, real time ten years behind today (the clock is today's date
and time minus ten years, checked every few seconds, so a stream started now reaches the Grand Finale on its 10th
anniversary, 15 Sep 2027); `60`, `600` and `3600`, a minute, ten minutes or an hour a second; `pictures`, every
picture (movie mode, a few seconds each, the quiet hours skipped); `highlights`, the highlight reel over and over.
Pictures are large when they are rare and smaller when they come fast (Picture size, live and fast; the speeds between
are in between). While it runs the page never pauses in the background, sound starts without a click where the browser
allows it (a kiosk or stream browser started with `--autoplay-policy=no-user-gesture-required`), the 3D view is drawn
at most 30 times a second (Frame rate), and the caption and panels move a few pixels every minute against screen
burn-in. The camera cones stay on (orbits and the trail go), fainter, fading in and out and turning smoothly from one
pointing to the next; the sound turns calm (softer, slower chimes with more echo, a quiet bed under them, no flyby
pulse), each with its own switch in Settings > Ambient. A thin timeline along the top shows the imaging sessions of
the last stretch and the coming one as short dashes (a day at live, about four minutes of playback at the faster
speeds), with the next three bodies to be photographed named and how long until then. Cutscenes still play when the clock crosses them; after one, or at the end of the reel or the mission, it
carries on by itself.

## Editing a stretch

Drag across the timeline's lanes to highlight a stretch (a click still moves the clock there, and dragging the row
of dates still pans), or press `I` and `O` at its ends; drag a highlighted edge to move it. A row comes up in the
Cassini Replay window, right above the timeline, with the stretch's times and frames and one button, **Edit** (or
Enter; × or Escape clears the highlight). Edit lets the highlight go and opens the stretch in the Movie Editor, first
as a small window that shows it loading: its frames listed, then every picture the editor and the camera windows will
show made ahead on the frame server (`POST /prebuild`, made by the pre-build tool's own makers in
`web/frames/prebuild.py`: processed and centered single frames, color composites, mosaic and movie passes, at the
windows' sizes and in the page's look and movie style), with how far it is and how long is left, and a line along the
foot of the timeline. A stretch whose pictures are all made already is ready in a moment (the server answers once it is
made when that takes under a third of a second, `prebuild.SEGMENT_ANSWER`). When it is done the window grows into the
whole editor; **Open now** grows it at once, the making carrying on in the editor's footer (Stop there; what is made
stays made). Playing (with its frame rate, `movie.fps`), the look and **Save movie…** are the editor's. When movie
mode spends most of its time waiting, a quiet note suggests opening a stretch this way, with a button that highlights
the next 300 frames. Settings > Playback: `segment.maxFrames` (Make ahead up to), `segment.hint`, and
`movie.completeFrames` (Complete color pictures only, on: a color set is one step, its finished color picture) and `playback.completeMosaics` (Complete mosaics only, off: a mosaic pass shows once finished, at its last frame, in every playback). `movies.mosaicFrames` (Settings > Movie > Mosaic movie frames: Rolling, the default, puts each new tile of a mosaic movie in as it is taken; Whole mosaics shows a new picture only when a lap is finished, every place taken again, so each step is a whole new mosaic; the server lists the frames that finish a lap in its note on the observation, `lap_ends`, and a film export carries `whole=1`). Repeat exposures that the pipeline stacks into one picture are one step, at the first of the run, and the status line shows the pictures a second movie mode really shows when that is below the frame rate set. One stretch is made at a time, at full speed: it gives way only to the
server's own picture requests (the camera windows' pictures go first), never to other jobs on the machine. It also
carries on with the tab in the background or another window in front (the rest of the page pauses, Settings >
Playback > Pause in the background): the tab title shows how far it is.

In the editor, **Look** sits at the top of the side panel with **Apply to: Whole movie | This frame**: Whole movie
(the default) changes every frame, This frame only the frame in front (or the picked frames, when it reads "3
picked"), and a tag on the picture says which ("Editing the whole movie", "Editing this frame only"). Its sliders and
More in Studio… follow it. Frames left out of the movie (removed by hand, or a camera, target or filter left out)
leave the strip; Show left-out frames (in the side panel, and Settings > Movie, `movieEdit.showOut`, off by default)
brings them back dimmed, so they can be put back.

## Moments

The Moments window (`src/moments.html`) lists the mission's moments by type: milestones, special moments (hand-picked),
closest views, finds (from the poster threads and the whole-mission geometry sweep), transits (moon transits, mutual
events, eclipses), plumes (passes where Enceladus' south polar plumes show clearly, `web/replay/plume_moments.py`) and
flybys. A bar over the list sorts them by date, type, body, length or photo score (click the
active sort again to turn it around; each sort heads its groups), shows or hides each type, keeps only the entries
that last at least as long as the At least slider, and searches titles, bodies and descriptions. A moment's type is
the `type` column of `web/replay/moments.csv` (special, find, transit or closest) or `web/replay/plume_moments.csv`
(plume); milestones and flybys go by their kind.

Potential moments, found by searches but not picked, stay out of sight until asked for: **Potential movies** shows
every sequence in the movie catalog (10 or more steps of one camera, view and target, and the sky stares; clicking one
plays it in movie mode, its camera's pictures only), and **Potential finds and transits too** adds the strong transit
scan results and the sweep's other candidates. They come from `web/replay/candidates.csv`, written by
`web/replay/make_candidates.py` from the three searches' outputs, which `build_data.py` turns into `data/candidates.json`;
the page loads it only when one of the two is switched on. The sort, the types and the slider are remembered in the
browser; the potential switches start off on every visit. Previous and next moment step through the shown entries in
time order, whatever the sort. In a short window (the body view's) the type rows fold behind a Filters button.

## Cache slices (one year at a time)

To try a change to the pictures on one year before rebuilding the whole mission, pre-build only that year into a
cache of its own: `python web/frames/prebuild.py processed --years 2004 --cache <slice cache> ...` (each phase the
same way; `--years 2004-2005` or `2004,2008`, or `--from 2004-06-01 --until 2004-07-15`; `prebuild.py count --years
2004` says how many items that is). A phase that finishes records the stretch it built, and the picture versions it
built them with, in `<cache>/slices.json` (`web/frames/slices.py`). A frame server on that cache answers
`/frames/slices.json` with the stretches every recorded phase covers under its own versions, and the page keeps its
timeline, Moments and Highlights to them, opens at their first moment when a link or the start time is outside them,
and says "2004 only" under the Moments. A cache with no record (the live one), a server whose versions differ from
the slice's, or a whole-mission run is the whole mission, as before. Settings > Playback > Only years with pictures
built (`playback.builtOnly`, on) turns it off: the whole mission, with pictures outside the slice made on demand.

## Timeline

The Cassini Replay window is mostly timeline. Its head holds the controls in one small cluster on the left (previous
moment, play/pause, next moment, movie mode, sound), the clock in the middle, and the timeline's zoom on the right.
The view follows the clock, turning the page when now runs off the right edge, until you move it yourself: the
mouse wheel or a two-finger swipe over the timeline scrolls through time, as far as the mission goes, and dragging
the top edge (the row of dates) does the same; a pinch, or ⌘/Ctrl with the wheel, zooms at the pointer. The view
then stays where you left it while playback carries on, and the "back to now" button at the top right lights up;
click it to center the current moment and follow it again. Jumping to a moment or clicking in the timeline (which
moves the clock there) follows again too. The slider zooms from the whole mission (left) to ten minutes (right),
around now while following, otherwise around the middle of the view; − and + halve and double the span.

Quiet stretches (`src/quiet.html`, Sam 2026-12-08): time with no pictures from the cameras that are on is squeezed, so
the pictures sit closer together. A stretch is squeezed when it would be wider than about 22 px at the timeline's zoom
(hours when the timeline shows a day, weeks when it shows years) and is drawn about 22 px wide, a little more the longer
it is. A small dot on the line between the camera lanes marks each one; pointing at it says how long it was. Where
pictures start again the timeline puts a date. The zoom (slider, − and +, the label's zoom) is the busy time across the
timeline, and the label says how much time the timeline really shows. In a body's view the stretches without that
body's pictures are squeezed. Playback crosses a stretch that would take more than 3 s at the speed set in about 1.5 to
4 s, easing in and out, and the status line says "speeding through … without pictures"; movie mode, the body view's
own gap skipping, cutscenes and ambient mode keep their rules. Settings > Playback > Squeeze quiet stretches: Timeline
and playback (default), Timeline only, Off; `?quiet=off` (or `timeline`) for one visit. Checks: `bench/quiet.cjs`.

## Window sizes and full view

Every window resizes from its bottom-right corner, from a thumbnail up to the whole screen; a picture window keeps
its picture square (a mosaic keeps its own shape, letterboxed) and stops growing at the bottom of the screen. Once a
picture is shown wider than 600 px the window asks the frame server for the 1024 px picture instead of the 512 px
one. The zoom button switches between the standard large size and the size you chose. Windows that show pictures
(the camera windows, per-body windows, Play a Body, Movie) also have a full-view button at the right of the title
bar: the window fills the screen under the menu bar, its picture as big as it fits. Double-click a picture or press
`F` for the same, `Esc` to come back. Sizes are remembered with the rest of the layout.

## Zoom lens

Move the pointer onto any picture (camera windows, body windows, full view) and a lens comes up showing
the area under the pointer magnified; it follows the pointer and the scroll wheel over it changes the magnification.
It draws from the frame server's full resolution picture (`size=full`, asked for once the lens is up), so it shows
detail the window's 512 or 1024 px picture does not have. On a phone, press and hold on a picture. Settings > Zoom
lens holds the magnification, size, delay, shape and position (`src/loupe.html`; any `<img data-loupe>` gets it too).

A mosaic's full resolution picture is still its 2048 px canvas, a fraction of its tiles' pixels. When the lens
magnifies past it, a moment after the pointer stops it loads the part under it at native resolution (one pixel per
frame pixel, `/frames/mosaic/<ID>/full.webp?crop=`, `web/frames/mosaic_native.py`: the same tiles, layout, seam
corrections, compose and colour as the window's mosaic) and the label says "native resolution W × H". Settings >
Zoom lens > "Native resolution in mosaics" turns it off. In full view a mosaic is shown big enough to look at its seams, so the
lens stays away there until the magnifying glass in the picture's top right corner turns it on (Settings > Zoom
lens > "On mosaics in full view", off by default). The save menu of a mosaic has "Full resolution mosaic":
the whole mosaic at native resolution as a JPEG (up to 24,000 px on its longest side); the server makes it when
it is first asked for (the row counts up) and keeps it in its own cache (`CASSINI_FULLRES_CACHE`, default
`<cache>-fullres`, at most `CASSINI_FULLRES_MB` = 5 GB), never in the pre-built cache.

## Dock

Along the bottom of the screen, as on the Mac (`src/dock.html`): Cassini and each body on stage now (the same list as
the main window's body picker; a click on a body opens its body view, below, flies the view there and brings that
body's windows forward; a blue dot marks the body in view, a grey dot one with windows open, a ring the body whose view
is open), then every planet Cassini photographed that is not on stage, then Moments, Highlights, Gallery and Settings (a click opens the window,
brings it forward, or tucks it away). A minimized window shrinks into the dock as a tile showing its last picture,
including the main window, and a click brings it back. Settings > Interface: Dock on or off (off brings back the
menu-bar tray), Dock position (bottom, left, right), icon size and magnification. On a phone the dock is a strip under
the replay controls that scrolls sideways.

Huygens is not in the row: once it has left Cassini (and while the viewer has it on stage) it waits in All bodies, under
Spacecraft.

The icons that are not a body's surface map are rendered pictures in `icons/` (256 px WebP): Cassini from NASA's model,
Huygens from ESA's descent module as it stood on Titan (`models/huygens_dm.glb.b64.txt`, from the Huygens landing
work), Saturn from its map with its rings passing in front of the globe (it takes a wider place in the dock), All bodies as seven of Saturn's moons from their maps, and Moments, Highlights, Settings and the two cameras lit as the
planets are. A minimized camera window shows its camera's icon in the corner of its picture.
`node web/cassini-os/icons/make_icons.cjs [name ...]` renders them again from `icons/make_icons.html` (Playwright; set
`THREE_DIR` to an unpacked three@0.128.0 where jsDelivr is out of reach; Saturn's icon needs
`data/textures/rings/saturn_rings.png`).

## Body view

A click on a body in the dock switches from Cassini's mission to that body's (`src/bodymode.html`). The timeline then
shows only that body's pictures, over its whole history from its first picture to its last (the months not loaded
from `data/targets/<body>.json`, the loaded ones from the catalog itself), with only its moments marked; Moments lists
only the moments about it; and the narrow-angle and wide-angle windows show only its pictures ("Titan · NAC"). A window
in the top right corner holds the body's picture counts, previous and next session, "Skip the gaps" (playback jumps
from one of the body's imaging sessions to the next instead of playing through the days or months between; Settings >
Body view sets how long a gap has to be), the list of its sessions (one per observation, with its NAC and WAC counts
and color sets) to jump to, "Whole history" to show it all on the timeline again, and every other body Cassini
photographed. The camera windows never go blank or shrink in a body's view: each keeps its last picture of the body
across jumps to other months until the next one arrives (a window with nothing yet shows the body's next picture),
pictures keep a square (a mosaic is letterboxed), and the picture after a jump dissolves in over the one before.
Every planet Cassini photographed a lot (1,000 pictures or more) stays in the dock wherever the mission is (Jupiter
while at Saturn, Saturn in the cruise); the dock's All bodies folder holds every body photographed, in groups
(planets and the Sun, Saturn's moons, Jupiter's moons, Earth's Moon, others), each with its surface map or else its
sharpest real picture. Picking a body that is not on stage now goes to its Moment nearest to now, or its busiest
session. Click Cassini in the dock, or close the body window, to go back. `?body=TITAN` opens a link in Titan's view.
On a phone the body window is a bar over the replay controls; tap its name for the sessions.

The list of bodies and their sessions comes from `web/replay/build_data.py` (`data/targets.json` and
`data/targets/<body>.json`, made with the rest of the whole-mission data). `window.cassiniBodyMode` (name, enter, exit,
index, sessions) is the way in for other parts of the page.

## Picture footprints

Settings > View > Picture footprints (off by default) outlines on each body where Cassini's last pictures landed
(`updateFootprints` in `web/replay/index.html`). Each frame's field of view is cast from the pointing at that frame
(`data/attitude`, the same file the camera cone uses) and Cassini's and the body's positions then, onto the body's
ellipsoid, and kept in the body's own frame so the trail turns with it. Only the part of a frame on the body is drawn.
"Footprints of the last" sets how many pictures (1 to 1000; only pictures that land on a body count). The newest
footprint is amber, narrow-angle frames blue, wide-angle grey-blue, older ones fading.

"Pictures in the footprints" lays the pictures themselves into the newest footprints ("Pictures laid down", 1 to 100):
the frame server's `/frames/processed/<ID>.webp` (the pipeline's frame as the camera windows show it, not centred),
stretched over the footprint's mesh ray by ray, with the pipeline's camera convention (samples toward the camera
frame's -X, lines toward -Y; `bootleg_autonav.project`). `?footprints=1` and `&footprintPictures=1` turn them on for one
visit. `bench/footprints.cjs` checks them (each footprint's middle on its frame's boresight, the cone's axis through
the newest one, the count slider).

## What Cassini is doing

`src/activity.html`. The pointing the page already loads says what the spacecraft was doing in the hours when the
cameras took nothing: dish on Earth (sending data; the menu bar says how long the signal takes), the radio signal
crossing the rings or bent around Saturn's or Titan's limb (radio occultations), dish on a body (radar or radio
science; on 14 January 2005, receiving Huygens), a long roll (fields and particles), or the instruments on a body.
It shows as a line in the menu bar, a thin strip along the top of the timeline (windows up to 120 days) and a faint
beam from the dish. While the dish is on Earth, Earth gets its marker and tag like any other body (it is otherwise
off stage at Saturn), and a faint thread runs from the beam to it. Settings > View: "What Cassini is doing", "Radio
beam", "Earth's marker while the dish is on it". Nothing is fetched or pre-built.
`bench/activity.cjs` checks it against ten things known to have happened in 2005, Earth's marker, and the legend.

## Seen so far, and pictures of a place

`src/coverage.html`, from a small table made once by `python web/replay/build_coverage.py --data web/replay/data`
(needs the pointing for the years it covers; about 50 KB a moon plus a list of pictures per place, in
`data/coverage/`; two years take three minutes on four cores, the whole mission about 35 minutes on the Mini).
Run it again whenever `build_data.py` rebuilds the catalog or the pointing. Without the table both stay silent: its
index is asked for the first time one of the two is used, not on every visit, and a request that fails is tried
again after a while (15 seconds, then longer), so a table built later is picked up without a reload.

- **Seen so far** (Settings > View, off unless turned on): each mapped moon is drawn only as sharply as Cassini had
  photographed it by the moment on the clock. A place not yet seen in sunlight is plain grey; each place comes into
  focus as its pictures are taken. The menu bar says how much of the moon in view has been seen. The moon's shader
  picks the surface map's mip level from the table; no picture is changed. Only the moons in view hold their table
  on the graphics card (the one in view, the cameras' target, any other drawn large; three at most, 6 MB each).
  Outside the years a table was built for (`--years`), the moons are drawn whole and the menu bar says which years
  the table covers.
- **Pictures of a place** (Settings > View, on): a click on a mapped moon lists the sharpest pictures Cassini took of
  that place, one per observation; a row puts the clock on its picture. The place is ringed on the globe and its
  pictures are ticked on the timeline.

`bench/coverage.cjs` checks both against Enceladus in 2005, and the page's sum of what has been seen against the
builder's. `bench/saved.cjs` loads the page with each of these settings (and the three above) saved away from its
default, and with the table missing.

## Shareable links

The address bar always holds the moment on screen (`src/link.html`), so a copied link opens on it again:
`?t=2005-02-16T23:27:00&view=enceladus&speed=3600&play=0&cam=1.836,0.4572,-0.6478`. `t` is the mission time
(UTC, to the second) and follows playback; `view` is `follow` (Cassini, looking where its camera points), `cassini`
(Cassini, free camera) or a body; `cam` is where the free camera sits around it; `speed` is mission seconds per
second; `play=0` opens paused and `movie=1` in movie mode. `ambient=1` (or a mode) opens in ambient mode. Other
parameters (`?frames=`, `?tex=`, `?finale`) are kept.
The page rewrites the URL with `history.replaceState` at most twice a second, so the back button is unaffected, and
a link's view is for that visit only (it does not change the Follow camera setting). Go > Copy Link to This Moment
(⇧⌘C) copies it.

## Gallery

The viewer's own library of saved pictures and films (`src/gallery.html`, Gallery in the dock or Go > Gallery…). The ＋ in
a picture window's title bar (or G) adds the picture on screen, full view has Add to Gallery beside its save button, and a
finished movie export has Add to Gallery beside Download. Everything stays on this device, in the browser's IndexedDB
(database `cassini-gallery`); no server keeps anything. Each item is its recipe (the moment, as share-link parameters
`t`, `view`, `cam`, `play=0`, plus the `/frames/...` address or the export options that make it through the pipeline)
and, unless Settings > Gallery > Keep a copy of each file is off, the file itself (full-resolution JPEG, or the MP4).
An item without its file (the browser cleared storage, or the setting is off) is made again by the server when opened.
Export Library writes one `.zip` of the pictures (JPEG) and films (MP4); with Include metadata
(Settings > Gallery > Export with metadata) it adds gallery.json and thumbs/, and Import reads that back.

Open an item to see it large, go to its moment, download it, remove it (with Undo) or share it. A shared link carries
the recipe, never the picture: `?t=…&view=…&play=0&pic=/frames/color.webp?ids=…` (or `film=from=…&until=…`) opens the
moment and shows the picture over it, made by the frame server. Share also offers the device's share sheet with the
file itself (phones), Copy picture, Reddit, X, Bluesky, Facebook, a text message and email. Link previews on social sites
need the frame server reachable from the internet.


## Cassini Studio

Editing saved pictures and films (`src/studio.html`): Edit on a gallery item, E for the picture in front, Studio in the
dock, or Go > Cassini Studio…. It works on the finished picture the pipeline made (or the export's film), like a photo
app: Adjust (exposure, contrast, black and white levels, midtones, saturation, warmth and tint for color balance,
sharpness, Auto levels, a histogram), Crop (Free, Original, Square, 4:5, 3:2, 16:9, 9:16; turn left/right, flip,
straighten), Filters (Vivid, Mono, Noir, Warm, Cool, Sepia, at a strength), and for a film its start and end. One WebGL
pass draws the edit for the preview, the saved JPEG and every frame of a film (recorded in the browser at its own
speed: MP4 where the browser records MP4, WebM in Firefox). Compare (hold, or \) shows the original; undo and redo.
Save to Gallery keeps the original and adds the edit beside it with its recipe (`edit`, a short string such as
`ct:30,sa:60,cr:0_0_0.7_0.7`) and the original's id, so editing it again starts from the original with every slider
where it was; Share… is the gallery's share menu, and a shared link to an edited picture carries `&edit=` so the page
that opens it applies the same edit to the picture the frame server makes. Settings > Studio: picture quality, film
quality (Mbit/s) and largest film size.

## Movie Editor

Choosing which frames go into a movie, and how they all look (`src/movieedit.html`), the way Cassini movies used to
be made by hand: every frame out, the bad ones thrown away, the rest put together. **Edit…** on a highlighted
stretch's row, **Edit frames…** in Export Movie, or Go > Movie Editor…. The window lists every raw frame of the
stretch as a filmstrip (the export's own plan, `/export/plan.json`), with the frame in front big above it, as in the
movie (its mosaic, color picture, movie pass or processed frame) or as the raw frame; double-click it to fill the
window. Frames are picked the Mac way: click picks one, shift-click picks the run to it, Cmd-click (Ctrl-click, or
Option/Alt-click) adds a frame to the pick or takes it out, Cmd-A picks every frame, Esc lets go. **Keep only** (K)
keeps the picked frames and removes all the others, so "these few would make a movie together" is a shift-click and
one button; **Remove** (Delete) takes the picked frames out, and Delete again puts them back. NAC and WAC frames never
go in one movie: a stretch with both cameras shows **NAC** and **WAC** tabs over the strip, each with only its own
frames, and the tab picked is the camera the movie is made from. Cameras,
Targets and Filters chips leave out whole groups (click to leave one out, double-click to keep only it, so "only the
Jupiter frames" is one double-click). **Pictures** picks what each frame shows: As in the movie (the camera windows'
mosaics, color pictures and movie passes), Full color only (each color set once, three-filter or two-filter, as its color picture), Every
frame processed (every filter on its own, stacked and calibrated, never put together) or Every frame raw (as Cassini
took it). The list holds every frame of the stretch however long it is; a film holds up to 20,000 pictures
(`CASSINI_EXPORT_MAX`). Left-out frames stay in the strip, dimmed. Taking a frame out never changes how
the others are made (a mosaic keeps all its tiles, a composite all its channels); its picture is only not shown.
**Edit the look in Studio…** opens the frame in front in Cassini Studio (Adjust and Filters); **Use for the movie**
makes that the look of every frame: the preview, **Play** (the kept frames at the movie frame rate), **Download
frame** (one frame at full size with the look, JPEG) and the saved movie, which the frame server draws the same way
(`web/frames/studio_look.py`). The edit is kept on this device per stretch, **Copy link** shares it (`&cut=`, the
stretch, cameras, frames taken out, targets and filters kept, and the look), and **Save movie…** opens Export Movie
on the edited film (the export takes `drop=`, `targets=`, `filters=` and `edit=`).

**This frame** edits one frame on its own, for the frame that looks off: Exposure, Contrast, Saturation and Warmth
for the frame in front (or every picked frame), or **Edit this frame in Studio…** for every slider and filter
(**Use for this frame**). Only those frames change; the rest keep the movie's look. An edited frame keeps its
exposure level, crop and nudge (drag the picture to move it), follows the movie's look in every slider it leaves
alone, and has a dot in the strip; **Reset** gives it the movie's look again. Its look is drawn the same way on the
preview, Play, Download frame and the saved movie, and travels in links and the export as
`fedit=ID~ex:-0.5,ct:0|ID~…` (the studio keys the frame sets over the movie's look, `studio_look.override`).

## Phone layout

On a screen under 600 px wide, or a touch screen under 500 px tall (Settings > Interface > Phone layout: Automatic,
Always or Never; `?phone=1` forces it), the windows dock instead of floating (`src/phone.html`). Upright: the NAC
and WAC pictures side by side under the menu bar, the 3D view in the middle, the replay controls along the bottom
(the speed slider on its own row; zoom shows the body picker), and Moments as a sheet over the view, opened from the list
button next to the moment arrows. Sideways: the two pictures down the left edge and the controls beside them. Tap a
picture for full screen, tap again to come back. Settings > Interface > Camera pictures on a phone (50 to 100 %) sets
how big the docked pictures are.

## Frame rate

The 3D view is drawn at a share of the screen's pixel density (`src/perf.html`, Settings > Performance). With
Automatic quality on, that share drops when the frame rate falls under the target (55 fps by default, so a 60 Hz screen that keeps missing frames steps down) and climbs
back when there is room; 3D resolution (30 to 100 %) is the most it may use. While nothing moves (paused, nobody
touching the view) the view is not redrawn, except once a second. Frosted windows off removes the blur behind
windows, which the browser redoes every frame. Show frame rate puts a read-out in the bottom right corner. The HUD
glow is drawn on the GPU in the HUD's own canvas, and surface maps are decoded off the main thread.

Orbits, trails and outlines are drawn as smooth lines (`src/smoothlines.html`): WebGL's own lines are one pixel wide
and the graphics card's multisampling hardly smooths them, so each line gets a mesh of thin quads whose pixels are lit
by how much of them the line covers. Settings > Performance > Smooth lines switches back to the plain lines (pixel
for pixel what the page drew before); Settings > View > Line width sets their width in screen pixels (1 by default,
as thin as the plain lines).

To measure: `node bench/fps.js URL OUT [WIDTH HEIGHT DPR SECS]` (needs `npm i playwright-core`; `CHANNEL=chrome`
on a Mac for the real GPU) reports the uncapped frame rate, the CPU time of each step of the render loop and the GPU.

## Playback speed

The speed slider sits next to play in the replay window (`src/head-quiet.html`): a log scale from real time to a
month of mission a second that lands on round speeds (`window.cassiniSpeed` in `src/settings.html`, shared with
Settings > Playback > Starting speed, 10 min/s by default, and the clock read-out). The arrow keys step from one round
speed to the next. It sets the clock through `setSpeed`, as a `?speed=` link does, and follows whatever set the speed
last. When a burst or a picture still being made slows the clock, the rate it really runs at shows under the speed
("now 3.2 min/s").

Past Settings > Playback > Load pictures up to (`playback.picturesUpTo`, 1 day/s by default, all the way right =
any speed), no frame server keeps up, so while playing faster than that the camera windows hold their last picture,
dimmed, and ask for nothing, and the clock runs at the full speed (no burst slowdown). The slider's track is dimmer
past that point. Pausing, scrubbing, movie mode or a slower speed bring the pictures back at once.

## Imaging bursts

In normal playback each camera window shows at most a set number of new pictures a second (10 by default). When
Cassini takes a burst of frames faster than that at the chosen speed, the clock slows down so every picture gets its
turn, then returns to full speed once the burst is over; the status line reads "imaging burst, slowed to …" while
it does. Change it with the slider under View > Bursts (0 to 24, 0 = no limit), or in the Settings window (Playback > Maximum images per second,
`playback.maxImageRate`, 0 = no limit) when the page has one. Movie mode keeps its own clock. A burst never slows the clock below a
share of the chosen speed (Playback > Bursts slow playback to no less than, `playback.burstFloor`, 25 % by default),
so a faster speed always plays faster: during the Saturn tour, where Cassini images almost all the time, 1 day/s used to
crawl at about 2 min/s.

## Cutscenes

Five moments of the mission play as short cutscenes: the launch, Saturn arrival, the Huygens release, the Huygens
landing and the Grand Finale (each its own file in `src/`; what they share is `src/cutscene.html`). While one plays:

- Escape or the Skip button ends it. Ended early, with the picture showing, it cuts to black and the interface comes up
  from there, so the jump from the cutscene's camera to the viewer's own is never seen.
- The rest of the page is out of reach. Its keys do nothing (Space, M, A, F, the arrows and the others would start
  playback, movie mode, ambient mode or a full view under the cutscene); S still mutes, and Tab, Enter and Space work the
  cutscene's own buttons. The faded interface cannot take the focus.
- A drag looks around and the wheel or a two-finger pinch zooms; the view eases back a few seconds later. Neither does
  anything while the black cover hides the picture (the cursor says so), and a view that was dragged goes back to the
  cutscene's own under the cover.
- With sound on but held by the browser until the first click (a cutscene opened from a link), a quiet "Click for
  sound" sits by the Skip button.
- A caption still fading out when the next is due leaves quickly first, so two never sit on top of each other.
- `cassiniSound.bed(level)` is a soft held tone (D and A) a cutscene can put under its picture; it is taken down when the
  cutscene ends.

## Launch

Playing the mission from the very start of the data (the Launch moment does that, or `?t=1997-10-15T08:43` and
Play), or opening `?launch`, plays a short opening (`src/launch.html`, about 25 seconds; Escape or Skip ends it, as in
every cutscene). The data begins where the Centaur upper stage let Cassini go, 42 min 40 s after liftoff, in low Earth
orbit: the screen fades to black, then up on Cassini on its own with Earth falling away beside it (above it on a phone
held upright, where there is no room beside), the clock reading its real height above Earth and how fast it is leaving,
and the captions name the plan ahead (borrow speed from Venus twice, Earth and Jupiter, then Saturn). A soft held tone
sits under the caption chords from the moment the picture comes up. The camera pulls back and drifts round, slowing all
the way, and settles onto Cassini over its last seconds, so at the end it is exactly where the viewer's own view takes
over: there is no cut and no cover, the interface fades back in around the same picture, and the mission plays on from
there. A drag looks around and the wheel or a pinch zooms, and the view stays where the visitor left it.

## Huygens landing

Playback crossing Huygens's entry into Titan's air (2005-01-14 09:05 UTC), the "Huygens enters Titan's atmosphere" or
"Huygens lands on Titan" Moment, the release cutscene's "Watch the landing", or `?huygens-landing` plays the landing
(`src/huygens-landing.html`, under two minutes): the entry glow at up to 12 g, the parachutes and the heat shield falling
away, Cassini listening from 69,000 km, the drogue descent over the probe's own landing-site map, touchdown at 4.5 m/s
on the DISR mosaic, then Cassini as the site sets at 12:50 UTC and its turn to Earth, the first data at ESOC
(16:19 UTC), and last the probe standing on Titan under the closing card (about 1 min 40 s in all). The camera's moves
are blends eased over screen time, so nothing jumps while the picture shows; through the descent it aims at the middle
of the probe and its parachute, and a drag cannot take it under the ground. A soft bed sits under the whole of it, the
rumble follows the air (none in vacuum or in Cassini's shots), and in Cassini's shots the probe's carrier is a faint
tone that stops when the link ends. The probe's speed, altitude and deceleration come from its track (needs `--huygens` in the data build);
the event times and facts are in `src/huygens-landing-data.json` with their sources. The probe is ESA's own models
(`models/make_huygens_shell.py` and `models/make_huygens_dm.py` turn the ESA SPICE Service's Cosmographia meshes into
`models/*.glb.b64.txt`; sources on branch `assets/huygens-models`): the entry shell comes off in two parts in the real
order, and the parachutes are disk-gap-band canopies at their real sizes. Inside Titan's haze the sky closes in around the
probe; near the ground the probe is held to the landing point on the globe at the descent table's altitude. The last card
stays with Huygens (paused, the view staying exactly where the last shot left it) or goes back to Cassini. `bench/huygens-landing.cjs` records it on a hand-stepped clock.

Huygens stays on Titan after the landing, at any time to the end of the mission: its marker and label sit on the landing
point while the camera is near Titan (within a dozen Titan radii, the site on the near side) or the view is on Huygens,
and the Huygens chip is there too. Clicking either goes down to it: ESA's model on the landing-site map, the drogue
lying downwind of it, under Titan's sky, with the ground kept level while you drag around it. The ground there is from what the
probe measured and saw: it stands with DISR toward azimuth 193 degrees, the pebbles in front of it are where and as large as its
own surface picture (PIA07232) shows them, the rest of the ground has the same mix of pebbles, and the 12 cm hole it made on
impact is 70 cm north of it. The drogue drifted on a few seconds after the landing toward the south-south-east (the
probe's camera saw it cross the Sun's glow, Schröder et al. 2017) and lies there collapsed, about 12 m off, its lines
slack across the ground and its riser draped over the probe's top. For example
`?t=2005-01-31T12:00:00&view=huygens&play=0`.

## Run it

The page reads the replay data through the `data` link (`data -> ../replay/data`), and the camera frames
from the frame server that serves them. Build the replay data once, then serve this folder with
`web/frames/frame_server.py`:

```
python web/replay/build_data.py --data <export dir> --years 1997-2017 --attitude <attitude dir> --huygens <huygens replay dir>
CASSINI_DATA=/Volumes/LaCie/cassiniprojectJAN05.zip python web/frames/frame_server.py --site web/cassini-os --host 0.0.0.0
```

Run the server from the repo folder so it finds the zip index (`zip_index/`). Then open
`http://<machine>:8765/` (Cassini OS) or `/replay/` (plain viewer).

The Cassini model (`web/replay/data/models/cassini.glb.b64.txt`, NASA 3D Resources "Cassini-Huygens",
Draco-decoded) and the planet textures are committed; everything else under `web/replay/data` is generated.
A fresh checkout or worktree therefore has no replay data: run `build_data.py` (with `--groups`) and
`build_coverage.py` in it, at its own commit, before serving it. The server refuses to start a `--site` whose `data`
has neither `mission.json` nor `bodies.json` (the page would stop at "trajectory data could not be loaded" after a
404 on `data/bodies.json`); `--allow-no-replay-data` starts it anyway.

## Change it

The page is generated: edit the head in `src/` (styles, markup, window manager, camera feed), then rebuild the page
from the current replay viewer:

```
python web/cassini-os/src/build.py
```

`src/build.py` takes the viewer's script from `web/replay/index.html` and patches in the hooks the heads use
(colours and fonts from CSS variables, a separate HUD canvas for the glowing orbits, NASA's model). If the
viewer changes a line a patch depends on, the build stops with an assertion naming that line.
Movie mode lives in `src/movie.html` (style and script); the build splices it into the page. It is only a rule for the clock: it skips the time between pictures and steps from one to the next at `movie.fps`, and the camera windows show each picture as usual.

`src/strip.py` strips the document wrapper for publishing as a claude.ai artifact.

## Mosaics

When Cassini steps the camera across a body a tile at a time, the camera window shows each new tile drawn over
the tiles before it. The frame server decides (`/frames/mosaic/<ID>.webp`, rule in `mosaic.panels`): same camera,
observation and filter (or colour set), the body moved at least 15% of a frame since the last tile, the tiles
overlap, at most 30 min apart and within 10% of the same distance. Stares, movies and filter cycles at one spot
stay single frames. It needs the geometry cache (`CASSINI_GEOMETRY_CACHE`, see `bootleg_autonav.py`); without it
nothing is a mosaic. The window shows its frame straight away and swaps in the mosaic (made by the pipeline like a
body reel picture: stacked, calibrated, aligned, centred north up by SPICE) when it arrives.
`window.cassiniMosaics = false` turns it off.

Most mosaics go further (`web/frames/obs_mosaic.py`): when the frame is in a mosaic pass (one camera, target and
observation, split at a 30 min pause or a 40% change in distance; three or more pointings, footprint under 16
frames), the route sends the pass's mosaic so far: every tile up to that frame, every filter, each tile scaled to
one km per pixel for the pass, placed by SPICE (no overlap needed), drawn like the mosaic benchmark
(`mosaic_benchmark.py`: one display scale for the pass, calibrated compose with none pinned), in false colour when
it cycles three or more colour filters. Where the body fills the frames (Titan's maps) the scale goes from the
darkest to the brightest of the body and the local contrast is raised, so surface detail shows. The view is the
pass's whole footprint (up to 8 frames, or a whole body; bigger ones get a 4 frame window that follows the newest
tile in steps), so it grows in place; the window takes its shape and keeps it up between tiles. Asking for a frame of
a pass starts making its tiles (about half a second each), so the mosaic is usually ready as the camera reaches
it; `python web/frames/obs_mosaic.py <frame id> --cache DIR --all` makes a pass ahead of time.

## Colour sets

The camera windows find filter sets in the catalog (`findSets` in `src/head-quiet.html`): a run of frames from
one camera on one target, in one observation, each within 5 minutes of the one before, through different colour
filters. Clear and polarizer frames end a run, and a filter coming round again starts a new one. Channels are
placed by each filter's effective wavelength from `filter_calibration.csv` (build.py writes the table into the page):

- RED, GRN and a blue (BL1, else BL2 or VIO): **true colour**
- any other three or more filters: **false colour**, longest wavelength as red, the middle one as green, the shortest as blue
- two filters: **two-filter colour**, longer as red, shorter as blue, green from both

Once a set's channels are all taken the window asks the frame server for `/frames/color.webp?ids=R,G,B`, which
calibrates the frames onto one brightness scale, aligns them and caches the result like the frames.

Design rule (Sam, 2026-10-19): the interface should be as unobtrusive as possible; the OS stays because
there is a lot to configure, and the camera feed is the main feature.

## Search and link previews

What Google and link previews read comes from `src/site.json` through `src/seo.py`, which `src/build.py` runs: the
page title and description, the share card (Open Graph and Twitter tags with `share.jpg`, 1200 × 630), the icons
(`favicon.svg`, `favicon-48.png`, `apple-touch-icon.png`), JSON-LD structured data (a `WebApplication`), a few lines
for browsers without JavaScript, and the About page, `about/index.html` (from `src/landing.html`): Cassini OS in plain
words with links into the app at a few moments. The About window's "More about the project" opens it. `robots.txt`
keeps `/flags/`, `/export/`, `/replay/` and `/stats/` out of search.

`site.json` `"url"` is the public address, empty while the site is only on the Mini. Set it (or build with
`CASSINI_SITE_URL=https://.../`) once the site has its public address: the build then writes the canonical links,
`og:url`, absolute share-image addresses, `sitemap.xml` and the robots.txt sitemap line. At launch:

1. Set the address in `site.json`, rebuild, commit `index.html`, `about/`, `robots.txt` and `sitemap.xml`.
2. Make `share.jpg` again from the live site with real pictures in the camera windows (a 1200 × 630 screenshot).
3. Verify the domain in Google Search Console (a DNS TXT record at Cloudflare is the easiest) and submit
   `sitemap.xml`; Bing Webmaster Tools can import it from Search Console.
4. Check the share card with a link preview checker and the structured data with Google's Rich Results Test.
