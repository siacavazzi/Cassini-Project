import sys, json, wave, subprocess, datetime as dt, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt, matplotlib.dates as md
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, 'scripts'); from index import index
frames_json, title, seconds, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
W, H, FPS, SR = 1080, 1920, 30, 44100
FONT = '/System/Library/Fonts/Helvetica.ttc'; f = lambda s: ImageFont.truetype(FONT, s)
P = json.load(open(frames_json))
ts = lambda s: dt.datetime.strptime(s[:17], '%Y-%jT%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp()
pt = np.array([ts(r[7]) for r in P])
t0, t1 = pt[0] - 120, pt[-1] + 240
m = np.load('work/m1.npz'); mt = m['t']; R, _, _ = index(m['v'], m['names'])
k = (mt >= t0 - 600) & (mt <= t1 + 600) & ~np.isnan(R); mt, R = mt[k], R[k]
logR = np.log10(np.maximum(R, 1.0))
def lr(t): return np.interp(t, mt, logR)
def rate(t): return 0.5 * 80 ** (np.clip(lr(t), 0, 5.3) / 5.3)        # 0.5 .. 40 clicks/s
# --- chart background
CH = 470
fig = plt.figure(figsize=(W/100, CH/100), dpi=100); ax = fig.add_axes([0.11, 0.2, 0.86, 0.68])
tx = [dt.datetime.utcfromtimestamp(x) for x in mt]
ax.fill_between(tx, 1, np.maximum(R, 1), color='#ff9800', alpha=0.35); ax.semilogy(tx, np.maximum(R, 1), color='#ff9800', lw=2)
ax.set_xlim(dt.datetime.utcfromtimestamp(t0), dt.datetime.utcfromtimestamp(t1)); ax.set_ylim(1, 1e6)
ax.set_facecolor('black'); fig.patch.set_facecolor('black')
for s in ax.spines.values(): s.set_color('#888')
ax.tick_params(colors='white', labelsize=18); ax.grid(alpha=0.25)
ax.xaxis.set_major_formatter(md.DateFormatter('%H:%M'))
ax.set_title('radiation around Cassini (MIMI/LEMMS, particles per cm² s sr)', color='white', fontsize=19)
for x in pt: ax.axvline(dt.datetime.utcfromtimestamp(x), ymin=0, ymax=0.04, color='#4fc3f7', lw=1)
fig.canvas.draw(); bg = Image.frombuffer('RGBA', fig.canvas.get_width_height(), fig.canvas.buffer_rgba()).convert('RGB')
x0 = ax.transData.transform((md.date2num(dt.datetime.utcfromtimestamp(t0)), 1))[0]; x1 = ax.transData.transform((md.date2num(dt.datetime.utcfromtimestamp(t1)), 1))[0]
ytop = CH - ax.transData.transform((0, 1e6))[1]; ybot = CH - ax.transData.transform((0, 1))[1]
plt.close(fig)
# --- audio: Poisson clicks, rate following the index
N = int(seconds * SR); rng = np.random.default_rng(7)
tv = np.arange(N) / SR; tm_ = t0 + tv / seconds * (t1 - t0)
lam = rate(tm_) / SR
hits = np.where(rng.random(N) < lam)[0]
L = int(0.012 * SR); n = np.arange(L) / SR
audio = np.zeros(N + L)
for h in hits:
    burst = rng.standard_normal(L) * np.exp(-n / 0.0006)                  # ~2 ms noise burst
    ring = np.sin(2*np.pi*(3200 + 300*rng.random())*n) * np.exp(-n / 0.0025) * 0.6   # small tube/speaker resonance
    audio[h:h+L] += (burst + ring) * (0.7 + 0.3*rng.random())
audio = np.diff(audio, prepend=0) * 0.5 + audio * 0.5                       # tilt toward highs
audio = audio[:N] / max(1e-9, np.max(np.abs(audio))) * 0.8
pcm = (audio * 32767).astype('<i2')
with wave.open(out + '.wav', 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
# --- video
cache = {}
def pic(i):
    if i not in cache:
        cache.clear(); im = Image.open(f'work/cf/{P[i][0]}.webp').convert('RGB').resize((W, W), Image.LANCZOS); cache[i] = im
    return cache[i]
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-threads', '2', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-i', out + '.wav', '-c:v', 'libx264', '-preset', 'medium', '-crf', '22', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k',
                       '-movflags', '+faststart', '-shortest', out + '.mp4'], stdin=subprocess.PIPE)
nf = int(seconds * FPS)
for j in range(nf):
    t = t0 + j / nf * (t1 - t0)
    i = max(0, np.searchsorted(pt, t, 'right') - 1)
    img = Image.new('RGB', (W, H), 'black'); d = ImageDraw.Draw(img)
    d.text((30, 28), title, font=f(46), fill='white')
    d.text((30, 92), dt.datetime.utcfromtimestamp(t).strftime('%d %b %Y  %H:%M UTC'), font=f(40), fill='#bbb')
    img.paste(pic(i), (0, 170))
    r = P[i]; d.text((30, 1265), f"{r[5].title()} · {r[4]/1000:g} s exposure · narrow-angle camera", font=f(34), fill='white')
    v = 10 ** lr(t); cps = rate(t)
    d.text((30, 1318), f"radiation {v:,.0f}" if v >= 10 else "radiation: quiet", font=f(38), fill='#ffb74d')
    d.text((620, 1318), f"≈ {cps:.0f} clicks/s" if cps >= 1.5 else f"≈ {cps:.1f} clicks/s", font=f(38), fill='#ffb74d')
    img.paste(bg, (0, 1390))
    cx = x0 + (t - t0) / (t1 - t0) * (x1 - x0)
    d.line([(cx, 1390 + ytop), (cx, 1390 + ybot)], fill='white', width=3)
    d.text((30, 1872), 'Pictures: Cassini ISS via this site. Radiation: NASA PDS PPI, MIMI/LEMMS E4+P7. Clicks follow the radiation.', font=f(21), fill='#888')
    ff.stdin.write(img.tobytes())
ff.stdin.close(); ff.wait(); print(out, len(hits), 'clicks')
