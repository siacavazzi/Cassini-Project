# Defect links: new copy (8983) vs current (8981)

Home network only. The Mac Mini is at **192.168.68.51**: 8983 is the new copy (all picture fixes), 8981 is the current copy. Both were up when I checked, 07:1xZ 12-12.

Each link opens the Cassini view at that frame's own time, paused, so the camera window shows that picture. Swap 8983 and 8981 to compare.

**Checked:** for every case I fetched the page and the exact picture the camera window asks for, from both servers. The page answered 200 every time. The picture codes are given per case.

**Not on 8983:** the gray Jupiter frames fix (film colour mix PR 720 / no raw tile PR 721; public ports 723/724) is in the page and export, not in the pictures. 8983's page build doesn't have it yet, so those frames still look gray there. Adding it next.

## 726: Jupiter, March 2001: pictures were off-centre because the Jupiter position kernel was missing. Now centred. Today's server has no centred picture for these at all (its camera window falls back to the uncentred frame).
- **Jupiter centring NAC** (N1362759804_1, 2001-03-08T16:11:05Z)
  - New: http://192.168.68.51:8983/?t=2001-03-08T16:11:05&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2001-03-08T16:11:05&view=cassini&play=0
  - Picture checked: `/frames/processed/N1362759804_1.webp?center=1&size=1024 → new 200 10606B, today 404 0B`
- **Jupiter centring WAC** (W1363092197_2, 2001-03-12T12:30:54Z)
  - New: http://192.168.68.51:8983/?t=2001-03-12T12:30:54&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2001-03-12T12:30:54&view=cassini&play=0
  - Picture checked: `/frames/processed/W1363092197_2.webp?center=1&size=1024 → new 200 10574B, today 404 0B`

## 722: Jupiter and Saturn approach pictures that used the CB1 methane filter as red came out lime/green. Now drawn with CB1 as red.
- **lime/CB1 Jupiter** (N1349081639_2, 2000-10-01T08:43:13Z)
  - New: http://192.168.68.51:8983/?t=2000-10-01T08:43:13&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2000-10-01T08:43:13&view=cassini&play=0
  - Picture checked: `/frames/movie/N1349081639_2.webp?size=1024 → new 200 16852B, today 200 15436B`
- **CB1 Saturn approach** (N1457954293_1, 2004-03-14T10:54:50Z)
  - New: http://192.168.68.51:8983/?t=2004-03-14T10:54:50&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2004-03-14T10:54:50&view=cassini&play=0
  - Picture checked: `/frames/movie/N1457954293_1.webp?size=1024 → new 200 28342B, today 200 26082B`

## 716: Colour mosaics had panels in clashing colours (pink/green) where a filter was saturated. Saturated filters are now filled from the colour around them.
- **panel colours Titan 159TI HIGHRES001** (N1704216553_1, 2012-01-02T16:38:16Z)
  - New: http://192.168.68.51:8983/?t=2012-01-02T16:38:16&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2012-01-02T16:38:16&view=cassini&play=0
  - Picture checked: `/frames/mosaic/N1704216553_1.webp?size=1024 → new 200 16448B, today 200 16516B`
- **panel colours Jupiter NSMAP103** (N1355716982_1, 2000-12-17T03:51:32Z)
  - New: http://192.168.68.51:8983/?t=2000-12-17T03:51:32&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2000-12-17T03:51:32&view=cassini&play=0
  - Picture checked: `/frames/movie/N1355716982_1.webp?mode=rolling&size=1024 → new 200 37644B, today 200 37560B`

## 717: Movies had good frames drawn black (and black frames between lit ones). The F ring/Prometheus pass now draws Saturn's cloud tops instead of black.
- **black frames F ring 080RF** (N1596947668_1, 2008-08-09T03:56:05Z)
  - New: http://192.168.68.51:8983/?t=2008-08-09T03:56:05&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2008-08-09T03:56:05&view=cassini&play=0
  - Picture checked: `/frames/movie/N1596947668_1.webp?size=1024 → new 200 49028B, today 200 34490B`

## 713: Mosaic movies (as-they-build) showed panels left over from earlier laps. Now each frame shows only tiles taken so far. Note: this makes some early frames look incomplete (the Jupiter crescent case in the blind check).
- **leftover panels 00ASA FIRMAP001** (W1477868433_1, 2004-10-30T22:35:09Z)
  - New: http://192.168.68.51:8983/?t=2004-10-30T22:35:09&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2004-10-30T22:35:09&view=cassini&play=0
  - Picture checked: `/frames/movie/W1477868433_1.webp?mode=rolling&size=1024 → new 200 19938B, today 200 24346B`

