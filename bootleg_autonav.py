# -*- coding: utf-8 -*-
"""
Created on Fri Nov 19 22:25:30 2021
https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/inrypl_c.html
@author: Sam Iacavazzi
"""
import spiceypy as sp
import numpy as np
import json
import math
import os
import threading
import data_source as ds


wd = os.getcwd()
Kernel_index_path = wd + "/data/cosp_1000/index"
       
loaded = False   
    
def check_kernels(start_year,end_year):
    global loaded
    if loaded == False:
        load_kernels(start_year,end_year)
        loaded = True

def date_to_clock(start,end):
    check_kernels()
    try:
        print(sp.str2et(start))
        start = sp.sce2c(-82,sp.str2et(start))
        end = sp.sce2c(-82,sp.str2et(end))
    except:
        print("Error converting image time to spacecraft clock time")
        raise 
        
    return [start, end]
    
"""
One lock for everything that touches CSPICE's state in a process with threads (the frame server, a build's
--threads): kernels loaded or cleared, and any SPICE call made with them. CSPICE is not thread safe. Before 2026-12-12
color_image (spice_lock) and obs_mosaic (_spice_lock) each held a lock of their own, so a request loading a year's
kernels under one could kclear() them under another's spkpos: the 8981 frame server aborted inside CSPICE (SIGABRT,
a range check) at 01:17Z on 12-12 while loading kernels, after running two days. Both are this lock now, and
load_kernels / unload_kernels take it themselves, so a caller that forgets it can at least not load or clear kernels
under another thread. Re-entrant: the pipeline nests SPICE steps.
"""
SPICE_LOCK = threading.RLock()


"""
Loads all SPICE kernels from start_year to end_year
"""
def load_kernels(start_year, end_year):
    with SPICE_LOCK:
        _load_kernels(start_year, end_year)


def _load_kernels(start_year, end_year):
    try:
        data = ds.listdir(Kernel_index_path)
    except (FileNotFoundError, KeyError) as e:
        data = []
    found = set()
    for kernel_index in data:
        year = int(kernel_index.split("_")[1])
        if (year >= start_year) and (year <= end_year):
            print(f"Loading {year} kernels...")       
            ds.furnsh_metakernel(f"{Kernel_index_path}/{kernel_index}")
            found.add(year)
    # every year asked for has its meta-kernel, or nothing is worked out without it (ds.KernelsMissing)
    lacking = [y for y in range(start_year, end_year + 1) if y not in found]
    if lacking:
        raise ds.KernelsMissing(f"no SPICE meta-kernel for {', '.join(map(str, lacking))} in {ds.get_kernel_source()} "
                                f"(cosp_1000/index; set CASSINI_KERNELS to the kernels archive)")
    # loaded after the year's kernels so their segments win over the mission (and c-smithed) ones
    for kernel in extra_kernels():
        sp.furnsh(kernel)
    print("Done!")

"""
USGS bundle-adjusted pointing for 6,896 Titan NAC frames (Weller, Karkoschka et al., USGS data release
2026, doi:10.5066/P14FAEKS; spice_extra/usgs_titan/README.md). A CK of Cassini's attitude (-82000) and
an SPK of Cassini relative to Titan, one segment per image covering only its exposure, so every other
moment of the mission keeps the mission kernels. Tie points fit to about 1.1 px. CASSINI_USGS_TITAN=0
leaves them out.
"""
USGS_TITAN_DIR = os.environ.get("CASSINI_USGS_TITAN_DIR") or \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "spice_extra", "usgs_titan")
# in load order: the correction carried over to the other frames of the same passes (make_neighbours_ck.py),
# then USGS's own CK and SPK, which win where they overlap
USGS_TITAN_KERNELS = ["Titan_neighbours_ck.bc", "Titan_CISS_2024_ck.bc", "Titan_CISS_2024_spk.bsp"]
# written next to a geometry cache answer worked out with these kernels loaded
USGS_TITAN_TAG = "usgs-titan-2024"
_usgs_frames = None


def usgs_titan_on():
    return os.environ.get("CASSINI_USGS_TITAN", "1").lower() not in ("0", "false", "no") and \
        os.path.exists(os.path.join(USGS_TITAN_DIR, "Titan_CISS_2024_ck.bc"))


"""
JPL's per-image corrected pointing (the C-smithed *_ISS.bc CKs of the mission kernels) carried over to every other frame
of the same observations (spice_extra/iss_smithed/make_smith_neighbours_ck.py), so no observation mixes corrected and
raw pointing (Sam 2026-11-16: 5,533 observations did; spice_extra/iss_smithed/check_mixed.py lists any). One type 3
segment per frame round its mid-exposure time, loaded before USGS's (theirs win where they overlap).
CASSINI_ISS_NEIGHBOURS=0 leaves it out.
"""
ISS_NEIGHBOURS_DIR = os.environ.get("CASSINI_ISS_NEIGHBOURS_DIR") or \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "spice_extra", "iss_smithed")
ISS_NEIGHBOURS_CK = "ISS_smithed_neighbours_ck.bc"
ISS_NEIGHBOURS_TAG = "iss-neighbours"   # + the CK's own content hash (pointing_tags): a regenerated CK never reuses old rows
_iss_frames = None


def iss_neighbours_on():
    return os.environ.get("CASSINI_ISS_NEIGHBOURS", "1").lower() not in ("0", "false", "no") and \
        os.path.exists(os.path.join(ISS_NEIGHBOURS_DIR, ISS_NEIGHBOURS_CK))


def iss_neighbours_frames():
    """Frame ids ISS_NEIGHBOURS_CK gives the carried-over corrected pointing (its .lis)."""
    global _iss_frames
    if _iss_frames is None:
        _iss_frames = set()
        path = os.path.join(ISS_NEIGHBOURS_DIR, ISS_NEIGHBOURS_CK[:-3] + ".lis")
        if iss_neighbours_on() and os.path.exists(path):
            with open(path) as f:
                _iss_frames = {line.strip() for line in f if line.strip()}
    return _iss_frames


def usgs_neighbours_frames():
    """The frames USGS's correction is carried over to (neighbours.lis), not USGS's own."""
    path = os.path.join(USGS_TITAN_DIR, "neighbours.lis")
    if not usgs_titan_on() or not os.path.exists(path):
        return set()
    with open(path) as f:
        return {line.strip() for line in f if line.strip()}


"""
Jupiter and the Galilean moons for the rest of the cruise (spice_extra/jupiter/README.md). The mission kernels have
Jupiter's own body (599) only to 2001-066T11:58:56, where co_1999312_01066_o_cru_v1.bsp ends: the next cruise SPK has
Jupiter's barycentre but not Jupiter, so every Jupiter frame after that failed find_target (SPICE(SPKINSUFFDATA)) and
was published as taken, uncentred, and the sky frames of those months could not be told whether Jupiter is in them
(Sam 2026-12-12: 1,335 Jupiter frames, 2001-03-07 to 04-29; two 2004-05-14 Jupiter calibration frames too). JUPITER_SPK,
cut from NAIF's jup365.bsp, covers only those times, so no frame the mission kernels placed changes. CASSINI_JUPITER_SPK=0 leaves it out.
"""
JUPITER_DIR = os.environ.get("CASSINI_JUPITER_DIR") or \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "spice_extra", "jupiter")
JUPITER_SPK = "Jupiter_2001_spk.bsp"
JUPITER_TAG = "jupiter-2001"   # + the SPK's own content hash (pointing_tags)
_jupiter_frames = None


def jupiter_spk_on():
    return os.environ.get("CASSINI_JUPITER_SPK", "1").lower() not in ("0", "false", "no") and \
        os.path.exists(os.path.join(JUPITER_DIR, JUPITER_SPK))


def jupiter_frames():
    """Frame ids inside JUPITER_SPK's span (its frames.lis): worked out again once with it loaded (pointing_tag)."""
    global _jupiter_frames
    if _jupiter_frames is None:
        _jupiter_frames = set()
        path = os.path.join(JUPITER_DIR, "frames.lis")
        if jupiter_spk_on() and os.path.exists(path):
            with open(path) as f:
                _jupiter_frames = {line.strip() for line in f if line.strip()}
    return _jupiter_frames


def extra_kernels():
    iss = [os.path.join(ISS_NEIGHBOURS_DIR, ISS_NEIGHBOURS_CK)] if iss_neighbours_on() else []
    jup = [os.path.join(JUPITER_DIR, JUPITER_SPK)] if jupiter_spk_on() else []
    if not usgs_titan_on():
        return iss + jup
    return iss + jup + [os.path.join(USGS_TITAN_DIR, k) for k in USGS_TITAN_KERNELS
                        if os.path.exists(os.path.join(USGS_TITAN_DIR, k))]


_tags = None


