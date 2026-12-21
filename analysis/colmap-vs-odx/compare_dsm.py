"""COLMAP DSM against a reference DSM on the reference's grid: offset, spread, tilt, dome, horizontal shift by tile.

  compare_dsm.py <name> <dsm.tif> [reference.tif]      default reference: ODX's dsm.tif
Writes /w/results/dsm_<name>.json and dsm_<name>.png (map of COLMAP minus reference).
"""
import sys, json
import numpy as np, rasterio, cv2
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from scipy.spatial import ConvexHull
from common import *

name, path = sys.argv[1:3]; refp = sys.argv[3] if len(sys.argv) > 3 else "/odx/odm_dem/dsm.tif"
with rasterio.open(refp) as r:
    A = r.read(1); A[A == r.nodata] = np.nan; T, crs, shape = r.transform, r.crs, r.shape
with rasterio.open(path) as r, WarpedVRT(r, crs=crs, transform=T, width=shape[1], height=shape[0], resampling=Resampling.nearest) as v:
    B = v.read(1, masked=True).filled(np.nan).astype("f4"); B[B < 0] = np.nan
D = B - A
res = T.a; k = int(round(1.0 / res))          # about 1 m cells
h, w = D.shape[0] // k, D.shape[1] // k
xs = T.c + (np.arange(w) + .5) * k * res - OFFSET[0]; ys = T.f - (np.arange(h) + .5) * k * res - OFFSET[1]
X, Y = np.meshgrid(xs, ys)
caps, ref = captures(), ref_lla(); nad = [n for n in caps if not caps[n]["oblique"]]
hull = ConvexHull(rtk("utm", nad, caps, ref)[:, :2])
core1 = np.all(hull.equations[:, 0, None, None] * X + hull.equations[:, 1, None, None] * Y + hull.equations[:, 2, None, None] <= 0, axis=0)
core = cv2.resize(core1.astype("u1"), (w * k, h * k), interpolation=cv2.INTER_NEAREST).astype(bool)
Dc = D[:h * k, :w * k]
def st(d):
    d = d[np.isfinite(d)]; q = np.percentile(d, [5, 25, 50, 75, 95])
    return dict(n=int(d.size), median_cm=float(q[2] * 100), nmad_cm=float(mad(d[::7]) * 100), p5_cm=float(q[0]*100), p95_cm=float(q[4]*100),
                iqr_cm=float((q[3]-q[1])*100), within_3cm=float(np.mean(np.abs(d) < .03)), within_10cm=float(np.mean(np.abs(d) < .10)))
fin = lambda M: np.isfinite(M[:h * k, :w * k])
o = dict(whole=st(Dc), core=st(Dc[core]),
         coverage_core=dict(colmap=float(fin(B)[core].mean()), reference=float(fin(A)[core].mean())),
         coverage_whole_of_reference=float((fin(B) & fin(A)).sum() / fin(A).sum()))
