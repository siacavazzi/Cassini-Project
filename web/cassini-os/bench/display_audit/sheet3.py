# sheet3.py out.jpg "title" (label img caption) x 3 per row ...: three-column version of sheet.py (today / middle / fixed)
import sys
sys.argv_ = sys.argv
exec(open('sheet.py').read().split("out, title, rest")[0])
out, title, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
rows = [rest[i:i + 9] for i in range(0, len(rest), 9)]
W, pad = 360, 16
tmp = ImageDraw.Draw(Image.new('RGB', (10, 10)))
tl = wrap(tmp, title, F(24), 3 * W + 2 * pad)
blocks = []
for r in rows:
    labs, ims, caps = r[0::3], [], []
    for p in r[1::3]:
        im = load(p); s = min(W / im.width, W / im.height); ims.append(im.resize((max(1, round(im.width * s)), max(1, round(im.height * s)))))
    caps = [wrap(tmp, c, F(18), W) for c in r[2::3]]
    blocks.append((labs, ims, caps))
H = pad + 32 * len(tl) + 10 + sum(34 + W + 10 + 24 * max(len(c) for c in caps) + pad for _, _, caps in blocks)
img = Image.new('RGB', (4 * pad + 3 * W, H), (22, 24, 28)); d = ImageDraw.Draw(img); y = pad
for l in tl: d.text((pad, y), l, font=F(24), fill=(240, 240, 240)); y += 32
y += 10
COL = ((245, 130, 110), (240, 200, 90), (120, 215, 140))
for labs, ims, caps in blocks:
    for k in range(3):
        x = pad + k * (W + pad)
        d.text((x, y), labs[k], font=F(22), fill=COL[k])
        d.rectangle([x, y + 34, x + W - 1, y + 34 + W - 1], fill=(0, 0, 0))
        img.paste(ims[k], (x + (W - ims[k].width) // 2, y + 34 + (W - ims[k].height) // 2))
        yy = y + 34 + W + 10
        for l in caps[k]: d.text((x, yy), l, font=F(18), fill=(225, 225, 225)); yy += 24
    y += 34 + W + 10 + 24 * max(len(c) for c in caps) + pad
img.save(out, quality=82); print(out, img.size)