def _content_tag(name, paths):
    """name + a short hash of the files' bytes (each file's size and its first and last MB: a few ms for the 33 MB CK),
    so the tag changes whenever a kernel is made again."""
    import hashlib
    h = hashlib.md5()
    for p in paths:
        if os.path.exists(p):
            size = os.path.getsize(p)
            h.update(str(size).encode())
            with open(p, "rb") as f:
                h.update(f.read(1 << 20))
                f.seek(max(0, size - (1 << 20)))
                h.update(f.read())
    return f"{name}-{h.hexdigest()[:10]}"


def pointing_tags():
    """(USGS tag, ISS neighbours tag): the tags geometry cache answers worked out with the extra pointing kernels are
    kept with, each its kernels' content hash, so a kernel made again (a regenerated carry-over) is worked out again
    instead of served the rows of the one before (180 2X2MOVIEA001 frames kept an earlier carry, 2026-11-16)."""
    global _tags
    if _tags is None:
        _tags = (_content_tag(USGS_TITAN_TAG, [os.path.join(USGS_TITAN_DIR, k) for k in USGS_TITAN_KERNELS]),
                 _content_tag(ISS_NEIGHBOURS_TAG, [os.path.join(ISS_NEIGHBOURS_DIR, ISS_NEIGHBOURS_CK)]),
                 _content_tag(JUPITER_TAG, [os.path.join(JUPITER_DIR, JUPITER_SPK)]))
    return _tags


def pointing_tag(frame):
    """The tag a geometry cache answer for frame is kept with when extra kernels give its pointing or its target's
    place (pointing_tags), or None for the mission kernels' own. A frame of the Jupiter SPK's span (jupiter_frames)
    takes its tag too, after its pointing's (+), so it is worked out again when either changes."""
    tag = None
    if frame in usgs_titan_frames():
        tag = pointing_tags()[0]
    elif frame in iss_neighbours_frames():
        tag = pointing_tags()[1]
    if frame in jupiter_frames():
        tag = pointing_tags()[2] if tag is None else f"{tag}+{pointing_tags()[2]}"
    return tag


"""
Frame ids (N1467471504_2) the USGS kernels change: the release's image list, and the WAC frames shuttered at the
same moment as one of its NAC frames (concurrent.lis), which take the corrected spacecraft attitude too, and the
other frames of the same passes the correction is carried over to (neighbours.lis)
"""
def usgs_titan_frames():
    global _usgs_frames
    if _usgs_frames is None:
        _usgs_frames = set()
        if usgs_titan_on():
            for name in ("images.lis", "concurrent.lis", "neighbours.lis"):
                if not os.path.exists(os.path.join(USGS_TITAN_DIR, name)):
                    continue
                with open(os.path.join(USGS_TITAN_DIR, name)) as f:
                    _usgs_frames |= {line.strip() for line in f if line.strip()}
    return _usgs_frames


ISS_SMITHED_FRAMES = os.path.join(ISS_NEIGHBOURS_DIR, "ISS_smithed_frames.lis")
_own_frames = None


def own_pointing_frames():
    """Frame ids whose pointing was measured on the picture itself: JPL's per-image C-smithed CK segments
    (ISS_SMITHED_FRAMES, 98,692 frames, made by make_smith_neighbours_ck.py) and USGS's Titan images with the WAC frames
    shuttered with them. Every other frame has the spacecraft's reconstructed attitude, carried-over correction or
    not, which shakes about 5 NAC px from frame to frame (pipeline audit finding 4: median 4.9, p90 9.5 against the
    moons in the pictures, where JPL's own pointing shakes 0.26), so a movie holding any such frame is stabilized on
    its pictures by default (obs_mosaic.auto_steady)."""
    global _own_frames
    if _own_frames is None:
        _own_frames = set()
        paths = [ISS_SMITHED_FRAMES]
        if usgs_titan_on():
            paths += [os.path.join(USGS_TITAN_DIR, "images.lis"), os.path.join(USGS_TITAN_DIR, "concurrent.lis")]
        for path in paths:
            if os.path.exists(path):
                with open(path) as f:
                    _own_frames |= {line.strip() for line in f if line.strip()}
    return _own_frames

"""
Extracts the SPICE kernels for one year from the zip without loading them
(does nothing when the data is unzipped)
"""
def extract_kernels(year):
    if not ds.using_zip(ds.get_kernel_source()):
        return
    for kernel_index in ds.listdir(Kernel_index_path):
        if int(kernel_index.split("_")[1]) == year:
            ds.extract_metakernel(f"{Kernel_index_path}/{kernel_index}")

"""
Unloads all SPICE kernels
"""
def unload_kernels():
    with SPICE_LOCK:
        print("Unloading all kernels...")
        sp.kclear()
        ds.clear_spice_cache()

# NAIF frame names of the two ISS cameras (cas_v4x.tf). These include the in-flight
# boresight and twist calibration, so no hard coded camera vectors are needed.
CAMERA_FRAMES = {"NAC": "CASSINI_ISS_NAC", "WAC": "CASSINI_ISS_WAC"}

# Catalog TARGET_NAMEs that NAIF's built-in name table doesn't know: misspellings of a moon's
# name (HYROKKIN is Hyrrokkin) and the provisional designations moons had when Cassini took
# their pictures (K07S4 is S/2007 S4, named Anthe later; S12_2004 and S13_2004 are still unnamed
# and have only NAIF's provisional codes). Registered with boddef so find_target (bodn2c, spkpos)
# places them; the ephemerides are in the irregular-satellite SPK (140809BP_IRRE_00256_25017.bsp)
# and, for Anthe, the regular-moon one. Every code was checked against frames of its name: the
# body lands in the frame. S8_2004 (Fornjot, 642), S14_2004 (Hati, 643) and S18_2004 (Bestla, 639)
# are left out: in their 2007 frames the SPK puts the moon 1.4-2.6 frame widths off the CCD (the
# shots were aimed with the orbits known then), so centring on it would draw an empty frame.
CATALOG_NAMES = {"HYROKKIN": 644, "SKADI": 627, "THRYM": 630, "ERRIAPO": 628, "SUTTUNG": 623,
                 "K07S4": 649, "S12_2004": 65040, "S13_2004": 65041}
for _name, _code in CATALOG_NAMES.items():
    sp.boddef(_name, _code)
# a frame cached before its name was registered failed with this; it is worked out again
UNKNOWN_NAME = "Spice returns not found for function: bodn2c"

# Correct for light time and stellar aberration so we get where the body *appears* to
# Cassini, not where it geometrically is at the instant of the exposure
ABCORR = "LT+S"

# All pixel values are in full resolution (1024 x 1024) pixels, even for summed images
FULL_FRAME = 1024
CCD_CENTER = (FULL_FRAME - 1) / 2  # 511.5, the centre of the CCD in 0 based pixels

"""
Ephemeris time at the middle of the exposure.
IMAGE_TIME in Cassini ISS labels is shutter close, not the middle of the exposure
"""
def image_et(label):
    info = label.info
    if "IMAGE_MID_TIME" in info:
        return sp.str2et(info["IMAGE_MID_TIME"])
    return sp.str2et(info["IMAGE_TIME"]) - (exposure_s(label) or 0.0) / 2

def camera_frame(label):
    if label.info["INSTRUMENT_NAME"].find("WIDE") != -1:
        return CAMERA_FRAMES["WAC"]
    return CAMERA_FRAMES["NAC"]

"""
Pixels per unit of tan(angle) off the boresight, from the focal length (mm) and pixel
size (microns) in the instrument kernel (cas_iss_v10.ti)
"""
def pixel_scale(frame):
    camera = sp.namfrm(frame)
    focal_length = sp.gdpool(f"INS{camera}_FOCAL_LENGTH", 0, 1)[0]
    pixel_size = sp.gdpool(f"INS{camera}_PIXEL_SIZE", 0, 1)[0] / 1000
    return focal_length / pixel_size

"""
Projects a direction in the camera frame onto the CCD (pinhole model).
Per cas_iss_v10.ti, samples increase towards -X and lines towards -Y of the camera
frame. Returns (sample, line) in 0 based full resolution pixels.
"""
def project(vector, scale):
    sample = CCD_CENTER - vector[0] / vector[2] * scale
    line = CCD_CENTER - vector[1] / vector[2] * scale
    return sample, line

"""
Angle (degrees, counter clockwise like cv2.getRotationMatrix2D) to rotate the image by
so that celestial (J2000) north points up
"""
def north_angle(cam, vector, scale):
    north = sp.mxv(cam, [0.0, 0.0, 1.0])
    sample, line = project(vector, scale)
    step = sp.vadd(vector, sp.vscl(1e-4 * sp.vnorm(vector), north))
    north_sample, north_line = project(step, scale)
    return math.degrees(math.atan2(north_sample - sample, line - north_line))

"""
The exposure (seconds) of the frame label is, from its EXPOSURE_DURATION (ms), or None (the geometry cache's fill
works from index rows, which have none)
"""
def exposure_s(label):
    try:
        return float(label.info.get("EXPOSURE_DURATION")) / 1000
    except (AttributeError, TypeError, ValueError):
        return None

