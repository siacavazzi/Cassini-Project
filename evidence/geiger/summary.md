# Geiger counter experiment: radiation data vs. noisy pictures

Experiment only (no page code). Question from Sam, 12-12: is there public data on the radiation Cassini flew
through, and could a Geiger-counter sound explain why some pictures are full of specks? **Yes, and yes.**

## 1. Data

- Source: NASA PDS Planetary Plasma Interactions node, PDS4 bundle `urn:nasa:pds:cassini-mimi-lemms-cal`
  (MIMI/LEMMS calibrated), plain HTTP listing, no login:
  - hourly: `https://pds-ppi.igpp.ucla.edu/data/cassini-mimi-lemms-cal/data-accumulation-rates-avg-1hr/<YYYY>/LACCAVG0_1HR_<YYYYDDD>_<vv>.CSV`
  - 1-minute: `.../data-accumulation-rates-avg-1min/<YYYY>/LACCAVG0_1MIN_<YYYYDDD>_<vv>.CSV`
  - each CSV has a PDS4 `.xml` label beside it; take the highest `_vv` of a day (1,886 days have a `_02`).
- Format: one CSV per day, 7 header rows (`valid_min`…`stdev`), then `"sci"` rows: UTC (`2005-100T00:30:30.000`),
  spacecraft clock, geometry, then 39 channels each with an `_UNCERT` column: A0–A8, C0–C7, E0–E4, P1–P9.
  Units counts/(s sr cm² keV), background-subtracted (small negatives happen), fill `-1.0e+38`.
- Coverage 2004-01-01 → 2017-09-15, 4,930 daily files per collection:
  - **1-hr: 4,930 files, ~116 MB** (downloaded in full for this test, 113,390 hours).
  - **1-min: 4,930 files, ~6.8 GB** (sum of listing sizes; ~1.3 MB/day). Only 19 days downloaded.
- **Jupiter flyby (Dec 2000):** not in the calibrated bundle (starts 2004). The *raw* LEMMS bundle
  `https://pds-ppi.igpp.ucla.edu/data/cassini-mimi-lemms-raw/data-accumulation-rates/` covers 1999-01-01 → 2017-09-15
  (`LACC0_<YYYYDDD>_0004.CSV`, 1.5–3.8 MB/day; 160 files in 2000, 307 in 2001), so Jupiter counts exist, uncalibrated.
  Not tried here.

## 2. Radiation index

`R = E4 × 3,960 keV + P7 × 46,801 keV` ≈ particles / (cm² s sr): electrons 0.79–4.75 MeV plus ions 12–59 MeV,
the penetrating particles that also hit the camera's CCD. Electrons dominate almost everywhere. Lone glitches
(a sample over 1e5 and 1000× its neighbours; ~7 in the hourly set) are dropped. Range ~0 (outer magnetosphere)
to ~1e6 (inner passes); pre-arrival cruise sits at ~60 (the instrument's background before SOI).
Plot: `mission_radiation.png`. Note that the Grand Finale gap dives are **not** the worst; the 2008 and the
late-2016 ring-grazing orbits through the belts are.

Sound mapping used in the clips: `clicks/s = 0.5 × 80^(log10(R)/5.3)` → 0.5 clicks/s when quiet, 40 at R ≈ 2e5.

Shipped size of one 8-bit log value (0 = no data, 1–255 = log10 R from 0 to 6), gzip -9, whole mission:

| series | values | gzipped |
|---|---|---|
| 1-hr | 120,167 | **57 KB** (measured) |
| 10-min | ~717,000 | ~650 KB (estimated from 19 busy days; quiet days pack smaller) |
| 1-min | ~7.2 M | ~4.7 MB (same estimate); split per month it would load ~30–40 KB at a time |

## 3. Does it match the noise? Yes, clearly.

401 frames from 16 observations (2005–2017): 6 high-radiation stretches (Janus, Epimetheus, Pandora, Aegaeon,
rings 2010/2017), 5 in between, 5 quiet ones with similar targets and exposures (Janus, Anthe, Hyperion, Mimas, Iapetus).
Specks = pixels above their 3×3 median by more than max(8 robust sigma, floor) that are also local maxima
(`scripts/spikes.py`). Served pictures: `/frames/<id>.webp?size=full` from the 8981 public preview server. Raw:
the 12-bit originals on the Mini's T7 (read with the repo's `data_source.read_img_bytes`).

| group | frames | raw specks per frame, median (p10–p90) | served specks, median (p10–p90) |
|---|---|---|---|
| high (R ~1.5e5–5e5) | 141 / 151 | 14,260 (920–28,525) | 11,264 (391–23,679) |
| in between (R ~200–7,000) | 99 / 100 | 1,864 (224–6,184) | 88 (18–472) |
| quiet (R < 50) | 129 / 150 | 103 (53–1,390) | 43 (22–205) |

Rank correlation radiation vs specks: **0.79 raw, 0.69 served** (log-log Pearson 0.80 / 0.76). Exposure time
alone: 0.13. Plot: `noise_vs_radiation.png`; side-by-side: `noise_example_sheet.png` (Janus 30 Jun 2008 vs
Janus 20 Feb 2008).

Honest caveats:
- The pipeline already removes most specks at moderate radiation (in-between group: 1,864 raw → 88 served), so the
  viewer only *sees* noise when R is above ~1e5. A sound would still explain the busy belts even when the picture is clean.
- Quiet frames with 1,000–3,000 specks are long exposures of textured targets (Hyperion's sponge surface, stars),
  not radiation: the counter catches texture there.
- The 2017-102 ring frames (R 1e4–1e5, short 0.3 s exposures over bright rings) have few specks: bright
  background raises the threshold and short exposures collect fewer hits.
- On 30 Jan 2017 (Epimetheus/Mimas, R up to 2e5) the served pictures look clean: exposures 0.07–1.2 s.

## 4. Clips

- `geiger_noisy_2008-06-30.mp4` (28 s, 1080×1920, H.264+AAC) and `.wav`: 30 Jun 2008 06:49–13:57 UTC, 62
  narrow-angle pictures (Enceladus → Janus inside the belts → Saturn's rings, quiet). Clicks climb to ~40/s in the
  belts and drop to ~1/s after 11:00. Each picture holds until the next one (gap 08:50–10:40 holds the speckled Janus).
  Open it in Cassini OS: http://192.168.68.52:8765/?t=2008-06-30T08:36:48&view=follow&speed=600&play=0
- `geiger_quiet_2008-02-20.mp4` (12 s) and `.wav`: Janus from far out, 20 Feb 2008, R ≈ 0, 5 clicks in 12 s.
  http://192.168.68.52:8765/?t=2008-02-20T22:20:00&view=follow&speed=600&play=0

Clicks: Poisson-timed, ~2 ms noise burst plus a short ~3.3 kHz ring, slight amplitude jitter (`scripts/make_clip.py`).

## Scripts

`scripts/` holds the small scripts that made all of this (parse, index, spike count, plots, clip). Working data was
deleted after the run.
