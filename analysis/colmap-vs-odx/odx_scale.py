"""Is ODX's DSM in true UTM or 384 ppm too large? Two tests.
1. The cameras ODX handed to its dense stage (opensfm/undistorted/reconstruction.json) against RTK in UTM.
2. Overlapping-tile phase correlation of ODX's DSM with COLMAP's in both frames, scale fitted with a bootstrap error."""
import json, sys
import numpy as np, rasterio, cv2
from rasterio.vrt import WarpedVRT
from concurrent.futures import ThreadPoolExecutor
from common import *
from scale_check import fit
caps, ref = captures(), ref_lla(); out = {}
r = json.load(open("/odx/opensfm/undistorted/reconstruction.json"))[0]
sh = {k: v for k, v in r["shots"].items() if "_D" in k}
key = lambda k: next(n for n in caps if n.split(".")[0] in k)
C = np.array([-rodrigues(s["rotation"]).T @ np.array(s["translation"]) for s in sh.values()]); n = [key(k) for k in sh]
out["dense-stage cameras"] = dict(count=len(n), against_RTK_utm=fit(rtk("utm", n, caps, ref), C), against_RTK_enu=fit(rtk("enu", n, caps, ref), C))
with rasterio.open("/odx/odm_dem/dsm.tif") as r:
    A = r.read(1); A[A == r.nodata] = np.nan; T, crs, shape = r.transform, r.crs, r.shape
def hp(a, s1, s2):
    a = np.where(np.isfinite(a), a, np.nanmedian(a)).astype("f4"); a = cv2.GaussianBlur(a, (0, 0), s1) - cv2.GaussianBlur(a, (0, 0), s2)
    s = np.std(a); return np.clip(a, -2.5 * s, 2.5 * s)
P = rtk("utm", list(caps), caps, ref)
t, win = 1536, cv2.createHanningWindow((1536, 1536), cv2.CV_32F)
for f in ("odx", "utm"):
    with rasterio.open(f"/w/dsm/inc_enu_pp_2640_{f}/dsm.tif") as r, WarpedVRT(r, crs=crs, transform=T, width=shape[1], height=shape[0]) as v:
        B = v.read(1, masked=True).filled(np.nan).astype("f4")
    def one(ij):
        i, j = ij; a, b = A[i:i+t, j:j+t], B[i:i+t, j:j+t]
        if np.isfinite(b).mean() < .9 or np.isfinite(a).mean() < .97: return None
        (dx, dy), q = cv2.phaseCorrelate(hp(a, 3, 12), hp(b, 3, 12), win)
        return (T.c + (j + t/2) * T.a - OFFSET[0], T.f + (i + t/2) * T.e - OFFSET[1], dx * T.a, dy * T.e, q)
    G = [(i, j) for i in range(0, shape[0] - t, t // 2) for j in range(0, shape[1] - t, t // 2)]
    with ThreadPoolExecutor(8) as ex: S = np.array([x for x in ex.map(one, G) if x])
    S = S[(np.hypot(S[:, 2], S[:, 3]) < .15)]
    def sc(s):
        x, y = s[:, 0], s[:, 1]; F = np.r_[np.c_[np.ones_like(x), 0*x, x, -y], np.c_[0*x, np.ones_like(x), y, x]]; z = np.r_[s[:, 2], s[:, 3]]; w = np.ones(len(z))
        for _ in range(15):
            p = np.linalg.lstsq(F * w[:, None], z * w, rcond=None)[0]; e = z - F @ p; w = 1 / np.sqrt(1 + (e / (2 * mad(e) + 1e-6)) ** 2)
        return p, mad(e)
    p, s = sc(S); g = np.random.default_rng(0); b = [sc(S[g.integers(0, len(S), len(S))])[0][2] for _ in range(200)]
    out[f"DSM shift, COLMAP {f} frame"] = dict(tiles=len(S), median_response=round(float(np.median(S[:, 4])), 3), colmap_minus_odx_scale_ppm=round(p[2] * 1e6), sd_ppm=round(float(np.std(b) * 1e6 * 2)), rotation_ppm=round(p[3] * 1e6),
        shift_east_cm=round(float(np.median(S[:, 2]) * 100), 2), shift_north_cm=round(float(np.median(S[:, 3]) * 100), 2), resid_cm=round(float(s) * 100, 2))
for k, v in out.items(): print(k, v)
json.dump(out, open("/w/results/odx_scale.json", "w"), indent=1, default=float)
