"""Raw frames -> rgb.tif, ms.tif, mask.tif.   ortho.py [--power P] [--sigma M] [--edge M] [--cache GB] [--workers N] [--no-visibility] [--out SUFFIX]

Each map pixel is a ground point: height from the surface, projected into every nadir frame that sees it, and each raw frame
read there once (Lanczos for RGB, cubic for MS). Frames are averaged with weight cos(angle from vertical)^P, tapered to nothing
at the frame edge. The four MS bands use the same captures with the same weights, so they share one mask and one mix. A frame
is left out where the surface hides the point from it (trees, buildings). No seam levelling, no colour change, raw DN.

mask.tif: 0 nothing, 1 measured surface under the pixel, 2 surface filled or extended (up to --edge metres from real surface).
Work goes tile by tile in threads; frames are read when a tile needs them and dropped again, so memory doesn't grow with the flight.
"""
import argparse, time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, Future
from threading import Lock
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window
from lib import *
T = 1024                      # RGB tile; MS tiles are half that, over the same ground
CUT = .01                     # a frame is skipped where its weight is below this share of the best frame's

class Cache:
    """Decoded frames, least recently used dropped first."""
    def __init__(s, gb): s.max, s.used, s.d, s.l, s.reads = gb*1e9, 0, OrderedDict(), Lock(), 0
    def get(s, path):
        with s.l:
            f = s.d.get(path)
            if f: s.d.move_to_end(path); mine = False
            else: f = s.d[path] = Future(); mine = True; s.reads += 1
        if mine:
            try:
                a = gray(DATA/path); assert a is not None, f"cannot read {path}"; a = cv2.cvtColor(a, cv2.COLOR_BGR2RGB) if path.endswith("JPG") else a
            except BaseException as x: f.set_exception(x); raise                 # or threads waiting for this frame hang for ever
            f.set_result(a)
            with s.l:
                s.used += a.nbytes
                for k in list(s.d):
                    if s.used <= s.max: break
                    if k != path and s.d[k].done(): s.used -= s.d.pop(k).result().nbytes
        return f.result()

def weight(u, v, cs, c, P):
    e = np.clip(np.minimum(np.minimum(u, c["w"]-1-u)/c["w"], np.minimum(v, c["h"]-1-v)/c["h"])/.04, 0, 1); return np.where((u > 2) & (v > 2) & (u < c["w"]-3) & (v < c["h"]-3), np.maximum(cs, .01)**P*e*e*(3-2*e)+1e-12, 0).astype(np.float32)

def sample(img, u, v, good, interp):
    h, w = img.shape[:2]; x0, x1 = max(int(u[good].min())-6, 0), min(int(u[good].max())+7, w); y0, y1 = max(int(v[good].min())-6, 0), min(int(v[good].max())+7, h)
    return cv2.remap(np.float32(img[y0:y1, x0:x1]), u-x0, v-y0, interp, borderMode=cv2.BORDER_REPLICATE)

def hidden(e, n, z, C, tol=.25):
    """Share (0 to 1, on the coarse grid e, n) by which the surface hides each point from a camera at C (map coordinates above
    S.base): walk from the point towards the camera and look for surface above the ray."""
    E, N = np.meshgrid(e, n); up = C[2]-z; dx, dy = (C[0]-E)/up, (C[1]-N)/up; slope = float(np.hypot(dx, dy).max()); rise = TOP-float(z.min()); out = np.zeros(z.shape, np.float32)
    if slope*rise < .1: return None
    hw = slope*rise+1; i0, i1 = max(int((S.y0-n.max()-hw)/S.res), 0), int((S.y0-n.min()+hw)/S.res)+2; j0, j1 = max(int((e.min()-hw-S.x0)/S.res), 0), int((e.max()+hw-S.x0)/S.res)+2
    if i1 <= i0 or j1 <= j0: return None
    a = S.z[i0:i1, j0:j1]
    if a.size == 0 or (rise := float(a.max()-z.min())) < .5: return None
    k = max(1, int(.1/S.res)); a = cv2.dilate(a, np.ones((k, k), np.uint8))[::k, ::k] if k > 1 else a
    for t in np.arange(tol, rise, max(.1/max(slope, 1e-3), rise/150)):
        s = cv2.remap(a, np.float32(((E+dx*t-S.x0)/S.res-.5-j0)/k), np.float32(((S.y0-N-dy*t)/S.res-.5-i0)/k), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); out = np.maximum(out, np.clip((s-z-t-tol)/.25, 0, 1))
    return cv2.GaussianBlur(out, (0, 0), 1) if out.any() else None