# how far (s) past half the exposure the image's pointing is looked for: past the rounding of IMAGE_MID_TIME to the
# millisecond (all the fill, which knows no exposures, looks past)
POINTING_SLACK = 0.002

"""
(et, J2000 to camera matrix) of Cassini's pointing (-82000) during the exposure of exposure seconds (None: unknown)
whose middle is et, from the last loaded CK with pointing within half of it (plus POINTING_SLACK), or None. For a
frame SPICE cannot place at its middle (the target behind the camera, or no pointing there at all): the C-smithed ISS
CKs (*_ISS.bc) hold an image's own pointing in a segment that covers only its exposure, and IMAGE_MID_TIME can fall
just outside it. W1354495588_1 (5 ms, Jupiter, ISS_C23JU_18ATM2X2B139_PRIME) has its middle 0.9 ms before its segment
opens, where the reconstructed CK (00275_01001rc.bc) points 91 degrees from Jupiter, so its composite failed as
"JUPITER is behind the camera" (2026-11-09); N1354496161_2 (3.8 s) has its segment at the end of its exposure, 1.9 s
on. The matrix is ckgp's own pointing turned onto the camera (no second look-up at a time that, converted back and
forth, could fall a fraction of a tick outside the segment); et is the pointing's time.
"""
def exposure_pointing(et, frame, exposure):
    half = (exposure or 0.0) / 2 + POINTING_SLACK
    try:
        clock = sp.sce2c(-82, et)
        ticks = sp.sce2c(-82, et + half) - clock
        cmat, found = sp.ckgp(-82000, clock, ticks, "J2000")
        at = sp.sct2e(-82, found)
        return at, sp.mxm(sp.pxform("CASSINI_SC_COORD", frame, at), cmat)
    except Exception:   # noqa: BLE001  (no pointing during the exposure: the frame is as SPICE had it)
        return None

"""
label = image label object
plot = TRUE for plot generation
output = target output directory
"""
def find_target(label,plot,output):
    et = image_et(label)
    frame = camera_frame(label)
    # SPICE's own answer for the archive's target (the geometry cache keeps it; the body a frame shows instead is worked
    # out from it, shown_targets)
    target = label.info.get("ARCHIVE_TARGET_NAME", label.info["TARGET_NAME"])
    try:
        sp.bodn2c(target) # make sure spice knows the target
    except:
        print("Target not found")
        raise

    # apparent position of the target seen from Cassini, in the camera frame
    position, light_time = sp.spkpos(target, et, "J2000", ABCORR, "CASSINI")
    try:
        cam = sp.pxform("J2000", frame, et)
    except Exception:   # noqa: BLE001  (no pointing at the middle: looked for through the exposure below)
        cam = None
    if cam is None or sp.mxv(cam, position)[2] <= 0:
        # the pointing at the middle of the exposure may not be the image's own (exposure_pointing). Then the frame is
        # worked out at the pointing's time, the target's place too, which label.geometry keeps, so reproject.py and
        # bodies_in_frame turn and place the frame as it is placed here
        found = exposure_pointing(et, frame, exposure_s(label))
        if found is not None:
            et, cam = found
            position, light_time = sp.spkpos(target, et, "J2000", ABCORR, "CASSINI")
        elif cam is None:
            cam = sp.pxform("J2000", frame, et)   # (SPICE's own error for no pointing)
    vector = sp.mxv(cam, position)
    if vector[2] <= 0:
        raise ValueError(f"{target} is behind the camera")

    scale = pixel_scale(frame)
    sample, line = project(vector, scale)
    z = sp.vnorm(position) # distance to target in km
    angle = north_angle(cam, vector, scale)
    print(f"Target location on image sensor sample:{sample} line:{line}")
    print(f"Twist: {angle}")

    if plot:
        # only for these plots: loaded here so the frame server never pays for matplotlib
        import matplotlib.pyplot as plt
        date = label.info["IMAGE_TIME"]
        targ = label.info["TARGET_NAME"]
        f = plt.figure(figsize = (10,10))
        ax = f.add_subplot(111)
        plt.xlim(0,FULL_FRAME)
        plt.ylim(FULL_FRAME,0) # line 0 is the top of the image
        plt.xlabel("Sample")
        plt.ylabel("Line")
        plt.title(f"Location of {targ.title()} on Cassini's {frame[-3:]} sensor")
        plt.text(0.5,0.9,f"Time: {date} | Target: {targ} | distance: {round(z,1)} km",horizontalalignment='center',
        verticalalignment='center',fontsize=14, transform = ax.transAxes)
        plt.plot(sample,line,marker='o', markerfacecolor='blue', markersize=18)
        plt.savefig(f'{output}/{label.info["PRODUCT_ID"]}.png')

    # what reproject.py needs to map this image's pixels onto the target's surface
    label.geometry = {"et": et, "camera": frame, "target": target, "center": CCD_CENTER, "scale": scale}

    # shift that moves the target to the centre of the image
    x = CCD_CENTER - sample
    y = CCD_CENTER - line

    """
    x = x shift (full resolution pixels) that centres the target
    y = y shift (full resolution pixels) that centres the target
    z = distance to target in km
    angle = rotation in degrees that puts celestial north up
    """
    return [x,y,z,angle]


"""
Geometry cache: find_target's answer for each frame, kept in a small SQLite file so the
frame server can centre a frame without loading its year of kernels. Loading a year reads
1.1-1.4 GB of kernels, 4-21 s from the USB disk on the Mac Mini, and the server would pay
that every time the frames it is asked for change year.

Off unless CASSINI_GEOMETRY_CACHE names the file. Every target find_target works out is
added to it (failures too, with their reason), and `python bootleg_autonav.py geometry`
fills it for the whole mission from Image_index.csv, one year of kernels at a time.
A frame centred from the cache has label.geometry, but no kernels are loaded for it, so
surface reprojection (reproject.py) still needs its year loaded; the batch pipeline
(color_image.export_sequence) leaves the cache off.
"""
GEOMETRY_CACHE = os.environ.get("CASSINI_GEOMETRY_CACHE")
# bumped whenever find_target's answer changes, so older answers are not used
GEOMETRY_VERSION = 1


class GeometryMissing(BaseException):
    """The geometry cache a build or server was told to use is not there, or holds far too few frames (Sam 2026-12-12,
    the silent-failure audit: a frame server started without CASSINI_GEOMETRY_CACHE, or pointed at a path that does
    not exist, answered every centred picture "SPICE has no place for the frame", and the page and film export fell
    back to uncentred and raw gray pictures with no error, twice in one night). A BaseException, as
    data_source.KernelsMissing is, so none of the pipeline's "except Exception: carry on without SPICE" fallbacks
    swallow it: the work stops with this message."""


# the share of Image_index.csv's frames the geometry cache must hold at GEOMETRY_VERSION for a build or server to use
# it (the 2026-12 caches hold 443,113 of 443,144: a cache half filled, or a fresh file sqlite made at a mistyped path,
# is far under)
GEOMETRY_FULL = 0.95


def geometry_off():
    """True when no geometry cache is set (a script or test working SPICE out itself); False when the one set is there.
    A cache that is set but missing raises GeometryMissing: read as no cache, every frame came out unplaced."""
    if not GEOMETRY_CACHE:
        return True
    if not os.path.exists(GEOMETRY_CACHE):
        raise GeometryMissing(f"CASSINI_GEOMETRY_CACHE={GEOMETRY_CACHE!r} does not exist: no picture can be placed")
    return False


def check_geometry(what="this build"):
    """Stops (GeometryMissing) unless the geometry cache is set, exists and holds a place or a stored answer for at
    least GEOMETRY_FULL of the index's frames. Called before a build or a server starts (prebuild.main,
    frame_server.main); a test or preview that means to run without one sets CASSINI_ALLOW_NO_GEOMETRY=1."""
    if os.environ.get("CASSINI_ALLOW_NO_GEOMETRY") == "1":
        print(f"WARNING: {what} runs without checking the geometry cache (CASSINI_ALLOW_NO_GEOMETRY=1): pictures "
              f"SPICE would place may come out unplaced", flush=True)
        return None
    if not GEOMETRY_CACHE:
        raise GeometryMissing(f"{what}: CASSINI_GEOMETRY_CACHE is not set. Without it every centred picture is "
                              f"answered 'SPICE has no place for the frame' and drawn uncentred. Set it to the "
                              f"geometry.sqlite this cache was built with (or CASSINI_ALLOW_NO_GEOMETRY=1 for a test)")
    geometry_off()
    index = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Image_index.csv")
    with open(index, "rb") as fh:
        frames = sum(1 for _ in fh) - 1
    import sqlite3
    db = sqlite3.connect(f"file:{GEOMETRY_CACHE}?mode=ro", uri=True, timeout=60)
    try:
        held = db.execute("SELECT count(*) FROM target WHERE version = ?", (GEOMETRY_VERSION,)).fetchone()[0]
    except sqlite3.Error as e:
        raise GeometryMissing(f"{what}: CASSINI_GEOMETRY_CACHE={GEOMETRY_CACHE!r} is not a geometry cache ({e})")
    finally:
        db.close()
    if held < GEOMETRY_FULL * frames:
        raise GeometryMissing(f"{what}: CASSINI_GEOMETRY_CACHE={GEOMETRY_CACHE!r} holds {held:,} of the index's "
                              f"{frames:,} frames at version {GEOMETRY_VERSION}: fill it first "
                              f"(python bootleg_autonav.py geometry) or point at the right file")
    return held
