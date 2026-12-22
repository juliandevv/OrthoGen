"""Final map against ODX with the lens held, on the same ground.   odx_check.py
Tiles must be complete in RGB and all four bands in EVERY map. Bands: the edge-direction matcher of bands_check.py (MS grid) and qa.py's gradient
matcher. Position: ODX minus ours in map coordinates. Detail: RGB green amplitude against one raw frame (work/ortho_60/single).
Coverage: by area, with ODX's own MS holes counted."""
import json
from multiprocessing import Pool
import numpy as np, cv2, rasterio
from rasterio.windows import Window
import bands_check as I
from lib import *
ODX = "/runs/combined_prewarp_60_odx388_lens/odm_orthophoto/odm_orthophoto.tif"; MAPS = dict(ours="/w", p60b="/runs/ortho_60/p60b", odx388_lens=ODX); n = 256
op = lambda p: rasterio.open(p, OVERVIEW_LEVEL="NONE")
def rd(d, bands, c, r, k): return d.read(bands, window=Window(c-k//2, r-k//2, k, k), boundless=True, fill_value=0).astype(np.float32)
def pick(d, e, m): c, r = ~d.transform*(e, m); return int(round(c)), int(round(r)), c, r
def four(name, e, m):
    """-> RGB, alpha, 4 MS bands (R G RE NIR), read centre minus asked centre in RGB px"""
    k = 2*n
    if name == "odx388_lens": d = op(ODX); a, b, c, r = pick(d, e, m); x = rd(d, [5, 6, 7, 8, 1, 2, 4, 3], a, b, k); return x[:3], x[3], x[4:], (a-c, b-r)
    R, M = op(MAPS[name]+"/rgb.tif"), op(MAPS[name]+"/ms.tif"); a, b, _, _ = pick(M, e, m); _, _, c, r = pick(R, e, m); g = rd(R, [1, 2, 3, 4], 2*a, 2*b, k); return g[:3], g[3], rd(M, [1, 2, 3, 4], a, b, n), (2*a-c, 2*b-r)
def down(a): return a.reshape(a.shape[0], n, 2, n, 2).mean((2, 4)) if a.shape[1] == 2*n else a
def up(a): return a if a.shape[1] == 2*n else np.stack([cv2.warpAffine(x, np.float32([[2, 0, .5], [0, 2, .5]]), (2*n, 2*n), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) for x in a])
hann = np.outer(np.hanning(n), np.hanning(n)).astype(np.float32); fq = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n))); BD = [(10, 20), (5, 10), (3.5, 5), (2.6, 3.5)]
def power(g): p = np.abs(np.fft.fft2((g/g.mean()-1)*hann))**2; return [float(p[(fq >= 1/b) & (fq < 1/w)].sum()) for w, b in BD]
def one(p):
    T = {k: four(k, *p) for k in MAPS}
    if any((t[1] == 0).any() or (t[2] == 0).any() for t in T.values()): return None
    out = {}
    for k, (rgb, _, ms, o) in T.items():
        w = down(rgb); g, r = I.prep(w[1]), I.prep(w[0]); m, u = down(ms), up(ms); v = [I.corr(r if b == 0 else g, I.prep(m[b])) for b in range(4)]; q = []
        for b in range(4): c = cv2.matchTemplate(I.qa.edges(u[b]), I.qa.edges(rgb[0 if b in (0, 2) else 1])[128:-128, 128:-128], cv2.TM_CCOEFF_NORMED); x, y, pk = I.qa.peak(c); q.append([x-128, y-128, pk])
        out[k] = dict(v=v, q=q)
    a, b = T["ours"], T["odx388_lens"]; pos = I.corr(I.prep(a[0][1]), I.prep(b[0][1]), 60); d = op("/runs/ortho_60/single/rgb.tif"); s = rd(d, [2, 4], *pick(d, *p)[:2], n); mid = lambda t: t[0][1][n//2:-n//2, n//2:-n//2]
    return dict(p=p, m=out, pos=[pos[0]+b[3][0]-a[3][0], pos[1]+b[3][1]-a[3][1], pos[2], pos[3]], pw=[power(mid(a)), power(mid(b)), power(mid(T["p60b"])), power(s[0]) if (s[1] > 0).all() else None])
if __name__ == "__main__":
    A = op("/w/rgb.tif"); B = A.bounds; al = A.read(4, out_shape=(A.height//32, A.width//32)); pts = [(e, m) for e in np.arange(B.left+4, B.right, 3.9) for m in np.arange(B.bottom+4, B.top, 3.9)]
    pts = [p for p in pts if al[tuple(np.minimum(np.array(A.index(*p))//32, np.array(al.shape)-1))]]
    with Pool(12) as p: R = [r for r in p.map(one, pts, chunksize=8) if r]
    o = dict(tiles=len(R), bands_cm={}); s = I.s
    for k in MAPS:
        v, q = np.array([r["m"][k]["v"] for r in R]), np.array([r["m"][k]["q"] for r in R]); g = v[:, :, 2] > 1.4*v[:, :, 3]
        o["bands_cm"][k] = {b: dict(edge_direction=s(np.hypot(*v[g[:, i], i, :2].T)*2.6), gradient_ncc=s(np.hypot(*q[q[:, i, 2] > .2, i, :2].T)*1.3), median_east_north=(np.median(v[g[:, i], i, :2], 0)*2.6*[1, -1]).round(2).tolist()) for i, b in enumerate(BANDS)}
    ok = [r for r in R if r["pos"][2] > 1.3*r["pos"][3]]; P = np.array([r["p"] for r in ok]); d = np.array([r["pos"][:2] for r in ok])*1.3*[1, -1]; E = np.c_[P-P.mean(0), np.ones(len(P))]; keep = np.linalg.norm(d-np.median(d, 0), axis=1) < 30; L = np.linalg.lstsq(E[keep], d[keep], rcond=None)[0]
    o["odx_minus_ours_cm"] = dict(matched=len(ok), size=s(np.linalg.norm(d, axis=1)), median_east_north=np.median(d, 0).round(2).tolist(), after_affine=s(np.linalg.norm(d-E@L, axis=1)), affine_ppm=(L[:2]*1e4).round().tolist())
    S = [r for r in R if r["pw"][3]]; o["detail_tiles"] = len(S); o["detail_vs_single_frame"] = {k: {f"{w*1.3:.1f}-{b*1.3:.1f} cm": round(float(np.median([np.sqrt(r["pw"][i][j]/r["pw"][3][j]) for r in S])), 3) for j, (w, b) in enumerate(BD)} for i, k in enumerate(("ours", "odx388_lens", "p60b"))}
    mk = op("/w/mask.tif").read(1); X = op(ODX); xa = X.read(8) > 0; c = X.res[0]*X.res[1]; xm = xa.copy(); G = A.res[0]
    for b in (1, 2, 3, 4): xm &= X.read(b) > 0
    o["area_m2"] = {k: round(float(v)) for k, v in dict(ours_rgb=(A.read(4) > 0).sum()*G*G, ours_ms=(mk > 0).sum()*4*G*G, ours_ms_on_measured_surface=(mk == 1).sum()*4*G*G, odx_rgb=xa.sum()*c, odx_all_bands=xm.sum()*c).items()}
    o["crs"] = [str(A.crs), str(X.crs)]; json.dump(o, open("/a/odx_check.json", "w"), indent=1); print(json.dumps(o))
