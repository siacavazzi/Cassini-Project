import numpy as np
DE4, DP7 = 4750-790, 58902-12101   # keV widths: intensity x width ~ particles / cm2 s sr
def despike(x, k=1):
    """Drop lone glitches: a sample over 1e5 and more than 1000x the larger of its neighbours."""
    y = x.copy(); pad = np.pad(np.nan_to_num(x), k, mode='edge')
    win = np.lib.stride_tricks.sliding_window_view(pad, 2*k+1)
    nb = np.max(np.concatenate([win[:, :k], win[:, k+1:]], axis=1), axis=1)
    y[(x > 1e5) & (x > 1000*np.maximum(nb, 1.0))] = np.nan
    return y
def index(v, names):
    n = list(names)
    e = despike(np.clip(v[:, n.index('E4')], 0, None)*DE4)
    p = despike(np.clip(v[:, n.index('P7')], 0, None)*DP7)
    both = np.isnan(e) & np.isnan(p)
    r = np.nan_to_num(e) + np.nan_to_num(p); r[both] = np.nan
    return r, e, p
