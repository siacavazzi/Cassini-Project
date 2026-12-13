"""Probe: per-step content shift of ring passes (r-map shift, lambda-map shift, inertial point reprojection)."""
import sys, math, time, numpy as np
sys.path.insert(0, "web/frames"); sys.path.insert(0, ".")
import obs_mosaic as om, bootleg_autonav as ba, reproject as rp
import spiceypy as sp
G = 17
def geo(ids):
    db = ba._geometry_db(); out = {}
    for k in range(0, len(ids), 900):
        part = ids[k:k+900]
        out.update({f: (et, cam) for f, et, cam in db.execute(
            f"SELECT frame, et, camera FROM target WHERE version=? AND error IS NULL AND frame IN ({','.join('?'*len(part))})",
            (ba.GEOMETRY_VERSION, *part)).fetchall()})
    return out
def frame_rays(et, cam):
    pos = np.array(sp.spkpos("CASSINI", et, "J2000", "NONE", "SATURN")[0])
    pole = np.array(sp.pxform("IAU_SATURN", "J2000", et)) @ np.array([0, 0, 1.0])
    C = np.array(sp.pxform(cam, "J2000", et)); s = ba.pixel_scale(cam)
    g = np.linspace(0, ba.FULL_FRAME - 1, G)
    S, L = np.meshgrid(g, g)
    v = np.stack([(ba.CCD_CENTER - S) / s, (ba.CCD_CENTER - L) / s, np.ones_like(S)], -1) @ C.T
    t = -(pos @ pole) / (v @ pole)
    P = pos + t[..., None] * v
    r = np.linalg.norm(P - (P @ pole)[..., None] * pole, axis=-1)
    # Saturn's disk in front (sphere of equatorial radius, flattened ignored)
    b = v @ pos; c = pos @ pos - 60268.0 ** 2; disc = b * b - (v * v).sum(-1) * c
    tdisk = (-b - np.sqrt(np.maximum(disc, 0))) / (v * v).sum(-1)
    disk = (disc > 0) & (tdisk > 0)
    on = (t > 0) & (r >= rp.RING_INNER) & (r <= rp.RING_OUTER) & ~(disk & (tdisk < t))
    return dict(pos=pos, pole=pole, C=C, s=s, P=P, r=r, on=on, disk=disk, S=S, L=L)
def to_px(f, P):
    d = (P - f["pos"]) @ f["C"]   # J2000 -> camera (C is cam->J2000, so rows: d @ C gives cam coords)
    return ba.CCD_CENTER - f["s"] * d[..., 0] / d[..., 2], ba.CCD_CENTER - f["s"] * d[..., 1] / d[..., 2], d[..., 2] > 0
def pass_metrics(u):
    fr = [f for f in u["frames"] if f[7]]
    gg = geo([f[1] for f in fr])
    fs = []
    for f in fr:
        if f[1] not in gg: continue
        with om._spice_lock:
            om._with_kernels(f[3]); fs.append((f, frame_rays(*gg[f[1]])))
    out = []
    for (fa, a), (fb, b) in zip(fs, fs[1:]):
        both = a["on"] & b["on"]
        if both.mean() < 0.3: out.append(None); continue
        # r map shift: |dr| / |grad r| in px
        gy, gx = np.gradient(a["r"], a["S"][0, 1] - a["S"][0, 0])
        grad = np.hypot(gx, gy)
        rs = np.median(np.abs(b["r"] - a["r"])[both] / np.maximum(grad[both], 1e-9))
        # inertial reprojection of b's ring points into a
        x, y, ok = to_px(a, b["P"])
        ip = np.median(np.hypot(x - b["S"], y - b["L"])[both & ok])
        out.append((round(rs / 1024, 3), round(ip / 1024, 3), bool(a["disk"].any() or b["disk"].any())))
    return out
if __name__ == "__main__":
    for spec in sys.argv[1:]:
        tgt, obs, cam = spec.split(":")
        for k, u in enumerate(om.units(tgt, obs, cam)):
            t0 = time.time(); m = pass_metrics(u)
            print(obs, cam, k, u["kind"], len(u["frames"]), "rmap/inertial shifts:", m[:8], "...", round(time.time() - t0, 2), "s")
def extent(u):
    fr = [f for f in u["frames"] if f[7]]
    gg = geo([f[1] for f in fr]); fs = []
    for f in fr:
        if f[1] in gg:
            with om._spice_lock:
                om._with_kernels(f[3]); fs.append(frame_rays(*gg[f[1]]))
    a = fs[0]; out = []
    for b in fs[1:]:
        x, y, ok = to_px(a, b["P"]); m = b["on"] & ok
        out.append(float(np.median(np.hypot(x - b["S"], y - b["L"])[m]) / 1024) if m.mean() > 0.3 else None)
    return out
