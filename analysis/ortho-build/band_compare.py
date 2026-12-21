"""Band alignment of several maps on the SAME ground: tiles are kept only where our map has all bands.   band_compare.py
Reads the tile files of tools/measure_align.py (/w/align_<name>.npz)."""
import json, sys
import numpy as np, rasterio
R = {"ours": ("/w/p60b/stack.tif", "/w/align_p60b.npz")}
for n, r in (("odx388_lens", "combined_prewarp_60_odx388_lens"), ("odx388", "combined_prewarp_60_odx388"), ("odx384_mapfix", "combined_prewarp_60_mapfix")): R[n] = (f"/runs/{r}/odm_orthophoto/odm_orthophoto.tif", f"/w/align_{n}.npz")
def load(n):
    with rasterio.open(R[n][0]) as d: t = d.transform
    z = np.load(R[n][1]); xy = z["xy"]+128; return np.c_[t.c+xy[:, 0]*t.a, t.f+xy[:, 1]*t.e], z["rows"]
P, Q = load("ours"); good = P[(Q[:, :, 4] > 0).all(1)]; B = ["Red", "Green", "NIR", "RedEdge"]; out = {}
for n in R:
    try: p, q = load(n)
    except FileNotFoundError: print(n, "missing"); continue
    near = np.array([np.abs(good-x).max(1).min() < 2.0 for x in p]); q = q[near]; o = out[n] = dict(tiles=int(near.sum()))
    for i, b in enumerate(B):
        k = q[:, i, 4] == 2; v = np.hypot(q[k, i, 0], q[k, i, 1])*1.3; o[b] = dict(median=round(float(np.median(v)), 2), p95=round(float(np.percentile(v, 95)), 2), max=round(float(v.max()), 1), unmeasured=round(float((q[:, i, 4] == 1).mean()), 3))
    print(n, json.dumps(o))
json.dump(out, open("/w/band_compare.json", "w"), indent=1)
