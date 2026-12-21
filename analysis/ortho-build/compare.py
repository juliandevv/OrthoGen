"""Our orthophoto against an ODX one, in numbers (roadmap 3.5).   compare.py <ours> <odx run> <out.json>
  position    how far each 256 px RGB tile of ours sits from ODX's (NCC, tools/measure_align.py's matcher)
  sharpness   power at each spatial wavelength over the same ground, ours / ODX, and both against one single raw frame
  coverage    area mapped by each
Tiles are cut from each raster on its own pixels (the sizes differ by 0.005 %), so neither is resampled for the test.
"""
import json, sys
from multiprocessing import Pool
import numpy as np, cv2, rasterio
from rasterio.windows import Window
sys.path.insert(0, "/w/scripts"); import measure_align as M
OURS, RUN, OUT = sys.argv[1:4]
FO, FX = f"/w/{OURS}/rgb.tif", f"/runs/{RUN}/odm_orthophoto/odm_orthophoto.tif"
SINGLE = "/w/single/rgb.tif"; T, D = 256, 128; BANDS = [(10, 20), (5, 10), (3.5, 5), (2.6, 3.5)]          # wavelengths, cm x 1.3 below

def init():
    global a, x, s; cv2.setNumThreads(1); a, x, s = rasterio.open(FO), rasterio.open(FX), rasterio.open(SINGLE)
def at(d, e, n, size, bands): 
    c, r = ~d.transform*(e, n); return d.read(bands, window=Window(int(round(c))-size//2, int(round(r))-size//2, size, size), boundless=True, fill_value=0).astype(np.float32), int(round(c))-c, int(round(r))-r
hann = np.outer(np.hanning(T), np.hanning(T)).astype(np.float32); fq = np.hypot(*np.meshgrid(np.fft.fftfreq(T), np.fft.fftfreq(T)))
def power(g): return np.abs(np.fft.fft2((g/g.mean()-1)*hann))**2          # relative to the tile's mean: ODX stores RGB x 257
def one(p):
    e, n = p; g, fx, fy = at(a, e, n, T, [1, 2, 3, 4]); h, gx, gy = at(x, e, n, T+2*D, [5, 6, 7, 8]); c = h[:, D:-D, D:-D]
    if (g[3] == 0).mean() > .02 or (c[3] == 0).mean() > .02: return None
    dx, dy, pk, sec, ok = M.match(M.edges(g[1]), M.edges(h[1])); r = [e, n, dx+gx-fx, dy+gy-fy, pk, ok]     # where ODX has the feature, minus ours
    q, *_ = at(s, e, n, T, [2, 4]); P = [power(g[1]), power(c[1])] + ([power(q[0])] if (q[1] > 0).all() else [])
    return r, [[float(P[i][(fq >= 1/b) & (fq < 1/w)].sum()) if i < len(P) else np.nan for w, b in BANDS] for i in range(3)]
if __name__ == "__main__":
    with rasterio.open(FO) as d: A = d.bounds; ao = (d.read(4) > 0).sum()*d.res[0]*d.res[1]
    with rasterio.open(FX) as d: ax = (d.read(8) > 0).sum()*d.res[0]*d.res[1]
    pts = [(e, n) for e in np.arange(A.left+4, A.right, 3.9) for n in np.arange(A.bottom+4, A.top, 3.9)]
    with Pool(12, init) as p: R = [r for r in p.map(one, pts, chunksize=8) if r]
    r = np.array([k[0] for k in R], float); pw = np.array([k[1] for k in R]); ok = r[:, 5] > 0; q = r[ok]; d = q[:, 2:4]*1.3; med = np.median(d, 0)
    E = np.c_[q[:, 0]-q[:, 0].mean(), q[:, 1]-q[:, 1].mean(), np.ones(len(q))]; keep = np.linalg.norm(d-med, axis=1) < 30
    L = np.linalg.lstsq(E[keep], d[keep]*[1, -1], rcond=None)[0]; res = d*[1, -1]-E@L; sz = lambda v: dict(median=round(float(np.median(v)), 2), p95=round(float(np.percentile(v, 95)), 2))
    f = lambda i, j: {f"{w*1.3:.1f}-{b*1.3:.1f} cm": round(float(np.nanmedian(np.sqrt(pw[:, i, k]/pw[:, j, k]))), 3) for k, (w, b) in enumerate(BANDS)}
    o = dict(tiles=len(r), measured=int(ok.sum()), shift_cm=sz(np.linalg.norm(d, axis=1)), systematic_east_north_cm=(med*[1, -1]).round(2).tolist(),
             fit_scale_ppm=[round(L[0, 0]*1e4, 0), round(L[1, 1]*1e4, 0)], fit_rotation_ppm=[round(L[1, 0]*1e4, 0), round(L[0, 1]*1e4, 0)], after_fit_cm=sz(np.linalg.norm(res, axis=1)),
             amplitude_ours_over_odx=f(0, 1), amplitude_ours_over_single_frame=f(0, 2), amplitude_odx_over_single_frame=f(1, 2), area_m2=dict(ours=round(float(ao)), odx=round(float(ax))))
    json.dump(o, open("/w/"+OUT, "w"), indent=1); np.savez("/w/"+OUT[:-5]+".npz", tiles=r, power=pw); print(json.dumps(o, indent=1))
