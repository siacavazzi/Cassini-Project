import json, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from scipy.stats import spearmanr
R = [r for r in json.load(open('work/rows.json')) if not np.isnan(r['r1'])]
plt.rcParams.update({'font.size': 20})
fig, axs = plt.subplots(2, 1, figsize=(10.8, 13.5), dpi=100)
for ax, key, title in ((axs[0], 'raw', 'Raw 12-bit frames (before any cleaning)'), (axs[1], 'served', 'Pictures as the site serves them')):
    rs = [r for r in R if r[key] is not None]
    x = np.maximum([r['r1'] for r in rs], 0.5); y = np.maximum([r[key] for r in rs], 1); e = np.array([r['exp'] for r in rs])
    g = np.array([r['g'] for r in rs])
    for m, c, lab in ((g=='high', '#c62828', 'high-radiation stretches'), (g=='mid', '#ef8f00', 'in-between stretches'), (g=='low', '#2e7d32', 'quiet stretches')):
        sc = ax.scatter(x[m], y[m], s=20 + e[m]/25, c=c, alpha=0.55, edgecolor='k', lw=0.3, label=lab)
    rho = spearmanr(x, y).statistic
    ax.set_xscale('log'); ax.set_yscale('log'); ax.grid(alpha=0.3)
    ax.set_title(f'{title}\n{len(rs)} frames, rank correlation {rho:.2f}', fontsize=21)
    ax.set_ylabel('bright specks per frame'); ax.set_xlabel('radiation index at the frame (LEMMS, 1-min)')
    ax.set_xlim(0.4, 2e6)
axs[0].legend(loc='upper left', fontsize=16, title='dot size = exposure time', title_fontsize=15)
fig.text(0.5, 0.004, '16 observations, 2005-2017 (narrow and wide camera). Index below 1 drawn at 0.5.', ha='center', fontsize=14)
fig.tight_layout(rect=(0, 0.015, 1, 1)); fig.savefig('out/noise_vs_radiation.png')
