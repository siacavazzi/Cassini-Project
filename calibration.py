# -*- coding: utf-8 -*-
"""
Radiometric calibration of the Cassini ISS frames.

The PNGs in the dataset are not raw camera data. The PDS transform tool that made them
stretched every frame on its own so its darkest pixel became 0 and its brightest 254,
which throws away the exposure time, the gain and how sensitive each filter is. Put
three of those frames together as R, G and B and every channel is stretched to full
brightness no matter what the camera actually saw, so the colors come out wrong (and a
single cosmic ray hit can make a whole channel go dark).

This module undoes the stretch where the PNG still allows it and then follows the
CISSCAL pipeline (Porco et al. 2004, West et al. 2010, Knowles et al. 2020) as far as
the label allows:

  1. undo the PNG stretch (only possible for 8 bit "TABLE" frames, and for 12 bit
     frames whose brightest and darkest pixels are less than 254 DN apart)
  2. undo the camera's 12 -> 8 bit square root table
  3. subtract the bias: fitted down the frame from the overclocked pixels in each line's
     prefix where the archive has them (overclock_bias), else BIAS_STRIP_MEAN (as CISSCAL 4,
     also for 8-bit table frames under 12 e-/DN), and the 2 Hz noise (horizontal banding)
     line by line (the "twohz" step): measured from the frame's own background where it has
     enough (CISSCAL's image mean method, cisscal_noise.image_hum; the "twohzsky" step, also on
     the 8-bit low gain and lossy frames CISSCAL leaves alone), else from the same overclocks
     (CISSCAL's default, cisscal_noise.two_hz)
  4. subtract the dark current (dark_current.py; the "dark" step), then replace the
     anti-blooming bright/dark pixel pairs (cisscal_noise.bright_dark; the "pairs" step)
  5. correct the camera's nonlinearity (CISSCAL's linearize tables, by gain state)
  6. divide by the exposure time, corrected for the shutter offset
  7. take the flat field out: dust rings, mottle and the ground calibration's flat
     (flat_field.py, CISSCAL's own maps; the "flat" step, Settings > Processing)
     and put the detector's hot and dead pixels back to the sky round them
     (dark_current.repair_hot, the camera team's lists and maps measured from the archive;
     the "hotpix" step)
  8. scale by the gain state, the pixel summation and the sensor's decline over time
  9. divide by the filter's sensitivity to sunlight (filter_calibration.csv) and the
     distance from the sun, giving I/F

Not done: bit weights (the converter's uneven steps, under 1 DN, mostly lost in the 8-bit
archive). The 2 Hz and pixel pair steps come from CISSCAL 4.1's IDL (ISIS's cisscal leaves
them out); CISSCAL's optional image-mean 2 Hz method is not ported (its default is the
overclocks).

Frames that can't be unstretched return None and the caller keeps the old behavior.
"""
import collections
import contextlib
import functools
import contextvars
import datetime
import gzip
import json
import math
import os
import re
import threading

import cv2
import numpy as np

import cisscal_noise as cn
import dark_current as dc
import data_source as ds
import flat_field as ff
import geometric_correction as gc


# Inverse of the camera's 12 -> 8 bit table, from CISSCAL calib/lut/lut.tab
# (Appendix F1 of the ISS Ground Calibration Report)
LUT = np.array([
    1, 3, 5, 7, 9, 11, 14, 16, 19, 22, 25, 28, 31, 35, 38, 42, 46, 49, 53, 57, 61,
    65, 70, 74, 79, 83, 88, 93, 98, 103, 108, 113, 119, 125, 130, 136, 142, 148,
    154, 160, 166, 173, 179, 186, 193, 199, 206, 213, 221, 228, 236, 243, 251, 259,
    267, 275, 283, 291, 299, 307, 316, 324, 333, 342, 351, 360, 369, 379, 388, 398,
    407, 417, 427, 437, 447, 457, 467, 478, 488, 499, 509, 520, 531, 542, 554, 565,
    576, 588, 600, 611, 623, 635, 647, 659, 672, 684, 697, 709, 722, 735, 747, 761,
    774, 787, 801, 814, 828, 842, 856, 870, 884, 898, 912, 926, 941, 955, 970, 985,
    1000, 1015, 1030, 1045, 1061, 1076, 1092, 1108, 1124, 1140, 1156, 1172, 1188,
    1204, 1221, 1237, 1254, 1271, 1288, 1305, 1322, 1339, 1357, 1374, 1392, 1410,
    1428, 1446, 1464, 1482, 1500, 1518, 1537, 1555, 1574, 1593, 1612, 1631, 1650,
    1669, 1689, 1708, 1728, 1748, 1768, 1788, 1808, 1828, 1848, 1868, 1889, 1909,
    1930, 1951, 1971, 1993, 2014, 2035, 2057, 2078, 2100, 2121, 2143, 2165, 2187,
    2209, 2232, 2254, 2276, 2299, 2322, 2344, 2367, 2390, 2413, 2437, 2460, 2484,
    2507, 2531, 2555, 2579, 2603, 2627, 2651, 2676, 2700, 2725, 2749, 2774, 2799,
    2824, 2849, 2874, 2900, 2925, 2951, 2977, 3003, 3029, 3055, 3081, 3107, 3133,
    3160, 3186, 3213, 3239, 3266, 3293, 3321, 3348, 3375, 3403, 3430, 3458, 3486,
    3514, 3542, 3570, 3598, 3627, 3655, 3684, 3712, 3741, 3770, 3799, 3828, 3857,
    3887, 3916, 3946, 3976, 4005, 4035, 4065, 4095], dtype=np.float64)

# Gain state from GAIN_MODE_ID, and each state's gain relative to state 2 (CISSCAL
# cassimg__dntoelectrons.pro). filter_calibration.csv is for state 2.
GAIN_STATES = {"215": 0, "95": 1, "29": 2, "12": 3}
GAIN_RATIOS = {
    "ISSNA": [0.135386, 0.309569, 1.0, 2.357285],
    "ISSWA": [0.125446, 0.290637, 1.0, 2.360374],
}

# Nonlinearity (CISSCAL calib/linearize/<camera><gain state>.lut, cassimg_linearise.pro): at each tabulated DN
# (bias taken out) the factor the DN is multiplied by; between them linear, for every whole DN 0-4095
LINEARITY_TABLES = {
    "ISSNA": [
        [(0.0, 0.958), (75.0, 0.958), (221.7, 0.972), (294.2, 0.977), (366.6, 0.98), (440.4, 0.979),
         (855.1, 1.008), (1351.2, 0.957), (1522.0, 0.944), (1766.9, 0.976), (2012.0, 1.071), (2288.3, 1.13),
         (2819.3, 1.121), (3496.7, 1.068), (4096.0, 1.08)],
        [(0.0, 0.987), (121.4, 0.987), (200.3, 0.997), (281.1, 0.995), (401.4, 0.995), (801.9, 0.996),
         (1201.5, 0.997), (1439.5, 0.999), (1755.4, 1.001), (2068.9, 1.004), (2534.9, 1.008), (2997.4, 1.013),
         (3603.9, 1.02), (4096.0, 1.024)],
        [(0.0, 0.974), (34.8, 0.974), (102.7, 0.99), (203.3, 1.0), (272.0, 0.997), (407.8, 0.997), (815.1, 0.998),
         (1221.9, 0.998), (1493.0, 0.999), (1757.1, 1.003), (2165.0, 1.002), (2565.4, 1.004), (3092.6, 1.008),
         (3741.8, 1.014), (4096.0, 1.017)],
        [(0.0, 0.986), (71.6, 0.986), (212.7, 0.997), (282.8, 0.999), (354.0, 0.998), (423.4, 1.001),
         (849.8, 0.998), (1273.8, 0.998), (1415.4, 0.998), (1697.5, 0.999), (2118.3, 1.001), (2537.5, 1.002),
         (3091.9, 1.005), (3640.4, 1.009), (4096.0, 1.011)]],
    "ISSWA": [
        [(0.0, 0.885), (55.3, 0.885), (153.5, 0.957), (250.7, 0.976), (300.5, 0.977), (694.9, 0.986),
         (1167.7, 1.006), (1472.7, 0.997), (1805.8, 0.976), (2430.6, 1.047), (2844.5, 1.101), (3405.9, 1.092),
         (4096.0, 1.168)],
        [(0.0, 0.839), (30.3, 0.839), (182.4, 0.977), (257.6, 0.988), (359.6, 0.991), (765.0, 0.998),
         (1118.5, 1.001), (1619.2, 1.006), (1917.9, 1.009), (2312.8, 1.012), (2803.6, 1.017), (3384.3, 1.023),
         (4096.0, 1.029)],
        [(0.0, 0.915), (21.8, 0.915), (121.2, 0.985), (240.3, 0.994), (320.1, 0.995), (598.8, 0.997),
         (1034.9, 1.0), (1509.9, 1.002), (1827.8, 1.002), (2219.6, 1.004), (2687.7, 1.007), (3231.7, 1.01),
         (3902.4, 1.02), (4096.0, 1.02)],
        [(0.0, 0.895), (47.2, 0.895), (131.4, 0.965), (256.5, 0.989), (340.8, 0.992), (760.7, 1.0),
         (1012.1, 1.002), (1514.2, 1.005), (1848.6, 1.006), (2183.0, 1.007), (2681.0, 1.009), (3177.4, 1.011),
         (3830.6, 1.015), (4096.0, 1.016)]],
}
LINEARITY = {}


def linearity(camera, state):
    """Factor for every whole DN 0-4095 (index), for the camera and gain state (CISSCAL's Linearize)."""
    key = (camera, state)
    if key not in LINEARITY:
        dn, c = zip(*LINEARITY_TABLES[camera][state])
        LINEARITY[key] = np.interp(np.arange(4096), dn, c)
    return LINEARITY[key]


# Light collected by a summed pixel compared to a full resolution one
SUM_FACTORS = {"FULL": 1.0, "SUM2": 0.25, "SUM4": 0.0625}

# Shutter offset in ms (CISSCAL cassimg__dividebyexpot.pro): a constant from the 2013
# Rhea calibration plus a small slope across the frame, fit to offset/*fm_so_p5.
SHUTTER_OFFSET = {"ISSNA": 2.75, "ISSWA": 2.67}
SHUTTER_SLOPE = {"ISSNA": (0.1409, -0.1896), "ISSWA": (-0.5339, -0.6368)}  # first, last sample

# Sensitivity decline over the mission (Knowles et al. 2020, cassimg__sensvstime.pro)
SENSITIVITY = {"ISSNA": (1.89457e-10, 1.47036e9), "ISSWA": (9.28360e-11, 1.51463e9)}

# Orbits for the distance from the sun: semi-major axis (AU), eccentricity, a perihelion date
ORBITS = {
    "JUPITER": (5.2026, 0.0484, datetime.datetime(1999, 5, 20), 11.862),
    "SATURN": (9.5549, 0.0555, datetime.datetime(2003, 7, 26), 29.457),
    # the bodies of the cruise, which are not at Jupiter (sun_distance's rule for a target without an orbit before
    # 2003): the Moon's 56 frames of 1999-08-18 were calibrated 24 times too bright in I/F, Venus's 24 of 1999-06-24
    # 47 times (its clouds at I/F 36), Masursky's 106 of 2000-01-23 3.6 times. Earth's and Venus's elements as SPICE
    # has them at the flybys (within 0.1% of its distances there); the Moon is at Earth's
    "EARTH": (1.00000, 0.01674, datetime.datetime(1999, 1, 3), 1.00001),
    "MOON": (1.00000, 0.01674, datetime.datetime(1999, 1, 3), 1.00001),
    "VENUS": (0.72333, 0.00678, datetime.datetime(1999, 4, 20), 0.61520),
    # asteroid 2685 Masursky has no ephemeris in the mission's kernels: its distance on the day Cassini passed it,
    # 1.6 million km off (Cassini's own from SPICE), as a circle
    "MASURSKY": (2.617, 0.0, datetime.datetime(2000, 1, 23), 1.0),
}

_filters = None


def filter_table():
    global _filters
    if _filters is None:
        # filled in its own dict and only then published: the threads that calibrate a pass's first frames at once
        # (obs_mosaic.pass_scale's pool) saw a half-filled table, found no factor for their filter and dropped the frame
        # (calibrate None): the MacBook's 269RI_HIPHASEFB001 plan without its first IR3 frame (2026-11-09)
        table = {}
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filter_calibration.csv")
        with open(path) as f:
            next(f)
            for line in f:
                camera, filters, wavelength, factor, k = line.strip().split(",")
                table[(camera, filters)] = float(k)
        _filters = table
    return _filters


def _value(info, key, default=None):
    value = info.get(key, default)
    if value is None:
        return default
    return str(value).replace('"', "").replace("<DEGC>", "")


def _filters_of(info):
    names = _value(info, "FILTER_NAME", "").strip("()").split(",")
    return [n.strip() for n in names]


"""
Distance between the sun and Saturn (or Jupiter, during the flyby) in AU, from a simple
Kepler orbit. Good to well under a percent, which is plenty here.
"""
def sun_distance(info):
    target = _value(info, "TARGET_NAME", "")
    time = _value(info, "IMAGE_TIME", "")
    try:
        date = datetime.datetime.strptime(time.replace("Z", "")[:17], "%Y-%jT%H:%M:%S")
    except ValueError:
        return None
    if target != "SATURN" and _value(info, "TARGET_DESC", "").upper().startswith("SATURN"):
        # the label says what the picture is of: a frame named for another body with an orbit of its own but described
        # as Saturn's ("Saturn-Rings": Earth seen through the rings in 2013 and 2017, a dot in a picture of the rings)
        # is lit at Saturn's distance, as it always was
        target = "SATURN"
    elif target not in ORBITS:
        # Cassini spent the mission at Saturn, and was near Jupiter only in 2000-2001
        target = "JUPITER" if date.year < 2003 else "SATURN"
    a, e, perihelion, period = ORBITS[target]
    mean_anomaly = 2 * math.pi * ((date - perihelion).days / 365.25 / period % 1)
    E = mean_anomaly
    for _ in range(20):
        E = E - (E - e * math.sin(E) - mean_anomaly) / (1 - e * math.cos(E))
    return a * (1 - e * math.cos(E))


"""
Finds how many DN the frame spanned before it was stretched to 0-254.

A frame that spanned D DN can only have the 254 / D spaced levels round(k * 254 / D)
in its PNG, so the smallest D whose levels contain every level in the PNG is the span.
Returns None if the PNG has no gaps (the span was 254 DN or more).
"""
def recover_span(png):
    levels = np.unique(png)
    if len(levels) < 16:
        return None
    for span in range(len(levels) - 1, 254):
        # level k lands on round_half_up(k * 254 / span), done in integers so
        # halves are exact (a float tolerance let span 252 cover all 255 values)
        k = np.arange(span + 1)
        allowed = (2 * k * 254 + span) // (2 * span)
        if np.isin(levels, allowed).all():
            return span
    return None


"""
Turns a stretched PNG back into the camera's DN, or None if that can't be done.
image = optional image on the same scale as png (a resized or stacked version of it)
to convert instead of png itself
"""
def unstretch(png, info, image=None):
    conversion = _value(info, "DATA_CONVERSION_TYPE", "")
    if conversion not in ("TABLE", "12BIT") and original_values(png, info) is None:
        return None  # 8LSB frames only kept the low 8 bits (and the archive only their stretched PNG)
    if ds.lut8():
        # the lean archive keeps the camera's codes (or the frame's original is at hand), so nothing has to be guessed
        if image is None:
            return full_values(png, info)
        low, high = value_range(png, info)
        return np.asarray(image, dtype=np.float64) * (high - low) / 254.0 + low
    png = np.asarray(png, dtype=np.float64)
    span = recover_span(png)
    if span is None:
        if conversion != "TABLE":
            return None
        span = 254  # a TABLE frame spans at most 255 DN, so 254 is within 1 DN
    elif conversion == "12BIT" and len(np.unique(png)) < 0.75 * (span + 1):
        # too few levels to trust the gaps: a sparse frame with a big span can
        # leave gaps that happen to fit a small one
        return None

    # The darkest pixel's DN is unknown, but dark sky sits at the bias level, so put
    # the darkest 0.1% of the frame there
    bias = float(_value(info, "BIAS_STRIP_MEAN", "0"))
    offset = np.floor(png * span / 254.0 + 0.5)
    darkest = bias - np.percentile(offset, 0.1)
    if conversion == "TABLE":
        darkest = min(max(darkest, 0), 255 - span)
    if image is not None:
        offset = np.asarray(image, dtype=np.float64) * span / 254.0
    return offset + int(darkest)


"""
unstretch of each of the 256 codes (CODES) of a lean archive frame's 8-bit image, or of its PNG when image is None:
what unstretch gives a pixel of that code, to look the pixels up in (_lookup)
"""
def _unstretch_codes(png, info, image=None):
    if image is not None:
        return unstretch(png, info, CODES)
    if _value(info, "DATA_CONVERSION_TYPE", "") not in ("TABLE", "12BIT"):
        return None
    return stored_values(CODES, info)


"""
Lean archive (helper programs/convert_archive.py) only: what the camera sent for each
pixel, from the 8-bit codes in the PNG. TABLE frames were sent as the codes themselves,
12BIT frames as DN, which the archive squeezed into the same codes.
"""
def stored_values(codes, info):
    codes = np.asarray(codes)
    if _value(info, "DATA_CONVERSION_TYPE", "") == "12BIT":
        return LUT[codes]
    return codes.astype(np.float64)


# every 8-bit code, for working a per pixel step out once per code instead of once per pixel (_lookup)
CODES = np.arange(256, dtype=np.uint8)


"""
Lean archive only: the smallest and largest of stored_values(codes, info), from the codes' own smallest and largest
(both conversions keep the codes' order), so a frame's million pixels are not turned into floats just for two numbers
"""
def stored_range(codes, info):
    codes = np.asarray(codes)
    if codes.dtype != np.uint8 or not codes.size:
        stored = stored_values(codes, info)
        return stored.min(), stored.max()
    values = stored_values(CODES, info)
    return values[codes.min()], values[codes.max()]


"""
table[codes] for 8-bit codes: what a per pixel step gives each of the 256 codes (table, worked out on CODES with the
step's own arithmetic, so the same numbers), looked up for every pixel; cv2.LUT does that ten times quicker than numpy
"""
def _lookup(codes, table):
    if codes.ndim == 2 or (codes.ndim == 3 and codes.shape[2] in (3, 4)):
        return cv2.LUT(np.ascontiguousarray(codes), np.ascontiguousarray(table))
    return table[codes]


"""
Lean archive only: stretches a frame of codes min..max -> 0..254 the way the old
dataset PNGs were, so code written for those still sees the same images.
8LSB frames were copied from the old PNGs and are returned as they are.
"""
def display_stretch(codes, info):
    if _value(info, "DATA_CONVERSION_TYPE", "") not in ("TABLE", "12BIT"):
        return codes
    codes = np.asarray(codes)
    if codes.dtype != np.uint8 or not codes.size:
        stored = stored_values(codes, info)
        low, span = stored.min(), stored.max() - stored.min()
        if span <= 0:
            return np.zeros_like(codes)
        return np.floor((stored - low) * 254.0 / span + 0.5).astype(np.uint8)
    low, high = stored_range(codes, info)
    span = high - low
    if span <= 0:
        return np.zeros_like(codes)
    # the stretch of each code (the codes outside the frame's range are held to it: they are never looked up)
    stored = np.clip(stored_values(CODES, info), low, high)
    return _lookup(codes, np.floor((stored - low) * 254.0 / span + 0.5).astype(np.uint8))


ORIGINAL_CONVERSIONS = ("12BIT", "8LSB")   # the frames the lean archive could not keep at full depth (original_values)


"""
Lean archive only: a 12BIT frame's true 12-bit DN where an original of it is at hand (data_source.original_dn: the
frames re-downloaded from the PDS, CASSINI_ORIGINALS), as float64 on the frame's own grid, else None: the lean archive
squeezed every 12BIT frame to 256 square-root codes (stored_values), a few DN apart in the dark and 16 at the top.
Also an 8LSB frame's (the camera sent the low 8 bits of each DN, for a faint scene): the archive has only the old
stretched PNG of it, which can't be calibrated (unstretch), its original can.
"""
def original_values(codes, info):
    if not ds.lut8() or _value(info, "DATA_CONVERSION_TYPE", "") not in ORIGINAL_CONVERSIONS:
        return None
    original = ds.original_dn(info.get("path"), np.shape(codes))
    if original is None:
        return None
    top = 4095 if _value(info, "DATA_CONVERSION_TYPE", "") == "12BIT" else 255
    if original.min() < 0 or original.max() > top:
        return None   # (garbled at the source, N1517057759_9: -30277..25243; the stored codes are what there is)
    if top == 255 and _wrapped(original):
        return None   # an 8LSB frame whose DN went past 255 kept only their low 8 bits: not the light, left out as before
    if top == 4095 and not _same_codes(original, codes, info):
        return None   # not the frame the archive squeezed (a wrong or garbled file): the stored codes are what there is
    return original.astype(np.float64)


ORIGINAL_MIDS = (LUT[:-1] + LUT[1:]) / 2   # the lean archive's squeeze (helper programs/convert_archive.py encode)
_same = collections.OrderedDict()
_same_lock = threading.Lock()


def _same_codes(original, codes, info):
    """Whether a 12BIT frame's original squeezes to exactly its stored codes, as the lean archive made them (37 of 37
    comparison frames do): kept per frame for the last few asked (calibrate asks several times)."""
    key = (str(info.get("path")), id(original))
    with _same_lock:
        if key in _same:
            return _same[key]
    codes = np.asarray(codes)
    same = codes.dtype == np.uint8 and np.array_equal(np.searchsorted(ORIGINAL_MIDS, original).astype(np.uint8), codes)
    if not same:
        print(f"The original of {info.get('path')} doesn't squeeze to its stored codes: not used", flush=True)
    with _same_lock:
        _same[key] = same
        while len(_same) > 16:
            _same.popitem(last=False)
    return same


WRAP_JUMP = (200, 5e-4)   # an 8LSB frame wrapped past 255 DN: neighbouring pixels WRAP_JUMP[0] or more apart on over
                          # WRAP_JUMP[1] of the frame (a bright patch's edge drops from 255 to 0; the picture pipeline
                          # audit, 11-16: 301 of the 1,652 8LSB frames)


def _wrapped(dn):
    dn = np.asarray(dn, np.int32)
    jumps = (np.abs(np.diff(dn, axis=1)) >= WRAP_JUMP[0]).sum() + (np.abs(np.diff(dn, axis=0)) >= WRAP_JUMP[0]).sum()
    return jumps > WRAP_JUMP[1] * dn.size


"""
Lean archive only: what the camera sent for each pixel at full depth, the one input every picture is calibrated from
(depth_image): a 12BIT frame's original DN where there is one (original_values), else its stored codes mapped back to
DN (stored_values); a TABLE frame's codes, all the camera sent. codes = the frame's PNG as stored, info = its label.
"""
def full_values(codes, info):
    original = original_values(codes, info)
    return stored_values(codes, info) if original is None else original


"""
The smallest and largest of full_values(codes, info): the range depth_image puts on 0..254 and unstretch takes back
"""
def value_range(codes, info):
    original = original_values(codes, info)
    return stored_range(codes, info) if original is None else (float(original.min()), float(original.max()))


"""
The picture a frame is calibrated from (calibrate's image), at full depth: its stored values (full_values) on the
scale of its display stretch (display_stretch: the frame's darkest stored code 0, its brightest 254; or those of
scale = (low, high) in stored values: a repeat put on the scale of the frame it is stacked with), float32 and not
rounded, resized to 1024 px as label.resize_image resizes a summed frame. calibrate turns it back into the very values
(unstretch). The display copy (resize_image: 255 levels over the frame's range) is kept for aligning and matching
frames only: calibrated, its levels were up to 16 DN apart on a 12-bit frame with anything bright in it (a median of
14), and the darkest 60% of a plume frame went from 5 codes to 2 levels (picture pipeline audit, 11-16). Frames the
lean archive keeps no camera values for (8LSB, or the old dataset PNGs) are their display copy, as before.
codes = the frame's PNG as stored (gray)
"""
def depth_image(codes, info, scale=None):
    codes = np.asarray(codes)
    if codes.ndim == 3:
        codes = codes[..., 0]
    # (as label.resize_image sizes the display copy: by the label, and by the picture stored, smaller than its label
    # says on N1855753770_1, NASA's own IMG 256 x 256 under a 1024 line label: kept at 256, its I/F met the 1024 line
    # valid mask in load_aligned's line fill)
    small = int(_value(info, "LINES", "1024") or 1024) < 1024 or codes.shape[0] in (256, 512)   # (the camera's summed sizes)
    original = original_values(codes, info)
    if not ds.lut8() or (_value(info, "DATA_CONVERSION_TYPE", "") not in ("TABLE", "12BIT") and original is None):
        image = display_stretch(codes, info) if ds.lut8() else codes
        return cv2.resize(image, (1024, 1024), interpolation=cv2.INTER_AREA) if small else image
    low, high = value_range(codes, info) if scale is None else scale
    span = float(high - low)
    if span <= 0:
        image = np.zeros(codes.shape, np.float32)
    elif original is None:
        # per code, looked up (_lookup), as display_stretch does: the same numbers, not rounded
        table = ((stored_values(CODES, info) - low) * (254.0 / span)).astype(np.float32)
        image = table[codes] if codes.dtype == np.uint8 else ((stored_values(codes, info) - low) * (254.0 / span)).astype(np.float32)
    else:
        image = ((original - low) * (254.0 / span)).astype(np.float32)
    return cv2.resize(image, (1024, 1024), interpolation=cv2.INTER_AREA) if small else image