def tile(rc):
    r, c = rc; side = T*G; e0, n0 = X0+c*side, Y0-r*side; ax = lambda m: (np.arange(m)+.5)*side/m; q = 128
    e, n = e0+ax(q), n0-ax(q); z, d = S.grid(e, n)                                             # coarse: which frames matter here
    if (d > EDGE).all(): return rc, None
    A, o, b = FR.fit(e0+side/2, n0-side/2, S.base, side); enu = lambda e, n, z: [np.float32(A[i, 0]*(e-o[0]) + A[i, 1]*(n[:, None]-o[1]) + A[i, 2]*z + b[i]) for i in range(3)]
    P = enu(e, n, z); near = [k for k in shots if np.hypot(*(shots[k][1][:2]-[P[0][q//2, q//2], P[1][q//2, q//2]])) < REACH]; Ai = np.linalg.inv(A); w = {}
    for k in near:
        wk = weight(*project(*P, *shots[k], cam), cam, PW)
        if not wk.any(): continue
        h = hidden(e, n, z, Ai @ (shots[k][1]-b)+[*o[:2], 0], TOL) if VIS else None; w[k] = (wk*(1-h)+1e-9*(wk > 0) if h is not None else wk, h)
    if not w: return rc, None
    # MS frames see less than RGB frames, so which ones matter is worked out for each (on Green for the four bands)
    wm = {k: np.minimum(weight(*project(*P, *PM[k]["G"], RIG["cams"]["G"], PV[k]), RIG["cams"]["G"], PW), v[0]+1e-9) for k, v in w.items() if k in PM}; out = []
    for ms, W0 in ((False, {k: v[0] for k, v in w.items()}), (True, wm)):
        m = T//2 if ms else T; e, n = e0+ax(m), n0-ax(m); z, d = S.grid(e, n); P = enu(e, n, z); ch = 4 if ms else 3; num, den = np.zeros((m, m, ch), np.float32), np.zeros((m, m), np.float32); cnt = np.zeros((m, m), np.uint8)
        best = np.max([*W0.values(), np.zeros((q, q), np.float32)], 0); lim = cv2.resize(best, (m, m))*CUT
        for k in [k for k, v in W0.items() if (cv2.dilate(v, np.ones((5, 5))) > CUT*best).any()]:
            if ms: g = [project(*P, *PM[k][b], RIG["cams"][b], PV[k]) for b in BANDS]; w_ = np.min([weight(*g[i], RIG["cams"][b], PW) for i, b in enumerate(BANDS)], 0)
            else: g = [project(*P, *shots[k], cam)]; w_ = weight(*g[0], cam, PW)
            if w[k][1] is not None: w_ = w_*(1-cv2.resize(w[k][1], (m, m)))+1e-9*(w_ > 0)
            cnt += w_ > 0; w_ = np.where(w_ > lim, w_, w_*1e-3); good = w_ > 0
            if not good.any(): continue
            f = CAP[k]; s = np.stack([sample(CACHE.get(f["ms"][b]), g[i][0], g[i][1], good, cv2.INTER_CUBIC) for i, b in enumerate(BANDS)], -1) if ms else sample(CACHE.get(f["rgb"]), g[0][0], g[0][1], good, cv2.INTER_LANCZOS4)
            num += w_[..., None]*s; den += w_
        ok = (den > 0) & (d <= EDGE); a = np.rint(num/np.maximum(den, 1e-30)[..., None]); a = np.where(ok[..., None], np.clip(a, 1, 65535) if ms else np.clip(a, 0, 255), 0).astype(np.uint16 if ms else np.uint8)
        out.append((np.moveaxis(a, 2, 0), np.where(ok, 1+(d > .4), 0).astype(np.uint8), cnt))
    return rc, out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--power", type=float, default=60); ap.add_argument("--sigma", type=float, default=.05); ap.add_argument("--edge", type=float, default=5); ap.add_argument("--tol", type=float, default=.25); ap.add_argument("--cache", type=float, default=3.5); ap.add_argument("--workers", type=int, default=10); ap.add_argument("--no-visibility", action="store_true"); ap.add_argument("--out", default="")
    a = ap.parse_args(); PW, EDGE, VIS, TOL = a.power, a.edge, not a.no_visibility, a.tol; t0 = time.time(); F = load("frames.json"); CAP = F["captures"]; FR = frame(); cam, shots = cameras(); S = Surface(a.sigma); RIG = load("rig.json"); PM = {k: {b: tuple(np.array(p[b][k]) for k in "RC") for b in BANDS} for k, p in RIG["poses"].items()}; PV = {k: p["G"]["v"] for k, p in RIG["poses"].items()}; CACHE = Cache(a.cache); G = F["gsd"]; TOP = float(S.z.max()); REACH = 1.1*F["height"]+T*G
    U = FR.to_utm(np.array([v[1] for v in shots.values()])); m = .8*F["height"]; sn = lambda v, up: (np.ceil if up else np.floor)(v/(2*G))*2*G; X0, Y0 = sn(U[:, 0].min()-m, 0), sn(U[:, 1].max()+m, 1); nc, nr = int(np.ceil((U[:, 0].max()+m-X0)/(T*G))), int(np.ceil((Y0-U[:, 1].min()+m)/(T*G)))
    prof = dict(driver="GTiff", crs=f"EPSG:{F['epsg']}", tiled=True, blockxsize=512, blockysize=512, compress="deflate", num_threads=4, BIGTIFF="IF_SAFER"); full = dict(width=nc*T, height=nr*T, transform=from_origin(X0, Y0, G, G))
    fr = rasterio.open(W/f"rgb{a.out}.tif", "w", count=4, dtype="uint8", photometric="RGB", alpha="YES", **full, **prof); fm = rasterio.open(W/f"ms{a.out}.tif", "w", width=nc*T//2, height=nr*T//2, count=4, dtype="uint16", nodata=0, transform=from_origin(X0, Y0, 2*G, 2*G), **prof)
    fk = rasterio.open(W/f"mask{a.out}.tif", "w", width=nc*T//2, height=nr*T//2, count=2, dtype="uint8", transform=from_origin(X0, Y0, 2*G, 2*G), **prof); fk.descriptions = ("0 none, 1 measured surface, 2 filled or extended surface", "nadir captures that see the point")
    order = [(r, c) if nc <= nr else (c, r) for r in range(max(nr, nc)) for c in (range(min(nr, nc)) if r % 2 else reversed(range(min(nr, nc))))]; area = np.zeros(4); views = []                 # snake along the short side: neighbours in time share frames
    with ThreadPoolExecutor(a.workers) as ex:
        for i in range(0, len(order), 4*a.workers):
            for (r, c), o in ex.map(tile, order[i:i+4*a.workers]):
                if o is None: continue
                (x, k, v), (y, l, _) = o; w = Window(c*T, r*T, T, T); w2 = Window(c*T//2, r*T//2, T//2, T//2); fr.write(x, [1, 2, 3], window=w); fr.write(np.uint8(k > 0)*255, 4, window=w); fm.write(y, window=w2); fk.write(l, 1, window=w2); fk.write(v[::2, ::2], 2, window=w2)
                area += np.array([(k > 0).sum(), (k == 2).sum(), 4*(l > 0).sum(), 0])*G*G; views.append(v[k > 0][::997])
    fr.close(); fm.descriptions = BANDS; fm.close(); fk.close()
    s = dict(gsd_rgb_m=G, gsd_ms_m=2*G, power=PW, surface_smoothing_m=a.sigma, edge_m=EDGE, visibility_test=VIS, captures=len(shots), size=[nc*T, nr*T], area_rgb_m2=round(area[0]), area_ms_m2=round(area[2]), area_on_filled_or_extended_surface_m2=round(area[1]), views_median=float(np.median(np.concatenate(views))), frame_reads=CACHE.reads, seconds=round(time.time()-t0, 1)); print(s); dump(s, f"ortho{a.out}.json")
