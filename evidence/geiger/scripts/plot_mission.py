import sys, numpy as np, datetime as dt, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, matplotlib.dates as md
sys.path.insert(0, sys.argv[1]); from index import index
d = np.load(sys.argv[2]); t = d['t']; R, E, P = index(d['v'], d['names'])
ok = ~np.isnan(R); t, R, E, P = t[ok], R[ok], E[ok], P[ok]
x = [dt.datetime.utcfromtimestamp(s) for s in t]
plt.rcParams.update({'font.size': 22})
fig, ax = plt.subplots(2, 1, figsize=(10.8, 13.5), dpi=100, gridspec_kw=dict(height_ratios=[3, 2]))
for a, lo, hi, title in ((ax[0], x[0], x[-1], 'Whole Saturn tour, 2004–2017 (hourly)'), (ax[1], dt.datetime(2017,4,20), dt.datetime(2017,9,16), 'Grand Finale, Apr–Sep 2017')):
    a.semilogy(x, np.maximum(E, 1), lw=0.7, color='#1f77b4', label='electrons 0.8–4.8 MeV (E4)')
    a.semilogy(x, np.maximum(P, 1), lw=0.6, color='#d62728', alpha=0.8, label='ions 12–59 MeV (P7)')
    a.set_xlim(lo, hi); a.set_ylim(1, 3e6); a.set_title(title, fontsize=24); a.grid(alpha=0.3)
    a.set_ylabel('particles / cm² s sr')
ax[0].xaxis.set_major_locator(md.YearLocator(2)); ax[0].xaxis.set_major_formatter(md.DateFormatter('%Y'))
ax[1].xaxis.set_major_locator(md.MonthLocator()); ax[1].xaxis.set_major_formatter(md.DateFormatter('%b'))
for when, lab, y in ((dt.datetime(2004,7,1), 'Saturn arrival\n1 Jul 2004', 1.5e6), (dt.datetime(2017,4,26), 'Grand Finale', 1.5e6)):
    ax[0].axvline(when, color='k', lw=1, ls='--'); ax[0].text(when, y, ' ' + lab, va='top', fontsize=17)
ax[1].axvline(dt.datetime(2017,9,15), color='k', lw=1, ls='--'); ax[1].text(dt.datetime(2017,9,14), 1.5e6, 'end ', ha='right', va='top', fontsize=17)
from matplotlib.lines import Line2D; ax[0].legend([Line2D([],[],color='#1f77b4',lw=5),Line2D([],[],color='#d62728',lw=5)], ['electrons 0.8–4.8 MeV', 'ions 12–59 MeV'], loc='lower left', fontsize=16, framealpha=0.9)
fig.text(0.5, 0.005, 'Cassini MIMI/LEMMS calibrated rates, NASA PDS PPI node. Spikes = passes close to Saturn.', ha='center', fontsize=14)
fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(sys.argv[3])
