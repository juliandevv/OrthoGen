"""Every solve's sparse points against ODX's DSM: height offset, tilt and dome without needing dense stereo.
A focal length error moves the whole surface, which camera positions and withheld priors do not show.
ODX's own sparse points go through the same test as the baseline. Writes /w/results/sparse_surface.json"""
import json, sys
import numpy as np, rasterio
from concurrent.futures import ProcessPoolExecutor
from common import *
import frames
caps, ref = captures(), ref_lla()
Mx = frames.matrix("odx")
with rasterio.open("/odx/odm_dem/dsm.tif") as r:
    Z = r.read(1); Z[Z == r.nodata] = np.nan; T = r.transform
C = rtk("utm", [n for n in caps if not caps[n]["oblique"]], caps, ref)
lo, hi = C[:, :2].min(0) , C[:, :2].max(0)

def test(X):
    P = np.c_[X, np.ones(len(X))] @ Mx[:3].T
    j, i = ((P[:, 0] - T.c) / T.a).astype(int), ((P[:, 1] - T.f) / T.e).astype(int)
    q = P[:, :2] - OFFSET[:2]
    ok = (i >= 0) & (j >= 0) & (i < Z.shape[0]) & (j < Z.shape[1]) & np.all((q > lo) & (q < hi), axis=1)
    d = P[ok, 2] - Z[i[ok], j[ok]]; q = q[ok]; g = np.isfinite(d); d, q = d[g], q[g]
    if len(d) < 100: return dict(n=len(d))
    med = np.median(d); near = np.abs(d - med) < max(5 * mad(d), .1)
    x, y = (q[near] - q.mean(0)).T; z = d[near]
    F = np.c_[np.ones_like(x), x, y, x*x + y*y]; p, *_ = np.linalg.lstsq(F, z, rcond=None)
    return dict(n=len(d), median_cm=round(med * 100, 2), nmad_cm=round(mad(d) * 100, 2), tilt_cm_per_100m=[round(v * 1e4, 2) for v in p[1:3]], dome_cm_at_50m=round(p[3] * 2.5e5, 2))
def job(d):
    ms = [read_colmap(x) for x in sorted(Path(d).iterdir()) if (x / "images.bin").exists()]
    if not ms: return None
    m = max(ms, key=lambda q: len(q["shots"])); X = m["pts"][m["track"] >= 3]
    if d.endswith("inc_utm_pp"):            # solved in UTM: bring it back to ENU with the exact map, heights stay as solved
        U = np.linalg.inv(frames.matrix("utm")); X = np.c_[X + OFFSET, np.ones(len(X))] @ U[:3].T
    return dict(f=round(m["cam"]["f"], 1), **test(X))
if __name__ == "__main__":
    out = {"ODX sparse": test(np.array(list(read_odx("enu")["pts"].values())))}
    D = [str(d) for d in sorted(Path("/w/sparse").iterdir()) if d.name != "global_pp"]
    with ProcessPoolExecutor(8) as ex:
        for d, r in zip(D, ex.map(job, D)):
            if r: out[Path(d).name] = r
    for k, v in out.items(): print(f"{k:24s}", v)
    json.dump(out, open("/w/results/sparse_surface.json", "w"), indent=1)
