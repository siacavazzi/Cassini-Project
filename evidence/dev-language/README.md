# Developer language in the app: what changed

Every visitor-visible string that was written for a developer, with the old and new wording. Change any new wording you like.

One rule now covers every failure message: the page shows plain words ("Cannot reach the server. Try again in a moment." when the connection or the server is the problem, otherwise a short sentence such as "Could not list the frames."), and the raw error goes to the browser console only.

## Changed

| Where | Old | New |
|---|---|---|
| Settings > Processing note (hidden on the public site) | …with everything on it comes from the cache at once. | …with everything on it is ready at once. |
| Empty camera window, before the first picture | No signal · Waiting for the frame server | No signal · Waiting for pictures |
| Camera window when the picture server is down | No signal · Frame server offline · run web/frames/frame_server.py | No signal · Cannot reach the server |
| Camera window when one picture is missing | No frame · N1234567890_1 is not in the archive | No picture · This picture is not available |
| Moments window footer, hover text | The picture cache holds 2013 (a slice); Settings > Playback shows the whole mission | Pictures are available for 2013 only |
| Status bar under the timeline (desktop) | Positions from Cassini's SPICE kernels (J2000). LCD lanes: narrow-angle (NAC) and wide-angle (WAC) frames colored by filter; RGB marks frames that belong to a red, green and blue set. | Positions from NASA's SPICE flight data. Timeline lanes: narrow-angle (NAC) and wide-angle (WAC) pictures colored by filter; RGB marks pictures that belong to a red, green and blue set. |
| Window menu, how a pass plays (hidden on the public site) | Auto: the server's call | Auto: chosen for each pass |
| Breadcrumb when a pass's whole mosaic is opened | Mosaic · ISS_052SA_STRMOVIA001_PRIME | Whole mosaic |
| Settings > Playback > Pictures a window may fall behind | When the frame server cannot make pictures as fast as the timeline passes them (a mosaic movie nobody has watched yet), the timeline slows down… | When pictures cannot load as fast as the timeline passes them, the timeline slows down… |
| Body reels body list (hidden on the public site) | No frame server | Cannot reach the server |
| Body reels window (hidden on the public site) | No signal · The body reels come from the frame server | No signal · Cannot reach the server |
| Body reels window (hidden on the public site) | No pictures · The frame server has no reel for Titan | No pictures · There is no reel for Titan |
| About window, hover text on the version line | Site 3d93fa41 Merge pull request #701 from siacavazzi/claude/… | Site 3d93fa41 |
| About window version hover (home site only) | Frame server v174 (restart pending) | Server v174 (restart pending) |
| Export window | This page cannot plan films yet (its film planner is missing). | Films cannot be made here yet. |
| Export window | This browser cannot make films: it has no video encoder (WebCodecs). A recent Chrome, Edge or Safari can. | This browser cannot make films: it has no video encoder. A recent Chrome, Edge or Safari can. |
| Export window, Movie Editor | The page cannot plan that film: <error text> | The page cannot plan that film. |
| Export window | Could not plan the film: <error text> / No frame server at http://… | Could not plan the film. (Cannot reach the server. Try again in a moment. when the connection is lost) |
| Export window (home site's server export) | No frame server. | Cannot reach the server. Try again in a moment. |
| Export window (home site's server export) | Failed: <error> / Failed: see the server log | The film could not be made. |
| Export window, 3D view film | The 3D view cannot be drawn here: <error text> | The 3D view cannot be drawn in this browser. |
| Export window, film made in the browser | Failed here: <error text> | The film could not be made. |
| Gallery, opening a shared film | <error text> | Could not plan the film. |
| Movie Editor, stabilization | Could not steady the movie: <error text> | Could not steady the movie. |
| Movie Editor, frame list | Could not list the frames: Unexpected token '<', "<!DOCTYPE "... is not valid JSON / No frame server at http://… | Cannot reach the server. Try again in a moment. (or: Could not list the frames.) |
| Movie Editor, save frame | Could not save the frame: <error text> | Could not save the frame. |
| Movie Editor, exposure graph | This frame server does not measure brightness yet. / Could not measure the brightness: <error text> | Could not measure the brightness. |
| Movie Editor, exposure graph | Even exposure needs a newer frame server; the level points work now. | Even exposure is not available here; the level points work. |
| Movie Editor | Could not open the frame: <error text> | Could not open the frame. |
| Movie Editor, Pre-process (home site only) | Asking the frame server… | Asking the server… |
| Movie Editor, Pre-process (home site only) | On hold: the frame server is busy with another job | On hold: the server is busy with another job |
| Movie Editor (home site; the public site says this computer) | Listing the frames: the frame server works out the picture each one shows | Listing the frames: the server works out the picture each one shows |
| Studio, mosaic tuning (hidden on the public site) | …The frame server puts the mosaic together again through the pipeline after each change. | …The mosaic is put together again after each change. |
| Studio, mosaic tuning (hidden on the public site) | The frame server is putting the mosaic together… | Putting the mosaic together… |
| Studio, mosaic tuning (hidden on the public site) | …Reset the mosaic brings back the frame server's own. | …Reset the mosaic brings back the original. |
| Studio | Could not make the mosaic again: <error text> | Could not make the mosaic again. |
| Studio | Could not open that picture: <error text> | Could not open that picture. |
| Studio | Could not make the picture: <error text> | Could not make the picture. |
| Gallery, Export Library checkbox hover | …and its thumbnail (gallery.json), so Import can bring the whole gallery back | …and its thumbnail, so Import can bring the whole gallery back |
| Settings > Gallery | Export Library also writes how each item was made and its thumbnail (gallery.json)… | …and its thumbnail, so Import… |
| Settings > Gallery | …Off: only how each was made is kept, and the frame server makes it again when you open it (needs the server). | …Off: only how each was made is kept, and it is made again when you open it. |
| Gallery, save | Could not get that picture from the frame server | Could not get that picture |
| Gallery thumbnail hover | Kept as a recipe only: the frame server makes it again when opened | Kept as a recipe only: it is made again when opened |
| Gallery, a shared picture | Made just now by the frame server from the archive, the same way… | Made just now from the archive, the same way… |
| Gallery | The frame server is making this picture, then the edit goes on… | Making this picture, then the edit goes on… |
| Gallery | The frame server could not make this picture (is it running?) | This picture could not be made. Try again in a moment. |
| Gallery | The frame server is making this picture… | Making this picture… |
| Gallery, shared film (home site) | Asking the frame server for this film… | Asking the server for this film… |
| Gallery, shared film (home site) | The frame server cannot make this film. | This film cannot be made. |
| Gallery, shared film (home site) | The film failed: <error> / see the server log | The film could not be made. |
| Gallery, shared film (home site) | The frame server is making this film · 12 of 40 pictures | Making this film · 12 of 40 pictures |
| Gallery, shared film (home site) | The frame server is making this film… | Making this film… |
| Gallery, shared film (home site) | No frame server to make this film. | Cannot reach the server to make this film. |
| Gallery, Export Library | Nothing to export: the frame server could not make the pictures | Nothing to export: the pictures could not be made |
| Pre-process (hidden on the public site) | The frame server cannot make that ahead. | The server cannot make that ahead. |
| Pre-process (hidden on the public site) | No frame server at http://… that makes pictures ahead. | Cannot reach the server to make pictures ahead. |
| Moments window footer hover | Potential moments: the movie catalog and the finds and transits nobody has picked yet… | Potential moments: movies, finds and transits nobody has picked yet… |
| Loading screen when the mission data fails | Could not load the trajectory files: <error text> | Could not load the mission. Check your connection and reload the page. |
| Settings > Export > Mosaics at full resolution | …Extra work on the frame server, made only when asked for… | …Extra work for the server, made only when asked for… |

## Worksheet rows: only the words "frame server" swapped (Sam 12-10 "go ahead"); the rest of each row is untouched and still yours to reword

| Row | Setting | Old | New |
|---|---|---|---|
| S-197 | Playback > Load pictures up to | (no frame server keeps up) | (the connection cannot keep up) |
| S-213 | Picture footprints | the frame server's processed frame | the processed picture |
| S-328 | Export > HDR film | Made by the frame server; | Made by the server; |
| S-332 | Export > Make films on this computer | the pictures the frame server already has… the frame server makes it. | the pictures the server already has… the server makes it. |

## Left as is on purpose

- Frame ids (N1487299402_1) and pass names (ISS_052SA_STRMOVIA001_PRIME) in a picture's info panel and caption: they are the archive's own names and link to NASA's records.
- Flags, body reels, Pre-process, server-made films and the Processing switches: hidden on the public site (web/public/policy.json, checked by web/test_public_switch.cjs). Their "frame server" wording was tidied where it was cheap; flag messages stay as your review tool.
- "Playback > Only the built years" hint (mentions the picture cache and a test build): hidden on the public site.
- Credits ("The Python libraries the frame server and the image pipeline run on"): credits are out of scope of the wording pass.
- SPICE, NAC/WAC, pipeline, WebGL: science or product words the /how page and welcome explain.