_geometry_local = threading.local()


class _CloseWithThread:
    """Closes a thread's geometry connection as the thread ends. The connection itself is only freed by the cycle
    collector (its statement cache points back at it), which can take hours in a long-running server: every request
    thread of the frame server left its connection (the .sqlite file and its -wal) open until the process hit its
    open-file limit and answered 404 to everything (the 8952 preview, 2026-11-11). This holder is in no cycle, so
    it goes, and closes the connection, as soon as the thread's locals do."""
    def __init__(self, db):
        self.db = db

    def __del__(self):
        try:
            self.db.close()
        except Exception:
            pass


def _geometry_db():
    db = getattr(_geometry_local, "db", None)
    if db is None:
        import sqlite3
        # check_same_thread off only so the closer may run wherever the thread's locals are cleared: each connection
        # is still used by its own thread alone
        db = sqlite3.connect(GEOMETRY_CACHE, timeout=60, isolation_level=None, check_same_thread=False)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS target (frame TEXT PRIMARY KEY, version INTEGER, x REAL, y REAL, "
                   "z REAL, angle REAL, et REAL, camera TEXT, target TEXT, scale REAL, error TEXT)")
        # frames whose answer came from extra pointing kernels (USGS_TITAN_TAG); a USGS frame without
        # its tag here was cached before those kernels were added and is worked out again
        db.execute("CREATE TABLE IF NOT EXISTS pointing (frame TEXT PRIMARY KEY, kernels TEXT)")
        _geometry_local.db = db
        _geometry_local.closer = _CloseWithThread(db)
    return db


def frame_id(label):
    return os.path.basename(label.info["path"]).split(".")[0]


"""
find_target's answer for label from the cache: [x, y, z, angle], with label.geometry set as
find_target sets it, or None if it isn't cached. Raises ValueError for a frame find_target
could not centre.
"""
def cached_target(label):
    if geometry_off():
        return None
    if _needs_usgs(frame_id(label)):
        return None
    row = _geometry_db().execute("SELECT x, y, z, angle, et, camera, target, scale, error FROM target "
                                 "WHERE frame = ? AND version = ?", (frame_id(label), GEOMETRY_VERSION)).fetchone()
    if row is None:
        return None
    if row[8] is not None:
        if UNKNOWN_NAME in row[8] and _known(label.info["TARGET_NAME"]):
            return None
        if transient(row[8]):
            return None   # (a failure of the run that stored it, not the frame's answer: worked out again)
        raise ValueError(row[8])
    label.geometry = {"et": row[4], "camera": row[5], "target": row[6], "center": CCD_CENTER, "scale": row[7]}
    return list(row[:4])


def _needs_usgs(frame):
    """True when frame's pointing comes from extra kernels (pointing_tag) and its cached answer was worked out
    without them: it is worked out again."""
    tag = pointing_tag(frame)
    if tag is None:
        return False
    return _geometry_db().execute("SELECT 1 FROM pointing WHERE frame = ? AND kernels = ?",
                                  (frame, tag)).fetchone() is None


# SPICE errors that say something of the run, not of the frame: a kernel file that could not be opened or was swapped
# under it (another build replacing the shared SPICE cache's copy), no logical unit or file slot left, a kernel not
# loaded. Stored as a frame's geometry, such an error was served to every later build as truth (11-17: 31 frames of the
# benchmark geometry held "SpiceFILEOPENFAIL ... reconnect logical unit" and drew unplaced). A frame's own answers stay
# errors: no coverage at its time (SPKINSUFFDATA, NOFRAMECONNECT), a target SPICE cannot name, a body behind the camera.
TRANSIENT_SPICE = ("FILEOPENFAIL", "NOMOREUNITS", "TOOMANYFILES", "NOSUCHFILE", "NOLOADEDFILES", "FILEREADFAILED",
                   "DAFNOSUCHHANDLE", "FILARCHMISMATCH", "reconnect logical unit", "MemoryError", "OSError",
                   "PermissionError", "FileNotFoundError")


# SPICE errors for a moment the loaded kernels do not cover (failures.COVERAGE): the kernel set's, worked out again on
# each fill of the cache (build_geometry_cache), never the frame's answer for good
COVERAGE_SPICE = ("SPKINSUFFDATA", "CKINSUFFDATA", "NOFRAMECONNECT", "FRAMEDATANOTFOUND", "NOTINPOINTING", "NOPOINTING")


def coverage_error(error):
    """Whether an error (or its stored text) says the kernels miss the frame's moment (COVERAGE_SPICE)."""
    text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    return any(t in text for t in COVERAGE_SPICE)


def transient(error):
    """Whether an error (an exception or its stored text) is the run's, not the frame's (TRANSIENT_SPICE): worked out
    again, never stored."""
    text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    return any(t in text for t in TRANSIENT_SPICE)


def _known(target):
    try:
        sp.bodn2c(target)
        return True
    except Exception:
        return False


def _store_rows(rows):
    db = _geometry_db()
    db.execute("BEGIN")
    db.executemany("INSERT OR REPLACE INTO target VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    db.executemany("INSERT OR REPLACE INTO pointing VALUES (?, ?)",
                   [(row[0], pointing_tag(row[0])) for row in rows if pointing_tag(row[0]) is not None])
    # (a frame stored with the mission kernels' own pointing loses any tag kept from extra kernels it was worked out
    # with before: left, the row said those kernels and the frame stayed stale for ever, stale_frames)
    db.executemany("DELETE FROM pointing WHERE frame = ?", [(row[0],) for row in rows if pointing_tag(row[0]) is None])
    db.execute("COMMIT")


def _store_seen(rows):
    if rows:
        db = _seen_db()
        db.execute("BEGIN")
        db.executemany("INSERT OR REPLACE INTO seen VALUES (?, ?, ?, ?)", rows)
        db.execute("COMMIT")


def _row(frame, target_loc=None, geometry=None, error=None):
    if error is not None:
        return (frame, GEOMETRY_VERSION, None, None, None, None, None, None, None, None, str(error)[:300])
    return (frame, GEOMETRY_VERSION, *map(float, target_loc), float(geometry["et"]), geometry["camera"],
            geometry["target"], float(geometry["scale"]), None)


"""
How much a shift worked out at the scale scale (find_target's pixel_scale, SPICE's pinhole camera) grows on a frame
of camera (a NAIF frame name) as the pipeline draws it: a WAC frame corrected by CISSCAL's geometric correction
(geometric_correction.py, the "geom" step) is a pinhole camera of focal length F_LINEAR (200.956 mm) where the
instrument kernel has 200.77 mm, so its pixels are LINEAR_SCALE / scale of SPICE's. 1 for the NAC, and for a WAC frame
the request leaves uncorrected. info = the frame's label (its shutter state), or None to ask only the request's steps.
"""
def linear_ratio(camera, scale, info=None):
    if camera != CAMERA_FRAMES["WAC"] or not scale:
        return 1.0
    import geometric_correction as gc
    if info is not None:
        on = gc.active(info)
    else:
        import calibration as cal
        on = cal.step("calibrate") and cal.step("geom")
    return gc.LINEAR_SCALE / float(scale) if on else 1.0


"""
find_target's answer [x, y, z, angle] for label on the frame as the pipeline draws it (linear_ratio): the shift and
label.geometry's scale grown for a corrected WAC frame. The cache keeps SPICE's own answer, so it stays good with the
"geom" step on or off.
"""
def linearized(label, target_loc):
    g = getattr(label, "geometry", None)
    if target_loc is None or not g:
        return target_loc
    ratio = linear_ratio(g.get("camera"), g.get("scale"), label.info)
    if ratio == 1.0:
        return target_loc
    label.geometry = dict(g, scale=float(g["scale"]) * ratio)
    return [target_loc[0] * ratio, target_loc[1] * ratio, *target_loc[2:]]


"""
find_target through the cache: the cached answer, or find_target's (kernels for the frame's
year must be loaded then; load_year is called first to load them) added to the cache, on the frame
as the pipeline draws it (linearized)
"""
def find_target_cached(label, load_year=None):
    target_loc = cached_target(label)
    if target_loc is None:
        with SPICE_LOCK:
            target_loc = _work_out(label, load_year)
    return linearized(label, shown_place(label, target_loc))