"""
The frame's bias level, in the units of its stored values (DN for 12BIT frames, codes for TABLE ones): its bias
strip's mean. A frame that lost lines in transmission can lose its bias strip with them (a strip mean of 0 or
below, as in the last frames of the 2006-12-04 spoke movie, -235): in the lean archive, dark sky sits at the bias
level, so the darkest 0.1% of the frame is taken instead, leaving out the lost lines (code 0).
"""
def bias_of(png, info):
    bias = float(_value(info, "BIAS_STRIP_MEAN", "0"))
    lossy = _value(info, "INST_CMPRS_TYPE", "").upper() == "LOSSY"
    if lossy and _fsw(info) <= 1.3:
        bias = 0  # the SIS: a lossy frame's strip mean is not valid with flight software 1.2 and 1.3
    if bias <= 0 and ds.lut8():
        stored = full_values(png, info)
        kept = stored[np.asarray(png) > 0]
        bias = float(np.percentile(kept, 0.1)) if kept.size else 0.0
    return bias


def _fsw(info):
    try:
        return float(_value(info, "FLIGHT_SOFTWARE_VERSION_ID", "0"))
    except ValueError:
        return 0.0


"""
The line-averaged overclocked pixels in DN, as cisscal's OverclockAvg gives them (ciss2isis ComputeOverclockAvg): the
two overclocked pixel sums each line's binary prefix carries (bytes 12-13 and 22-23, the lean archive's .prefix.gz),
averaged as the summing mode needs (one valid column before flight software 1.3), through the 12 -> 8 bit table for
TABLE frames, the first line taken from the second when it is over twice it. Returns (averages, kept): kept = the lines
whose overclocks can be used, leaving out lines lost in downlink (no valid pixels) and lines whose overclocks came down
garbled (OVERCLOCK_OUTLIER: more than 10 DN or 10 sigma from the frame's median; a partial downlink can keep a line's
count but not its prefix: N1413937500_2's line 129 reads -8,155 DN, which tilted the fitted bias by 36 DN down the
frame, a bright band at the top of a dark star field). Not as cisscal, which uses every line. None for a lossy frame
(cisscal reads no overclocks from those: they are corrupt) or when the prefixes aren't there.
"""
OVERCLOCK_OUTLIER = (10.0, 10.0)    # DN, robust sigmas: a line's overclock average further from the median than both
def overclock_avg(info):
    path = info.get("path")
    if not path or _value(info, "INST_CMPRS_TYPE", "").upper() == "LOSSY":
        return None
    base = str(path).split(".")[0]
    try:
        raw = gzip.decompress(ds.read_bytes(base + ".prefix.gz"))
    except Exception:
        return None
    lines = int(_value(info, "LINES", "0") or 0)
    if lines <= 0 or len(raw) % lines:
        return None
    prefix = np.frombuffer(raw, np.uint8).reshape(lines, -1)
    if prefix.shape[1] < 24:
        return None
    first = prefix[:, 12:14].copy().view(">i2")[:, 0].astype(np.float64)
    last = prefix[:, 22:24].copy().view(">i2")[:, 0].astype(np.float64)
    sums = {"FULL": 1, "SUM2": 2, "SUM4": 4}.get(_value(info, "INSTRUMENT_MODE_ID", "FULL"), 1)
    if _fsw(info) < 1.3:
        avg = last
    elif sums == 1:
        avg = (first / 2 + last / 6) / 2
    elif sums == 2:
        avg = (first + last / 3) / 2
    else:
        avg = (first + last) / 2
    if _value(info, "DATA_CONVERSION_TYPE") == "TABLE":
        avg = LUT[np.clip(avg, 0, 255).astype(np.int64)]
    kept = (prefix[:, 2].astype(int) * 256 + prefix[:, 3]) > 0
    if kept.sum() < 2:
        return None
    avg = avg.copy()
    if avg[0] > 2 * avg[1]:
        avg[0] = avg[1]
    middle = np.median(avg[kept])
    spread = 1.4826 * np.median(np.abs(avg[kept] - middle))
    kept &= np.abs(avg - middle) <= max(OVERCLOCK_OUTLIER[0], OVERCLOCK_OUTLIER[1] * spread)
    if kept.sum() < 2:
        return None
    return avg, kept


"""
CISSCAL's bias from the overclocked pixels (cassimg__debias.pro, cisscal ComputeBias, OverclockFit): a straight line
fitted down the frame to the kept lines' overclock averages (overclock_avg), the bias at each line. None where
CISSCAL 4 uses the strip mean instead: a lossy frame, an 8-bit table frame at a gain under 12 e-/DN (CISSCAL 4.0's
rule; its overclocks are too coarse after the table, cisscal_noise.table_low_gain), or no prefixes.
"""
def overclock_bias(info):
    if cn.table_low_gain(info):
        return None
    got = overclock_avg(info)
    if got is None:
        return None
    avg, kept = got
    n = np.arange(1, len(avg) + 1, dtype=np.float64)
    b, a = np.polyfit(n[kept], avg[kept], 1)
    return a + b * n


"""
The share of its plain frame's I/F a polarized colour frame calibrates to (sets_passes.polarized_share:
POLARIZED_SHARE, IR_POLARIZED_SHARE), or None for any other frame: a narrow-angle frame through P0, P60 or P120 and a
colour filter, or a wide-angle frame through a near-infrared band and IRP0 or IRP90, in an observation the index loaders
read as that band (sets_passes.polarized_index: stacking.load_index's "polarized" column).
"""
def polarized_share(info, camera):
    names = _filters_of(info)
    import stacking
    sp = stacking._sets_passes()
    if len(names) < 2 or sp.polarized_filter(camera, names[0], names[1]) is None:
        return None
    global _polarized
    if _polarized is None:
        idx = stacking.load_index()
        _polarized = ({stacking.frame_id(p) for p, u in zip(idx["path"].tolist(), idx["polarized"].tolist())
                       if u and isinstance(p, str)} if "polarized" in idx else set())
    frame = os.path.basename(str(info.get("path") or "")).split(".")[0]
    return sp.polarized_share(camera, names[0], names[1]) if frame in _polarized else None


"""
The band a polarized colour frame stands for (polarized_share's frames), or None: band_of's name for it.
"""
def polarized_band(info):
    camera = _value(info, "INSTRUMENT_ID", "")
    if not polarized_share(info, camera):
        return None
    import stacking
    names = _filters_of(info)
    return stacking._sets_passes().polarized_filter(camera, names[0], names[1])


_polarized = None   # the frame ids stacking.load_index reads as polarized colour frames (polarized_share)


"""
Calibrates one frame to I/F. Returns None if the frame can't be calibrated.
png = the frame's PNG as stored in the dataset
image = optional image on the same scale as png to calibrate instead (see unstretch)
"""
def calibrate(png, info, image=None, smooth=True, lost=None):
    # lost: for a summed frame whose picture still has the pixels it lost in downlink as stored (not filled yet), those
    # pixels at the camera's own size (label.valid_mask(camera=True), inverted): bridged before the frame is enlarged
    camera = _value(info, "INSTRUMENT_ID", "")
    names = _filters_of(info)
    if any(name.startswith(("P", "IRP")) for name in names):
        # polarizers use their clear filter's calibration, like CISSCAL
        if camera == "ISSNA":
            names[0] = "CL1"
        else:
            names[1] = "CL2"
    filters = "".join(names)
    k = filter_table().get((camera, filters))
    gain = _value(info, "GAIN_MODE_ID", "").split("ELECTRONS")[0].strip()
    mode = _value(info, "INSTRUMENT_MODE_ID", "FULL")
    exposure = float(_value(info, "EXPOSURE_DURATION", "0"))
    distance = sun_distance(info)
    if k is None or gain not in GAIN_STATES or mode not in SUM_FACTORS or exposure <= 0 or distance is None:
        return None

    # lean archive: every pixel of the 8-bit image (or PNG) is one of 256 codes, so the steps up to the shutter's
    # per column exposure are worked out for the 256 codes and looked up (_lookup): the same numbers, a third of the time
    pixels = np.asarray(png if image is None else image)
    # (a frame whose original is at hand is worked out per pixel: its values are not 256 codes)
    codes = (ds.lut8() and pixels.dtype == np.uint8 and pixels.ndim == 2 and np.asarray(png).size > 0
             and original_values(png, info) is None)
    dn = _unstretch_codes(png, info, image) if codes else unstretch(png, info, image)
    if dn is None:
        return None

    # CISSCAL's step 1, the bit weights: the camera's 12-bit converter's uneven steps (bitweighted), before the bias
    dn = bitweighted(dn, info)
    bias = bias_of(png, info)
    if _value(info, "DATA_CONVERSION_TYPE") == "TABLE":
        dn = np.interp(dn, np.arange(256), LUT)
        bias = LUT[int(min(max(bias, 0), 255))]
    dn = dn - bias
    # what changes from pixel to pixel before the nonlinearity: the overclocked pixels' bias, line by line, in place
    # of the strip mean, and the dark current (the "dark" step); with neither, every step up to the shutter is
    # worked out per code
    shape = pixels.shape if codes else dn.shape
    offset = None
    spots = None
    lines_bias = overclock_bias(info)
    sky = None
    if step("twohz"):
        # CISSCAL's 2 Hz noise, one value per line, taken off with the bias: measured from the frame's own background
        # where it has enough (cisscal_noise.image_hum, the "twohzsky" step; CISSCAL's image mean method, here also on
        # the 8-bit low gain and lossy frames CISSCAL leaves alone), else from the overclocked pixels (two_hz)
        hum = None
        full_size = shape == (int(_value(info, "LINES", "0") or 0), int(_value(info, "LINE_SAMPLES", "0") or 0))
        if step("twohzsky") and full_size:
            image = _lookup(pixels, dn) if codes else np.asarray(dn, dtype=np.float64)
            if lines_bias is not None:
                image = image - (lines_bias - bias)[:, None]
            # the zeros of the stored codes: the picture calibrated is their display stretch, whose zero is the
            # frame's darkest code, on a dark sky a good share of its pixels (taken for lost ones, they were left out
            # of the sky the noise is measured on, most on the lines the noise pulls down)
            raw = np.asarray(png)
            missing = cn.missing_pixels(raw if raw.shape == pixels.shape else pixels)
            measured = []
            hum = cn.image_hum(np.where(missing, 0.0, image), missing, info, dc.dark_dn(info), sky_out=measured)
            sky = measured[0] if measured else None
        if hum is None:
            got = overclock_avg(info)
            hum = cn.two_hz(info, *got) if got is not None else None
        if hum is not None:
            lines_bias = (lines_bias if lines_bias is not None else np.full(len(hum), float(bias))) + hum
    if lines_bias is not None:
        rows = np.interp(np.linspace(0, len(lines_bias) - 1, shape[0]), np.arange(len(lines_bias)), lines_bias)
        offset = (rows - bias)[:, None] * np.ones((1, shape[1]))
    if step("dark"):
        dark = dc.dark_for(info, shape)
        if dark is not None:
            if step("darksky"):
                # what the dark model leaves in the frame's own dark sky (dc.sky_residual, beyond CISSCAL)
                before = _lookup(pixels, dn) if codes else np.asarray(dn, np.float64)
                left = dc.sky_residual(before - (offset if offset is not None else 0.0) - dark)
                if left is not None:
                    dark = dark + left
            offset = dark.astype(np.float64) if offset is None else offset + dark
            spots = dc.dark_spots(info)
    if offset is not None:
        dn = (_lookup(pixels, dn) if codes else dn) - offset
        codes = False
    if step("pairs") and cn.wants_pairs(info) and shape == (int(_value(info, "LINES", "0") or 0),
                                                            int(_value(info, "LINE_SAMPLES", "0") or 0)):
        # CISSCAL's anti-blooming bright/dark pixel pairs (cisscal_noise.bright_dark), in DN after the dark
        full = _lookup(pixels, dn) if codes else dn
        fixed, count = cn.bright_dark(full)
        if count:
            dn, codes = fixed, False
    # CISSCAL's linearize: the factor for the whole DN below (a negative DN takes DN 0's)
    dn = dn * linearity(camera, GAIN_STATES[gain])[np.clip(dn, 0, 4095).astype(np.int64)]

    if _value(info, "SHUTTER_STATE_ID", "ENABLED") != "DISABLED":
        first, last = SHUTTER_SLOPE[camera]
        exposure = exposure - np.linspace(first, last, pixels.shape[1] if codes else dn.shape[1]) - SHUTTER_OFFSET[camera]
        exposure = np.maximum(exposure, 0.1)
    dn = dn * 1000.0
    per_second = (_lookup(pixels, dn) if codes else dn) / exposure
    if step("flat"):
        # dust rings, mottle and the flat field (flat_field.correction), at the image's own size
        flat = ff.correction_for(info, per_second.shape)
        if flat is not None:
            per_second *= flat
    if step("hotpix"):
        # (the pixels lost in downlink, raw 0 as the fill step takes them, left out of the repair's medians)
        raw = np.asarray(png if np.asarray(png).ndim == 2 else pixels)
        dc.repair_hot(per_second, info, spots, raw == 0 if raw.ndim == 2 else None)
    if smooth:
        per_second = deblock(per_second, pixels, info)
        if sky is not None and step("skysmooth") and (SKY_SMOOTH_ORIGINALS or not _smooth_off(info)):
            # on the stored codes (the image a picture is calibrated from is their display stretch, a code several
            # levels apart there)
            # (a frame with its original, when SKY_SMOOTH_ORIGINALS turns smoothing on for it: its true DN on the codes'
            # scale, fractional, so the smoothing's code-step tests see no steps the squeeze made)
            per_second = smooth_sky(per_second, _smooth_steps(png, info), sky, _value(info, "TARGET_NAME", "") in SKY_SLOPE_BODIES and _slopes.get())

    gain_ratio = GAIN_RATIOS[camera][GAIN_STATES[gain]]
    slope, start = SENSITIVITY[camera]
    try:
        image_number = float(_value(info, "IMAGE_NUMBER", "0"))
    except ValueError:
        image_number = 0
    sensitivity = 1 + slope * (image_number - start) if image_number > start else 1.0

    # per_second * k / gain_ratio * SUM_FACTORS[mode] * sensitivity * distance ** 2, in place (the same steps in the
    # same order) so a frame's worth of float64 is not made five more times
    per_second *= k
    per_second /= gain_ratio
    per_second *= SUM_FACTORS[mode]
    per_second *= sensitivity
    per_second *= distance ** 2
    # a polarized colour frame (sets_passes.polarized_index: a visible polarizer frame standing for its colour filter)
    # brought to its plain frame's I/F, so a set of them has a plain set's colour balance
    share = polarized_share(info, camera)
    if share:
        per_second /= share
    # a summed frame drawn at the picture's size comes this far as blocks, each of the camera's pixels repeated (every
    # step above works camera pixel by camera pixel on them): now enlarged smoothly from the camera's own pixels
    per_second = enlarged(per_second, info, lost, clipped_codes(png, info))
    # CISSCAL's step 11, the WAC's geometric distortion and per-filter focal length (geometric_correction.py; the
    # "geom" step), last as in CISSCAL: the frame resampled onto one straight grid for every filter
    if step("geom"):
        per_second = gc.correct(per_second, info)
    return per_second


SUMMED_ENLARGE = cv2.INTER_CUBIC   # how a summed frame's calibrated picture is enlarged from the camera's own pixels
                                   # (enlarged): bicubic. Sam's taste call 23 (2026-11-17), of three shown on nine frames:
                                   # each camera pixel a 2x2 or 4x4 block (as it was: stair steps along every limb and
                                   # ring edge, plain at 4x4), bilinear (soft), bicubic (C: keeps a little more edge
                                   # contrast, and goes slightly past its neighbors' brightness on 0.5 to 2% of pixels)