## 714: Colour pictures took their white from a small bright moon beside the main body (olive Titan beside Tethys). Now the moon is left out of the white. Its follow-up fix (6fa15b23) undoes the side effect that washed out Saturn sets and the Enceladus close-up: those now match today again.
- **Titan beside Tethys** (N1666108461_1, 2010-10-18T15:07:45Z)
  - New: http://192.168.68.51:8983/?t=2010-10-18T15:07:45&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2010-10-18T15:07:45&view=cassini&play=0
  - Picture checked: `/frames/color.webp?center=1&ids=N1666108421_1,N1666108461_1,N1666108501_1&size=1024 → new 200 26274B, today 200 20304B`
- **Enceladus close-up** (W1635842872_1, 2009-11-02T08:04:53Z)
  - New: http://192.168.68.51:8983/?t=2009-11-02T08:04:53&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2009-11-02T08:04:53&view=cassini&play=0
  - Picture checked: `/frames/processed/W1635842872_1.webp?center=1&size=1024 → new 200 115928B, today 200 115928B`
- **Saturn twice colour** (W1730569107_1, 2012-11-02T16:45:00Z)
  - New: http://192.168.68.51:8983/?t=2012-11-02T16:45:00&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2012-11-02T16:45:00&view=cassini&play=0
  - Picture checked: `/frames/color.webp?center=1&ids=W1730569107_1,W1730569124_1,W1730569090_1&size=1024 → new 200, today 200 (site order of the ids)`

## 711: Colour sets with a coloured fringe round the limb.
- **limb fringe set** (W1564637485_1, 2007-08-01T04:56:46Z)
  - New: http://192.168.68.51:8983/?t=2007-08-01T04:56:46&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2007-08-01T04:56:46&view=cassini&play=0
  - Picture checked: `/frames/color.webp?center=1&ids=W1564637485_1,W1564637453_1&size=1024 → new 200 27372B, today 200 27320B`

## 712: Colour sets where one filter had lost lines: drawn from the whole frames instead of gray/striped.
- **lost channel set** (W1712022911_1, 2012-04-02T01:03:44Z)
  - New: http://192.168.68.51:8983/?t=2012-04-02T01:03:44&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2012-04-02T01:03:44&view=cassini&play=0
  - Picture checked: `/frames/color.webp?center=1&ids=W1712022928_1,W1712022945_2,W1712022911_1&size=1024 → new 200 (38,954 B), today 200 (22,164 B)`

## 715: Small moons in front of a big body took the big body's tint. Now tinted from their own body.
- **wrong-body tint Atlas** (N1496872672_1, 2005-06-07T21:30:25Z)
  - New: http://192.168.68.51:8983/?t=2005-06-07T21:30:25&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2005-06-07T21:30:25&view=cassini&play=0
  - Picture checked: `/frames/movie/N1496872672_1.webp?size=1024 → new 200 30094B, today 200 26760B`

## 728: Pictures centred on the seen body were shifted the wrong way (sign error). Dione 188DI ICYEXO001 and NAV stills of Tethys, Iapetus, Rhea now land centred.
- **Dione 188DI ICYEXO001** (N1745867263_1, 2013-04-28T18:12:40Z)
  - New: http://192.168.68.51:8983/?t=2013-04-28T18:12:40&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2013-04-28T18:12:40&view=cassini&play=0
  - Picture checked: `/frames/movie/N1745867263_1.webp?size=1024 → new 200 7530B, today 200 6776B`
- **Tethys NAV centring** (N1833926550_1, 2016-02-11T22:58:05Z)
  - New: http://192.168.68.51:8983/?t=2016-02-11T22:58:05&view=cassini&play=0
  - Today: http://192.168.68.51:8981/?t=2016-02-11T22:58:05&view=cassini&play=0
  - Picture checked: `/frames/processed/N1833926550_1.webp?center=1&size=1024 → new 200 11484B, today 200 11246B`

**Notes**
- 726: today 404 means the current copy has no centred picture for that frame. The page then shows the uncentred one.
- 714 Enceladus: new and today are now byte-identical. That is the intended result of the follow-up fix.