def _work_out(label, load_year):
    """(find_target_cached, under SPICE_LOCK) find_target's answer for label, worked out with its year's kernels and
    stored in the cache, failures too (but not the run's own, transient)."""
    if load_year:
        load_year()
    try:
        try:
            target_loc = find_target(label, False, "graphs")
        except Exception as e:
            if not transient(e):
                raise
            # (the run's failure: once more with the year's kernels unloaded and loaded afresh, not on the same
            # handles: label_handler's load_year does nothing for the year already loaded unless forced)
            if load_year:
                try:
                    load_year(force=True)
                except TypeError:   # (a loader without force)
                    unload_kernels()
                    load_year()
            target_loc = find_target(label, False, "graphs")
    except Exception as e:
        if GEOMETRY_CACHE and not transient(e):
            _store_rows([_row(frame_id(label), error=f"{type(e).__name__}: {e}")])
        raise
    if GEOMETRY_CACHE:
        _store_rows([_row(frame_id(label), target_loc, label.geometry)])
    return target_loc


"""
find_target's answer target_loc for label (the archive's target) made the place of the body the frame shows instead
(shown_targets; with no cache, worked out here with the frame's kernels loaded, shown_body over bodies_in_frame), with
label.geometry's target and the label's TARGET_NAME that body. target_loc as it is for a frame that shows its target.
"""
def shown_place(label, target_loc):
    target = label.geometry["target"]
    if GEOMETRY_CACHE:
        hit = shown_targets().get(frame_id(label))
        found = (hit[0], -hit[1], -hit[2], None, hit[3]) if hit else None
    else:
        km = _radius_km(target)
        radius = km / target_loc[2] * label.geometry["scale"] if km and target_loc[2] else None
        found = None
        if radius is not None and radius <= SEEN_RADIUS:
            try:
                found = shown_body(radius, bodies_in_frame(label.geometry["et"], label.geometry["camera"], target))
            except Exception:   # noqa: BLE001  (no other body worked out: the frame keeps its target)
                found = None
    if not found:
        return target_loc
    label.info.setdefault("ARCHIVE_TARGET_NAME", label.info.get("TARGET_NAME"))
    label.info["TARGET_NAME"] = found[0]
    label.geometry["target"] = found[0]
    return [-found[1], -found[2], found[4], target_loc[3]]


"""
Fills the geometry cache for every frame in Image_index.csv, a year at a time: the year's
kernels are loaded once, then find_target runs on each of its frames from the index's
IMAGE_MID_TIME, camera and target (the same fields find_target reads from a label).
Frames already cached are skipped, so it can be stopped and run again; frames the USGS Titan
kernels cover are worked out again once after those kernels are added (--usgs-titan does only them).
"""
def build_geometry_cache(years=None, target=None, usgs_only=False, frames=None):
    import contextlib
    import io
    import time
    import types
    import pandas as pd
    index = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Image_index.csv"),
                        usecols=["path", "IMAGE_MID_TIME", "INSTRUMENT_ID", "TARGET_NAME"], low_memory=False)
    index = index[index["path"].notna() & index["IMAGE_MID_TIME"].notna()]
    if target:
        index = index[index["TARGET_NAME"] == target]
    index = index.assign(year=index["IMAGE_MID_TIME"].str[:4].astype(int), day=index["IMAGE_MID_TIME"].str[5:8].astype(int),
                         frame=index["path"].str.rsplit("/", n=1).str[-1].str.split(".").str[0])
    # label_handler.auto_center loads the kernels of the year of IMAGE_TIME (shutter close), which
    # can be the next year for a frame taken in the last seconds of a year; those are left to it
    index = index[~((index["day"] >= 365) & (index["IMAGE_MID_TIME"].str[9:11] == "23"))]
    cached = list(_geometry_db().execute("SELECT frame, error FROM target WHERE version = ?", (GEOMETRY_VERSION,)))
    # frames whose archive target SPICE cannot name, not yet worked out by the seen rule (seen_body)
    seen = {f for f, in _seen_db().execute("SELECT frame FROM seen WHERE version = ?", (SEEN_VERSION,))}
    unnamed = {frame for frame, error in cached if error and UNKNOWN_NAME in error} - seen
    # frames that failed because SPICE didn't know their target's name, which is registered now (CATALOG_NAMES)
    retry = set(index.loc[index["TARGET_NAME"].isin(CATALOG_NAMES), "frame"]) & {
        frame for frame, error in cached if error and UNKNOWN_NAME in error}
    # frames the USGS Titan kernels cover that were worked out before they were added
    # and the frames the ISS neighbours CK covers: each worked out again until kept with its kernels' tag
    # and the frames of the Jupiter SPK's span: each worked out again until kept with its kernels' tag (pointing_tag)
    usgs = usgs_titan_frames()
    stored = dict(_geometry_db().execute("SELECT frame, kernels FROM pointing"))
    retry |= {f for f in usgs | iss_neighbours_frames() | jupiter_frames() if stored.get(f) != pointing_tag(f)}
    if usgs_only:
        index = index[index["frame"].isin(usgs)]
    if frames is not None:
        # (a refresh of some frames, refresh_stale: those, each worked out again)
        index = index[index["frame"].isin(set(frames))]
        retry |= set(frames)
    # rows holding a failure of the run that stored them (transient), not the frame's answer: worked out again
    retry |= {frame for frame, error in cached if error and transient(error)}
    # ... and rows holding a coverage failure (a kernel missing the moment: SPKINSUFFDATA, no pointing): the kernel
    # set changes (spice_extra, a new meta-kernel), and a stored failure outlived its cause for ever: 6 2010 MUTUALEVE
    # Janus/Prometheus frames kept SPKINSUFFDATA from an older kernel set the 2010 kernels cover (12-12). Few frames,
    # each a quick SPICE call; one still failing is stored again
    retry |= {frame for frame, error in cached if error and coverage_error(error)}
    done = {frame for frame, _ in cached} - retry - unnamed
    for year, rows in index.groupby("year"):
        if years and year not in years:
            continue
        rows = rows[~rows["frame"].isin(done)]
        if rows.empty:
            continue
        start = time.time()
        with contextlib.redirect_stdout(io.StringIO()):
            unload_kernels()
            load_kernels(year, year)
        loaded = time.time() - start
        out, seen_rows = [], []
        for frame, mid, camera, name in zip(rows["frame"], rows["IMAGE_MID_TIME"], rows["INSTRUMENT_ID"], rows["TARGET_NAME"]):
            label = types.SimpleNamespace(info={"path": frame + ".png", "IMAGE_MID_TIME": mid, "TARGET_NAME": name,
                                                "INSTRUMENT_NAME": "WIDE ANGLE CAMERA" if camera == "ISSWA" else "NARROW ANGLE CAMERA"})
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    out.append(_row(frame, find_target(label, False, "graphs"), label.geometry))
            except Exception as e:
                error = f"{type(e).__name__}: {e}"
                if transient(error):
                    # (the run's failure, not the frame's: once more with the year's kernels loaded afresh; still
                    # failing, it is left out and worked out by the next fill)
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            unload_kernels()
                            load_kernels(year, year)
                            out.append(_row(frame, find_target(label, False, "graphs"), label.geometry))
                        continue
                    except Exception as e2:   # noqa: BLE001
                        error = f"{type(e2).__name__}: {e2}"
                        if transient(error):
                            print(f"{frame}: {error[:120]} (not stored)", flush=True)
                            continue
                body = None
                if UNKNOWN_NAME in error:
                    # an archive target SPICE cannot name: the body the frame shows and its place on it (seen_body),
                    # kept aside; the frame stays unplaced unless its whole group is relabelled (_place_seen)
                    place = None
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            body = seen_body(label)
                            if body:
                                label.info["TARGET_NAME"] = body
                                place = json.dumps(_row(frame, find_target(label, False, "graphs"), label.geometry))
                    except Exception as e2:   # noqa: BLE001
                        body, error = None, f"{error}; seen: {type(e2).__name__}: {e2}"
                    seen_rows.append((frame, SEEN_VERSION, body or "", place))
                out.append(_row(frame, error=error))
            if len(out) >= 5000:
                _store_rows(out)
                out = []
        _store_rows(out)
        _store_seen(seen_rows)
        seen_rows = []
        print(f"{year}: {len(rows)} frames in {time.time() - start:.0f} s (kernels {loaded:.0f} s)", flush=True)
    unload_kernels()
    _place_seen()


def _seen_groups(seen):
    """The frames of seen ({frame: body}) that are relabelled: those of each (archive target, observation, camera)
    group of the index every frame of which is in seen with one body, its observation no star-tracking one."""
    group, members, out = _index_groups(), {}, {}
    for f, g in group.items():
        members.setdefault(g, []).append(f)
    for g in {group.get(f) for f in seen}:
        frames = members.get(g, ())
        if not g or _tracks_star(g[1]):
            continue
        if frames and all(f in seen for f in frames) and len({seen[f] for f in frames}) == 1:
            out.update((f, seen[f]) for f in frames)
    return out