"""
A summed frame's calibrated picture enlarged smoothly. The camera summed its pixels 2x2 or 4x4 (512 or 256 lines:
181,430 frames, 41% of the archive), and the picture is drawn at 1024 px with each camera pixel repeated as a block
(depth_image, label.resize_image), which is what the calibration above works on: the bias and dark per camera line, hot
pixels and lost lines per camera pixel (enlarged smoothly before them, the repairs left short streaks). Here, after all
of them and before the geometric correction, the blocks are taken back to the camera's own pixels (each block's mean:
the flat field and the smoothing above vary inside one) and enlarged with SUMMED_ENLARGE. A frame at its own size (the
science TIFF's, a full size frame) is left as it is. Masks kept beside a frame (lost, saturated pixels) stay block shaped,
and the lost and the saturated pixels themselves keep the values they had: only what the camera measured is enlarged.
iof = the calibrated frame (2-D), info = its label; lost, clipped = its lost and its saturated pixels at the camera's
own size (label.valid_mask(camera=True) inverted, clipped_codes), or None
"""
def enlarged(iof, info, lost=None, clipped=None):
    s = summing_of(info)
    h, w = iof.shape[:2]
    if s <= 1 or iof.ndim != 2 or h % s or w % s or h != s * int(_value(info, "LINES", "0") or 0):
        return iof
    small = np.ascontiguousarray(iof).reshape(h // s, s, w // s, s).mean(axis=(1, 3))
    gone = None
    if lost is not None and np.shape(lost) == small.shape and np.any(lost):
        # the pixels lost in downlink (zeros, or garbage after a lost packet) bridged first: enlarged with them, a lost
        # line bled two camera pixels into the rows on each side of it, which the line fill that comes later (on
        # the picture, with its block shaped mask) does not reach (the Iapetus 049IA mosaic: a band of streaks)
        gone = np.asarray(lost, bool)
        small = bridged(small, gone)
    out = cv2.resize(small, (w, h), interpolation=SUMMED_ENLARGE)
    if clipped is not None and np.shape(clipped) == small.shape and np.any(clipped):
        # what the camera saturated is not a measurement, and enlarged with its neighbors it would put part of its
        # clipped value into them (the masks kept beside the frame are block shaped: a pixel beside a blown-out one
        # then reads half blown and counts as measured; the Grand Finale ring mosaics' clipped patches changed).
        # So the saturated camera pixels and the SUMMED_CLIPPED_NEAR round them (as far as the enlargement reaches)
        # stay as they were, blocks, fading into the enlarged picture over one camera pixel more
        side = 2 * (SUMMED_CLIPPED_NEAR + 1) + 1
        near = cv2.dilate(np.asarray(clipped, np.uint8), np.ones((side, side), np.uint8)).astype(np.float32)
        keep = np.clip(cv2.resize(near, (w, h), interpolation=cv2.INTER_LINEAR), 0, 1)
        out = keep * iof + (1 - keep) * out
    if gone is not None:
        # and the lost pixels themselves keep what they held (their blocks, as in a frame not enlarged): the bridge is
        # only there so that they do not bleed. Left bridged they changed what is measured on the frame before its
        # fills: a pass's black sits over its sky's fine structure (obs_mosaic.pass_scale's sky_tops), which counts
        # the lost pixels too, and without them it fell by a quarter to a half on the 4x4 filters of the Grand Finale
        # ring mosaics (269RI HIPHASEFB001: VIO 3.4e-4 to 1.5e-4, IR3 2.8e-4 to 2.1e-4), so the mosaic drew 14% brighter
        # with its faint rings and their seams lifted. With their own values back it is within 1% of what it was
        out = np.where(np.repeat(np.repeat(gone, s, 0), s, 1), iof, out)
    return out.astype(iof.dtype, copy=False)


SUMMED_CLIPPED_NEAR = 2   # camera pixels round a saturated one left as blocks (enlarged): the bicubic's reach


"""
The pixels of a frame's stored codes the camera saturated, at the codes' own size and as the frame was taken (saturated's
test on the codes, not moved by the geometric correction, which comes after enlarged), or None when codes is not the
frame's stored picture (a 2-D array)
"""
def clipped_codes(codes, info):
    codes = np.asarray(codes)
    if codes.ndim != 2 or not codes.size:
        return None
    if ds.lut8() and _value(info, "DATA_CONVERSION_TYPE", "") in ("TABLE", "12BIT"):
        top = 4095 if _value(info, "DATA_CONVERSION_TYPE", "") == "12BIT" else 255
        low, high = stored_range(codes, info)
        if high < top:
            return np.zeros(codes.shape, bool)
        if low >= top:
            return np.ones(codes.shape, bool)
        return codes >= 250
    return codes >= 254


"""
values (2-D) with its lost pixels (lost: True where lost) bridged down their columns: each from the nearest kept
pixels above and below it, in proportion to how near each is (the one there is, at a frame's top or bottom). A column
with nothing kept (a summed frame's first and last: label.valid_mask always counts them lost) is bridged along its
rows the same way, from the nearest pixels left and right that are kept or were bridged down their columns. (It took
the kept pixels' median: where a ring or a limb crosses the frame's edge that is the sky's value, and enlarged it put
a band 1 to 2 camera pixels wide, a fifth to a third too dark and then a tenth too bright, down the valid pixels beside
each edge: PR 566's review.) Only so they do not bleed when the frame is enlarged (enlarged): the picture's own fills
(image_correction.fill_lines, fill_invalid) still take them as lost and fill them their way.
"""
def bridged(values, lost):
    kept = ~np.asarray(lost, bool)
    if not kept.any():
        return values
    fill, found = _bridged_down(values, kept)
    if not found.all():
        # (every row has a pixel found: a kept pixel's whole column is)
        across, _ = _bridged_down(fill.T, found.T)
        fill = np.where(found, fill, across.T)
    return np.where(kept, values, fill)


def _bridged_down(values, kept):
    # (values with each pixel not kept taken down its column from the nearest kept ones, whether its column has one)
    h, w = values.shape
    rows = np.arange(h)[:, None]
    cols = np.broadcast_to(np.arange(w), (h, w))
    up = np.maximum.accumulate(np.where(kept, rows, -1), axis=0)                    # the nearest kept row above
    down = np.minimum.accumulate(np.where(kept, rows, h)[::-1], axis=0)[::-1]       # ... and below
    above, below = up >= 0, down < h
    a, b = values[np.clip(up, 0, h - 1), cols], values[np.clip(down, 0, h - 1), cols]
    t = (rows - up) / np.maximum(down - up, 1)
    fill = np.where(above & below, a + (b - a) * t, np.where(above, a, b))
    return np.where(kept, values, fill), above | below


"""
CISSCAL's bit weight correction (cisscal main.cpp BitweightCorrect, step 1 of Calibrate; ground calibration,
bitweight/<nac|wac>g<gain state><m10|p5|p25>_bwt.tab): each DN the camera's analog-to-digital converter gave, as the
level it truly stands for (its steps are not all one DN wide: up to about a tenth of a DN apart from it). As cisscal:
on frames neither lossy nor TABLE converted (12BIT and 8LSB), gain states 1 to 3 (none for 215 e/DN), the table chosen
by camera, gain state and front optics temperature (below -5 C m10, below 25 C p5, else p25), before the bias comes
off. dn = the frame's values (any shape, or the 256-code table calibrate works per code). Unchanged when the tables
are not there.
"""
def bitweighted(dn, info):
    if (_value(info, "INST_CMPRS_TYPE", "").upper() == "LOSSY"
            or _value(info, "DATA_CONVERSION_TYPE", "") not in ("12BIT", "8LSB")):
        return dn
    gain = GAIN_STATES.get(_value(info, "GAIN_MODE_ID", "").split("ELECTRONS")[0].strip())
    if not gain:
        return dn
    table = _bitweights(_value(info, "INSTRUMENT_ID", ""), gain, ff.temperature_name(info))
    return dn if table is None else np.interp(dn, np.arange(len(table), dtype=np.float64), table)


@functools.lru_cache(maxsize=None)
def _bitweights(camera, gain, temp):
    name = f"{'nac' if camera == 'ISSNA' else 'wac'}g{gain}{temp}_bwt.tab"
    path = os.path.join(ff.ROOT, "bitweight", name)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        text = f.read().split("\\begindata", 1)[-1]
    values = np.array([float(v) for v in re.split(r"[,\s]+", text) if v], np.float64)
    return values if len(values) == 4096 else None


LOSSY_RATIO = (6.0, 10.0)  # a lossy frame compressed more than LOSSY_RATIO[0] times has its compression blocks smoothed, all of
                     # LOSSY_SMOOTH from LOSSY_RATIO[1]: at 52 to 1 (the 2005-11-27 Enceladus plumes, 0.22 s) a faint glow is
                     # a staircase of flat 8 px blocks one code apart, which a picture stretched to show it draws as terraces.
                     # Full from 10 to 1 (20 until 11-16): at 10.7 to 1 a third of it left the dim rings of 103RI
                     # TDIFN45HP001 (W1613182176_1) in blocks a few codes apart, the darkest under the black, so they were
                     # drawn as ragged dark patches
LOSSY_SMOOTH = 4.0   # ... towards the frame blurred over this many pixels (sigma, at full resolution),
LOSSY_STEP = 2.5     # ... only where the stored codes are within this many of that blur, so the blocks' one-code steps go
                     # and edges, stars and real detail (more codes apart) stay as they were


"""
A heavily compressed lossy frame's blocks smoothed (LOSSY_RATIO): its brightness drawn towards its blur over
LOSSY_SMOOTH pixels where the stored codes are within LOSSY_STEP of theirs, in proportion. iof = the frame calibrated,
pixels = its codes (or a stacked picture on their scale), the same size
"""
def deblock(iof, pixels, info):
    if _value(info, "INST_CMPRS_TYPE", "").upper() != "LOSSY":
        return iof
    try:
        ratio = float(_value(info, "INST_CMPRS_RATIO", "0"))
    except ValueError:
        return iof
    share = min(max((ratio - LOSSY_RATIO[0]) / (LOSSY_RATIO[1] - LOSSY_RATIO[0]), 0.0), 1.0)
    pixels = np.asarray(pixels)
    if share <= 0 or pixels.shape != iof.shape:
        return iof
    sigma = LOSSY_SMOOTH * iof.shape[1] / 1024
    codes = pixels.astype(np.float32)
    near = np.abs(codes - cv2.GaussianBlur(codes, (0, 0), sigma)) / LOSSY_STEP
    weight = share * np.clip(1 - near, 0, 1)
    return iof + weight * (cv2.GaussianBlur(iof, (0, 0), sigma) - iof)


SKY_SMOOTH_ORIGINALS = False  # smooth_sky on a frame calibrated from its true 12-bit original (original_values): off. It keys
                           # on the archive's squeezed codes, and on the true DN (no code steps, the 2 Hz bands taken off
                           # by the twohz step) it only painted those codes' contours back in as terraces (2017 plume
                           # N1876463740_1, 11-16); TABLE frames (8-bit codes, all the camera sent) keep it
                           # ... decided per build, not per frame: with originals in use (CASSINI_ORIGINALS set) every
                           # 12BIT frame is left unsmoothed, also the few whose original is missing or rejected (a frame
                           # its download marked "check"), so no frame of a movie looks smoothed among unsmoothed ones


def _smooth_steps(png, info):
    """What smooth_sky measures a frame's code steps on: its stored codes, or with its original its true values on the
    codes' scale (fractional): a 12BIT frame's DN through the squeeze's table, an 8LSB frame's DN as they are (the camera's
    own 0-255 scale; through the 12-bit table they would sit within 0-53 and real detail read as steps)"""
    original = original_values(png, info)
    if original is None:
        return png
    if _value(info, "DATA_CONVERSION_TYPE", "") == "12BIT":
        return np.interp(original, LUT, np.arange(256.0)).astype(np.float32)
    return original.astype(np.float32)


def _smooth_off(info):
    return bool(ds.ORIGINALS) and not ds.ORIGINALS_OFF and _value(info, "DATA_CONVERSION_TYPE", "") in ORIGINAL_CONVERSIONS


SKY_SMOOTH = LOSSY_SMOOTH  # smooth_sky: the dark sky drawn towards its blur over this many pixels (sigma, at full resolution),
SKY_STEP = LOSSY_STEP      # ... where the stored codes are within this many of that blur, as deblock does
SKY_HOLE = 41              # ... with the holes in the dark sky up to about this many pixels across filled (stars)
SKY_RAMP = 60              # ... and over SKY_GLOW where its level rises half a code to a code or more over this many pixels
SKY_GLOW = 16              # ... (sigma, at full resolution): a glow's own slope
SKY_LEVEL = 20             # ... that level the stored codes blurred over this many pixels (sigma, at full resolution)
SKY_GLOW_TOP = 24          # ... and beyond the dark sky, where that glow is up to this many codes over the sky (fading out by twice it)
SKY_GLOW_MOVE = (1.0, 2.0) # ... but a glow pixel its smoothing would move further than this many codes from its own (from the
                           # first, none from the second) keeps its own: the glow's one-code steps move a code at most, a
                           # crescent's terminator, too steep for the blur, was pulled down to the edge of the smoothing and
                           # drawn as a hard line along it (Titan's color crescents, 2015-2017; Sam 11-14). Only on the
SKY_SLOPE_BODIES = ("TITAN",)   # frames of these targets: every other frame keeps the smoothing as it was (on all of them,
                           # the change moved Jupiter's approach movie's evening and ring movies' registration)
                           # The lift guard: on every frame SKY_GLOW_MOVE stops the smoothing lifting a pixel over its own codes
                           # (since 11-17): spread from a limb's soft edge 16 px into the faint sky beside it, it lifted the
                           # sky 0.04 -> 0.11 of white 10 px past Saturn's limb (N1469611288_1) while the edge pixels, kept
                           # out of it, stayed dark: a thin black gap, then a grainy halo fading out (Sam, 11-17). Guarding
                           # both ways on every frame moved movie registration (the 2005 Saturn movie, 57 px)
SKY_LINE = (32, 0.75)      # the glow's rise and reach are measured from each line's dark sky (its median over that line's
                           # pixels of the measured dark sky, with at least SKY_LINE[0] of them; a line with fewer takes the
                           # nearest lines') on a line less than SKY_LINE[1] dark sky, not the whole line's median: on a line mostly across Saturn that median is the
                           # body, so the limb, cloud belts and ring edges counted as faint glow and were smoothed over
                           # SKY_GLOW px (a second, darker limb about 10 px inside Saturn's; pipeline audit finding 12)


"""
The dark sky's one-code steps smoothed, on a frame whose 2 Hz noise was measured from its sky (calibrate's
"twohzsky"; the "skysmooth" step). A dark sky in the lean archive is a handful of codes (4 or 5 on the 2004 approach
frames): the 2 Hz noise shows in it as how many of a line's pixels sit a code up or down, so once each line's level is
taken off (right on average) the code most of a line's pixels share lands a fraction of a code higher or lower than
the next line's, and a picture stretched to show the sky draws those as the bands again. As deblock: the frame drawn
towards its blur over SKY_SMOOTH pixels where the stored codes are within SKY_STEP of theirs (stars, edges and real
detail, more codes apart, stay as they were), here only on the dark sky the 2 Hz noise was measured on
(cisscal_noise.dark_sky, its edge feathered over the same blur), and blurred over the steps alone. iof = the frame
calibrated, png = its stored codes, sky = that dark sky, all the same size.
"""
def smooth_sky(iof, png, sky, slopes=False):
    pixels = np.asarray(png)
    if pixels.shape != iof.shape or np.shape(sky) != iof.shape:
        return iof
    sigma = SKY_SMOOTH * iof.shape[1] / 1024
    codes = pixels.astype(np.float32)
    # fully smoothed up to a code from the blur (the steps themselves), less so on to SKY_STEP; the blur taken again
    # without what is further than that from the first one, so the sky round a star is measured against the sky's
    # own codes, not lifted by the star (it would keep its steps in a ring round every star)
    step = np.ones_like(codes)
    for _ in range(2):
        blur = cv2.GaussianBlur(codes * step, (0, 0), sigma) / np.maximum(cv2.GaussianBlur(step, (0, 0), sigma), 1e-6)
        step = np.clip(1 - (np.abs(codes - blur) - 1) / (SKY_STEP - 1), 0, 1).astype(np.float32)
    # the blur of the steps alone (a star, a cosmic ray or an edge left out of it, so none spreads a halo round itself)
    blur = cv2.GaussianBlur(iof * step, (0, 0), sigma) / np.maximum(cv2.GaussianBlur(step, (0, 0), sigma), 1e-6)
    # the sky with its small holes closed (a star, a cosmic ray and the margin the noise measurement leaves round
    # them), so the sky round a star is smoothed as the rest is and the star itself is kept by its own codes (step)
    area = cv2.morphologyEx(np.asarray(sky, dtype=np.uint8), cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (SKY_HOLE, SKY_HOLE)))
    weight = step * cv2.GaussianBlur(area.astype(np.float32), (0, 0), sigma)
    # a glow that rises a code within SKY_RAMP pixels (a plume's fan, a moon's halo) is smoothed over SKY_GLOW pixels
    # instead: its one-code steps are its brightness contours, tens of pixels apart, and smoothed over SKY_SMOOTH between
    # them it was drawn as flat terraces whose edges the 2 Hz bands scalloped (spot check 7: ISS_279EN_PLUME001_PIE
    # N1876460140_1, Enceladus's plume a stack of blocks); over SKY_GLOW they blend into its slope. A stray light
    # gradient across the frame, a few codes over its width, is smoothed as the rest of the sky
    # (each line's dark sky level taken off first, so the 2 Hz bands themselves are no rise)
    floor = _sky_lines(codes, sky)
    level = cv2.GaussianBlur(codes - floor, (0, 0), SKY_LEVEL * iof.shape[1] / 1024)
    rise = np.hypot(*np.gradient(level)) * SKY_RAMP * 1024 / iof.shape[1]
    glow = np.clip(2.0 * rise - 1.0, 0, 1).astype(np.float32)
    if glow.any():
        # (only from and onto pixels whose codes are within a code of that wider blur's, found as step is: the moon's
        # night side beside a plume's root, a few codes darker, kept its own level; blurred with the plume it went gray)
        wide = SKY_GLOW * iof.shape[1] / 1024
        near = step.copy()
        for _ in range(2):
            spread = cv2.GaussianBlur(codes * near, (0, 0), wide) / np.maximum(cv2.GaussianBlur(near, (0, 0), wide), 1e-6)
            near = step * np.clip(1 - (np.abs(codes - spread) - 1) / (SKY_STEP - 1), 0, 1).astype(np.float32)
        # (near's own blur, the weight under both, worked out once)
        under = np.maximum(cv2.GaussianBlur(near, (0, 0), wide), 1e-6)
        spread = cv2.GaussianBlur(iof * near, (0, 0), wide) / under
        # the codes that smoothing would give, against the pixel's own: past SKY_GLOW_MOVE it is a slope, not a step
        smoothed = cv2.GaussianBlur(codes * near, (0, 0), wide) / under
        # (on every frame, a pixel the smoothing would lift more than SKY_GLOW_MOVE over its own codes keeps them, and
        # on SKY_SLOPE_BODIES' frames one it would move either way)
        moved = np.abs(smoothed - codes) if slopes else smoothed - codes
        near = near * np.clip((SKY_GLOW_MOVE[1] - moved) / (SKY_GLOW_MOVE[1] - SKY_GLOW_MOVE[0]), 0, 1).astype(np.float32)
        blur = blur + glow * near * (spread - blur)
        # and on past the dark sky into the glow's bright part, up to SKY_GLOW_TOP codes over the sky: a plume's root
        # is too bright for the dark sky, so it kept its stored codes, a few flat levels whose edge with the smoothed
        # fan was a hard grainy ring (Sam, 11-04: "hard looking artifacts"); a moon's lit side, far brighter, and its
        # texture (more than a code off the wider blur, near) stay as they are
        over = smoothed - floor
        faint = np.clip(2.0 - over / SKY_GLOW_TOP, 0, 1).astype(np.float32)
        weight = np.maximum(weight, glow * near * faint)
    return iof + weight * (blur - iof)