c10 = 8                                       # 8 cells = 10.4 cm: is there a height at all?
g = lambda M: np.isfinite(M[:h * k // c10 * c10, :w * k // c10 * c10]).reshape(h * k // c10, c10, w * k // c10, c10).any((1, 3))
cc = core[c10 // 2::c10, c10 // 2::c10][:h * k // c10, :w * k // c10]
o["coverage_core_10cm_cells"] = dict(colmap=float(g(B)[cc].mean()), reference=float(g(A)[cc].mean()))
# 1 m medians, then robust plane and quadratic
M = np.full((h, w), np.nan)
for i in range(h):
    row = Dc[i * k:(i + 1) * k:3].reshape(-1, w, k)[:, :, ::3]
    c = np.isfinite(row).mean((0, 2)); 
    with np.errstate(all="ignore"):
        import warnings; warnings.simplefilter("ignore")
        M[i] = np.where(c > .3, np.nanmedian(row, axis=(0, 2)), np.nan)
def robust(F, z):
    wgt = np.ones(len(z))
    for _ in range(20):
        p, *_ = np.linalg.lstsq(F * wgt[:, None], z * wgt, rcond=None); r = z - F @ p; s = mad(r) + 1e-6
        wgt = np.sqrt(1 / (1 + (r / (2 * s)) ** 2))
    return p, mad(r)
for lab, m in (("whole", np.isfinite(M)), ("core", np.isfinite(M) & core1)):
    x, y, z = X[m], Y[m], M[m]; cx, cy = X[core1].mean(), Y[core1].mean(); x, y = x - cx, y - cy
    p, s1 = robust(np.c_[np.ones_like(x), x, y], z)
    q, s2 = robust(np.c_[np.ones_like(x), x, y, x**2 + y**2, x**2 - y**2, x * y], z)
    o[f"surface_{lab}"] = dict(cells=int(m.sum()), cell_median_cm=float(np.median(z)*100), cell_nmad_cm=float(mad(z)*100), tilt_cm_per_100m_east=float(p[1]*1e4), tilt_cm_per_100m_north=float(p[2]*1e4),
        dome_cm_at_50m=float(q[3]*2500*100), saddle_cm_at_50m=[float(q[4]*2500*100), float(q[5]*2500*100)], nmad_after_plane_cm=float(s1*100), nmad_after_quadratic_cm=float(s2*100))
# horizontal shift by 13 m tile: phase correlation of high-passed heights
t = 1024; S = []
win = cv2.createHanningWindow((t, t), cv2.CV_32F)
def hp(a):
    a = np.where(np.isfinite(a), a, np.nanmedian(a)).astype("f4"); a = cv2.GaussianBlur(a, (0, 0), 1.5) - cv2.GaussianBlur(a, (0, 0), 20)
    s = np.std(a); return np.clip(a, -3 * s, 3 * s)
for i in range(0, D.shape[0] - t, t):
    for j in range(0, D.shape[1] - t, t):
        a, b = A[i:i+t, j:j+t], B[i:i+t, j:j+t]
        if np.isfinite(a).mean() < .95 or np.isfinite(b).mean() < .6: continue
        (dx, dy), resp = cv2.phaseCorrelate(hp(a), hp(b), win)
        if resp > .05 and np.hypot(dx, dy) < 40:
            S.append((T.c + (j + t/2) * res - OFFSET[0], T.f - (i + t/2) * res - OFFSET[1], dx * res, -dy * res, resp))
S = np.array(S)
if len(S) > 8:
    x, y = S[:, 0], S[:, 1]
    F = np.r_[np.c_[np.ones_like(x), np.zeros_like(x), x, -y], np.c_[np.zeros_like(x), np.ones_like(x), y, x]]; z = np.r_[S[:, 2], S[:, 3]]
    p, s = robust(F, z)
    o["horizontal_shift"] = dict(tiles=len(S), median_east_cm=float(np.median(S[:, 2])*100), median_north_cm=float(np.median(S[:, 3])*100),
        magnitude_median_cm=float(np.median(np.hypot(S[:, 2], S[:, 3]))*100), scale_ppm=float(p[2]*1e6), rotation_ppm=float(p[3]*1e6), resid_nmad_cm=float(s*100))
json.dump(o, open(f"/w/results/dsm_{name}.json", "w"), indent=1)
r = lambda v: {a: r(b) for a, b in v.items()} if isinstance(v, dict) else [round(b, 2) for b in v] if isinstance(v, list) else round(v, 3)
print(name); [print(" ", a, r(b)) for a, b in o.items()]
np.savez_compressed(f"/w/results/dsm_{name}_1m.npz", M=M, x=xs, y=ys, core=core1)
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(1, 2, figsize=(13, 5), gridspec_kw=dict(width_ratios=[1.4, 1]))
im = ax[0].pcolormesh(xs, ys, M * 100, cmap="RdBu_r", vmin=-10, vmax=10, shading="nearest"); ax[0].set_aspect("equal")
ax[0].plot(*rtk("utm", nad, caps, ref)[:, :2].T, "k.", ms=3); ax[0].set(title="COLMAP minus ODX surface, 1 m medians (dots: nadir cameras)", xlabel="east, m", ylabel="north, m")
fig.colorbar(im, ax=ax[0], label="cm")
v = Dc[core]; v = v[np.isfinite(v)] * 100
ax[1].hist(np.clip(v[::11], -30, 30), 120, color="#4c78a8"); ax[1].axvline(np.median(v), color="k", lw=1); ax[1].set(title="Inside the nadir camera block, per 1.3 cm cell", xlabel="cm", yticks=[])
fig.tight_layout(); fig.savefig(f"/w/results/dsm_{name}.png", dpi=80)