def _place_seen():
    """Writes the target row of every frame _seen_groups relabels (the place on its body that the seen table keeps),
    and an unplaced row for every other frame the seen rule looked at: a frame whose group is not relabelled (its
    frames see different bodies or none, a star-tracking observation) is never centred on a body nor grouped with it,
    as before the rule."""
    db = _seen_db()
    rows = list(db.execute("SELECT frame, body, place FROM seen WHERE version = ?", (SEEN_VERSION,)))
    relabel = _seen_groups({f: b for f, b, place in rows if b and place})
    placed = [tuple(json.loads(place)) for f, b, place in rows if f in relabel]
    unplaced = [_row(f, error=f"{UNKNOWN_NAME}; seen: {b or 'nothing'}, its group not relabelled")
                for f, b, place in rows if f not in relabel]
    _store_rows(placed + unplaced)
    print(f"seen rule: {len(placed)} frames placed on the body they show, {len(unplaced)} left unplaced", flush=True)


def stale_frames():
    """Frames whose stored place was worked out with other pointing than the current code's (pointing_tag): a USGS
    or ISS neighbours frame stored untagged or under an earlier kernel's tag, or a frame stored with extra kernels that
    no longer give its pointing. Read as they are, they gave a pass a different plan in the first build after a
    pointing change than in every later one, whose tiles had worked the frames out again meanwhile (cached_target):
    Titan 108TI REGMAP001's angle -1.5669 against -1.5711, 11-17. Read only; [] without a cache."""
    if geometry_off():
        return []
    db = _geometry_db()
    stored = dict(db.execute("SELECT frame, kernels FROM pointing"))
    placed = {f for f, in db.execute("SELECT frame FROM target WHERE version = ?", (GEOMETRY_VERSION,))}   # (rows held)
    tagged = usgs_titan_frames() | iss_neighbours_frames() | jupiter_frames()
    out = [f for f in tagged if f in placed and stored.get(f) != pointing_tag(f)]
    out += [f for f, k in stored.items() if f not in tagged and k is not None and f in placed]
    return sorted(set(out))


def refresh_stale(quiet=False):
    """Works out again, with the current pointing, every frame stale_frames lists, and stores them: run once by the
    process that starts a build, before anything reads the cache to group or plan passes (prebuild.main, the frame
    server, image_bench's private copy), so a pass plans the same in its first build and every later one. One writer
    at a time: the refresh holds a lock beside the cache file (a second process waits, then finds nothing stale). The
    count worked out again; 0 when nothing was stale."""
    if not stale_frames():
        return 0
    import fcntl
    with open(GEOMETRY_CACHE + ".refresh.lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            stale = stale_frames()   # (again: another process may have refreshed them while this one waited)
            if stale:
                if not quiet:
                    print(f"geometry: {len(stale)} frames stored with other pointing than this code's, worked out again",
                          flush=True)
                build_geometry_cache(frames=stale)
                # a stale frame the fill cannot work out (not in the index, or in a year's last seconds, which it leaves
                # to find_target_cached): its rows dropped, so it is worked out on demand with this code's pointing
                # instead of listed again at every start
                left = set(stale) & set(stale_frames())
                if left:
                    db = _geometry_db()
                    db.execute("BEGIN")
                    db.executemany("DELETE FROM target WHERE frame = ?", [(f,) for f in left])
                    db.executemany("DELETE FROM pointing WHERE frame = ?", [(f,) for f in left])
                    db.execute("COMMIT")
                    if not quiet:
                        print(f"geometry: {len(left)} of them not worked out by the fill, left to be worked out on demand",
                              flush=True)
            return len(stale)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


"""
Works out again every frame the geometry cache holds as behind the camera, with its label's exposure: the fill knows
no exposures (it looks only POINTING_SLACK past the middle), and rows from before exposure_pointing never looked. A
frame whose pointing during its exposure has the target in front is stored placed; the rest keep their error. Run
once on a cache filled before 2026-11-09 (`python bootleg_autonav.py geometry --behind`); 247 rows, 2 placed.
"""
def recheck_behind():
    import contextlib
    import io
    import pandas as pd
    import label_handler
    rows = [f for f, in _geometry_db().execute("SELECT frame FROM target WHERE version = ? AND error LIKE ?",
                                               (GEOMETRY_VERSION, "%is behind the camera%"))]
    index = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Image_index.csv"),
                        usecols=["path"], low_memory=False)
    paths = {os.path.basename(p).split(".")[0]: p for p in index["path"].dropna()}
    out, placed, years = [], 0, {}
    for frame in rows:
        if frame not in paths:
            continue
        label = label_handler.label(paths[frame], as_png=True)
        years.setdefault(int(label.info["IMAGE_TIME"][:4]), []).append(label)
    for year, labels in sorted(years.items()):
        with contextlib.redirect_stdout(io.StringIO()):
            unload_kernels()
            load_kernels(year, year)
        for label in labels:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    out.append(_row(frame_id(label), find_target(label, False, "graphs"), label.geometry))
                placed += 1
                print(f"placed {frame_id(label)}", flush=True)
            except Exception as e:
                if not transient(e):
                    out.append(_row(frame_id(label), error=f"{type(e).__name__}: {e}"))
    _store_rows(out)
    unload_kernels()
    print(f"{len(out)} behind-the-camera frames worked out again, {placed} placed", flush=True)


"""
The other bodies in each frame, beside its target: where SPICE puts every Saturn moon (NAIF 601-653), Saturn and
Jupiter whose disk touches the frame, kept in the geometry cache's bodies table, so a movie's stabilization can be
held on its target when a second moon is in the picture (obs_mosaic.steady_chain: Sam 2026-11-04, a moon transiting
another pulled the stabilization off the target and back). One row per body in the frame: x, y where its centre is
from the CCD's centre (full resolution pixels, the camera's own axes, as find_target projects it), r its radius
(pixels, the PCK's mean radius over the distance) and km its distance, so which is in front is known; a frame worked out with no body in it but its target has one row
with body '' so it reads as done. Filled by `python bootleg_autonav.py bodies`, a year of kernels at a time, for the
frames the target table places.
"""
BODIES_VERSION = 1
BODY_CODES = [699, 599] + list(range(601, 654))
BODY_MARGIN = 0.1   # of a frame: a body this far past the frame's edge is listed too (a limb coming in)


def _bodies_db():
    db = _geometry_db()
    db.execute("CREATE TABLE IF NOT EXISTS bodies (frame TEXT, version INTEGER, body TEXT, x REAL, y REAL, r REAL, km REAL)")
    db.execute("CREATE INDEX IF NOT EXISTS bodies_frame ON bodies (frame)")
    return db


_radii = {}


def _mean_radius(code):
    if code not in _radii:
        try:
            _radii[code] = float(np.mean(sp.bodvcd(code, "RADII", 3)[1]))
        except Exception:
            _radii[code] = None
    return _radii[code]


def bodies_in_frame(et, frame, target):
    """[(body, x, y, r, km)] for every body of BODY_CODES but target whose disk touches the frame (BODY_MARGIN round
    it) at et seen by camera frame: x, y its centre from the CCD's centre (full resolution pixels, camera axes), r its
    radius in pixels, km its distance. Kernels for et must be loaded."""
    cam = sp.pxform("J2000", frame, et)
    scale = pixel_scale(frame)
    reach = FULL_FRAME / 2 * (1 + 2 * BODY_MARGIN)
    out = []
    for code in BODY_CODES:
        try:
            name = sp.bodc2n(code)
        except Exception:
            continue
        if name == target:
            continue
        radius = _mean_radius(code)
        if not radius:
            continue
        try:
            position, _ = sp.spkpos(str(code), et, "J2000", ABCORR, "CASSINI")
        except Exception:
            continue
        vector = sp.mxv(cam, position)
        if vector[2] <= 0:
            continue
        sample, line = project(vector, scale)
        r = radius / sp.vnorm(position) * scale
        x, y = sample - CCD_CENTER, line - CCD_CENTER
        if max(abs(x), abs(y)) - r <= reach:
            out.append((name, float(x), float(y), float(r), float(sp.vnorm(position))))
    return out


"""
The body a frame whose archive target SPICE cannot name looks at (Sam 2026-11-16): 33,773 frames of the mission are
filed under SKY (28,196), UNK (4,336), NONE, DARKSKY or a star, so find_target cannot place them, and they were never
grouped into passes, centred, or played as movies and mosaics, though many look at Saturn's rings, Saturn or a moon
(a VIMS ring stare, ISS_237RI_0PHASEC001_VIMS, all UNK). seen_body works out what such a frame shows, from where
SPICE points the camera: the body shown_body would take (the biggest disk at least SHOWN_RADIUS px that the frame has
whole), else Saturn when the frame looks at its rings (a ray through the frame meets Saturn's equatorial plane between
its cloud tops and RING_KM: the main rings, the F ring), else nothing (a star field, a calibration). The fill
(build_geometry_cache) keeps the answer in the seen table and places the frame on that body in the target table, as it
places any frame on its target; shown_targets then makes it a picture of that body, when every frame of its
observation's archive target and camera sees the same one (a pass is never split).
"""
SEEN_VERSION = 2       # 2: each frame's place on its body kept (place), written only for relabelled groups
RING_KM = 140500.0     # km from Saturn's centre: the F ring's outer edge, the furthest the seen rule counts as rings
SATURN_EQ_KM = 60268.0
SEEN_GRID = 9          # rays a side through the frame, looked at for the rings