"""
Each line's dark sky level for smooth_sky: on a line less than SKY_LINE[1] dark sky, the median of its stored codes
over the measured dark sky (sky), from lines with at least SKY_LINE[0] of those pixels (scaled to the frame's width;
a line with fewer takes the level of the nearest lines that have them); a line mostly of dark sky, its own median. (lines, 1) float32; a frame with no such line falls back on each line's own median.
"""
def _sky_lines(codes, sky):
    sky = np.asarray(sky, dtype=bool)
    median = np.median(codes, axis=1, keepdims=True)
    count = sky.sum(axis=1)
    enough = count >= max(4, SKY_LINE[0] * codes.shape[1] // 1024)
    if not enough.any():
        return median
    # (every line taken has sky pixels, so no all-NaN line)
    level = np.nanmedian(np.where(sky[enough], codes[enough], np.nan), axis=1)
    lines = np.arange(codes.shape[0])
    level = np.interp(lines, lines[enough], level).astype(np.float32)[:, None]
    # a line mostly of dark sky keeps its own median (its sky's level already): a frame of dark sky with a glow, a
    # plume or a small moon in it is smoothed exactly as before
    return np.where((count >= SKY_LINE[1] * codes.shape[1])[:, None], median, level)


"""
Which pixels of a frame the camera saturated (the top of its 12 bit range, or of the 8 bit
table). codes = the frame's PNG as stored; image = optional image on the same scale (resized or
stacked) to mark instead. A frame whose brightest pixel is below the top has none.
"""
def saturated(codes, info, image=None):
    conversion = _value(info, "DATA_CONVERSION_TYPE", "")
    image = np.asarray(codes if image is None else image)
    if ds.lut8() and conversion in ("TABLE", "12BIT"):
        top = 4095 if conversion == "12BIT" else 255
        low, high = stored_range(codes, info)
        if high < top:
            return np.zeros(image.shape, bool)
        if low >= top:
            # every pixel at the top: the display stretch has no range to spread and draws the frame black (0), so a
            # display image marks none of it (080EN PLMHINCL001's 82-220 s WAC frames near the Sun, saturated all
            # over, drew as flat tiles in the flat field's pattern instead of being left out of the mosaic)
            return np.ones(image.shape, bool)
        # the display stretch puts the top at 254; a resized frame's partly full pixels count too
        return gc.correct_mask(image >= 250, info)
    return gc.correct_mask(image >= 254, info)


"""
How pictures are drawn from I/F, set per request (looking): "balanced", the one display model of the
color plan (steps C1-C5: black per channel at the sky's median plus one noise margin shared by every
channel, white at the WHITE_PCT percentile of the lit pixels with a soft shoulder, filled mosaic passes on
one black and white for every filter, mosaic seams solved once per tile on linear values), or "classic",
the stretch before it (black at the 98th percentile of the sky, white at the brightest pixel, each mosaic
filter stretched and matched on its own). The frame server keeps the two in separate caches.
"""
LOOKS = ("balanced", "classic")
_look = contextvars.ContextVar("look", default="balanced")

NOISE_MARGIN = 2.0   # balanced: the black sits this many times the sky's noise (pooled over the channels)
                     # above each channel's sky level
WHITE_PCT = 99.5     # balanced: the percentile of the lit pixels of the brightest channel that is white
MAX_STRETCH = 1.4    # balanced: white at most this many times darker than the classic white (the brightest
                     # pixel), so a picture is never stretched far enough to show its scan lines, compression
                     # blocks and 8-bit steps
SPIKE = 6.0          # balanced composites: a one-channel spike this many times the sky's grain is cleaned (_clean_spikes)
STREAK = 7           # balanced composites: in the sky, one-channel streaks (a cosmic ray's track) narrower than this many
                     # pixels are cleaned too (_clean_streaks)
STREAK_BODY = 2000    # _clean_streaks: a patch of this many pixels not sky is a body, and the sky within 2 STREAK px of it is left
NIGHT_TARGETS = ("SATURN",)   # night_black: the bodies whose night side ringshine lights
NIGHT_LIT = 0.25      # ... of white (over 15 px): the lit crescent; a frame whose crescent covers at most NIGHT_LIT_MOST
NIGHT_LIT_MOST = 0.3  # ... of it,
NIGHT_DIM = 0.1       # ... and whose dim part (under this of white) covers at least NIGHT_DIM_LEAST of it, is a night side
NIGHT_DIM_LEAST = 0.5
NIGHT_CODES = {"SA": "SATURN"}   # night_target: an observation's target code (ISS_196SA_STORMW014_RIDER) for its body
NIGHT_LIFTED = 0.02   # ... and whose night side the picture draws lifted (its median at least this of white over the black
                      # it has): one drawn near black already (W1738173795, 5 of 255) keeps its faint glow and stars, which
                      # a black at its night side's median took to pure black
NIGHT_KEEP = 0.3      # ... drawn with its black at (1 - NIGHT_KEEP) of the dim part's median: the ringshine stays, a little


"""
The black (a share of white, as load_linear's margin) of a balanced picture with no sky of Saturn's night side: a
frame the lit crescent covers little of (NIGHT_LIT_MOST) and its dim night side most of (NIGHT_DIM_LEAST), taken off up
to (1 - NIGHT_KEEP) of the night side's median, so the ringshine on it stays visible without the gamma lifting it to a
third of white (taste call 31: 196SA STORMW014's MT3 / CB2 / MT2 set, W1756377010, its night side 3 to 7% of the
crescent drawn at 64 to 83 of 255 with no sky to set a black on). 0 for anything else: a body's dark terrain in sunlight
(Iapetus) is not a night side, and only Saturn's is lit by its rings (NIGHT_TARGETS). lum: the picture's brightness
(white 1, level 0), infos: its frames' labels, margin: the black it has already.
"""
def night_target(info):
    """The body a frame looks at for night_black: its TARGET_NAME, or where that is unknown (a rider's frames: "UNK"),
    the body its observation's target code names (NIGHT_CODES: 196SA STORMW014's WAC frames)"""
    name = str(_value(info, "TARGET_NAME", "") or "").strip('"').upper()
    if name and name != "UNK":
        return name
    m = re.match(r"^[A-Z]+_(?:C\d+|\d{3}|\d{2}[A-Z]|000)([A-Z]{2})_", str(_value(info, "OBSERVATION_ID", "") or "").strip('"'))
    return NIGHT_CODES.get(m.group(1), "") if m else ""


def night_black(lum, infos, margin=0.0):
    if not infos or night_target(infos[0]) not in NIGHT_TARGETS:
        return 0.0
    local = cv2.blur(np.asarray(lum, np.float32), (15, 15))
    dim = local < NIGHT_DIM
    if (local >= NIGHT_LIT).mean() > NIGHT_LIT_MOST or dim.mean() < NIGHT_DIM_LEAST:
        return 0.0
    night = float(np.median(local[dim]))
    if night - margin < NIGHT_LIFTED:
        return 0.0
    return night * (1 - NIGHT_KEEP)


SKY_DARK = 99        # balanced composites: this percentile of the dark sky's brightness is below the toe (tone)
SHOULDER = 0.8       # balanced composites: above this share of white, brightness rolls off softly instead
                     # of clipping (limbs and ring highlights past the white keep their shape)
FLOOR_SHARE = 0.4    # balanced: the black is at least this share of the lit picture's floor, the FLOOR_PCT percentile of
FLOOR_PCT = 0.05     # its brightness (the channels' mean above their sky levels, after a 3x3 median), so a picture whose lit
                     # part is one even surface (Titan's haze, a moon close-up) spreads over the range instead of the gamma
                     # lifting it to near-white, and a lit sky that fails the sky test (a plume's, stray light) goes dark.
                     # The floor is the lit part's darkest real feature: at the 0.5 percentile, the few cracks and crater
                     # shadows under it went black ink on Enceladus and Rhea close-ups (spot check round 3)
                     # 0.8 until 11-08: through the gamma it took the darkest real feature down to a fifth of its light,
                     # and every even surface's contrast with it, so the 2017 cache looked stretched, deep and blocky
                     # everywhere (Titan haze, rings, cloud decks; Sam, 11-08: "pushing the data way too far")
FLOOR_GAIN = 1.5     # ... but the floor black never stretches a picture more than this many times its contrast with the
                     # black at its sky (or at zero): black at most (1 - 1 / FLOOR_GAIN) of the lit part's WHITE_PCT
                     # percentile. Uncapped, an even surface (Titan's haze, a cloud deck) was spread 2-3x over the range,
                     # past what MAX_STRETCH allows the white, and showed its compression blocks and 8-bit steps
FLOOR_EDGE = 10      # With sky, the floor is taken at least FLOOR_EDGE pixels from it (none when under FLOOR_MIN of the
FLOOR_MIN = 0.01     # picture is that far), and only an even lit part has it taken off (with sky or without): none when
FLOOR_EVEN = (0.3, 0.6)  # the floor is under FLOOR_EVEN[0] of the lit part's WHITE_PCT percentile, all of FLOOR_SHARE from
                     # FLOOR_EVEN[1], so dim things between the sky and the body (faint rings, a shadow, a night side) keep
                     # their light
FLOOR_BODY = 2e-4    # ... and a lit thing of at least this share of the picture with no pixel FLOOR_EDGE from the sky (a small
                     # moon, a narrow ring) whose median is lower is the floor, so a dim moon beside a bright ring is not
                     # drawn black (Mimas under the A ring, spot check round 3)
FLOOR_BORDER = 4     # ... and none of it within this many px (of 1024) of the frame's edge: the CCD's last columns read dark
                     # on many frames (N1492367324_1, Titan's even haze: columns 1022-1023), and the 3x3 median keeps them
FLAT_EVEN = (0.4, 0.6)   # _flat_black: a picture with no sky whose floor is over FLAT_EVEN[0] of its top is low-contrast,
FLAT_SHARE = 0.0         # wholly from FLAT_EVEN[1]: its black up to FLAT_SHARE of its floor, while its pixel noise is
                         # (0: off, no-sky pictures as main draws them, the conservative look; 0.8 spread the 2007 cloud
                         # decks but greyed the hexagon and Titan close-ups and blacked the decks' ring line: taste call 32)
FLAT_NOISE = 150         # no more than 1 / FLAT_NOISE of the range from black to top (1.7 of 255 levels: at 100 the
                         # grain showed on near-featureless frames, Fable 11-21)
FLAT_DARK_SHARE = 0.02   # ... and only when what is that dark is a thin line, at most this share of the picture
FLAT_DARK = 0.25         # ... and the darkest features' light kept unless they are under this share of its top
FLAT_PCT = 2             # ... the floor here: the FLAT_PCT percentile, so a narrow dark line does not count as its floor
GLOW_IOF = (1e-3, 5e-3)  # balanced, no sky: a picture whose median brightness (I/F) is under GLOW_IOF[0] is lit sky (a plume's
GLOW_PCT = 50        # or the E ring's glow, stray light, a star field's offset), not a sunlit surface, which is brighter than
                     # GLOW_IOF[1]: its black is its GLOW_PCT percentile, so the sky goes near black and only the glow
                     # brighter than the sky shows; in between, a blend (on a log scale) from the floor black
GLOW_FINE = (0.066, 0.1)  # ... but only for smooth light: none of it as the picture's fine structure (the 90th percentile of
                     # its 1.5 px detail, against 8 px, over its median) goes from GLOW_FINE[0] to GLOW_FINE[1], so faint
                     # rings seen at high phase or from their unlit side keep the floor black (glows and star fields measure
                     # under 0.04, rings over 0.15; measured net of the camera's banding and noise, the faint sky round a distant
                     # moon still measures 0.04-0.065 on its leftover pattern, the equinox shadow's faint ringlets 0.084 (about half its glow black, as main gave it): the
                     # blend runs between them, spot check and Fable 11-21)
NET_OVER = 1.15      # _floor's glow test: a net fine structure this many times the plain one is taken as made by the net
FINE_NOISE = 0.4     # fine_structure(net): white noise of this spread puts about 0.31 of it (0.4 with 8-bit steps) in the 90th percentile of its 1.5 px detail
TOE = 0.05           # balanced composites: a margin up to this share of white (the sky's noise) has a toe (tone) as wide as
                     # it and centred on it, so a night side or twilight it reaches into (the sky test counts it as sky)
                     # fades out smoothly instead of being cut off with a ragged edge; from twice this (a floor black,
                     # FLOOR_SHARE) the toe is an eighth of the margin, starting at it, as before; in between, a blend
CLASSIC_NEUTRAL = 0.02   # classic color sets: a pixel under this share of white (its channels' mean, linear) fades to gray
TOE_NEUTRAL = True   # balanced composites: through the toe a pixel's color fades in with its brightness (tone; fix plan D)
SATURATED = 4.0      # balanced, one frame: a pixel the camera saturated is drawn at least this many times white above its
                     # black (past the shoulder: white), whatever the picture's scale puts it at (draw_saturated)
SATURATED_FLOOR = (0.05, 0.25)  # ... and a frame saturated over more than SATURATED_FLOOR[0] of it has less of its floor (and
                     # glow) black, none from SATURATED_FLOOR[1]: what is left unsaturated is its dim edge, not an even
                     # surface, and keeps a soft gradient up to the white instead of going black
SATURATED_GLOW = (0.001, 0.01, 0.5)  # ... and a frame saturated over SATURATED_GLOW[0] of it has less of its glow black
                     # (GLOW_IOF), SATURATED_GLOW[2] of it from SATURATED_GLOW[1]: the camera saturated on something bright
                     # in it (a crescent and its plumes in a 100 s exposure), so it is not only lit sky, and its night side
                     # keeps a soft edge instead of a hard black cut-out (none of the glow black lifts the haze to flat gray)


EASE_GAMMA = 1.6     # balanced: a bright subject's highlights are drawn on a gamma eased toward this (eased_gamma), never
EASE_LIT = (0.55, 0.85)  # below it: a moon close-up, a bright limb, the lit rings, whose lit median (its brightest channel,
                     # white = 1) sits from EASE_LIT[0] of white to EASE_LIT[1] and over. At gamma 2.2 a body that bright is
                     # drawn in the top tenth of the range (a median at 0.83 of white is 234 of 255) and reads as blown out
                     # though nothing clipped; eased, its brightest 40% spreads over 68 levels instead of 54. A dim picture
                     # (a crescent, a star field, a night side, most of whose lit pixels are well under white) keeps 2.2
EASE_TOE = (0.25, 0.75)  # ... and the shadows keep theirs: a single picture's curve (encode_eased) is gamma's own up to
                     # EASE_TOE[0] of white (a crack, a crater's shadow, a dim moon beside a bright ring are not darkened)
                     # and the eased gamma's from EASE_TOE[1], blended (smoothstep) in between
EASE_PASS = 2.2      # a mosaic's or movie's pass (obs_mosaic.pass_scale, drawn on one gamma number, also in the page) eases
                     # from the benchmark's 3.0 no lower than this, the single pictures' gamma, so its night sides and
                     # shadows are no darker than a single picture's


def look():
    return _look.get()


"""
How a balanced color picture maps its filters to color (color plan phase 2b): "natural" (the default) turns a
true color set into the colors an eye would see (natural_mix), a set with a methane band into what an eye would
have seen of it (eye_mix, as "eye" does: Sam 2026-11-02, fix plan group C, methane sets came out teal, pink or
green) and balances any other false color set so the body comes out gray (false_mix); "false" balances every false
color set, methane ones too, as "natural" did before; "raw" draws each filter straight as a channel, as before;
"eye" (natural color emulation) draws a true color set as "natural" does and any other set as what an eye would
have seen of it (eye_mix). The classic look is always raw.
"""
COLORS = ("natural", "raw", "eye", "false")
_colors = contextvars.ContextVar("colors", default="natural")


def colors():
    return _colors.get()


@contextlib.contextmanager
def coloring(name):
    token = _colors.set(name if name in COLORS else COLORS[0])
    try:
        yield
    finally:
        _colors.reset(token)


"""
The display model in use, for cache names: "classic", "balanced" (natural color), "raw" (balanced, filters drawn
straight), "eye" (balanced, natural color emulation) or "false" (balanced, every false color set balanced gray)
"""
def style():
    if look() == "classic":
        return "classic"
    return colors() if colors() in ("raw", "eye", "false") else "balanced"


def false_balanced():
    """True when false color sets the style draws with a false color balance (false_mix) are balanced: natural
    color and false color, the balanced look's mixes."""
    return style() in ("balanced", "false")


@contextlib.contextmanager
def looking(name):
    token = _look.set(name if name in LOOKS else LOOKS[0])
    try:
        yield
    finally:
        _look.reset(token)


"""
The pipeline's steps a request turns off (Settings > Processing; the picture routes' off=, a comma list), to see what
each one does: "stack" (repeat exposures of the same filter merged, stacking.load_stacked and load_hdr), "hdr" (an
exposure bracket merged into one picture in mosaics and movies, stacking.load_hdr; off merges only identical
exposures, a plain stack), "fill" (pixels lost in downlink filled from round them), "calibrate" (every frame put on
I/F and one display scale; off shows each frame on the archive's own stretch), "twohz" (calibrate's 2 Hz noise, the
horizontal banding, taken out line by line), "twohzsky" (the 2 Hz noise measured from the frame's own background,
cisscal_noise.image_hum; off measures it from the overclocked pixels only, cisscal_noise.two_hz), "skysmooth" (that dark
sky's one-code steps smoothed, smooth_sky), "dark" (calibrate's dark current and
the WAC's hot pixels taken out, dark_current.py), "darksky" (what the dark model leaves in the frame's own dark
sky, its column stripes and lift, taken out too, dark_current.sky_residual; off uses the model as it is), "pairs" (calibrate's anti-blooming bright/dark pixel pairs replaced,
cisscal_noise.bright_dark), "flat" (calibrate's flat field: dust rings, mottle and the
detector's flat taken out, flat_field.py), "hotpix" (calibrate's repair of the hot and dead pixels, which stay put
while the sky moves, dark_current.repair_hot), "geom" (calibrate's last step, CISSCAL's geometric correction of the
WAC: its barrel distortion and each filter pair's focal length taken out, every WAC frame resampled onto one straight
grid, geometric_correction.py; the masks of lost and saturated pixels moved with it), "align" (a color set's channels moved onto one another),
"stretch" (the lean archive's stored camera codes stretched as the old PNGs were, label_handler.resize_image; off keeps the
codes as Cassini sent them, the frame route's picture), "detail" (the local contrast a still takes on its body's disk:
the Saturn look, color_image._still_detail, and the close-up detail filter, obs_mosaic.detail_on_disk), "sharpen" (a
still's last step, noise-aware fine sharpening, sharpen.adaptive_sharpen), "blend" (a
mosaic's tiles blended where they meet, mosaic.composite), "level" (each tile leveled to the tiles round it along
their seams, mosaic._level), "surface" (a mosaic's tiles' surface redrawn as at one moment,
obs_mosaic.surface_pictures) and "panels" (a mosaic's pointings moved onto one another where they overlap,
obs_mosaic.panel_places). Every step is on by default; off steps go into the cache names (variant), so the pictures
made with every step on keep their names. "blend", "level", "surface" and "panels" are the exception: they change
only how tiles are drawn together, or redraw or move tiles from the tiles made, never a frame or a tile, so they are
left out of variant (a mosaic with them off draws the same tiles) and the mosaics name them themselves
(mosaic.drawing; obs_mosaic.SURFACE_TAG, PANEL_TAG, EDGE_TAG).
"""
STEPS = ("stack", "hdr", "fill", "calibrate", "twohz", "twohzsky", "skysmooth", "dark", "darksky", "pairs", "flat", "hotpix", "geom", "align",
         "stretch", "detail", "sharpen", "blend", "level", "surface", "panels")
# every step off (off=all): the frame as Cassini sent it, only placed by SPICE (the camera windows' Raw with Auto center)
ALL = "all"
_off = contextvars.ContextVar("off", default=frozenset())
_slopes = contextvars.ContextVar("slopes", default=True)


"""Sky smoothing's slope guard (SKY_SLOPE_BODIES) on or off for this request (on by default)."""
@contextlib.contextmanager
def slope_guard(on):
    token = _slopes.set(bool(on))
    try:
        yield
    finally:
        _slopes.reset(token)


"""Whether sky smoothing's slope guard changes how any of the frames of labels is calibrated (SKY_SLOPE_BODIES)."""
def slope_guarded(labels):
    return _slopes.get() and step("skysmooth") and any(
        _value(lbl.get_info(), "TARGET_NAME", "") in SKY_SLOPE_BODIES for lbl in labels)


def let_go():
    """What a frame's calibration keeps for the next frame, let go: the WAC distortion correction's plans and maps
    (geometric_correction: up to 400 MB), the dark model's tables and darks (dark_current: 70 MB a camera mode, 4 MB
    a readout) and the flat fields (flat_field: 4 MB a map). Each is made again, the same numbers, when a frame next
    asks for it (a plan 70 ms, a camera mode's dark tables half a second). For the pre-build, which asks once a
    pass's tiles are made: the pass's solve and the pictures drawn of its tiles calibrate nothing, and held these
    beside the mosaic being composed, 0.5 GB of the 1.5 GB a WAC colour mosaic pass had allocated at its top
    (2026-11-16)."""
    for kept in (gc._plan, gc._map, dc._parameters, dc._dark, ff._map, ff._correction):
        kept.cache_clear()


def step(name):
    """True when the pipeline step name is on for this request (STEPS)."""
    return name not in _off.get()


def variant():
    """What a cache name gets for the steps turned off: "" with every step on, else "-off-" and their names."""
    off = _off.get() - {"blend", "level", "surface", "panels"}
    return "-off-" + "-".join(s for s in STEPS if s in off) if off else ""


@contextlib.contextmanager
def stepping(names):
    """The pipeline steps names (a comma list or an iterable of STEPS names; others are ignored; ALL: every step)
    turned off."""
    if isinstance(names, str):
        names = names.split(",")
    if ALL in names:
        names = STEPS
    token = _off.set(frozenset(n for n in names if n in STEPS))
    try:
        yield
    finally:
        _off.reset(token)


def mode():
    """The request's whole display model (look, colors and the steps turned off), to carry to another thread (in_mode)
    and to key what is kept in memory."""
    return look(), colors(), _off.get()


@contextlib.contextmanager
def in_mode(m):
    with looking(m[0]), coloring(m[1]), stepping(m[2]):
        yield


"""
The channel mix of a color set, a 3x3 matrix on linear values ([red, green, blue] out of the set's channels in
order), or None to draw each filter straight: natural color only, in the balanced look.
camera = "N" or "W"; bands = the set's color filters in channel order ("RED", "GRN", "BL1", "CB2", "MT3"...)
target = the body the set is of (TARGET_NAME), for false color
gains = false color: per band, the gain that brings the body's typical brightness to the set's mean
(false_gains), when the caller has measured it itself (a mosaic's pass); otherwise the table's
A two-filter set (longer wavelength first) is drawn as three channels, green the mean of the two (two_bands), and
balanced like a false color set: straight, one band floods the picture (IR3 over VIO, solid orange; UV2 over UV1,
solid blue). Two visible color filters (NATURAL_PAIR: RED with BL1 or GRN) already look natural and stay straight.
"""
NATURAL_PAIR = ("RED", "GRN", "BL1", "BL2", "VIO")
# A pair with the one filter a body's surface shows through, a window in its haze (Titan's CB3, 938 nm: its other filters
# see the haze and clouds above), is never false color balanced: its surface shows as the difference between the bands
# (dark markings bluer, the haze rim blue), which the balance flattens into one orange. It is drawn in approximate
# color (pair_mix: the body's own color, the bands' difference kept), straight where that has nothing to go on
SURFACE_WINDOW = {"TITAN": "CB3"}


def emulated(bands, target=None):
    """True when natural color draws a set as natural color emulation does (eye_mix): it has a methane band, which
    shows how high the clouds are, not their color, and balanced turns the planet teal, pink or green. A two-filter
    set through a body's surface window (SURFACE_WINDOW: Titan's CB3 and MT1) keeps its own drawing."""
    if not any(is_methane(b) for b in bands):
        return False
    return not (len(bands) == 2 and SURFACE_WINDOW.get(str(target or "").upper()) in bands)


"""
The body whose color natural color emulation (eye_mix) gives a set: its target, unless the target is one the tables
know nothing of (no eye color, no tint, no typical brightness in any of the set's bands) and its observation is named
after a body they do know (ISS_159SA_STORMW..., OBS_BODY). Saturn's storm watch frames are filed under whichever small
moon rode along (JANUS, HELENE, METHONE, PALLENE: ..._RIDER) or under UNK, and drew the whole planet in that moon's gray,
under a False color label: 490 methane sets (Spot check 9, 2026-11-06).
"""
OBS_BODY = {"SA": "SATURN", "TI": "TITAN", "JU": "JUPITER", "EN": "ENCELADUS", "RH": "RHEA", "DI": "DIONE",
            "TE": "TETHYS", "MI": "MIMAS", "IA": "IAPETUS"}


def _known_body(target, bands, camera):
    t = str(target or "").upper()
    eye_tint(t)   # (loads the eye colors)
    return t in _eye_colors or tint_of(t) is not None or any(body_level(t, b, camera) is not None for b in bands)


def mix_target(target, bands, camera=None, obs=None):
    if not obs or _known_body(target, bands, camera):
        return target
    m = re.match(r"ISS_C?\d{2,3}([A-Z]{2})", str(obs).replace('"', "").strip())
    body = OBS_BODY.get(m.group(1)) if m else None
    return body if body and _known_body(body, bands, camera) else target


def color_mix(camera, bands, target=None, gains=None, own=False, obs=None, levels=None):
    if len(bands) in (2, 3) and (style() == "eye" or style() == "balanced" and emulated(bands, target)):
        if len(bands) == 3 and natural_mix(camera, bands) is not None:
            return natural_mix(camera, bands)
        m = eye_mix(camera, bands, mix_target(target, bands, camera, obs))
        if m is not None or style() == "eye":
            return m
        # no eye mix (a filter without a wavelength): natural color balances it as before
    if not false_balanced() or len(bands) not in (2, 3):
        return None
    if len(bands) == 2:
        if all(b in NATURAL_PAIR for b in bands):
            return None
        if SURFACE_WINDOW.get(str(target or "").upper()) in bands:
            # (approximate color: the body's own color, its surface markings as the bands' difference; straight, as
            # before, where the body has no measured color or the bands no typical level)
            return pair_mix(camera, bands, target, levels or ([1 / g for g in gains] if gains else None))
        if gains:
            # gains bring each band to the set's mean: the levels they balance are as their inverses
            gains = balance(two_bands([1 / g for g in gains]), tint_of(target))
    else:
        m = natural_mix(camera, bands)
        if m is not None:
            return m
    gains = gains or false_gains(target, bands, camera)
    if not gains and own:
        # no mission measure of the body in these bands (a clear frame, a rare filter or body): the picture's own
        # balance alone (load_linear's FALSE_OWN), so no band outshines the others
        gains = [1.0] * 3
    if not gains:
        return None
    m = np.diag(np.asarray(gains, np.float32)).view(FalseMix)
    m.tint = tint_of(target)
    return m


"""
Approximate color for a two-filter set whose false color balance would flatten what it shows (a surface window pair,
SURFACE_WINDOW: Titan's CB3 with MT1, IR1, RED...; 94% of Titan's two-filter sets). Drawn straight (longer red, the
mean green, shorter blue) such a pair came out cream to gray, though Titan is orange-tan in every true color set.
Each band is read against the body's typical brightness in it (body_level, the mission's measure), drawn straight as
two_bands, and times the body's own color (eye_tint, as the pipeline's true color sets draw it): where both bands are
at their typical share the body has its true color, and where they differ (a dark surface marking in CB3, the haze
rim brighter in MT1) the color leans the way the straight pair leans, by as much. Nothing is invented between the
bands: two filters can't measure a hue, so the hue is the body's measured one and only the bands' difference varies.
levels: the set's own lit levels per band (load_linear, or a mosaic pass's pass_scale), used for both bands when the
table lacks one (WAC IR2/IR1), so the ratio is still one picture's own. None (drawn straight) for a body with no
measured color (eye_colors.json) or with no level for a band.
camera = "N" or "W"; bands = the two filters, longer wavelength first; target = TARGET_NAME
"""
def approximate_pair(camera, bands, target=None):
    """True when natural color draws the two-filter set in approximate color (pair_mix, given the set's levels where
    the table lacks a band): a surface window pair of a body with a measured color, in the balanced natural look."""
    t = str(target or "").upper()
    eye_tint(t)   # (loads the eye colors)
    return len(bands) == 2 and style() in ("balanced", "false", "eye") and SURFACE_WINDOW.get(t) in bands and t in _eye_colors


def pair_mix(camera, bands, target=None, levels=None):
    if len(bands) != 2:
        return None
    t = str(target or "").upper()
    eye_tint(t)   # (loads the eye colors)
    if t not in _eye_colors:
        return None
    ref = [body_level(t, b, camera) for b in bands]
    if any(v is None for v in ref):
        if not levels or len(levels) != 2 or min(levels) <= 0:
            return None
        ref = [float(v) for v in levels]
    level = (ref[0] + ref[1]) / 2
    gains = [level / v for v in two_bands(ref)]
    return np.diag(np.asarray(_eye_colors[t]["rgb"], np.float64) * gains).astype(np.float32)


"""
A two-filter set's channels (or levels), longer wavelength first, as three: red the longer, blue the shorter and
green their mean, as the frame server always drew them
"""
def two_bands(channels):
    if len(channels) != 2:
        return list(channels)
    return [channels[0], (channels[0] + channels[1]) / 2, channels[1]]


class FalseMix(np.ndarray):
    """A false color mix (a gain per band, diagonal), the tint its balance aims at (tint_of) and, for a mosaic, its
    pass's typical color (each band's log share of the brightness, so the color doesn't shift as tiles arrive), kept
    through arithmetic."""
    tint = None
    typical = None

    def __array_finalize__(self, obj):
        self.tint = getattr(obj, "tint", None)
        self.typical = getattr(obj, "typical", None)


_matrices = None


"""
True color sets (RED, GRN and BL1, BL2 or VIO): the fitted filter-to-sRGB matrix of the camera
(color_matrices.json), which turns what the three filters saw into the color an eye would see; a gray body
stays gray. None for other sets, and for a NAC set with VIO (no fit).
"""
RED_STANDINS = {"W": ("HAL",), "N": ("CB1",)}
# natural_mix: a band inside RED's passband stands in for RED in a set that has no RED, so the set of a sunlit body is
# true color. On the wide-angle camera HAL (H-alpha, 656 nm): the 1999 Moon flyby's HAL / GRN / BL1 set
# (W1313634468_1) was balanced as false color, which drew the gray Moon exactly gray. Not HAL on the narrow-angle
# camera, whose HAL / GRN / BL1 sets are night-side lightning and emission searches (146SA NALGTNG001, C24JU
# 1X2NITE022): emission, not a colour. On the narrow-angle camera CB1 (619 nm, the continuum either side of methane's
# 619 nm band: 603 and 635 nm), the red of its CB1 / GRN / BL1 sets of Jupiter (2000 approach, 377 sets) and Saturn
# (2004 approach, 611 sets; 1,114 in all): balanced as false color their green came out as bright as their red, a
# lime-cream Jupiter beside the WAC's natural RED / GRN / BL1 set of the same hour (approach movies, 2026-12-11).
# Taken as RED as it is (no gain: a body's I/F at 603-635 nm is its I/F in RED's passband to within the bodies'
# own colour slope there), as HAL is. Only beside BL1: the NAC's CB1 / GRN / BL2 sets (723, Saturn 2004-2017, many of
# them polarizer sequences) drew pink-salmon through the BL2 matrix, further from the WAC's set of the same hour than
# their false-color balance (Fable blind, 2026-12-12: today's balance better in 6 of 7), so they keep it, in colour.


def natural_mix(camera, bands):
    global _matrices
    wac = not (camera.startswith("N") or camera == "ISSNA")
    if len(bands) != 3 or (bands[0] != "RED" and bands[0] not in RED_STANDINS["W" if wac else "N"]) or bands[1] != "GRN" \
            or bands[2] not in ("BL1", "BL2", "VIO"):
        return None
    if not wac and bands[0] == "CB1" and bands[2] != "BL1":   # CB1 stands in beside BL1 only (above)
        return None
    if _matrices is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "color_matrices.json")) as f:
            _matrices = json.load(f)
    key = ("NAC" if camera.startswith("N") or camera == "ISSNA" else "WAC") + {"VIO": "vio", "BL2": "bl2"}.get(bands[2], "")
    m = _matrices.get(key)
    return None if m is None else np.asarray(m, np.float32)


_bodies = None
_wavelengths = None


def band_wavelength(camera, band):
    """A color filter's effective wavelength in nm on the camera ("N" or "W"), with the other wheel clear, or of
    two stacked filters ("IR2/IR1") the pair's (filter_calibration.csv), or None."""
    global _wavelengths
    if _wavelengths is None:
        table = {}   # filled, then published (filter_table)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "filter_calibration.csv")) as f:
            next(f)
            for line in f:
                cam, filters, nm = line.strip().split(",")[:3]
                for clear in ("CL1", "CL2"):
                    for name in (filters[3:] if filters.startswith(clear) else None,
                                 filters[:3] if filters.endswith(clear) and len(filters) == 6 else None):
                        if name and name not in ("CL1", "CL2"):
                            table[(cam[3], name)] = float(nm)
                if len(filters) == 6 and "CL" not in (filters[:2], filters[3:5]):
                    # two color filters stacked, one on each wheel ("IR2/IR1", as band_of names it): the pair's own
                    table[(cam[3], filters[:3] + "/" + filters[3:])] = float(nm)
        _wavelengths = table
    cam = "N" if str(camera or "").startswith("N") or camera == "ISSNA" else "W"
    return _wavelengths.get((cam, band)) or _wavelengths.get(("W" if cam == "N" else "N", band))


def body_level(target, band, camera=None, sure=True):
    """The body's typical lit I/F in a band over the mission (false_color_bodies.json, the camera's own, else both
    cameras'), or None: too few frames (BODY_MIN) or, when sure, a spread past BODY_SPREAD (false_gains' rules)."""
    global _bodies
    if _bodies is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "false_color_bodies.json")
        table = {}   # filled, then published (filter_table)
        if os.path.exists(path):
            with open(path) as f:
                table = json.load(f)
        _bodies = table
    body = _bodies.get(str(target or "").upper(), {})
    cam = "N" if str(camera or "").startswith("N") or camera == "ISSNA" else "W"
    for m in (body.get(cam, {}).get(band), body.get(band)):
        if m and m.get("n", 0) >= BODY_MIN and m["median"] > 0 and \
                (not sure or m["iqr"][1] <= BODY_SPREAD * max(m["iqr"][0], 1e-9)):
            return m["median"]
    return None


"""
Natural color emulation (colors=eye): what an eye would have seen of a set taken through other filters than red,
green and blue. Each of RED, GRN and BL1 is estimated from the set's own bands, then the camera's natural matrix
(natural_mix) turns them into color, so the whole mix is one 3x3 matrix on the set's linear channels, the same as a
true color set's (the page mixes it as it does those).
- A band's brightness is read against the body's typical brightness in it (body_level, measured by this same
  pipeline over the mission, so a filter's calibration cancels out). Where every band is at its typical share the
  body has its own color (eye_tint: as the true color sets draw it, else BODY_TINTS, else gray); where they differ,
  the color leans the way the bands do: at a visible wavelength between two bands by their ratios interpolated
  linearly in wavelength, past the set's bands by the nearest band's.
- Methane bands (MT1, MT2, MT3) see how high the clouds are, not the color of what is there, and stay out of the
  color while the set has another band (Saturn's MT3 + CB2 + MT2 takes its color from CB2 alone, Saturn's color).
  They stay in the brightness, METHANE_DETAIL of a band's share (each against its typical), so their clouds and
  belts show as lighter and darker in the body's color instead of the set flattening to one cream (Saturn's
  MT3 + MT2 + BL1).
- A body whose measure is unsure in a color band (body_level's sure: too few frames, or a spread past BODY_SPREAD,
  two-toned Iapetus) or that has none is drawn in one color, its own (eye_tint, gray when it has none), with the
  bands' brightness: ratios to an unsure typical are not its color (Iapetus came out hot pink).
- A two-filter set is its two bands, as color_mix's channels: longer, mean, shorter.
camera = "N" or "W"; bands = the set's color filters in channel order; target = TARGET_NAME
"""
METHANE = ("MT1", "MT2", "MT3")
EYE_BANDS = ("RED", "GRN", "BL1")
METHANE_DETAIL = 2.0   # a methane band's share of the brightness against another band's: twice, so the cloud heights
                       # the methane bands see (Jupiter's belts and red spot, Saturn's storms) stand out against the color
                       # band's even disk; at half they faded into it and the planet read pale (MT3 + MT2 + UV1, BL1)
METHANE_DETAIL_WINDOW = 0.5   # the share against a body's surface window (SURFACE_WINDOW): there the methane bands see
                              # the haze that hides the surface, and more of them washes out Titan's dark terrain in CB3


def is_methane(band):
    """True for a methane band, alone or stacked ("MT2", "IR2/MT2"); sets_passes.is_methane's rule."""
    return any(p in METHANE for p in str(band or "").split("/"))
_eye_colors = None


def eye_tint(target):
    """The body's own color for eye_mix, linear red, green, blue of mean 1: as the pipeline's true color composites
    draw it (eye_colors.json, web/frames/eye_colors.py), else BODY_TINTS, else gray."""
    global _eye_colors
    if _eye_colors is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eye_colors.json")
        table = {}   # filled, then published (filter_table)
        if os.path.exists(path):
            with open(path) as f:
                table = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
        _eye_colors = table
    got = _eye_colors.get(str(target or "").upper())
    return got["rgb"] if got else tint_of(target) or [1.0, 1.0, 1.0]


