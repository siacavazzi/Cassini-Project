"""Rig: two publishes into one mirror through the real publisher code (publish.store, Ledger, with_revisions, manifest).
Publish A = "v174": four pictures. Publish B = a redraw under the same picture versions: ONE picture written over at
its same key with other bytes; the other three written again with the same bytes (skipped, as the real publisher does).
  python publish_ab.py A|B WT MIRROR STATE
"""
import io, json, os, sys
from PIL import Image, ImageDraw, ImageFont

which, wt, mirror, state = sys.argv[1:5]
sys.path.insert(0, os.path.join(wt, "web", "frames"))
import publish
from publish import keys

HERE = os.path.dirname(os.path.abspath(__file__))
versions = {"frame_server.FRAME_VERSION": "rig-v174"}   # the same in A and B: no version bump
tags = keys.family_tags(versions)


def pic(src, label, colour):
    im = Image.open(os.path.join(HERE, src)).convert("RGB")
    im.thumbnail((512, 512))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 34)
    d.rectangle([0, im.height - 54, im.width, im.height], fill=(0, 0, 0))
    d.text((12, im.height - 48), label, fill=colour, font=f)
    b = io.BytesIO(); im.save(b, "WEBP", quality=90)
    return b.getvalue()


PICS = [  # (url the page asks, source, label in A, label in B)
    ("/frames/movie/N1500060789_2.webp?size=512", "src1.webp", "movie frame: as drawn in A", "movie frame: REDRAWN in B"),
    ("/frames/movie/N1600000000_1.webp?size=512", "src2.webp", "other pass: unchanged", None),
    ("/frames/N1500060789_2.webp?size=512", "src1.webp", "plain frame: unchanged", None),
    ("/frames/movie/N1500070000_1.webp?size=512", "src3.webp", "same shard, unchanged", None),
]
ledger = publish.Ledger(os.path.join(state, "ledger.sqlite"))
target = publish.Mirror(mirror)
for url, src, a, b in PICS:
    key = keys.canonical("GET", url, tags)["key"]
    label, col = (b, (255, 90, 90)) if which == "B" and b else (a, (120, 220, 255))
    got = publish.store(target, ledger, [(key, pic(src, label, col), "image/webp", {}, "whole")])
    print(f"{which} {key}: {'written' if got[0][3] else 'already there (skipped)'}")
pid = ("20261209T200000Z-aaaaaaa" if which == "A" else "20261209T210000Z-bbbbbbb")
answer = publish.with_revisions({"spans": None, "phases": {}}, state, tags, pid)
man = publish.manifest(pid, pid[-7:], versions, tags, answer, {"version": "rig"}, {"total": {"objects": 4, "bytes": 0}})
key = keys.KEYS["manifest"]["key_format"].format(publish_id=pid)
publish.store(target, None, [(key, json.dumps(man, indent=1).encode(), "application/json", {}, "manifest")])
print(key, "revisions:", json.dumps(answer["revisions"]))