def _seen_db():
    db = _geometry_db()
    # place: the target row (JSON) find_target gives the frame on that body, written to the target table only for the
    # groups that are relabelled (_place_seen)
    db.execute("CREATE TABLE IF NOT EXISTS seen (frame TEXT PRIMARY KEY, version INTEGER, body TEXT, place TEXT)")
    if "place" not in {row[1] for row in db.execute("PRAGMA table_info(seen)")}:
        # (a seen table from before places were kept: its rows have none, and are worked out again, SEEN_VERSION)
        db.execute("ALTER TABLE seen ADD COLUMN place TEXT")
    return db


def _tracks_star(observation):
    """Whether an observation follows a star (its name's target code ST: a stellar occultation, the camera riding on
    UVIS or VIMS as the star crosses the rings): its frames keep their archive target, the star, though they look at
    the rings (098ST URBETCRU001 drawn as Saturn's made a mosaic of a thin streak, one sliver of ring a frame)."""
    import re
    return bool(re.match(r"^[A-Z]+_(?:C\d+|\d{3}|\d{2}[A-Z]|000)ST_", str(observation or "")))


def _rings_in_frame(et, frame):
    """Whether a ray through the frame (SEEN_GRID x SEEN_GRID of them, corners and middle included) meets Saturn's
    equatorial plane in front of the camera between SATURN_EQ_KM and RING_KM from its centre. Kernels for et loaded."""
    position, _ = sp.spkpos("CASSINI", et, "IAU_SATURN", "NONE", "SATURN")
    rotate = sp.pxform(frame, "IAU_SATURN", et)
    scale = pixel_scale(frame)
    steps = np.linspace(0, FULL_FRAME - 1, SEEN_GRID)
    for sample in steps:
        for line in steps:
            ray = sp.mxv(rotate, [(CCD_CENTER - sample) / scale, (CCD_CENTER - line) / scale, 1.0])
            if abs(ray[2]) < 1e-12:
                continue
            t = -position[2] / ray[2]
            if t <= 0:
                continue
            if SATURN_EQ_KM < math.hypot(position[0] + t * ray[0], position[1] + t * ray[1]) <= RING_KM:
                return True
    return False


def seen_body(label):
    """The body a frame whose archive target SPICE cannot name shows (the rule above), or None. Kernels for its
    year loaded."""
    et, frame = image_et(label), camera_frame(label)
    try:
        sp.pxform("J2000", frame, et)
    except Exception:   # noqa: BLE001  (no pointing at the middle: the exposure's, as find_target looks for it)
        found = exposure_pointing(et, frame, exposure_s(label))
        if found is None:
            return None
        et = found[0]
    hit = shown_body(0.0, bodies_in_frame(et, frame, None))
    if hit:
        return hit[0]
    return "SATURN" if _rings_in_frame(et, frame) else None


def bodies_of(ids):
    """{frame id: [(body, x, y, r, km)]} from the bodies table, for the frames ids that were worked out ([] for one
    with no other body in it): every body but the one the frame shows (its target, or shown_targets'); a frame not
    worked out is left out. On the frame as it is drawn, as stacking.places
    reads the target's shift: a WAC frame's x, y and r grown by its geometric correction (linear_ratio)."""
    if geometry_off():
        return {}
    db, out = _bodies_db(), {}
    for k in range(0, len(ids), 900):
        part = ids[k:k + 900]
        for frame, body, x, y, r, km, camera, scale in db.execute(
                f"SELECT b.frame, b.body, b.x, b.y, b.r, b.km, t.camera, t.scale FROM bodies b LEFT JOIN target t "
                f"ON t.frame = b.frame AND t.version = ? WHERE b.version = ? AND b.frame IN ({','.join('?' * len(part))})",
                (GEOMETRY_VERSION, BODIES_VERSION, *part)):
            got = out.setdefault(frame, [])
            if body:
                k_ = linear_ratio(camera, scale)
                got.append((body, x * k_, y * k_, r * k_, km))
    shown = shown_targets()
    moved = [f for f in out if f in shown]
    if moved:
        # a frame that shows another body than its target (shown_targets) is drawn round that body: the archive's
        # target is one of the others
        for frame, target, x, y, z, camera, scale in db.execute(
                f"SELECT frame, target, x, y, z, camera, scale FROM target WHERE version = ? "
                f"AND frame IN ({','.join('?' * len(moved))})", (GEOMETRY_VERSION, *moved)):
            k_, km = linear_ratio(camera, scale), _radius_km(target)
            out[frame] = [b for b in out[frame] if b[0] != shown[frame][0]] + \
                         [(target, -x * k_, -y * k_, (km / z * scale if km else 0.0) * k_, z)]
    return out


"""
The body a frame shows, when it is not the archive's target (Sam 2026-11-12: a few clear filter frames of the Saturn
approach looked unprocessed, as if nothing centred them). A frame whose target's disk is SEEN_RADIUS px or less in
radius (a moon a pixel or two across: the satellite searches ISS_C42OT_SATELLORB001/002, the storm watches' RIDER frames
on a small moon, a mutual event's far moon) is a picture of the biggest body SPICE puts on it, when that body's disk is
SHOWN_RADIUS px or more and the frame has it whole (Saturn, a third of the frame wide). It is centred, turned, grouped
into passes and calibrated as one (label.TARGET_NAME, reel's index, stacking.places, cached_target, bodies_of), where
centring on the dot moved the picture a few pixels and left Saturn cut at its edge, and a storm watch's frame of Saturn
was not centred at all (its moon too small to centre on). A frame that cuts its biggest disk (Saturn's limb filling a
WAC frame, its centre at the edge; Saturn filling the frame behind a moon) keeps its target: centred on that body, most
of the view would be empty, and a smaller body is not what the frame shows. The archive's target is kept as the label's
ARCHIVE_TARGET_NAME. Read from the geometry cache's target and bodies tables (find_target's and bodies_in_frame's
answers, which stay SPICE's own for the archive's target), so it needs the bodies table filled. Over the mission
(2026-11-12) 665 of 407,795 placed frames: most on Saturn, the rest on Rhea, Dione, Enceladus, Mimas, Tethys and Titan.
"""
SEEN_RADIUS = 2.0     # px: a disk this small is a dot (a cosmic ray hit or a star is as big); nothing to centre on
SHOWN_RADIUS = 12.0   # px: a disk at least this big (24 px across) is a body the picture shows (an 8 px moon in a
                      # corner of a frame full of rings, N1480613061_1, is not what it shows)


def shown_body(radius, others):
    """The body (one of others, bodies_in_frame's (body, x, y, r, km)) a frame shows instead of its target, whose disk
    is radius px in radius (None: of no known size), or None when the frame shows its target."""
    if radius is None or radius > SEEN_RADIUS:
        return None
    seen = [b for b in others if b[0] and b[3] is not None and b[3] >= SHOWN_RADIUS]
    if not seen:
        return None
    biggest = max(seen, key=lambda b: b[3])
    # the biggest disk on the frame, when the frame has it whole (one it cuts, Saturn filling the frame behind a moon,
    # is what the frame shows, and no centring helps)
    return biggest if max(abs(biggest[1]), abs(biggest[2])) + biggest[3] <= FULL_FRAME / 2 else None


def _radius_km(target):
    """The target's mean radius (km): the frame server's table (obs_mosaic.RADIUS) where it has the target, else
    SPICE's (kernels loaded), else None, the same in the frame server and the batch pipeline."""
    try:
        import obs_mosaic
        km = obs_mosaic.RADIUS.get(target)
    except ImportError:
        km = None
    if km:
        return km
    try:
        return _mean_radius(sp.bodn2c(target))
    except Exception:   # noqa: BLE001  (no kernels loaded, or a target SPICE does not know: no size)
        return None


_shown = None          # (bodies table's size, answer)
_shown_checked = 0.0
_shown_lock = threading.Lock()
SHOWN_RECHECK = 60     # s between looks at whether the bodies table grew (a cache filled while a server runs)


def _index_groups():
    """{frame: (archive target, observation, camera)} from Image_index.csv."""
    import pandas as pd
    index = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Image_index.csv"),
                        usecols=["path", "TARGET_NAME", "OBSERVATION_ID", "INSTRUMENT_ID"], low_memory=False)
    index = index[index["path"].notna()]
    ids = [p.rsplit("/", 1)[-1].split(".")[0] for p in index["path"].tolist()]
    return dict(zip(ids, zip(index["TARGET_NAME"].tolist(), index["OBSERVATION_ID"].tolist(),
                             index["INSTRUMENT_ID"].tolist())))