def eye_mix(camera, bands, target=None):
    bands = list(bands)
    if len(bands) not in (2, 3):
        return None
    nm = [band_wavelength(camera, b) for b in bands]
    if any(v is None for v in nm):
        return None
    use = [i for i, b in enumerate(bands) if not is_methane(b)] or list(range(len(bands)))
    natural = natural_mix(camera, list(EYE_BANDS)).astype(np.float64)
    # the body's natural color as what RED, GRN and BL1 would measure of it (the natural matrix undone)
    eye = np.linalg.solve(natural, np.asarray(eye_tint(target), np.float64))
    n = range(len(bands))
    sure = [body_level(target, bands[i], camera) for i in n]
    # a body drawn in one color: a color band without a sure measure
    one = any(sure[i] is None for i in use)
    # the typical each band is read against: the sure measure; for a body drawn in one color none, each band's I/F
    # as it is (an unsure typical, Iapetus' IR3 at 0.02 against a lit side at 0.3, blew the picture out)
    ref = [1.0] * len(bands) if one else sure
    # the brightness: each band against its typical, a methane band (one the color leaves out) at METHANE_DETAIL of
    # a band's share, where its typical is known
    detail = METHANE_DETAIL_WINDOW if SURFACE_WINDOW.get(str(target or "").upper()) in bands else METHANE_DETAIL
    weight = [1.0 if i in use else detail if ref[i] is not None else 0.0 for i in n]
    ref = [v or 1.0 for v in ref]
    bright = np.array([w / (sum(weight) * ref[i]) for i, w in enumerate(weight)], np.float64)
    a = np.zeros((3, len(bands)), np.float64)
    if one:
        a = np.outer(eye, bright)
    else:
        want = [band_wavelength(camera, b) for b in EYE_BANDS]
        order = sorted(use, key=lambda i: nm[i])
        for k, w in enumerate(want):
            # the ratio to the typical at w: the nearest band's past the ends, else the two bands' either side, linearly
            lo = [i for i in order if nm[i] <= w]
            hi = [i for i in order if nm[i] > w]
            if not lo or not hi:
                parts = [((lo or hi)[-1 if lo else 0], 1.0)]
            else:
                i, j = lo[-1], hi[0]
                t = (w - nm[i]) / (nm[j] - nm[i])
                parts = [(i, 1 - t), (j, t)]
            for i, share in parts:
                a[k, i] += eye[k] * share / ref[i]
        if len(use) < len(bands):
            # the methane bands' brightness, in the body's color: none at the body's typical shares
            a += np.outer(eye, bright - np.array([1 / (len(use) * ref[i]) if i in use else 0.0 for i in n]))
    # brightness kept: the body at its typical brightness in the bands comes out as bright as their mean (the mean over
    # all bands, methane ones too, drew methane sets 15-28% darker and flatter, not less pale)
    level = np.mean([ref[i] for i in use])
    a *= level
    if len(bands) == 2:
        a = np.stack([a[:, 0], np.zeros(3), a[:, 1]], axis=1)
    return (natural @ a).astype(np.float32)


"""
False color: per band, the gain that brings the body's typical lit brightness in that band (false_color_bodies.json,
the median over the mission's frames of the body, per camera) to the mean of the set's bands, so the body as a
whole comes out gray and only its differences between bands show as color: a methane band (MT2, MT3) is far darker
than its neighbors and otherwise turns the whole planet teal or magenta. One table for the mission, not a balance per
picture, so a movie of the set doesn't change color from frame to frame. None (filters drawn straight) when the
table lacks the body or a band, or its measure is unsure (BODY_MIN frames, a spread past BODY_SPREAD: a two-toned
or phase-dependent body, like Iapetus).
camera = "N" or "W"; target = TARGET_NAME
"""
BODY_MIN = 10
BODY_SPREAD = 3.0    # the upper quartile over the lower


def false_gains(target, bands, camera=None):
    global _bodies
    if _bodies is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "false_color_bodies.json")
        table = {}   # filled, then published (filter_table)
        if os.path.exists(path):
            with open(path) as f:
                table = json.load(f)
        _bodies = table
    body = _bodies.get(str(target or "").upper(), {})
    cam = "N" if str(camera or "").startswith("N") or camera == "ISSNA" else "W"
    meds = []
    for b in bands:
        m = body.get(cam, {}).get(b) or body.get(b)
        if not m or m.get("n", 0) < BODY_MIN or m["median"] <= 0 or m["iqr"][1] > BODY_SPREAD * max(m["iqr"][0], 1e-9):
            return None
        meds.append(m["median"])
    return balance(two_bands(meds), tint_of(target))


"""
False color gains that bring levels (the body's brightness per band) toward their mean (times the body's natural
tint, BODY_TINTS, where it has one), FALSE_BALANCE of the way
in log terms, keeping their total: all the way would give a dim band like MT3 over four times its brightness and lift
its noise, so the body is left a little tinted instead (apply_mix holds what still stands out)
"""
FALSE_BALANCE = 0.9
FALSE_OWN = 0.75
OWN_NEAR = 0.3       # ... measured where every band's share is within this (log) of the picture's typical

# the most one band's gain may be over another's: MT3 is so dark on Saturn (gains of 8 to 11) that whatever is less
# methane-absorbed (the rings, the equatorial haze, the limb) would come out a vivid pink and its structure stand out
# like scan lines
GAIN_SPREAD = 12.0



def spread_capped(gains):
    low = min(gains)
    return [min(g, low * GAIN_SPREAD) for g in gains]


# the target of the balance for bodies with a color of their own, instead of gray: their natural color (sRGB, the color
# investigation's references, /mnt/project-files/color-investigation/filter_to_srgb_matrices.json), so a false color
# Jupiter comes out cream and tan rather than blue-gray
BODY_TINTS = {"JUPITER": (255, 237, 206), "SATURN": (255, 242, 214), "TITAN": (255, 217, 162)}


def tint_of(target):
    """The body's natural color as linear red, green, blue of mean 1, or None (gray)."""
    t = BODY_TINTS.get(str(target or "").upper())
    if t is None:
        return None
    lin = [float(decode(np.float64(v / 255), "srgb")) for v in t]
    return [v * 3 / sum(lin) for v in lin]


def balance(levels, tint=None):
    mean = sum(levels) / len(levels)
    tint = tint or [1.0] * len(levels)
    gains = spread_capped([(mean * t / v) ** FALSE_BALANCE for v, t in zip(levels, tint)])
    k = sum(levels) / sum(g * v for g, v in zip(gains, levels))
    return [g * k for g in gains]


"""
A channel mix (color_mix) on linear channels (3 x H x W). A false color mix (a gain per band, diagonal) is meant to
take the body's tint away; where it makes a pixel more colorful than drawn straight instead (Saturn's rings, which
methane doesn't darken, or Jupiter's limb haze, bright in MT3), the pixel goes to the body's tint (gray where it has
none) at the balanced brightness,
fully once the balance adds FALSE_REVERT of saturation (its straight color, teal on Jupiter, would stand out too). Then saturation past FALSE_CHROMA[0]
rolls off through a soft knee to at most FALSE_CHROMA[1] (on linear values, against the tint).
"""
FALSE_CHROMA = (0.15, 0.25)
FALSE_REVERT = 0.1
FALSE_DETAIL = 5.0    # ... and fine detail below this blur (pixels) taken from the bands at gentler gains:
DETAIL_SPREAD = 4.0   # none over this times another's (4x keeps the scan lines down; the full gains lift them)
REVERT_FLOOR = 0.02   # ... where the bands' mean is at least this share of white
# broad color differences across the body (a dusty-rose band under the ring shadow, one half of a disk pink and the
# other sage, a lavender side, one mosaic tile olive and the next mauve) are what a dim band's full gain makes of small
# real changes in its share; FALSE_FLAT of the picture's color variation broader than FALSE_BROAD (a share of the
# picture's size) is taken out, toward its typical color, while finer color (belts, clouds, storms) stays
FALSE_BROAD = 0.10
FALSE_FLAT = 0.6


def _saturation(x):
    top, low = x.max(axis=0), x.min(axis=0)
    return np.where(top > 0, (top - low) / np.maximum(top, 1e-12), 0)


def _broad_blur(v, sigma):
    """cv2.GaussianBlur(v, (0, 0), sigma) for a wide sigma (a tenth of a mosaic's canvas, hundreds of pixels):
    blurred at 1/f of the size and scaled back up, which is the same picture to well under a level (the blur
    leaves nothing finer than sigma) at a hundredth of the cost; a mosaic movie's color picture took seconds."""
    f = int(sigma // 8)
    h, w = v.shape[:2]
    if f < 2 or min(h, w) < 8 * f:
        return cv2.GaussianBlur(v, (0, 0), sigma)
    small = cv2.resize(v, (max(1, round(w / f)), max(1, round(h / f))), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), sigma / f)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def _flatten_broad(x, lit, typical=None):
    if lit.sum() < 100:
        return x
    lum = x.mean(axis=0)
    share = np.log(np.maximum(x, 1e-6) / np.maximum(lum, 1e-6))
    if typical is None:
        typical = [np.median(c[lit]) for c in share]
    typical = np.asarray(typical, np.float32).reshape(3, 1, 1)
    sigma = FALSE_BROAD * max(x.shape[1:])
    weight = np.where(lit, lum, 0).astype(np.float32)
    soft = lambda v: _broad_blur(v, sigma)
    norm = np.maximum(soft(weight), 1e-12)
    broad = np.stack([soft(c * weight) / norm for c in (share - typical)])
    flat = np.exp(share - FALSE_FLAT * broad)
    flat *= 3 / np.maximum(flat.sum(axis=0), 1e-12)
    return np.where(lit & (x.min(axis=0) > 0), lum * flat, x)


def apply_mix(mix, x):
    false = isinstance(mix, FalseMix)
    tint = np.asarray(mix.tint if false and mix.tint else [1.0, 1.0, 1.0], np.float32).reshape(3, 1, 1)
    raw = x
    x = np.tensordot(np.asarray(mix, np.float32), x, axes=1)
    if false:
        # the bands channels first in memory for the mean, min and max over them (mix_display's picture is channels
        # last, where those take 10 to 45 times as long): the same operations in the same order, so the same values.
        # The weighted sums (tensordot) keep raw, so BLAS gets the layout it had
        bands = np.ascontiguousarray(raw)
        # judged against the tint the balance aims at, not gray, so a body's own color (Titan's orange) is no outlier
        lum = x.mean(axis=0)
        mean = bands.mean(axis=0)
        straight = bands * (lum / np.maximum(mean, 1e-12))
        w = np.clip((_saturation(x / tint) - _saturation(straight / tint)) / FALSE_REVERT, 0, 1)
        # only where every band has signal: the sky's noise has no band ratio to compare
        w = np.where((bands.min(axis=0) > 0) & (mean > REVERT_FLOOR), w, 0)
        x = x + (lum * tint - x) * w
        knee, cap = FALSE_CHROMA
        sat = _saturation(x / tint)
        held = knee + (cap - knee) * np.tanh((sat - knee) / (cap - knee))
        k = np.where(sat > knee, held / np.maximum(sat, 1e-12), 1)
        x = lum * tint + (x - lum * tint) * k
        x = _flatten_broad(x, mean > REVERT_FLOOR, mix.typical)
        # the balance's color and broad brightness, the fine detail of the bands at gains no more than DETAIL_SPREAD
        # apart: a dim band's full gain (MT3 on Saturn, 8 to 10) would lift its ring, limb and haze structure and noise
        # far above the others', while equal weights (the straight picture) lose the detail only that band shows
        gains = np.diagonal(np.asarray(mix, np.float32))
        gentle = np.minimum(gains, gains.min() * DETAIL_SPREAD)
        sharp = np.tensordot(gentle / gentle.mean(), raw, axes=([0], [0])) / len(gains)
        soft = lambda v: cv2.GaussianBlur(v, (0, 0), FALSE_DETAIL)
        bright = x.mean(axis=0)
        base, flat = soft(bright), soft(sharp)
        ok = (flat > REVERT_FLOOR) & (soft(mean) > REVERT_FLOOR)
        detail = np.where(ok, sharp * base / np.maximum(flat, 1e-12), bright)
        x = np.stack([np.where(ok, detail * soft(c) / np.maximum(base, 1e-12), c) for c in x])
    return x


"""
A color picture already drawn (H x W x 3 uint8, gamma encoded, its channels on one white) with its channel mix
(color_mix) applied on the linear values, the brightest channel rolling off past the shoulder as in tone
"""
def mix_display(rgb, mix, gamma=2.2, shoulder=SHOULDER):
    x = decode(np.moveaxis(rgb[..., :3].astype(np.float32) / 255, -1, 0), gamma).astype(np.float32)
    x = apply_mix(mix, x)
    _shoulder(x, shoulder)
    return np.moveaxis((encode(np.clip(x, 0, 1), gamma) * 255 + 0.5).astype(np.uint8), 0, -1)


"""
A frame's color filter ("RED", "CB2", "BL1/GRN"...), the filters other than the clear ones, as reel.colour_filter
"""
def band_of(info):
    band = polarized_band(info)
    if band:
        # a polarized colour frame is its band's (sets_passes.polarized_index)
        return band
    return "/".join(f for f in _filters_of(info) if not f.startswith("CL")) or "CL1/CL2"


"""
Loads the frames of one color image and puts them on the same brightness scale.

labels = label objects, one per channel
images = the channels' images as label.resize_image (or stacking.load_stacked) returns
them; loaded with resize_image if not given
deep = optional list, one per label: the picture to calibrate that channel from at full depth (calibrated_each), or None
iofs = optional list, one per label: an I/F image already calibrated (stacking.load_hdr) to use
instead of calibrating that channel's image, or None
scale = optional fixed display scale shared by every picture of a mosaic, a dict with "white"
(the I/F that becomes full brightness), "blacks" (one I/F per channel that becomes black) and
optionally "gamma" and "shoulder"; without it each picture is stretched on its own as below
saturated = with scale, optional list, one per label: the pixels the camera saturated (stacking.load_hdr's clipped,
saturated_of), drawn white, or None
off_disk = without scale, for a color set drawn in the classic look (color_image.load_aligned): as load_linear's, the
sky its blacks are measured on when _sky finds too little, so that sky is black in every channel (fix plan D)
valid = with scale, optional list, one per label: False where the frame lost a pixel in downlink that nothing filled;
a picture's own black (the scale's black_of) is measured without them
Returns one BGR uint8 image per label. If every frame calibrates, all channels share one
stretch so their relative brightness is what the camera measured. Otherwise the images
are returned unchanged, each with its own stretch as before.
"""
def load_channels(labels, images=None, sky_fraction=0.1, sky_percentile=98, gamma=2.2, iofs=None, scale=None,
                  saturated=None, off_disk=None, deep=None, valid=None):
    if images is None:
        images = [lbl.resize_image() for lbl in labels]
    iofs = _calibrated(labels, images, iofs, deep)
    if iofs is None:
        return images
    if scale is not None:
        # every picture of a mosaic on the same scale, so tiles and filters keep what the camera saw
        gamma = scale.get("gamma", gamma)
        out, drawn_at = [], []
        for i, (iof, black) in enumerate(zip(iofs, scale["blacks"])):
            # a picture's own black where the scale measures one on it (obs_mosaic.tile_scale), on its valid pixels
            # (valid: one mask per label, False where the frame lost a pixel in downlink that nothing filled)
            mask = valid[i] if valid is not None and i < len(valid) else None
            own = (scale["black_of"](iof, mask) if mask is not None else scale["black_of"](iof)) if scale.get("black_of") else None
            black, toe = (own["black"], own["toe"]) if own else (black, scale.get("toe"))
            out.append(display(iof, black, scale["white"], gamma, scale.get("shoulder"), toe, hdr=len(iofs) == 1))
            drawn_at.append((black, toe))
        for picture, full, iof, (black, toe) in zip(out, saturated or [], iofs, drawn_at):
            # what the camera saturated is brighter than it could measure: white, as in a one frame picture
            # (draw_saturated), wherever the shared white puts its clipped value (a mosaic's white is its brightest
            # tile's, often a shorter exposure's, and a clipped crescent came out one flat gray). But only as far as
            # the light it saturated on reaches white: a long exposure of a faint glow saturates on light far under a
            # mosaic's white, and drawn white it was a blotch many times brighter than the glow round it, and in a
            # colour mosaic one band of three at white (the Grand Finale high-phase ring mosaics: 269RI HIPHASEFB001's
            # 38 s BL1 and 6.8 s GRN saturated at I/F 0.0009-0.001 in the glow under Saturn, where RED read 0.0013,
            # drew a cyan and blue blob). saturated_code: the clip as bright as the light round it, eased to white from
            # SAT_WHITE, for a patch a smooth glow climbs into; one with an edge or among ringlets stays white (260RI
            # HIPHASEFA001's lone 3.8 s RED, W1865188311_1, saturated over 80% of the frame with a hard edge: still a
            # white block, since nothing round it says how bright it was)
            if full is not None and full.any():
                # (a movie's frame, shown alone: a patch at the top of a smooth lit surface, climbing, drawn as that light)
                climb = climbing(iof, full) if scale.get("sat_white_all") else None
                plain = picture[climb] if climb is not None and climb.any() else None
                picture[full] = saturated_code(iof, full, lambda v: display(v, black, scale.get("sat_white") or scale["white"], gamma,
                                                                            scale.get("shoulder"), toe)[..., 0])
                if plain is not None:
                    picture[climb] = plain
                if scale.get("sat_white_all"):
                    # (a movie's frame, shown alone: a body's clipped disc, a solid patch sat_white_all of the frame or
                    # more with a lit edge, is white, as draw_saturated draws a one frame picture's; obs_mosaic.tile.
                    # Only that patch: a hot pixel or star the frame also saturated keeps saturated_code, as do star
                    # trails and junk round a dark frame. White as a whole it was a bright speck on the sky, 188EN
                    # PLMMPMR001's frame 13, ENCSET 293's frame 30)
                    disc = _white_patch(full if plain is None else full & ~climb, picture, scale["sat_white_all"])
                    if disc is not None:
                        picture[disc] = 255
        sink = _hdr_sink.get()
        if sink and len(iofs) == 1 and saturated and saturated[0] is not None and sink[-1].shape == saturated[0].shape:
            # ... and HDR_SATURATED times white in its recovery map (where it is drawn white)
            sink[-1][saturated[0] & (out[0][..., 0] == 255)] = hdr_code(np.log2(HDR_SATURATED))
        return out
    sky = None
    if off_disk is not None and len(iofs) > 1 and not _sky(iofs).mean() > sky_fraction:
        # a color set's sky lit all over (a faint offset round a small moon): everything off the body's disk
        sky = off_disk(iofs)
    blacks, white, _ = picture_scale(iofs, sky_fraction, sky_percentile, sky=sky,
                                     summing=[summing_of(lbl.get_info()) for lbl in labels])
    if white <= 0:
        return images
    shoulder = SHOULDER if look() == "balanced" else None
    return [display(iof, black, white, gamma, shoulder) for iof, black in zip(iofs, blacks)]


SAT_WHITE = (64, 96)    # (saturated_code) display codes: a saturated patch whose clip, or the light round it, is drawn
                        # under SAT_WHITE[0] keeps that code; from SAT_WHITE[1] it is white, as before; eased between.
                        # Only a faint glow far under white is drawn as itself (269RI's glow under Saturn, 44-47): from
                        # 192, ringlets a long exposure clipped among bright ringlets (195RI HIPHASEC001, 143-245) were
                        # drawn as flat gray bands among white ones
SAT_RING = 3            # px round a saturated patch read for the light it saturated on
SAT_RING_MOST = 4.0     # ... and at most this many times the patch's own clip: what reads far brighter beside a patch the
                        # camera clipped in the same exposure is a bled or spiked pixel, not light (260RI HIPHASEFA001's
                        # W1865188311_1: clipped at 0.0016 I/F, a tenth of its patch's edge read 0.8)
SAT_NEAR = 0.8          # ... a patch whose ring reads this share of its clipped value or more there is a glow that rose
SAT_SMOOTH = (0.3, 0.6) # ... through the camera's limit when this share of its ring does (eased between): drawn as that
                        # glow; under it the patch has an edge and is white (250EN ENCELSPOL001's crescent: its ring the
                        # night side and the sky; 269RI HIPHASEFB001's glow: its whole ring within 2% of the clip)
SAT_RING_PCT = 90       # ... their percentile (not their top: a bled column or a spike beside a patch reads anything)


SAT_SOLID = 0.7   # (_largest_share) a saturated patch whose area is this much of its convex hull or more is a body's disc


SAT_EDGE_LIT = 24   # (_lit_round) display code: a saturated patch whose edge is this bright is part of a lit body (Enceladus 2006's clipped cap: 37-38; junk round a dark frame: 0)


def _lit_round(picture, full):
    """The display code that a quarter of the unsaturated pixels just round mask full (SAT_RING px) reach: a saturated
    disc's edge is in part the lit body it clipped on (Enceladus 2006's terrain round its clipped cap, the sky over its
    limb the rest); junk saturated round a dark frame has only sky round it (Io 2000's eclipse frames 1 and 12, a
    blocky ring round Io in a frame lost in part)."""
    side = 2 * SAT_RING + 1
    edge = cv2.dilate(np.asarray(full, np.uint8), np.ones((side, side), np.uint8)).astype(bool) & ~np.asarray(full, bool)
    v = np.asarray(picture)[edge]
    return float(np.percentile(v, 75)) if v.size else 0.0


