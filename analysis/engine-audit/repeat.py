"""How far apart are two engine maps of the same ground?   repeat.py <run a> <run b> [<run a> <run b> ...]      (b minus a, cm)
Horizontal: RGB tiles of 7 m matched in map coordinates (edge directions, bands_check.py). Height: median DSM difference in the same tiles where the
ground is flat. Both with a plane fit, so scale, turn and tilt show."""
import json, sys
from multiprocessing import Pool
import numpy as np, rasterio
from rasterio.windows import Window, from_bounds
import bands_check as I
from lib import *
op = lambda p: rasterio.open(p, OVERVIEW_LEVEL="NONE"); n = 256
def one(q):
    a, b, e, m = q; T, z = [], []
    for r in (a, b):
        d = op(f"/runs/{r}/rgb.tif"); g = d.res[0]; c, k = ~d.transform*(e, m); c, k = int(round(c)), int(round(k)); x = d.read([2, 4], window=Window(c-n, k-n, 2*n, 2*n), boundless=True, fill_value=0)
        if (x[1] == 0).any(): return None
        T.append((I.prep(x[0].astype(np.float32).reshape(n, 2, n, 2).mean((1, 3))), c-(~d.transform*(e, m))[0], k-(~d.transform*(e, m))[1])); s = op(f"/runs/{r}/dsm.tif"); z.append(s.read(1, window=from_bounds(e-3, m-3, e+3, m+3, s.transform), out_shape=(60, 60)))
    v = I.corr(T[0][0], T[1][0], 60); f = [t[t > -9000] for t in z]; ok = min(map(len, f)) > 2500 and max(np.percentile(t, 95)-np.percentile(t, 5) for t in f) < .5
    return e, m, (v[0]*2+T[1][1]-T[0][1])*g*100, -(v[1]*2+T[1][2]-T[0][2])*g*100, v[2]/max(v[3], 1e-6), (np.median(f[1])-np.median(f[0]))*100 if ok else np.nan
def fit(P, v): E = np.c_[P-P.mean(0), np.ones(len(P))]; L = np.linalg.lstsq(E, v, rcond=None)[0]; return L, v-E@L
if __name__ == "__main__":
    A = sys.argv[1:]; out = {}
    for a, b in zip(A[::2], A[1::2]):
        x, y = op(f"/runs/{a}/rgb.tif").bounds, op(f"/runs/{b}/rgb.tif").bounds; pts = [(a, b, e, m) for e in np.arange(max(x[0], y[0])+8, min(x[2], y[2]), 11.2) for m in np.arange(max(x[1], y[1])+8, min(x[3], y[3]), 11.2)]
        with Pool(12) as p: R = np.array([r for r in p.map(one, pts, chunksize=8) if r])
        k = R[:, 4] > 1.4; P, d = R[k, :2], R[k, 2:4]; near = np.linalg.norm(d-np.median(d, 0), axis=1) < 40; L, res = fit(P[near], d[near]); h = np.isfinite(R[:, 5]); z = R[h, 5]; j = np.abs(z-np.median(z)) < 30; M, zr = fit(R[h, :2][j], z[j]); q = lambda v: np.percentile(v, (5, 50, 95)).round(1).tolist()
        o = out[f"{b} minus {a}"] = dict(tiles=len(R), matched=int(k.sum()), horizontal=I.s(np.linalg.norm(d, axis=1)), median_east_north=np.median(d, 0).round(1).tolist(), horizontal_after_affine=I.s(np.linalg.norm(res, axis=1)), affine_ppm=(L[:2]*1e4).round().tolist(),
            height_tiles=int(h.sum()), height_5_50_95=q(z), height_tilt_cm_per_100m=[round(float(v)*100, 1) for v in M[:2]], height_after_tilt_5_50_95=q(zr)); print(json.dumps({f"{b}-{a}": o}))
    json.dump(out, open("/a/repeat_%s.json" % "_".join(A), "w"), indent=1)