def shown_targets():
    """{frame: (body, x, y, z)} for every frame of the geometry cache that shows another body than its target
    (shown_body): the body, the shift that centres it (find_target's x, y, SPICE's own pixels) and its distance (km).
    Decided for each observation's frames of one archive target and camera together (a pass): all of them that SPICE
    places show the same body, or none is relabelled, so a sweep that cuts Saturn on some frames is never split into
    two passes nor its colour sets broken (15 such groups, 52 frames, over the mission). Read again when the bodies
    table has grown (looked at every SHOWN_RECHECK s), so a server started before it was filled agrees with a later
    pre-build."""
    global _shown, _shown_checked
    import time
    if _shown is not None and time.monotonic() - _shown_checked < SHOWN_RECHECK:
        return _shown[1]
    with _shown_lock:
        if _shown is not None and time.monotonic() - _shown_checked < SHOWN_RECHECK:
            return _shown[1]
        if geometry_off():
            return {}
        db = _bodies_db()
        _seen_db()
        size = (db.execute("SELECT max(rowid) FROM bodies").fetchone()[0] or 0,
                db.execute("SELECT max(rowid) FROM seen").fetchone()[0] or 0)
        _shown_checked = time.monotonic()
        if _shown is not None and _shown[0] == size:
            return _shown[1]
        rows = {}
        for frame, target, z, scale, body, x, y, r, km in db.execute(
                "SELECT t.frame, t.target, t.z, t.scale, b.body, b.x, b.y, b.r, b.km FROM bodies b JOIN target t "
                "ON t.frame = b.frame AND t.version = ? WHERE b.version = ? AND t.error IS NULL AND b.r >= ?",
                (GEOMETRY_VERSION, BODIES_VERSION, SHOWN_RADIUS)):
            rows.setdefault(frame, [target, z, scale, []])[3].append((body, x, y, r, km))
        found, sizes = {}, {}
        for frame, (target, z, scale, others) in rows.items():
            if target not in sizes:
                sizes[target] = _radius_km(target)
            km = sizes[target]
            hit = shown_body(km / z * scale if km and z and scale else None, others)
            if hit:
                found[frame] = (hit[0], -hit[1], -hit[2], hit[4])
        # frames whose archive target SPICE cannot name, placed on the body they show (seen_body): relabelled when
        # every frame of their observation's archive target and camera shows the same body
        seen = {}
        for frame, body, x, y, z in db.execute(
                "SELECT s.frame, s.body, t.x, t.y, t.z FROM seen s JOIN target t ON t.frame = s.frame AND t.version = ? "
                "WHERE s.version = ? AND s.body != '' AND t.error IS NULL AND t.target = s.body",
                (GEOMETRY_VERSION, SEEN_VERSION)):
            # the target row was worked out on the seen body (t.target = s.body): its x, y are find_target's own shift
            # already, as this table gives it, kept as they are (the bodies table's x, y above are where a body sits
            # on the frame, the shift's negative). Until 2026-12-12 these were negated too, so every one of these
            # frames' pictures moved its body away from the middle by twice its offset (N1383182086_1, Jupiter
            # 2001-10-31, at the left edge instead of the middle)
            seen[frame] = (body, x, y, z)
        # (only _place_seen's relabelled groups are placed; checked again, as the fill may have run on another rule)
        out = {f: seen[f] for f in _seen_groups({f: v[0] for f, v in seen.items()})} if seen else {}
        if found:
            group = _index_groups()
            placed = {f for f, in db.execute("SELECT frame FROM target WHERE version = ? AND error IS NULL",
                                             (GEOMETRY_VERSION,))}
            members = {}
            for f, g in group.items():
                members.setdefault(g, []).append(f)
            for g in {group.get(f) for f in found}:
                frames = [f for f in members.get(g, ()) if f in placed]
                if frames and all(f in found for f in frames) and len({found[f][0] for f in frames}) == 1:
                    out.update((f, found[f]) for f in frames)
        _shown = (size, out)
        return out


def relabel(label):
    """Makes label a picture of the body its frame shows (shown_targets): TARGET_NAME that body, the archive's
    target kept as ARCHIVE_TARGET_NAME. Nothing for a frame that shows its target."""
    if not GEOMETRY_CACHE or "TARGET_NAME" not in label.info:
        return
    hit = shown_targets().get(frame_id(label))
    if hit and label.info["TARGET_NAME"] != hit[0]:
        label.info.setdefault("ARCHIVE_TARGET_NAME", label.info["TARGET_NAME"])
        label.info["TARGET_NAME"] = hit[0]


def build_bodies_cache(years=None, observations=None):
    """Fills the bodies table for every frame the target table places (or only those of the observations named),
    a year of kernels at a time; frames already in it are skipped, so it can be stopped and run again."""
    import contextlib
    import io
    import time
    import pandas as pd
    index = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "Image_index.csv"),
                        usecols=["path", "IMAGE_MID_TIME", "OBSERVATION_ID"], low_memory=False)
    index = index[index["path"].notna() & index["IMAGE_MID_TIME"].notna()]
    if observations:
        index = index[index["OBSERVATION_ID"].isin(observations)]
    index = index.assign(year=index["IMAGE_MID_TIME"].str[:4].astype(int),
                         frame=index["path"].str.rsplit("/", n=1).str[-1].str.split(".").str[0])
    db = _bodies_db()
    placed = {f: (et, cam, tgt) for f, et, cam, tgt in db.execute(
        "SELECT frame, et, camera, target FROM target WHERE version = ? AND error IS NULL", (GEOMETRY_VERSION,))}
    done = {f for (f,) in db.execute("SELECT DISTINCT frame FROM bodies WHERE version = ?", (BODIES_VERSION,))}
    for year, rows in index.groupby("year"):
        if years and year not in years:
            continue
        frames = [f for f in rows["frame"] if f in placed and f not in done]
        if not frames:
            continue
        start = time.time()
        with contextlib.redirect_stdout(io.StringIO()):
            unload_kernels()
            load_kernels(year, year)
        loaded = time.time() - start
        out = []
        for f in frames:
            et, cam, tgt = placed[f]
            try:
                found = bodies_in_frame(et, cam, tgt)
            except Exception:
                continue   # (no pointing for it this year's kernels hold: left for another run)
            out += [(f, BODIES_VERSION, *b) for b in found] or [(f, BODIES_VERSION, "", None, None, None, None)]
            if len(out) >= 5000:
                db.execute("BEGIN")
                db.executemany("INSERT INTO bodies VALUES (?, ?, ?, ?, ?, ?, ?)", out)
                db.execute("COMMIT")
                out = []
        db.execute("BEGIN")
        db.executemany("INSERT INTO bodies VALUES (?, ?, ?, ?, ?, ?, ?)", out)
        db.execute("COMMIT")
        print(f"{year}: {len(frames)} frames in {time.time() - start:.0f} s (kernels {loaded:.0f} s)", flush=True)
    unload_kernels()


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Fills the geometry cache (CASSINI_GEOMETRY_CACHE) from Image_index.csv")
    ap.add_argument("what", choices=["geometry", "bodies"])
    ap.add_argument("--years", help="e.g. 2005 or 2004-2017 (default: every year)")
    ap.add_argument("--target", help="only frames of this target, e.g. ENCELADUS")
    ap.add_argument("--observations", nargs="*", help="bodies: only the frames of these OBSERVATION_IDs")
    ap.add_argument("--usgs-titan", action="store_true", help="only the frames the USGS Titan kernels cover")
    ap.add_argument("--stale", action="store_true", help="geometry: work out again only the frames stored with other "
                    "pointing than this code's (refresh_stale)")
    ap.add_argument("--behind", action="store_true", help="geometry: work out again the frames cached as behind the "
                    "camera, with their labels' exposures (recheck_behind)")
    args = ap.parse_args()
    if not GEOMETRY_CACHE:
        ap.error("set CASSINI_GEOMETRY_CACHE to the cache file, e.g. /Volumes/SAM_IAC_PHOTO/cassini-work/archives/geometry-usgs.sqlite")
    years = None
    if args.years:
        first, _, last = args.years.partition("-")
        years = set(range(int(first), int(last or first) + 1))
    if args.what == "bodies":
        build_bodies_cache(years, args.observations)
    else:
        if args.usgs_titan and not usgs_titan_frames():
            ap.error(f"no USGS Titan kernels in {USGS_TITAN_DIR} (or CASSINI_USGS_TITAN=0)")
        if args.stale:
            print(f"{refresh_stale()} frames worked out again")
        elif args.behind:
            recheck_behind()
        else:
            build_geometry_cache(years, args.target, args.usgs_titan)