def _white_patch(full, picture, share):
    """(display with sat_white_all) The mask of mask full's largest 8-connected patch when it is a body's clipped disc:
    share of the picture or more, solid (SAT_SOLID of its convex hull) and with a lit edge (_lit_round SAT_EDGE_LIT or
    more); else None."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(np.asarray(full, np.uint8), connectivity=8)
    if count < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    patch = labels == k
    if _largest_share(patch) < share or _lit_round(picture, patch) < SAT_EDGE_LIT:
        return None
    return patch


def _largest_share(full):
    """The share of the whole picture that mask full's largest 8-connected patch takes up, when that patch is solid
    (its area SAT_SOLID of its convex hull or more: a body's disc); else 0. A ring of saturated junk round a small
    body with a hole in it (Io 2000's eclipse frames 1 and 12, lines lost, a blocky gray-green ring) is no disc."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(np.asarray(full, np.uint8), connectivity=8)
    if count < 2:
        return 0.0
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    area = float(stats[k, cv2.CC_STAT_AREA])
    contours, _ = cv2.findContours((labels == k).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.contourArea(cv2.convexHull(np.vstack(contours)))
    return area / full.size if hull > 0 and area >= SAT_SOLID * hull else 0.0


def saturated_code(iof, full, draw):
    """The display codes (uint8, one per pixel of full) of the pixels the camera saturated (full) in a picture of I/F
    iof drawn by draw (I/F array -> codes). A patch the light round it climbs up to (SAT_SMOOTH of the unsaturated pixels
    SAT_RING round it within SAT_NEAR of its own clipped value: a smooth glow that rose through the camera's limit) is
    drawn as bright as that light: its own clipped value (its median: a hot pixel or a cosmic ray in the patch
    calibrates to anything) or the SAT_RING_PCT percentile round it (up to SAT_RING_MOST times the clip: where every
    exposure merged saturated, the clipped value sits under what a shorter one measured round it), whichever is
    higher, white once that is drawn at SAT_WHITE[1], eased from SAT_WHITE[0]. A patch with an edge (a sunlit
    crescent against its night side and the sky, a ring arc) is brighter than anything round it says: white, as before.
    So the glow under Saturn that a 38 s exposure saturated on at a hundredth of the mosaic's white is drawn about as
    bright as the glow round it, not as a white blotch, and Enceladus' crescent stays white."""
    full = np.asarray(full, bool)
    iof = np.asarray(iof, np.float32)
    if iof.shape != full.shape:
        iof = cv2.resize(iof, full.shape[::-1], interpolation=cv2.INTER_AREA)
    count, labels = cv2.connectedComponents(full.astype(np.uint8), connectivity=8)
    side = 2 * SAT_RING + 1
    ring = cv2.dilate(full.astype(np.uint8), np.ones((side, side), np.uint8)).astype(bool) & ~full
    near = cv2.dilate(labels.astype(np.float32), np.ones((side, side), np.uint8))   # (the patch each ring pixel is next to)
    from scipy import ndimage
    index = np.arange(1, count)
    level = np.zeros(count, np.float32)
    smooth = np.zeros(count, np.float32)
    if count > 1:
        # (each patch's median from the saturated pixels alone: ndimage.median sorts every pixel it is given by label
        # and value, and given the whole frame it sorted a million of them for a handful of saturated ones, 0.3 to
        # 0.5 s a frame; a patch's pixels are the same either way, so is its median)
        level[1:] = ndimage.median(iof[full], labels[full], index)
        near = near.astype(np.int32)
        on = ring & (near > 0)
        if on.any():
            v, k = iof[on], near[on]
            round_it = ndimage.labeled_comprehension(v, k, index, lambda q: np.percentile(q, SAT_RING_PCT), np.float32, 0.0)
            close = ndimage.mean((v >= SAT_NEAR * level[k]).astype(np.float32), k, index)
            smooth[1:] = np.clip((np.nan_to_num(close) - SAT_SMOOTH[0]) / (SAT_SMOOTH[1] - SAT_SMOOTH[0]), 0, 1)
            level[1:] = np.maximum(level[1:], np.minimum(round_it, SAT_RING_MOST * level[1:]))
    codes = draw(level[None, :]).astype(np.float32)[0]
    w = np.clip((codes - SAT_WHITE[0]) / float(SAT_WHITE[1] - SAT_WHITE[0]), 0, 1)
    codes = codes + (255 - codes) * (w * w * (3 - 2 * w))
    codes = 255 - (255 - codes) * smooth   # (a patch with an edge: white)
    return (codes[labels[full]] + 0.5).astype(np.uint8)[:, None]


"""
The patches of mask full (what the camera saturated) that are the top of a smooth lit surface, not a body of their own:
nearly all of the pixels just round a patch (CLIMB_SHARE of its SAT_RING px ring) and most of a wider band round it
(the median of its CLIMB_WIDE px band) read within CLIMB_NEAR of its own clipped value (its median), so the light
climbs right up to the camera's limit and the patch is only a little brighter than it. Such a patch is drawn as that
light, its own clipped value, never white: painted white, each filter's patch (each saturated over its own part of
the limb, the exposures running from 0.08 to 12 s) was a flat white plateau far over the lit haze beside it, 60-75% of
white, and in colour the plateaus that do not line up drew Titan's bright limb as hard violet, white and orange bands
(T-93, 2013-07-26, ISS_195TI_EUVFUV001_UVIS: WAC RED, GRN, BL1 and VIO saturated over 1 to 4% of each frame, every
patch's ring within 2-6% of its clip; Sam, 12-01: "titan processing on WAC can be very harsh", "mainly on color pics").
A clipped disc or crescent against the sky or its night side (Enceladus, a moon's lit cap) has dark sky in its band
and stays white. iof: the picture the patches are measured on (linear, any scale with its black at 0 or near it),
full: bool mask of the same shape. Returns a bool mask (all False when no patch is one).
"""
CLIMB_SHARE = 0.9   # (climbing) of a patch's ring within CLIMB_NEAR of its clipped value
CLIMB_NEAR = 0.85   # ... the share of its clipped value the light round it reads
CLIMB_WIDE = 15     # (climbing) px (of 1024) round the patch in its wider band, whose median is within CLIMB_NEAR too
CLIMB_LEAST = 4     # (climbing) px: patches smaller than this are left as they are (a hot pixel, a cosmic ray)


def climbing(iof, full):
    full = np.asarray(full, bool)
    out = np.zeros(full.shape, bool)
    if not full.any():
        return out
    iof = np.asarray(iof, np.float32)
    if iof.shape != full.shape:
        iof = cv2.resize(iof, full.shape[::-1], interpolation=cv2.INTER_AREA)
    k = max(1.0, full.shape[1] / 1024)
    side = 2 * max(1, int(round(SAT_RING * k))) + 1
    wide = 2 * max(1, int(round(CLIMB_WIDE * k))) + 1
    # (the specks along a patch's ragged edge, where the light hovers at the clip, are one patch with it: alone, each
    # speck's ring is its patch's and they were left white, a dotted outline round the patch drawn as its light)
    grouped = cv2.dilate(full.astype(np.uint8), np.ones((side, side), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(grouped, connectivity=8)
    labels = np.where(full, labels, 0)
    for i in range(1, count):
        x, y, w, h = (int(v) for v in stats[i, :4])
        pad = wide
        y0, y1, x0, x1 = max(0, y - pad), min(full.shape[0], y + h + pad), max(0, x - pad), min(full.shape[1], x + w + pad)
        patch = labels[y0:y1, x0:x1] == i
        if patch.sum() < CLIMB_LEAST:
            continue
        other = full[y0:y1, x0:x1]
        v = iof[y0:y1, x0:x1]
        level = float(np.median(v[patch]))
        if level <= 0:
            continue
        ring = cv2.dilate(patch.astype(np.uint8), np.ones((side, side), np.uint8)).astype(bool) & ~other
        band = cv2.dilate(patch.astype(np.uint8), np.ones((wide, wide), np.uint8)).astype(bool) & ~other
        if ring.sum() < 4 or band.sum() < 4:
            continue
        if (v[ring] >= CLIMB_NEAR * level).mean() >= CLIMB_SHARE and float(np.median(v[band])) >= CLIMB_NEAR * level:
            out[y0:y1, x0:x1] |= patch
    return out


"""
A classic color picture's channels (linear, 0-1, white = 1) with their darkest part neutral: a pixel's color fades in
with its brightness (the channels' mean) from gray at 0 to all of it at CLASSIC_NEUTRAL, as the balanced look's toe
does (tone), so what is left over one channel's black (a stray light glow in one filter, its noisier sky) is not a
tint. Brightness is unchanged
"""
def neutral_dark(x):
    x = np.stack(x).astype(np.float32)
    k = np.clip(x.mean(axis=0) / np.float32(CLASSIC_NEUTRAL), 0, 1)
    if (k < 1).any():
        x += (x.mean(axis=0) - x) * (1 - k * k * (3 - 2 * k))
    return x


"""
neutral_dark on a classic color picture already drawn and aligned (BGR uint8 images, one per channel, gamma encoded),
after its alignment, so the channels it was aligned on are the ones it was drawn with before
"""
def neutral_display(imgs, gamma=2.2):
    x = neutral_dark([decode(im[..., 0].astype(np.float32) / 255, gamma) for im in imgs])
    return [cv2.cvtColor((encode(np.clip(c, 0, 1), gamma) * 255 + 0.5).astype(np.uint8), cv2.COLOR_GRAY2BGR) for c in x]


"""
Each channel's I/F image, calibrating those not given; None for a frame that can't be calibrated.
Each is calibrated at full depth: from deep's picture for it (color_image.load_aligned: its stack at full depth,
stacking.load_stacked's deep, filled as its display copy was), or where there is none from the frame's own stored
values (depth_image), never from its display copy in images (255 levels over its range: the dark codes merged)
"""
def calibrated_each(labels, images, iofs=None, deep=None):
    given = iofs or [None] * len(labels)
    deep = deep or [None] * len(labels)
    iofs = []
    for lbl, image, iof, picture in zip(labels, images, given, deep):
        if iof is None:
            png = ds.imread(lbl.export(), cv2.IMREAD_GRAYSCALE)
            info = lbl.get_info()
            if picture is None and summing_of(info) > 1:
                # (a summed frame's own stored values still have what it lost in downlink, bridged before it is
                # enlarged; a picture given is filled already)
                iof = calibrate(png, info, depth_image(png, info), lost=~lbl.valid_mask(camera=True))
            else:
                iof = calibrate(png, info, depth_image(png, info) if picture is None else picture)
        iofs.append(iof)
    return iofs


"""
The channels' I/F images (float32), calibrating those not given; None if any frame can't be calibrated
"""
def _calibrated(labels, images, iofs=None, deep=None):
    iofs = calibrated_each(labels, images, iofs, deep)
    if any(iof is None for iof in iofs):
        failed = [lbl.get_info().get("path") for lbl, iof in zip(labels, iofs) if iof is None]
        print(f"Can't calibrate {failed}, using the stretched frames")
        return None
    return [iof.astype(np.float32) for iof in iofs]


"""
Balanced composites, drawn after their channels are aligned (color_image.load_aligned): each channel's
linear brightness above its sky level (white = 1), and the noise margin in the same units, for tone.
Taking the margin off each channel on its own (a black above the sky per channel) changes the color of
everything only a little brighter than the sky, a shadowed ring or a night side: the channel that is
dimmest there loses the largest share of itself. tone takes it off the picture's brightness instead, so
dim parts keep the color the camera measured and only get darker.
labels, images, iofs = as load_channels; floor = how much of the picture's floor black to take (0 to 1, saturated_floor); glow = how much of its glow black (0 to 1, saturated_glow)
off_disk = for a color set, a function of its channels' I/F giving where its sky is off its body's disk (a mask, or None),
asked only when _sky finds under a tenth of the frame is sky (color_image.dim_off_disk)
returns (channels, margin, the channel mix (color_mix) or None), or None when a frame can't be calibrated or there is nothing to draw
"""
def load_linear(labels, images=None, iofs=None, floor=1.0, glow=1.0, off_disk=None, deep=None):
    if images is None:
        images = [lbl.resize_image() for lbl in labels]
    iofs = _calibrated(labels, images, iofs, deep)
    if iofs is None:
        return None
    # the sky is measured once, for the scale and the toe below
    sky = _sky(iofs)
    share = 0.1   # (_balanced_scale's sky_fraction)
    if len(iofs) > 1 and not sky.mean() > share and off_disk is not None:
        # a color set's sky lit all over (stray light, a faint offset round a small moon): everything off the body's
        # disk is its sky (off_disk), so each channel's level is set on it and none of the light tints the sky
        disk_sky = off_disk(iofs)
        if disk_sky is not None and disk_sky.mean() > share:
            sky = disk_sky
    levels, margin, white, measured = _balanced_scale(iofs, share, sky=sky, floor=floor, glow=glow,
                                                      summing=[summing_of(lbl.get_info()) for lbl in labels])
    if white > 0 and all(overexposed(lbl.get_info()) for lbl in labels):
        # frames the planners exposed past full well on purpose: white from what the camera did not saturate
        white = unsaturated_white(iofs, levels, margin, white,
                                  [saturated_of(lbl, iof.shape[:2]) for lbl, iof in zip(labels, iofs)])
    if white <= 0:
        return None
    channels = [(iof - np.float32(level)) / np.float32(white) for iof, level in zip(iofs, levels)]
    infos = [lbl.get_info() for lbl in labels]
    # a two-filter set's own lit level per band, for its approximate color where the table lacks a band (pair_mix)
    pair = None
    if len(channels) == 2:
        both = np.mean(channels, axis=0)
        lit = both > 0.2 * np.percentile(both, 99)
        if lit.sum() > 100:
            pair = [float(np.median(c[lit])) for c in channels]
    mix = color_mix(_value(infos[0], "INSTRUMENT_ID", ""), [band_of(i) for i in infos], _value(infos[0], "TARGET_NAME", ""),
                    own=True, obs=_value(infos[0], "OBSERVATION_ID", ""), levels=pair)
    false = isinstance(mix, FalseMix)
    lum = None
    if false:
        # false color: the mission's typical balance of the body (the table) misses a frame unlike it (Saturn's
        # high latitudes); FALSE_OWN of what is left between the picture's own lit bands is taken off as well. A
        # movie of one scene, whose frames are alike, still keeps one color
        bands = two_bands(channels)
        lum = np.mean(channels, axis=0)
        lit = lum > 0.2 * np.percentile(lum, 99)
        if lit.sum() > 100:
            # over the pixels near the picture's typical band ratios, so rings or a bright equatorial band don't steer it
            logs = [np.log(np.maximum(c[lit], 1e-6) / np.maximum(lum[lit], 1e-6)) for c in bands]
            typical = np.logical_and.reduce([np.abs(v - np.median(v)) < OWN_NEAR for v in logs])
            if typical.sum() > 100:
                lit = np.where(lit)
                lit = tuple(i[typical] for i in lit)
            tint = tint_of(_value(infos[0], "TARGET_NAME", ""))
            own = [float(np.median(c[lit])) * g for c, g in zip(bands, np.diagonal(mix))]
            if min(own) > 0:
                gains = spread_capped([g * o ** FALSE_OWN for g, o in zip(np.diagonal(mix), balance(own, tint))])
                mix = np.diag(np.asarray(gains, np.float32)).view(FalseMix)
                mix.tint = tint
    margin /= white
    sky = sky if measured else np.ones(iofs[0].shape, dtype=bool)
    if measured:
        # the toe starts no lower than the darker half of the sky's own brightness (SKY_DARK of it stays black),
        # since the gamma lifts even a tiny remainder into visible grain. Only the darker half, by its mean over
        # 15 pixels, so faint ring glow or a night side in the sky doesn't count as sky
        lum = np.mean(channels, axis=0) if lum is None else lum
        local = cv2.blur(lum, (15, 15))
        dark = sky & (local <= np.median(local[sky]))
        if len(iofs) == 1 and _mostly_sky(iofs[0]) is not None:
            # a frame of sky all over round a speck (_mostly_sky, flat but for its banding): all of its sky, so the
            # brighter half of its banding and blotchy noise isn't left above black as islands that white lifts into
            # bright worms (m-calypso05, m-pallene15 stills, Fable 11-24)
            dark = sky
        if dark.sum() > 100:
            margin = max(margin, float(np.percentile(lum[dark], SKY_DARK)))
    if len(channels) > 1 and (measured or false):
        # without sky (a body filling the frame) the grain is measured on the whole picture
        channels = _clean_spikes(channels, sky, false, summing=[summing_of(i) for i in infos])
        if measured:
            channels = _clean_streaks(channels, sky, false)
    # (and, with no sky, the frames' labels, for tone's night side black: night_black)
    return channels, margin, mix, (None if measured else infos)


"""
Hot pixels and cosmic ray hits in one channel of a composite: a pixel far above its 3x3 median in its own
channel (SPIKE times that channel's sky grain, and above twice the median) where no other channel has a
peak within 2 pixels, is set to its median. False color (natural), whose balance would make them salmon or cyan dots:
against a 5x5 median, so 2x2 clusters go too, and where not every other channel peaks, so two-channel hits go. Drawn together (tone), such a pixel would be a pastel dot; a
star or a small bright feature is in every channel, so it stays.
channels = linear channels, not yet aligned; sky = the sky mask
"""
def _clean_spikes(channels, sky, natural=False, summing=None):
    # on summed frames at the camera's own pixel size (summing_of): one of its pixels is a 2x2 or 4x4 block of the
    # picture's, which a 3x3 median here keeps whole, so a cosmic ray stayed as a colored dot
    s = min(summing) if summing else 1
    if s > 1 and all(c.shape[0] % s == 0 and c.shape[1] % s == 0 for c in channels):
        h, w = channels[0].shape[:2]
        small = [cv2.resize(np.asarray(c, np.float32), (w // s, h // s), interpolation=cv2.INTER_AREA) for c in channels]
        sky_small = cv2.resize(np.asarray(sky, np.uint8), (w // s, h // s), interpolation=cv2.INTER_NEAREST) > 0
        cleaned = _clean_spikes(small, sky_small, natural)
        out = []
        for c, a, b in zip(channels, small, cleaned):
            hit = cv2.resize((b != a).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
            out.append(np.where(hit, cv2.resize(b, (w, h), interpolation=cv2.INTER_NEAREST), c))
        return out
    meds = [cv2.medianBlur(c, 5 if natural else 3) for c in channels]
    res = [c - m for c, m in zip(channels, meds)]
    noises = [float(np.percentile(np.abs(r[sky]), 99)) / 2.6 for r in res]
    peaks = [cv2.dilate(r, np.ones((5, 5), np.uint8)) > SPIKE * n for r, n in zip(res, noises)]
    out = []
    for i, (c, m, r, n) in enumerate(zip(channels, meds, res, noises)):
        spike = (r > SPIKE * n) & (r > m) & (r > 0)
        others = [p for j, p in enumerate(peaks) if j != i]
        # natural color: not where every other channel peaks too (a star or a moon); raw: where none does
        spike &= ~np.logical_and.reduce(others) if natural else ~np.logical_or.reduce(others)
        out.append(np.where(spike, m, c))
    return out


"""
Cosmic ray tracks in one channel of a composite's sky: a streak 2 to 6 pixels wide, which a 3x3 median
(_clean_spikes) takes for the sky itself, so it came out as a blue, green or red dash. In the sky (its holes closed,
since _sky leaves the bright track out), a pixel far above its channel's STREAK x STREAK opening (what is left once
every bright patch narrower than that is taken off: SPIKE times the channel's sky grain, measured as _clean_spikes
does) where no other channel peaks within 2 pixels (natural: not every other one), with the faint pixels round it, is
set to the mean of the sky round it. A star is in every channel, so it stays; the body is not sky, and the sky
within 2 STREAK px of a body (STREAK_BODY) is left as it is (a limb's haze or a plume can be brighter in one filter).
channels = linear channels, not yet aligned; sky = the measured sky mask
"""
def _clean_streaks(channels, sky, natural=False):
    near = cv2.morphologyEx(sky.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((2 * STREAK + 1,) * 2, np.uint8)) > 0
    # nor next to a body (STREAK_BODY px or more not sky): a limb's haze or a plume's root may be in one filter only
    count, labels, stats, _ = cv2.connectedComponentsWithStats((~sky).astype(np.uint8), connectivity=8)
    big = np.isin(labels, 1 + np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= STREAK_BODY))
    near &= ~(cv2.dilate(big.astype(np.uint8), np.ones((4 * STREAK + 1,) * 2, np.uint8)) > 0)
    if not near.any():
        return channels
    box = np.ones((STREAK, STREAK), np.uint8)
    res = [c - cv2.morphologyEx(c, cv2.MORPH_OPEN, box) for c in channels]
    # the opening of grain sits below the sky, so its residual is measured above its own typical value
    res = [r - np.float32(np.median(r[sky])) for r in res]
    noises = [float(np.percentile(np.abs(c - cv2.medianBlur(c, 3))[sky], 99)) / 2.6 for c in channels]
    peaks = [cv2.dilate(r, np.ones((5, 5), np.uint8)) > SPIKE * n for r, n in zip(res, noises)]
    out = []
    for i, (c, r, n) in enumerate(zip(channels, res, noises)):
        streak = near & (r > SPIKE * n)
        others = [p for j, p in enumerate(peaks) if j != i]
        streak &= ~np.logical_and.reduce(others) if natural else ~np.logical_or.reduce(others)
        if not streak.any():
            out.append(c)
            continue
        # and its faint edge
        streak |= near & (cv2.dilate(streak.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & (r > 2 * n)
        keep = (sky & ~streak).astype(np.float32)
        win = (4 * STREAK + 1,) * 2
        fill = cv2.blur(c * keep, win) / np.maximum(cv2.blur(keep, win), 1e-6)
        fill = np.where(cv2.blur(keep, win) > 0.05, fill, cv2.morphologyEx(c, cv2.MORPH_OPEN, box))
        out.append(np.where(streak, fill, c).astype(c.dtype))
    return out


"""
Balanced composites' channels (load_linear, aligned) as BGR uint8 images: the noise margin comes off the
brightness (the channels' mean) through a toe (TOE), black up to its start (the sky at or below its own level is
black), then turning into the brightness less the margin, and every channel is scaled by the same factor, so a pixel
keeps its color.
Past the shoulder the brightest channel rolls off softly (roll_off), the others by the same factor. mix = the
set's channel mix (color_mix), applied first, on the linear values. A bright subject's highlights are drawn on an
eased gamma (eased_gamma, from its lit median; encode_eased). saturated = optional list, one per channel, of the pixels
the camera saturated in it (a color set's, aligned with the channels, or None): a channel saturated where another is
not is filled from those (fill_saturated), so channels that clipped at different levels don't come out yellow, red or
cyan (a saturated limb, Hyperion's bright side) and the surface the others saw stays; where every channel saturated,
neutral white.
"""
still_look = contextvars.ContextVar("still_look", default=None)   # color_image.load_aligned: a Saturn picture's look


def tone(channels, margin, mix=None, shoulder=SHOULDER, gamma=2.2, saturated=None, night=None):
    every = None
    if saturated is not None and any(m is not None and m.any() for m in saturated):
        channels, every = fill_saturated(channels, saturated)
    if mix is not None:
        # a two-filter set's mix is on three channels, green the mean of the two (color_mix)
        channels = two_bands(channels)
    x = np.stack(channels).astype(np.float32)
    if mix is not None:
        x = apply_mix(mix, x)
    lum = x.mean(axis=0)
    if night:
        # a balanced picture with no sky: Saturn's night side's black (night_black: night, its frames' labels), on the
        # brightness drawn here, after the mix and whatever the set was drawn from (a set drawn grey from one filter
        # has no mix: W1738173795, its night side at 0.005 where its mixed bands read 0.04, went to pure black)
        margin = max(margin, night_black(lum, night, margin))
    w = max(margin / 8, min(margin, TOE))
    # how far past the margin the toe starts: 0 for a sky's margin (centred on it), half its width for a floor black
    late = w / 2 * min(max(margin / TOE - 1, 0.0), 1.0) if TOE > 0 else w / 2
    start = margin - w / 2 + late
    if w > 0:
        toed = np.where(lum <= start, 0, np.where(lum <= start + w, (lum - start) ** 2 / (2 * w),
                                                  lum - margin - late))
        x *= np.where(lum > 0, toed / np.maximum(lum, 1e-12), 0)
        # and neutral at black: through the toe a pixel's color comes in with its brightness, from gray at the toe's
        # start to all of it at its top, so the sky's grain and what is left of a faint veil (one filter's noisier
        # sky, a stray light offset) fade to black without a tint (fix plan D: violet, teal, brown, blue-gray skies)
        k = np.clip((lum - start) / w, 0, 1)
        if TOE_NEUTRAL and (k < 1).any():
            gray = x.mean(axis=0)
            x += (gray - x) * (1 - k * k * (3 - 2 * k))
    look = still_look.get()
    if look and look.get("headroom"):
        # Saturn's atmosphere (obs_mosaic.saturn_look): white given headroom over the disk's, so its bright half is not
        # rolled off by the shoulder into a few levels (what the camera saturated is still drawn white, below)
        # ... on the body's disk only where SPICE puts it (look["disk"]: x, y, radius px at 1024; obs_mosaic.ring_white
        # for a movie): the rings and the sky round it keep today's white, eased over RING_SOFT of the radius at the limb
        h = np.float32(1 / look["headroom"])
        if look.get("disk"):
            k = x.shape[2] / 1024
            cx, cy, r = (v * k for v in look["disk"])
            r *= 1.0   # (obs_mosaic.RING_DISK)
            soft = 0.06   # (obs_mosaic.RING_SOFT; obs_mosaic imports this module, so the value is kept here too)
            ys = np.arange(x.shape[1], dtype=np.float32)[:, None] - np.float32(cy)
            xs = np.arange(x.shape[2], dtype=np.float32)[None, :] - np.float32(cx)
            t = np.clip((np.sqrt(ys * ys + xs * xs) - np.float32(r * (1 - soft))) / np.float32(2 * soft * r), 0, 1)
            on = 1 - t * t * (3 - 2 * t)
            x *= (1 - (1 - h) * on).astype(np.float32)
        else:
            x *= h
    eased = eased_gamma(gamma, lit_median(x.max(axis=0)))
    # HDR (hdr_capture): the picture's brightness before the shoulder and the clip below, white = 1 (a new array:
    # x itself is not touched, so the picture drawn is the same with HDR on or off)
    sink = _hdr_sink.get()
    linear = x.max(axis=0) if sink is not None else None
    if shoulder:
        _shoulder(x, shoulder)
    if every is not None:
        x[:, every & ~climbing(x.max(axis=0), every)] = 1.0
    x = np.clip(x, 0, 1)
    drawn = [cv2.cvtColor((encode_eased(c, gamma, eased) * 255 + 0.5).astype(np.uint8), cv2.COLOR_GRAY2BGR) for c in x]
    if sink is not None:
        try:
            if every is not None:
                linear[every] = HDR_SATURATED
            sink.append(recovery_map(linear, drawn))
        except Exception as e:
            print(f"No HDR map: {e}")
    return drawn


"""
HDR. tone draws an 8-bit picture: white at the lit body's WHITE_PCT percentile, what is brighter rolled off by the
shoulder and clipped, then gamma encoded. With hdr_capture open, tone also keeps a recovery map of that picture: per
pixel of its highlights (HDR_FROM), log2 of how much brighter the linear picture was than the one drawn (decoded at
HDR_GAMMA), from HDR_LOG2[0] to
HDR_LOG2[1] stops in 8 bits (0 stops at code HDR_ZERO). The drawn picture times 2 ** map is the picture with its highlights
linear again, white = 1, what the camera saturated (HDR_SATURATED) included, and its mid tones and shadows as drawn, so an HDR still (PQ AVIF, a gain map
JPEG) can be made from the cached picture and its map with no pipeline run, on any display curve. Shadows keep the 8-bit
picture's steps. The drawn picture is the same bytes with the capture open or not.
"""
HDR_LOG2 = (-1.0, 4.0)   # recovery map range, stops (a code is 5/255 of a stop)
HDR_GAMMA = 2.2          # the drawn picture decoded at this gamma for the map (the gamma tone draws on)
HDR_SATURATED = 8.0      # what the camera saturated, in the map: this many times white (past any display's peak)
HDR_FROM = (0.4, 0.7)    # the map's highlights: from this share of white (0 stops under it) to all of it at the second
HDR_EPS = 1.0 / 1024     # added to both sides of the ratio, so black over black is 0 stops
HDR_ZERO = int(round(-HDR_LOG2[0] / (HDR_LOG2[1] - HDR_LOG2[0]) * 255))
_hdr_sink = contextvars.ContextVar("hdr_sink", default=None)


@contextlib.contextmanager
def hdr_capture():
    """While open (in this thread or task), each tone call appends its recovery map (uint8, H x W) to the list
    yielded; the last one is the picture's"""
    sink = []
    token = _hdr_sink.set(sink)
    try:
        yield sink
    finally:
        _hdr_sink.reset(token)


_hdr_served = threading.local()


def hdr_note_served(picture, stops):
    """A picture maker's note (this thread) of the cached picture it just served and its recovery map's path, for an
    HDR version of it (the frame server's hdr=1, an HDR film); (None, None) to clear it"""
    _hdr_served.pair = (picture, stops)


def hdr_served():
    """(picture, map) the last maker on this thread served (hdr_note_served), or (None, None)"""
    return getattr(_hdr_served, "pair", (None, None))


def hdr_sink():
    """The list hdr_capture opened here, or None"""
    return _hdr_sink.get()


def recovery_map(linear, drawn, gamma=HDR_GAMMA):
    """linear (H x W, white = 1, before the shoulder and clip) over drawn (tone's BGR uint8 channels, their max,
    decoded at gamma), as log2 stops in uint8 (HDR_LOG2)"""
    shown = np.max([d[..., 0] for d in drawn], axis=0).astype(np.float32) / 255
    shown = np.power(shown, np.float32(gamma if isinstance(gamma, (int, float)) else HDR_GAMMA))
    stops = np.log2((np.maximum(linear, 0) + HDR_EPS) / (shown + HDR_EPS))
    # only the highlights: 0 stops under HDR_FROM of white, all of it from HDR_FROM[1] up (smoothstep between), so the
    # shadows and mid tones of an HDR still are the drawn picture's own and the map is small (mostly one code)
    t = np.clip((linear - np.float32(HDR_FROM[0])) / np.float32(HDR_FROM[1] - HDR_FROM[0]), 0, 1)
    stops *= t * t * (3 - 2 * t)
    lo, hi = HDR_LOG2
    return (np.clip((stops - lo) / (hi - lo), 0, 1) * 255 + 0.5).astype(np.uint8)


def hdr_code(stops):
    """The recovery map's code for so many stops"""
    lo, hi = HDR_LOG2
    return int(round(np.clip((stops - lo) / (hi - lo), 0, 1) * 255))


def recover(rgb, stops):
    """The linear picture (H x W x 3 float32, white = 1) from a drawn picture (uint8, gamma encoded) and its recovery
    map (uint8): what an HDR still is made from"""
    lo, hi = HDR_LOG2
    gain = np.exp2(stops.astype(np.float32) / 255 * (hi - lo) + lo)
    return np.power(rgb.astype(np.float32) / 255, np.float32(HDR_GAMMA)) * gain[..., None]


"""
A color set's channels (linear, aligned) with each channel's saturated pixels (masks, one per channel or None) filled
from the channels that did not saturate there: each of those scaled by the set's typical ratio of the two (the median
over the lit pixels neither saturated), averaged. The camera says nothing of the color there (the clipped value is only
a floor of the true one, and the channels clip at different levels: a limb glare yellow, Hyperion's bright side cyan),
so it gets the picture's typical color with the surface the others saw. Returns (channels, the pixels every channel saturated, or None)
reach: the ratio the picture has near each pixel instead (over a Gaussian of reach pixels, the typical one where too
little near it says), for a picture whose colour changes across it: a mosaic of Saturn from its pole's blue-green to its
gold lower latitudes, where the one typical ratio gave the clipped gold the pole's green.
where: the pixels a ratio may be measured over (with the lit ones), None for every one; floor: False for pixels a
channel did not see rather than saturated (color_image.per_body's far body behind a nearer one in some filter), which
are filled with the ratio alone, never brought up to the channel's clipping.
"""
FILL_NEAR = 0.05   # (fill_saturated's reach) the share of the pixels round one measured, from which their ratio is used whole
FILL_FLOOR = 99.9  # (fill_saturated) percentile of a channel's unsaturated lit pixels a pixel it saturated is filled no darker than
FILL_MOST = 0.5    # (fill_saturated) a channel saturated over more than this share of the lit picture is filled from the others alone, not floored


def lit_of(channels):
    """The lit pixels of a picture's channels (linear): where the brightest channel is a fifth of its top or more."""
    top = np.max([np.asarray(c, np.float32) for c in channels], axis=0)
    return top > 0.2 * np.percentile(top, 99)


def mostly_saturated(mask, lit):
    """Whether a channel saturated (mask) over most of the lit picture (FILL_MOST): too little of it is left to say how
    bright it was, so its fill takes the others' colour whole. The North Pole map movie (175SA NPOLMAP001: RED
    saturated over about 70% of the disk) drew salmon floored, the pale gold its neighbours give it filled."""
    n = int(lit.sum())
    return n > 0 and float((np.asarray(mask, bool) & lit).sum()) > FILL_MOST * n


def fill_saturated(channels, masks, reach=None, where=None, floor=True):
    masks = [np.zeros(channels[0].shape, bool) if m is None else np.asarray(m, bool) for m in masks]
    x = [np.asarray(c, np.float32) for c in channels]
    lit = lit_of(x)
    seen = lit if where is None else lit & np.asarray(where, bool)
    out = []
    for i, (c, m) in enumerate(zip(x, masks)):
        if not m.any():
            out.append(c)
            continue
        total = np.zeros(c.shape, np.float32)
        count = np.zeros(c.shape, np.float32)
        for j, (o, n) in enumerate(zip(x, masks)):
            both = seen & ~m & ~n & (o > 0)
            if j == i or both.sum() < 100:
                continue
            ratio = np.float32(np.median(c[both] / o[both]))
            use = m & ~n
            if reach:
                # (worked out at a smaller size: the blur is wide)
                q = max(1, int(reach // 8))
                small = lambda v: cv2.resize(v, (max(1, v.shape[1] // q), max(1, v.shape[0] // q)), interpolation=cv2.INTER_AREA)
                big = lambda v: cv2.resize(v, (c.shape[1], c.shape[0]), interpolation=cv2.INTER_LINEAR)
                w = both.astype(np.float32)
                num = cv2.GaussianBlur(small(c * w), (0, 0), reach / q)
                den = cv2.GaussianBlur(small(o * w), (0, 0), reach / q)
                near = cv2.GaussianBlur(small(w), (0, 0), reach / q)
                # (where little near says, eased to the typical ratio)
                k = np.clip(near / FILL_NEAR, 0, 1)
                field = big(k * num / np.maximum(den, 1e-6) + (1 - k) * ratio)
                total[use] += field[use] * o[use]
            else:
                total[use] += ratio * o[use]
            count[use] += 1
        filled = c.copy()
        some = count > 0
        filled[some] = total[some] / count[some]
        # never under the channel's clipping: a saturated pixel is at least as bright as the brightest the channel
        # read where it did not saturate (the top of its unsaturated lit pixels, just under where it clipped). The
        # ratio is measured where the channel did not clip, its dimmer part, so a channel that clipped over much of
        # the frame was filled under its own clipping and the other's colour took over: Saturn 2011 (150SA
        # NHEMMOVIE001, RED saturated over a third of the frame, GRN over a tenth) drew flat yellow-green patches
        # with ragged edges along GRN's clipping. Not for a channel saturated over most of the picture
        # (mostly_saturated), whose fill keeps the others' colour.
        under = lit & ~m
        if floor and some.any() and under.sum() >= 100 and not mostly_saturated(m, lit):
            floor = np.float32(np.percentile(c[under], FILL_FLOOR))
            filled[some] = np.maximum(filled[some], floor)
        out.append(filled)
    every = np.logical_and.reduce(masks)
    return out, (every if every.any() else None)


"""
The median of a picture's lit pixels, on its brightest channel (white = 1): those over a fifth of its 99th percentile,
as false color's balance takes them, and not the ones drawn saturated (draw_saturated puts them far past white). 0 for
a picture with under 100 such pixels
"""
def lit_median(top):
    top = np.asarray(top, dtype=np.float32)
    unsaturated = top[top < SATURATED / 2]
    if unsaturated.size < 100:
        return 0.0
    lit = unsaturated[unsaturated > 0.2 * np.percentile(unsaturated, 99)]
    return float(np.median(lit)) if lit.size >= 100 else 0.0


"""
The gamma a bright subject's highlights are drawn on: gamma, eased toward least (EASE_GAMMA; never raised, never below
it) as its lit median (lit, white = 1) goes from EASE_LIT[0] to EASE_LIT[1], so a bright subject spreads over the range
instead of sitting in the top tenth of it; gamma as given when it is a curve ("srgb") or already at or under least
"""
def eased_gamma(gamma, lit, least=EASE_GAMMA):
    if isinstance(gamma, str) or gamma <= least:
        return gamma
    t = min(max((lit - EASE_LIT[0]) / (EASE_LIT[1] - EASE_LIT[0]), 0.0), 1.0)
    return round(float(gamma - (gamma - least) * t), 4)


"""
Display brightness (0-1) from linear brightness (0-1, white = 1) for a single picture (tone): encode at gamma up to
EASE_TOE[0], at eased from EASE_TOE[1], a smoothstep blend of the two in between (monotonic for gammas from 1.5 up);
encode itself when eased is gamma
"""
def encode_eased(x, gamma, eased):
    if eased == gamma:
        return encode(x, gamma)
    t = np.clip((x - np.float32(EASE_TOE[0])) / np.float32(EASE_TOE[1] - EASE_TOE[0]), 0, 1)
    shadows = encode(x, gamma)
    return shadows + t * t * (3 - 2 * t) * (encode(x, eased) - shadows)


"""
One picture's own display scale, as load_channels uses it: (black per channel, white, whether the
blacks were measured on the sky or left at zero for want of sky), in I/F.
iofs = the picture's channels, float32 I/F
"""
def picture_scale(iofs, sky_fraction=0.1, sky_percentile=98, floor=True, sky=None, summing=None):
    # Sky is where every channel is dark; without enough sky the black point stays at zero. sky: a sky of the
    # caller's instead (load_channels' off_disk)
    sky = _sky(iofs) if sky is None else sky
    blacks = [0.0] * len(iofs)
    measured = bool(sky.mean() > sky_fraction)
    if look() == "classic":
        # Black point per channel: just above the sky left after the bias (dark current,
        # stray light, noise), so the sky's noise, DN steps and lossy compression blocks
        # don't come out as colored speckle
        if measured:
            blacks = [np.percentile(iof[sky], sky_percentile) for iof in iofs]
        # One white point for all channels: the brightest channel's brightest pixel, after a
        # 3x3 median so a single cosmic ray hit or hot pixel can't set it
        white = max(cv2.medianBlur(iof - np.float32(black), 3).max() for iof, black in zip(iofs, blacks))
        if summing and max(summing) > 1:
            # (at the camera's own pixel size on a summed frame, but only on a sunlit picture, as _balanced_scale's guard)
            native = max(_despeckled(iof - np.float32(black), s).max() for iof, black, s in zip(iofs, blacks, summing))
            if native < white:
                sunlit = _sunlit(iofs)
                white = native * sunlit + white * (1 - sunlit)
        return blacks, white, measured
    # the sky just measured, not measured again (a percentile of every pixel of each channel)
    levels, margin, white, measured = _balanced_scale(iofs, sky_fraction, sky_percentile, sky=sky, floor=floor,
                                                      summing=summing)
    return [level + margin for level in levels], white, measured


"""
How much a picture is sunlit surface rather than lit sky, 0 to 1: its median I/F (its brightest channel's) on GLOW_IOF's
log scale, as the glow black reads it (under GLOW_IOF[0] lit sky: an aurora stare, a night sky)
"""
def _sunlit(iofs):
    median = max(max(float(np.median(i)) for i in iofs), 1e-12)
    return float(np.clip(np.log(median / GLOW_IOF[0]) / np.log(GLOW_IOF[1] / GLOW_IOF[0]), 0, 1))


"""
How many of the picture's (1024 px) pixels across one of the camera's pixels is: 2 on a SUM2 frame (512 lines), 4 on a
SUM4 frame (256 lines), else 1
"""
def summing_of(info):
    try:
        lines = int(str(info.get("LINES", "1024")).strip() or 1024)
    except ValueError:
        return 1
    return max(1, 1024 // lines) if 0 < lines < 1024 else 1


"""
A 3x3 median of img (2-D, float32) at the camera's own pixel size: s = summing_of, the picture's pixels across one of the
camera's (a summed frame's resized picture). At s 1, cv2.medianBlur's own
"""
def _despeckled(img, s=1):
    img = np.asarray(img, np.float32)
    if s <= 1 or img.shape[0] % s or img.shape[1] % s:
        return cv2.medianBlur(img, 3)
    h, w = img.shape[:2]
    small = cv2.medianBlur(cv2.resize(img, (w // s, h // s), interpolation=cv2.INTER_AREA), 3)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)


"""
Sky is where every channel is dark: under SKY_CUT of its 99.9th percentile, or, where that cut runs through the sky's
own noise (a frame of empty sky, nothing lit but stars: its cut sits at about the noise's middle once the noise is
measured at full depth, #491, so half the sky was taken for lit and drawn as a gray floor with its line stripes,
N1637448980_1, N1444023957_1), within SKY_NOISE times that noise of the sky's level. The noise is the dark pixels'
spread below their median (their 16th percentile to it), which a glow or a body above the sky does not reach; the cut
runs through it when the darkest pixels' top (the cut) is within SKY_SPLIT times it of their median, and only on a
frame that is noise and stars alone (_noise_only): a faint ring band under one bright ring keeps its cut.
"""
SKY_CUT = 0.05     # of the 99.9th percentile
SKY_NOISE = 4.0    # the sky's noise times this above its level is sky too, where the cut runs through the noise ...
SKY_SPLIT = 2.0    # ... (the cut within this many times the noise of the dark pixels' median)
SKY_FLAT = 0.4     # ... and only on a frame of noise alone: blurred, it varies by at most this times the noise ...
SKY_FLAT_PX = 32   # ... over this many pixels (sigma) (_noise_only)


def _noise_only(iof, middle, noise):
    """Whether a frame is its sky's noise and stars alone (middle, noise: its dark pixels' level and spread): blurred over
    SKY_FLAT_PX with its stars and anything past SKY_NOISE times the noise clipped, it varies by at most SKY_FLAT times
    the noise. A faint glow or ring band over part of the frame is large-scale structure the blur keeps (earth-fb-still,
    the Grand Finale's faint rings under one bright ring that set the 99.9th percentile: 0.81, where the empty skies of
    N1444023957_1, N1637448980_1 and six others measure 0.02 to 0.25 with their originals)."""
    clipped = np.clip(np.nan_to_num(iof.astype(np.float32)), middle - SKY_NOISE * noise, middle + SKY_NOISE * noise)
    big = cv2.GaussianBlur(clipped, (0, 0), SKY_FLAT_PX)
    m = 2 * SKY_FLAT_PX
    inner = big[m:-m, m:-m] if min(big.shape[:2]) > 4 * m else big
    return float(np.std(inner)) <= SKY_FLAT * noise


SKY_WHOLE_IOF = 4e-4    # _mostly_sky: only a frame whose median I/F is under this (the empty skies fixed here: 2e-5 to 2.8e-4)
SKY_MOSTLY = 0.95       # _sky: a frame this share of whose pixels lie within SKY_NOISE noise of its own median ...
SKY_FLAT_BANDED = 0.6   # ... and whose clipped blur, its row and column banding taken out, varies by at most this times that noise is sky all over (_mostly_sky)


def _mostly_sky(iof):
    """The cut under which a frame that is its sky nearly all over is sky, or None. SKY_CUT of the 99.9th percentile
    finds no sky on a frame of noise round a speck (a distant moon, a star field: its sky is a few hundred noise widths
    above nothing but only a few tens under its brightest pixels, so under 1000 pixels lie below the cut, and the
    _noise_only rescue never runs); the sky then went unmeasured, the black sat on the floor and the whole frame came out
    a gray banded panel (Calypso 2005 N1511290086_1, Polydeuces 2012 N1726540043_1, Telesto W1524686058_1, Phoebe
    N1515090832_1, Io N1357386993_1: sky medians 20 to 70 of 255). Here the frame's own median and its 16th
    percentile give the sky level and noise; when SKY_MOSTLY of it lies within SKY_NOISE noise of that level and its
    clipped blur, its row and column banding taken out, is flat to SKY_FLAT_BANDED (these frames measure 0.45 to 0.59 of
    their noise; the E-ring glow sloping down rz-enceladus15-still's frame, N1807689257_1, 1.36), the frame is sky all
    over, its speck and stars above the cut."""
    low, middle = (float(v) for v in np.percentile(iof, (16, 50)))
    noise = middle - low
    # only a dark frame (its median under SKY_WHOLE_IOF): a bland, even cloud deck filling the frame (Saturn's NAC
    # close-ups, I/F 0.1 to 0.5) is as flat round its median and is no sky (the 573-item bench drew four of them gray),
    # nor is the faint ring light within the noise of a Daphnis ring movie's frames (I/F 7e-4 to 1e-3, as flat as the
    # stills fixed here: their Processed level lost the faint ring and the bench's full_black failed)
    if noise <= 0 or middle >= SKY_WHOLE_IOF:
        return None
    cut = middle + SKY_NOISE * noise
    if float((iof < cut).mean()) < SKY_MOSTLY:
        return None
    clipped = np.clip(np.nan_to_num(iof.astype(np.float32)), middle - SKY_NOISE * noise, cut)
    # the camera's column and row banding taken out first: each column's, then each row's median less its own blur over
    # SKY_FLAT_PX (the banding is a few rows or columns across; a glow's slow slope down the frame, the E ring's or a
    # plume's, stays and fails the flatness, rz-enceladus15-still's lower glow was cut to black when the whole row
    # median came off)
    def banding(profile):
        return (profile - cv2.GaussianBlur(profile.reshape(1, -1), (0, 0), SKY_FLAT_PX).ravel()).astype(np.float32)
    clipped = clipped - banding(np.median(clipped, axis=0))[None, :]
    clipped = clipped - banding(np.median(clipped, axis=1))[:, None]
    big = cv2.GaussianBlur(clipped, (0, 0), SKY_FLAT_PX)
    m = 2 * SKY_FLAT_PX
    inner = big[m:-m, m:-m] if min(big.shape[:2]) > 4 * m else big
    return cut if float(np.std(inner)) <= SKY_FLAT_BANDED * noise else None


def _sky(iofs, whole=True):
    """whole: also a frame that is sky all over round a speck (_mostly_sky); off for a movie frame's own sky black
    (obs_mosaic's black track), whose frame has its lit parts already set to its sky's median and is flat for that;
    and only for a one-frame picture: a color set's channels keep the sky they always had, so its alignment guide and
    channel mix are as before (m-paaliaq15 and rz-hyperion04 composites lost their target core and colour with it)"""
    whole = whole and len(iofs) == 1
    sky = np.ones(iofs[0].shape, dtype=bool)
    for iof in iofs:
        cut = SKY_CUT * float(np.percentile(iof, 99.9))
        dark = iof[iof < cut]
        if dark.size >= 1000:
            low, middle = (float(v) for v in np.percentile(dark, (16, 50)))
            noise = middle - low
            if noise > 0 and cut - middle < SKY_SPLIT * noise and _noise_only(iof, middle, noise):
                cut = max(cut, middle + SKY_NOISE * noise)
        if whole and float((iof < cut).mean()) < SKY_MOSTLY:
            # a frame of sky round a speck that the cut above misses (_mostly_sky)
            whole = _mostly_sky(iof)
            if whole is not None:
                cut = max(cut, whole)
        sky &= iof < cut
    return sky


"""
The balanced scale of one picture: (sky level per channel, one noise margin, white, whether the sky was
measured), in I/F. The sky level (sky_levels) is the real offset left after the bias (dark current, stray
light), which differs between channels, so the sky stays neutral; the margin above it, the same for every
channel, keeps the sky's noise from coming out as colored speckle (a margin per channel, the 98th
percentile, takes more off the noisiest channel and tints dim limbs and terminators).
"""
"""
The noise floor of a balanced black: the noisiest channel's classic margin (its sky's 98th percentile above its
median), so no channel shows more of its sky noise, scan lines or compression blocks than before. The margin from
neighboring pixels' differences alone is about 0 on frames stored in 8 bits (most neighbors are equal).
skies = per channel, its sky pixels (I/F)
"""
def noise_floor(skies, sky_percentile=98):
    return max(float(np.percentile(v, sky_percentile) - np.median(v)) for v in skies if v.size) if skies else 0.0


def _balanced_scale(iofs, sky_fraction=0.1, sky_percentile=98, sky=None, floor=True, glow=1.0, summing=None):
    sky = _sky(iofs) if sky is None else sky
    measured = bool(sky.mean() > sky_fraction)
    levels, margin = [0.0] * len(iofs), 0.0
    if measured:
        # the noise floor (noise_floor) taken with the sky levels, on the same sky pixels and medians
        levels, margin = sky_levels([[iof] for iof in iofs], [[sky]] * len(iofs), floor_pct=sky_percentile)
    # the black no lower than a share of the lit picture's own floor, as one margin (tone takes it off the brightness,
    # so every channel keeps its color): its darkest parts stay a little above black and the rest spreads out
    if floor:
        margin = max(margin, floor * _floor(iofs, levels, sky if measured else None, glow))
    blacks = [level + margin for level in levels]
    # One white for all channels: the WHITE_PCT percentile of the brightest channel over the lit pixels (the
    # body, not the sky), so a few bright limb or ring pixels don't leave the body dim and gray; the shoulder
    # (display) keeps what is brighter
    lit = ~sky if measured else np.ones(sky.shape, dtype=bool)
    if lit.sum() < 100:
        lit = np.ones(sky.shape, dtype=bool)
    blurred = [cv2.medianBlur(iof - np.float32(black), 3) for iof, black in zip(iofs, blacks)]
    white = max(float(np.percentile(b[lit], WHITE_PCT)) for b in blurred)
    # (the brightest pixel after a 3x3 median at the camera's own pixel size, _despeckled: on a summed frame one of its
    # pixels is a 2x2 or 4x4 block of these, which a 3x3 median here keeps whole, so one hot pixel or star set the white,
    # and a 4x4 spoke-movie ring frame, N1581470364_1, was drawn 6 times too dark. Only on a sunlit picture: a picture of
    # lit sky (its median under GLOW_IOF[0], an aurora stare's night sky) keeps the guard as it was, as its brightest
    # few pixels are all there is to show and taken off they lift its noise into a gray veil; between, a blend on a log
    # scale, as the glow black's)
    summing = summing or [1] * len(iofs)
    brightest = max(float(b.max()) for b in blurred)
    if max(summing) > 1:
        native = max(float(_despeckled(iof - np.float32(black), s).max()) for iof, black, s in zip(iofs, blacks, summing))
        sunlit = _sunlit(iofs)
        brightest = native * sunlit + brightest * (1 - sunlit) if native < brightest else brightest
    white = max(white, brightest / MAX_STRETCH)
    if white <= 0 and measured:
        # a sky whose only lit pixels are single-pixel points (a star field measured as sky all over, _mostly_sky): the
        # 3x3 median takes every one of them out, so the white is taken from them as they are rather than none at all
        white = max(float(np.percentile((iof - np.float32(black))[lit], WHITE_PCT)) for iof, black in zip(iofs, blacks))
    return levels, margin, white, measured


OVEREXPOSED = 100.0   # a frame whose label forecasts its brightest signal past this share (%) of full well was exposed
                      # past full well on purpose (EXPECTED_MAXIMUM's first value: the planners knew the bright body would
                      # blow out and exposed that long for something faint beside it: Enceladus's plumes, Enceladus in
                      # Saturn's shadow, the F and D ring movies; 24,789 frames)
OVEREXPOSED_SATURATED = 0.05   # ... and under this share of the picture really saturated (with a third of it blown out
                      # there is little left to show, and a lower white only sends more of it to white)
OVEREXPOSED_GAIN = 4.0   # ... is drawn on the white of what the camera did not saturate, at most this many times brighter
                      # (unsaturated_white). Sam's taste call 24 (2026-11-17), B of three shown on ten frames: as it was
                      # (the plume a faint smudge under a white set by the blown-out crescent), at most 4 times (the plume
                      # plain, the sky still dark), at most 16 times (banding and grain in the sky)
OVEREXPOSED_NEAR = 4  # px round a saturated pixel left out with it (the charge it bled)


"""
The label's forecast of the frame's brightest signal, as a percent of full well (EXPECTED_MAXIMUM's first value), or
None where the label has none ("UNK")
"""
def expected_maximum(info):
    m = re.match(r"\(?\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", _value(info, "EXPECTED_MAXIMUM", "") or "")
    return float(m.group(1)) if m else None


def overexposed(info):
    """True for a frame its label says was exposed past full well on purpose (OVEREXPOSED)"""
    forecast = expected_maximum(info)
    return forecast is not None and forecast > OVEREXPOSED


"""
The white of a picture whose frames were all exposed past full well on purpose (overexposed), when little of it really
saturated (OVEREXPOSED_SATURATED): the WHITE_PCT percentile of what the camera did not saturate (after the same 3x3
median, above the picture's black, the saturated pixels and the OVEREXPOSED_NEAR px round them left out), no more than
OVEREXPOSED_GAIN times under the white given, and never over it. The white given is set by the blown-out sliver of the
body, which leaves the faint thing the frame was taken for near black; the saturated pixels are drawn white either way
(draw_saturated). Passes (obs_mosaic.pass_scale) keep their own white.
iofs, levels, margin, white = as _balanced_scale has them; masks = each frame's saturated pixels (saturated_of) or None
"""
def unsaturated_white(iofs, levels, margin, white, masks):
    masks = [np.asarray(m, bool) for m in masks if m is not None and np.shape(m) == iofs[0].shape[:2]]
    if not masks:
        return white
    blown = np.logical_or.reduce(masks)
    if not 0 < blown.mean() < OVEREXPOSED_SATURATED:
        return white
    side = 2 * OVEREXPOSED_NEAR + 1
    near = cv2.dilate(blown.astype(np.uint8), np.ones((side, side), np.uint8)) > 0
    faint = None
    for iof, level in zip(iofs, levels):
        left = cv2.medianBlur(np.asarray(iof, np.float32) - np.float32(level + margin), 3)
        seen = ~near & (left > 0)
        if seen.sum() > 500:
            top = float(np.percentile(left[seen], WHITE_PCT))
            faint = top if faint is None else max(faint, top)
    if faint is None:
        return white
    return min(white, max(faint, white / OVEREXPOSED_GAIN))


"""
Pixels the camera saturated (saturated: the top of its range, brighter than it could measure), per frame, at the size of
its codes; labels = the frames' labels (their own codes, so not for repeats merged in I/F, stacking.load_hdr)
"""
def saturated_masks(labels):
    return [saturated(ds.imread(lbl.export(), cv2.IMREAD_GRAYSCALE), lbl.get_info()) for lbl in labels]


"""How much of its floor black (load_linear's floor) a frame saturated over share of it gets (SATURATED_FLOOR)"""
def saturated_floor(share):
    return min(max((SATURATED_FLOOR[1] - share) / (SATURATED_FLOOR[1] - SATURATED_FLOOR[0]), 0.0), 1.0)


"""How much of its glow black (_floor's, GLOW_IOF) a frame saturated over share of it gets (SATURATED_GLOW)"""
def saturated_glow(share):
    less = min(max((share - SATURATED_GLOW[0]) / (SATURATED_GLOW[1] - SATURATED_GLOW[0]), 0.0), 1.0)
    return 1.0 - less * (1.0 - SATURATED_GLOW[2])


"""
Saturated pixels (masks, saturated_masks) drawn white in a one frame picture's balanced channels (load_linear's, white
= 1 above the margin), in place: a frame saturated all over is otherwise one even surface spread into the flat field's
pattern. margin = load_linear's; returns the share of the frame saturated
"""
def draw_saturated(channels, margin, masks):
    share = 0.0
    for c, full in zip(channels, masks):
        if not full.any():
            continue
        # (not a patch at the top of a smooth lit surface: drawn as that light, climbing)
        white = full & ~climbing(c, full)
        c[white] = np.maximum(c[white], np.float32(margin + SATURATED))
        share = max(share, float(full.mean()))
    return share


"""
The pixels the camera saturated in the frame of label lbl (saturated, on its own codes), at shape (rows, columns)
"""
def saturated_of(lbl, shape):
    full = saturated(ds.imread(lbl.export(), cv2.IMREAD_GRAYSCALE), lbl.get_info())
    if full.any() and full.shape != tuple(shape):
        full = cv2.resize(full.astype(np.uint8), tuple(shape)[::-1], interpolation=cv2.INTER_NEAREST).astype(bool)
    return full


"""
A picture's fine structure (GLOW_FINE): the 90th percentile of its detail at 1.5 px (against 8 px) over its median
brightness; a smooth glow, a star field or noise measure little, ringlets and gaps a lot
"""
def fine_structure(lum, net=False):
    if net:
        # (net: the camera's own pattern left out: each line's and column's median taken off, so row banding and column
        # stripes are not structure, and the pixel noise's share of the detail taken off in quadrature. A faint sky
        # round a distant moon, a few times its noise over zero, measured 0.06-0.09 on its noise and banding alone, was
        # taken for faint rings and kept its gray: 24 distant-moon stills on a mid-gray banded sky, spot check 11-21)
        lum = np.ascontiguousarray(lum, dtype=np.float32)
        middle = float(np.median(lum))
        lum = lum - np.median(lum, axis=1, keepdims=True) - np.median(lum, axis=0, keepdims=True) + np.float32(2 * middle)
        # the noise from neighbouring pixels' differences, as their spread up to the 95th percentile (a sky stored in
        # 8 bits steps by whole codes: most differences are 0 and their median says nothing; edges and stars past it)
        steps = np.abs(np.diff(lum, axis=1)).ravel()
        steps = steps[steps <= np.percentile(steps, 95)]
        noise = float(np.sqrt(np.mean(steps * steps))) / math.sqrt(2) if steps.size else 0.0
    detail = np.abs(cv2.GaussianBlur(lum, (0, 0), 1.5) - cv2.GaussianBlur(lum, (0, 0), 8))
    top = float(np.percentile(detail, 90))
    if net:
        top = math.sqrt(max(top * top - (FINE_NOISE * noise) ** 2, 0.0))
    return float(top / max(float(np.percentile(lum, 50)), 1e-12))


"""
The black a picture's floor sets (FLOOR_SHARE): a share of the FLOOR_PCT percentile of its brightness above the sky
levels, taken after a 3x3 median (so a dead pixel or a lost line's edge doesn't set it): the darkest real feature of the
lit part, a crack, a crater's shadow, so it keeps some light above the black instead of going black (FLOOR_PCT).
sky = the sky mask, or None for a picture without sky: then every pixel brighter than the sky test's cut (_sky: a
border of empty columns is not the floor) and not FLOOR_BORDER from the frame's edge, and FLOOR_SHARE of it, or up to
its GLOW_PCT percentile when the picture is as dim as lit sky (GLOW_IOF) and smooth (GLOW_FINE). With sky, the pixels
at least FLOOR_EDGE from it (and FLOOR_BORDER from the edge), and FLOOR_SHARE of it as that floor goes from FLOOR_EVEN[0]
to FLOOR_EVEN[1] of their WHITE_PCT percentile; 0 when under
FLOOR_MIN of the picture is that far from the sky, and no higher than the median of any other lit thing in the picture
too small or thin to be that far from the sky (a small moon, a narrow ring: FLOOR_BODY), so it is not drawn black
"""
def _floor(iofs, levels, sky=None, glow=1.0):
    lum = iofs[0] - np.float32(levels[0]) if len(iofs) == 1 else \
        np.mean([iof - np.float32(level) for iof, level in zip(iofs, levels)], axis=0)
    lum = np.ascontiguousarray(lum, dtype=np.float32)
    dark = cv2.medianBlur(lum, 3)
    if sky is None:
        middle, bright = (float(v) for v in np.percentile(lum, (50, GLOW_PCT)))
        lit = (lum >= 0.05 * np.percentile(lum, 99.9)) & _inner(lum.shape)
        lit = lit if lit.sum() > 100 else np.ones(lum.shape, dtype=bool)
        floor, top = (float(v) for v in np.percentile(dark[lit], (FLOOR_PCT, WHITE_PCT)))
        black = _flat_black(lum, lit, dark, top, min(FLOOR_SHARE * max(floor, 0.0), _floor_cap(top)))
        dim = min(max(float(np.log(GLOW_IOF[1] / max(middle, 1e-12)) / np.log(GLOW_IOF[1] / GLOW_IOF[0])), 0.0), 1.0)
        bright = max(bright - black, 0.0)
        if dim == 0 and -1e30 < lum.min() and lum.max() < 1e30:
            # a picture brighter than lit sky (most): none of its glow whatever its fine structure, a finite share for
            # pixels of this size (their blurs cannot overflow into a NaN), so the same number (zero, of the same
            # sign) without measuring it (two blurs, ~35 ms)
            return black + glow * dim * bright
        # (net of the camera's pattern; taking the line medians off a frame a faint ring crosses diagonally left its
        # edges as more structure, Pallene N1523883045_1 0.069 -> 0.088, and its sky went from 37 to 49 of 255; spot
        # check 11-22)
        plain, net = fine_structure(lum), fine_structure(lum, net=True)
        # (the plain measure where the net one is well over it, NET_OVER: the line medians' removal itself made the
        # structure; within it the net one, as #609 had it: the equinox shadow's faint ringlet, plain 0.079 net 0.084)
        fine = plain if net > NET_OVER * plain else net
        smooth = (GLOW_FINE[1] - fine) / (GLOW_FINE[1] - GLOW_FINE[0])
        return black + glow * dim * min(max(smooth, 0.0), 1.0) * bright
    side = 2 * FLOOR_EDGE + 1
    lit = (~sky).astype(np.uint8)
    far = cv2.erode(lit, np.ones((side, side), np.uint8)).astype(bool) & _inner(lum.shape)
    if far.sum() < FLOOR_MIN * far.size:
        return 0.0
    floor, top = (float(v) for v in np.percentile(dark[far], (FLOOR_PCT, WHITE_PCT)))
    # a lit thing with no pixel that far from the sky: its median, when lower, is the floor
    count, labels, stats, _ = cv2.connectedComponentsWithStats(lit, connectivity=8)
    if count > 2:
        reached = np.zeros(count, dtype=bool)
        reached[np.unique(labels[far])] = True
        small = [i for i in range(1, count) if not reached[i] and stats[i, cv2.CC_STAT_AREA] >= FLOOR_BODY * lum.size]
        for i in small:
            x, y, w, h = (int(v) for v in stats[i, :4])
            box = labels[y:y + h, x:x + w] == i
            floor = min(floor, float(np.median(lum[y:y + h, x:x + w][box])))
    if floor <= 0 or top <= 0:
        return 0.0
    return min(FLOOR_SHARE * _even(floor, top) * floor, _floor_cap(top))


"""
The floor black of a low-contrast picture with no sky (FLAT_EVEN): a close-up a cloud deck, Titan's haze or the rings
fill, whose floor (its FLAT_PCT percentile: a narrow dark line across it, a ring's shadow or a dark column, is not its
floor) is most of the way to its top (its WHITE_PCT percentile). FLOOR_SHARE of the floor, capped at FLOOR_GAIN, left such a picture in the top third of the range and the
gamma drew it as one plain square (2007 Saturn cloud decks N1565100696_1 and N1565242114_1 peach, 2008 Titan MT1
N1578275934_1 white, their raw codes full of structure; regression 11-20). From FLAT_EVEN[0] to FLAT_EVEN[1] of
evenness the black goes up to FLAT_SHARE of the floor, but never so high that the picture's own noise (from neighbouring
pixels' differences over the lit part, as sky_levels measures the sky's: its texture and edges, a dark line, do not
count) is over 1 / FLAT_NOISE of the range from black to top: a clean picture spreads, a noisy one only as far as its
noise allows (the "pushed too far" of 11-08). (A sky_grain measure over 33 px counted the clouds' own texture and the
dark line's edges as grain, 0.115 I/F on N1565242114_1, and left the decks as they were.) lum, lit, dark = _floor's brightness, lit pixels and brightness after its 3x3 median; black = the floor black as it was
"""
def _flat_black(lum, lit, dark, top, black):
    floor = float(np.percentile(dark[lit], FLAT_PCT))
    if floor <= 0 or top <= 0:
        return black
    flat = min(max((floor / top - FLAT_EVEN[0]) / (FLAT_EVEN[1] - FLAT_EVEN[0]), 0.0), 1.0)
    if flat <= 0 or float(np.mean(dark[lit] < FLAT_DARK * top)) > FLAT_DARK_SHARE:
        # (and not a picture with dark parts of its own over FLAT_DARK_SHARE of it: rings with dark bands between them,
        # equinox-shadow-still, whose faint ringlets went black; only a thin dark line is let go black)
        return black
    steps = np.abs(np.diff(lum, axis=1))[lit[:, 1:] & lit[:, :-1]]
    if steps.size < GRAIN_LEAST:
        return black
    noise = 1.4826 * float(np.median(steps)) / math.sqrt(2)
    want = min(FLAT_SHARE * floor, top - FLAT_NOISE * noise)
    darkest = float(np.percentile(dark[lit], FLOOR_PCT))
    if darkest > FLAT_DARK * top:
        # the few darkest real features (an icy moon's cracks, under the FLAT_PCT percentile) keep some light: black no
        # higher than FLAT_SHARE of them. Not when they are far darker than the rest (a dark line across a cloud deck,
        # a lost column: under FLAT_DARK of the top), which would hold the whole picture back
        want = min(want, FLAT_SHARE * darkest)
    return black + flat * max(want - black, 0.0)


"""The highest floor black (FLOOR_GAIN) for a lit part whose WHITE_PCT percentile above the sky levels is top"""
def _floor_cap(top):
    return (1.0 - 1.0 / FLOOR_GAIN) * max(top, 0.0)


"""The pixels of a picture of shape (rows, columns) at least FLOOR_BORDER (scaled from 1024 px) from its edge"""
def _inner(shape):
    border = max(1, int(round(FLOOR_BORDER * shape[1] / 1024)))
    inner = np.zeros(shape, dtype=bool)
    inner[border:-border, border:-border] = True
    return inner


"""How even a lit part is (FLOOR_EVEN): 0 to 1 as its floor goes from FLOOR_EVEN[0] to FLOOR_EVEN[1] of its top"""
def _even(floor, top):
    if floor <= 0 or top <= 0:
        return 0.0
    return min(max((floor / top - FLOOR_EVEN[0]) / (FLOOR_EVEN[1] - FLOOR_EVEN[0]), 0.0), 1.0)


"""
Balanced blacks: per channel its sky level plus one margin for every channel, NOISE_MARGIN times the sky's
noise pooled over the channels. The sky level is its median, or, where the sky holds faint diffuse light (a
ring's glow, a night side lit by the rings), the 20th percentile plus 0.84 noise, whichever is lower: the
same for a sky of pure noise, and below the glow otherwise. The noise is measured from neighboring sky
pixels' differences, so a glow's slow change across the picture does not count as noise.
images = per channel, its pictures (2-D I/F); masks = per channel, the sky of each picture
"""
def sky_blacks(images, masks):
    levels, margin = sky_levels(images, masks)
    return [level + margin for level in levels]


"""
sky_blacks' parts: (the sky level per channel, the margin). floor_pct: the margin no less than the skies' noise floor
at that percentile (noise_floor), from the same sky pixels and medians
"""
def sky_levels(images, masks, floor_pct=None):
    levels, noises, floors = [], [], []
    for ims, ms in zip(images, masks):
        sky = np.concatenate([im[m] for im, m in zip(ims, ms)])
        steps = np.concatenate([np.abs(np.diff(im, axis=1))[m[:, 1:] & m[:, :-1]] for im, m in zip(ims, ms)])
        noise = 1.4826 * float(np.median(steps)) / math.sqrt(2) if steps.size else 0.0
        # sky is this loop's own array (concatenate's), so it can be reordered
        median, pcts = _median_percentiles(sky, (20,) if floor_pct is None else (20, floor_pct))
        levels.append(min(float(median), float(pcts[0]) + 0.84 * noise))
        noises.append(noise)
        if floor_pct is not None:
            # the floor on the sky's grain only (sky_grain): its spread less its slow light
            grain = sky_grain(ims, ms)
            spread = float(pcts[1] - median)
            if grain.size >= GRAIN_LEAST:
                fine = float(np.percentile(grain, floor_pct) - np.median(grain))
                spread = fine + GRAIN_GLOW * max(spread - fine, 0.0)
            floors.append(spread)
    margin = NOISE_MARGIN * math.sqrt(sum(n * n for n in noises) / len(noises))
    if floor_pct is not None:
        margin = max(margin, max(floors))
    return levels, margin


GRAIN_SMOOTH = 65    # sky_grain: the sky less its own mean over this many pixels (of 1024) is its grain
GRAIN_LEAST = 1000   # ... measured on at least this many sky pixels (else the sky's spread as it is)
GRAIN_GLOW = 0.5     # ... plus this share of the slow light's spread over it: on the grain alone Saturn's scattered light
                     # came up as a wide glow band past the limb that read as a halo (Fable, 11-21: saturn-limb-still), and Titan's
                     # scattered light as a lifted rectangle the size of the frame in a colour set (titan04-composite); with half of it the glow is fainter and narrower and still fades out, no hard rim


"""
A sky's grain: each picture's sky pixels (ims, masks: as sky_levels has one channel's) less the mean of the sky round
them over GRAIN_SMOOTH pixels (scaled from 1024, the sky alone: the body is left out of the mean), as one array. Noise,
scan lines, compression blocks, 8-bit steps and hot pixels are in it; slow light is not: the glow of scattered light
round a bright body, Titan's haze reaching out past its limb, the E ring's or a night side's faint light. A balanced
black sat on the sky's 98th percentile over its median as the sky was, so all of that slow light went under black with
the grain, and Titan's haze ended at a hard rim on black (W1878376655_1: margin 0.0021 I/F, the grain's 0.0004; Sam,
11-19: "blacks too crushed"). On the grain the black still hides the sky's speckle and lines, and the slow light fades
out smoothly through the toe instead.
"""
def sky_grain(ims, masks):
    out = []
    for im, m in zip(ims, masks):
        if not m.any():
            continue
        k = max(3, int(round(GRAIN_SMOOTH * im.shape[1] / 1024)) | 1)
        w = m.astype(np.float32)
        x = np.where(m, im, 0).astype(np.float32)
        den = cv2.blur(w, (k, k))
        local = cv2.blur(x, (k, k)) / np.maximum(den, np.float32(1e-6))
        out.append((im.astype(np.float32) - local)[m])
    return np.concatenate(out) if out else np.zeros(0, np.float32)


"""
np.median(v) and np.percentile(v, p) for each p of pcts, the same values as each call on its own: the same calls, in
place on v (a working array of the caller's, which this reorders) instead of each on a copy of its own. A value at a
rank is the same whichever order a partition starts from unless v holds a NaN or both signs of zero, which partitions
can order differently, so then each is taken on its own as before. Each percentile is its own call, with p as given:
numpy 2 works out a list of percentiles of float32 pixels in float64 and a single one (a Python number) in float32.
"""
def _median_percentiles(v, pcts):
    if v.size and not np.isnan(v).any():
        zero = np.signbit(v[v == 0])
        if zero.all() or not zero.any():
            got = [np.percentile(v, p, overwrite_input=True) for p in pcts]
            return np.median(v, overwrite_input=True), got
    return np.median(v), [np.percentile(v, p) for p in pcts]


"""
The display scale shared by the tiles of a mosaic that would each otherwise be stretched on its
own (the reel's mosaics): every tile's own scale (picture_scale, without the floor black), then per
channel the median of the blacks of the tiles that had sky to measure them on (a tile filled by the body
says nothing about the sky), and one white, the brightest tile's, so no tile clips. With no sky in any
tile, the tiles' own floor blacks (FLOOR_SHARE): the lowest, so no tile is darker than alone, and each
tile's white, above its own black, that much higher on the shared one. Each tile looks much as it would
alone, but all are on one scale, so they meet without brightness or colour steps.
pictures = one list of channel I/F images per tile (stacking.load_hdr)
"""
def tiles_scale(pictures, gamma=2.2, summing=None):
    # summing: one list per picture, summing_of each of its frames (a summed tile's white guard at the camera's size)
    summing = summing or [None] * len(pictures)
    scales = [picture_scale([iof.astype(np.float32) for iof in iofs], floor=False, summing=sm)
              for iofs, sm in zip(pictures, summing)]
    measured = [s for s in scales if s[2]]
    if measured:
        blacks = [float(np.median([s[0][c] for s in measured])) for c in range(len(pictures[0]))]
        white = max(float(s[1]) for s in scales)
    else:
        scales = [picture_scale([iof.astype(np.float32) for iof in iofs], summing=sm) for iofs, sm in zip(pictures, summing)]
        blacks = [min(float(s[0][c]) for s in scales) for c in range(len(pictures[0]))]
        white = max(float(s[1]) + float(np.mean(s[0])) - float(np.mean(blacks)) for s in scales)
    scale = {"blacks": blacks, "white": white, "gamma": gamma}
    if look() == "balanced":
        scale["shoulder"] = SHOULDER
    return scale


"""
The display scale shared by all the pictures of a mosaic, for load_channels: per channel a black, and
one white for all channels, the white_pct percentile of every pixel above its channel's black (every
channel on one white keeps the colour the camera measured).
the black is the sky's floor, the median over the pictures of each one's floor_pct percentile I/F, in both
looks: a mosaic's faint sky changes from tile to tile, and any black other than its floor (a sky level plus a
noise margin was tried) raised one filter's black more than another's and tinted that sky.
channels = one list per channel of the pictures' I/F images (stacking.load_hdr)
"""
def shared_scale(channels, white_pct=99.9, floor_pct=5, gamma=2.2):
    blacks = [float(np.median([np.percentile(iof, floor_pct) for iof in iofs])) for iofs in channels]
    white = max(float(np.percentile(np.concatenate([iof[::8, ::8].ravel() for iof in iofs]) - black, white_pct))
                for iofs, black in zip(channels, blacks))
    return {"blacks": blacks, "white": white, "gamma": gamma}


"""
Display brightness (0-1) from linear brightness (0-1, white = 1) and back: a power of 1 / gamma, or the
standard sRGB curve when gamma is "srgb".
"""
def encode(x, gamma=2.2):
    if gamma == "srgb":
        return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)
    return np.power(x, 1 / float(gamma))


def decode(v, gamma=2.2):
    if gamma == "srgb":
        return np.where(v <= 0.04045, v / 12.92, np.power((np.maximum(v, 0.04045) + 0.055) / 1.055, 2.4))
    return np.power(v, float(gamma))


"""
A soft shoulder on linear brightness (white = 1): unchanged up to knee, then rolling off toward 1 with no
step in slope, so what is brighter than white keeps its shape instead of clipping flat. Worked out only past the
knee (a few bright pixels of most pictures), each the same value as over the whole picture.
"""
def roll_off(x, knee):
    room = 1 - knee
    out = x.copy()
    past = ~(x <= knee)
    out[past] = knee + room * np.tanh((x[past] - knee) / room)
    return out


"""
x (channels first, linear) with its brightest channel rolled off past shoulder (roll_off) and the other channels by
the same factor, so a pixel keeps its color; in place, and only the pixels past the shoulder (the rest were multiplied
by 1)
"""
def _shoulder(x, shoulder):
    top = x.max(axis=0)
    past = top > shoulder
    top = top[past]
    x[:, past] *= roll_off(top, shoulder) / np.maximum(top, 1e-12)


"""
An I/F image as a BGR uint8 image: black -> 0, black + white -> 255, gamma encoded (or the sRGB curve,
gamma "srgb"); with a shoulder, brightness past it rolls off softly (roll_off) instead of clipping
"""
def display(iof, black, white, gamma=2.2, shoulder=None, toe=None, hdr=False):
    x = iof - black
    if toe:
        # a soft toe instead of a hard clip at black: values just above it fade in quadratically over toe (I/F),
        # so noise sitting at the black point is a smooth dark fade, not black salt among gray grain
        x = np.where(x <= 0, 0, np.where(x <= toe, x * x / (2 * toe), x - toe / 2))
    x = x / white
    # hdr: with hdr_capture open, the picture's recovery map (as tone keeps one) from x before the shoulder and clip
    sink = _hdr_sink.get() if hdr else None
    linear = x.astype(np.float32) if sink is not None else None
    x = np.clip(roll_off(x, shoulder) if shoulder else x, 0, 1)
    gray = (encode(x, gamma) * 255 + 0.5).astype(np.uint8)
    if sink is not None:
        try:
            sink.append(recovery_map(linear, [gray[..., None]], gamma))
        except Exception as e:
            print(f"No HDR map: {e}")
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
