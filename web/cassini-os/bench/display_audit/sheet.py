# sheet.py out.jpg "title" "left label" left.(png|url) "left caption" "right label" right.(png|url) "right caption" [more pairs...]
# Phone-readable two-column evidence sheet: each row a pair; URLs are fetched from 8981.
import sys, io, urllib.request
from PIL import Image, ImageDraw, ImageFont
F = lambda n: ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', n)
def load(p):
    if p.startswith('http') or p.startswith('/frames'):
        u = p if p.startswith('http') else 'http://192.168.68.51:8981' + p
        return Image.open(io.BytesIO(urllib.request.urlopen(u.split('#')[0], timeout=60).read())).convert('RGB')
    return Image.open(p).convert('RGB')
def wrap(d, text, font, w):
    out, line = [], ''
    for word in text.split():
        t = (line + ' ' + word).strip()
        if d.textlength(t, font=font) > w and line: out.append(line); line = word
        else: line = t
    out.append(line); return out
out, title, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
rows = [rest[i:i + 6] for i in range(0, len(rest), 6)]
W, pad = 520, 18
tmp = ImageDraw.Draw(Image.new('RGB', (10, 10)))
tl = wrap(tmp, title, F(26), 2 * W + pad)
blocks = []
for lab_l, im_l, cap_l, lab_r, im_r, cap_r in rows:
    ims = []
    for p in (im_l, im_r):
        im = load(p); s = min(W / im.width, W / im.height); im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))))
        ims.append(im)
    caps = [wrap(tmp, c, F(19), W) for c in (cap_l, cap_r)]
    blocks.append((lab_l, lab_r, ims, caps))
H = pad + 34 * len(tl) + 10
for _, _, ims, caps in blocks: H += 36 + W + 10 + 25 * max(len(c) for c in caps) + pad
img = Image.new('RGB', (3 * pad + 2 * W, H), (22, 24, 28)); d = ImageDraw.Draw(img); y = pad
for l in tl: d.text((pad, y), l, font=F(26), fill=(240, 240, 240)); y += 34
y += 10
for lab_l, lab_r, ims, caps in blocks:
    for k, (lab, im, cap, col) in enumerate(zip((lab_l, lab_r), ims, caps, ((245, 130, 110), (120, 215, 140)))):
        x = pad + k * (W + pad)
        d.text((x, y), lab, font=F(24), fill=col)
        d.rectangle([x, y + 36, x + W - 1, y + 36 + W - 1], fill=(0, 0, 0))
        img.paste(im, (x + (W - im.width) // 2, y + 36 + (W - im.height) // 2))
        yy = y + 36 + W + 10
        for l in cap: d.text((x, yy), l, font=F(19), fill=(225, 225, 225)); yy += 25
    y += 36 + W + 10 + 25 * max(len(c) for c in caps) + pad
img.save(out, quality=80); print(out, img.size)
