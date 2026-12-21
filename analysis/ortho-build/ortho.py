"""Raw frames -> our orthophoto (roadmap 3.1 to 3.3).    ortho.py <out name> [--power P] [--sigma M] [--rgb-only] [--one FRAME]

Each output pixel is a ground point: its height comes from the surface, the point is projected into every nadir frame that
sees it, and the raw frame is read there once (Lanczos for RGB, cubic for MS). The frames are averaged with weight
cos(angle from vertical)^P, tapered to nothing towards the frame edge. No seam levelling, no colour change, raw DN.
RGB at 1.3 cm, MS at 2.6 cm on a grid that nests with it. Oblique frames are never read (geo.load_cameras drops them).

Writes /w/<out>/rgb.tif (R, G, B, alpha), ms.tif (R, G, RE, NIR; 0 = no data) and meta.json.
"""
import argparse, json, os, time
from multiprocessing import Pool
from rasterio.transform import from_origin
from rasterio.windows import Window
from geo import *
T = 1024                                                                    # RGB tile, px; MS tiles are half that
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--power", type=float, default=60); ap.add_argument("--sigma", type=float, default=.05)
ap.add_argument("--rgb-only", action="store_true"); ap.add_argument("--one"); ap.add_argument("--rig", default="rig.json"); ap.add_argument("--workers", type=int, default=10)
BG = ("RGB", "R", "G", "RE", "NIR")

def read(p):
    if p.endswith("JPG"): return cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)
    return cv2.imread(p, -1)

def sample(img, u, v, interp):
    h, w = img.shape[:2]; good = (u > 2) & (v > 2) & (u < w-3) & (v < h-3)
    if not good.any(): return None, None
    x0, x1 = max(int(u[good].min())-6, 0), min(int(u[good].max())+7, w); y0, y1 = max(int(v[good].min())-6, 0), min(int(v[good].max())+7, h)
    return cv2.remap(img[y0:y1, x0:x1].astype(np.float32), u-x0, v-y0, interp, borderMode=cv2.BORDER_REPLICATE), good

def tile(job):
    r, c, band = job; f = 1 if band == "RGB" else 2; n = T//f; g = GSD*f; cv2.setNumThreads(1)
    e = X0 + (c*T)*GSD + (np.arange(n)+.5)*g; nn = Y0 - (r*T)*GSD - (np.arange(n)+.5)*g
    mx, my = np.meshgrid(np.float32((e-S.x0)/S.res-.5), np.float32((S.y0-nn)/S.res-.5))
    z = cv2.remap(S.z, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    sup = cv2.remap(np.uint8(S.support), mx, my, cv2.INTER_NEAREST, borderValue=0) > 0
    ch = 3 if band == "RGB" else 1; num = np.zeros((n, n, ch), np.float32); den = np.zeros((n, n), np.float32); cnt = np.zeros((n, n), np.uint8)
    if sup.any():
        E, N = np.meshgrid(e-o[0], nn-o[1]); U = np.float64(z) + (S.base-o[2])
        X, Y, Z = (np.float32(A[i, 0]*E + A[i, 1]*N + A[i, 2]*U) for i in range(3))
        cx, cy = X[n//2, n//2], Y[n//2, n//2]
        for name, (R, C, cam, img) in FR[band].items():
            if np.hypot(C[0]-cx, C[1]-cy) > 60: continue
            u, v, cs = project(X, Y, Z, R, C, cam); s, good = sample(img, u, v, cv2.INTER_LANCZOS4 if ch == 3 else cv2.INTER_CUBIC)
            if s is None: continue
            ed = np.minimum(np.minimum(u, cam["w"]-1-u)/cam["w"], np.minimum(v, cam["h"]-1-v)/cam["h"])/.04; ed = np.clip(ed, 0, 1)
            w = np.where(good, cs**P*ed*ed*(3-2*ed) + 1e-12, 0).astype(np.float32); num += w[..., None]*(s if s.ndim == 3 else s[..., None]); den += w; cnt += good
    ok = sup & (den > 0); a = np.where(ok[..., None], num/np.maximum(den, 1e-20)[..., None], 0)
    a = np.clip(np.rint(a), 0, 255).astype(np.uint8) if ch == 3 else np.where(ok[..., None], np.clip(np.rint(a), 1, 65535), 0).astype(np.uint16)
    return job, a, ok, cnt

if __name__ == "__main__":
    q = ap.parse_args(); P = q.power; t0 = time.time(); out = f"/w/{q.out}"; os.makedirs(out, exist_ok=True)
    cam, shots = load_cameras(); A, o = utm2enu(); S = Surface(q.sigma); Ai = np.linalg.inv(A)
    ALL = np.array([s[1] for s in shots.values()])                          # the grid is the same whatever is mapped
    if q.one == "centre": q.one = list(shots)[int(np.argmin(np.linalg.norm(ALL-ALL.mean(0), axis=1)))]
    if q.one: shots = {q.one: shots[q.one]}
    bands = BG[:1] if q.rgb_only else BG; rig = None if q.rgb_only else json.load(open("/w/"+q.rig))
    jobs = [(b, n) for b in bands for n in shots]
    with Pool(12) as p: ims = p.map(read, ["/data/"+n[:-6]+SUF[b] for b, n in jobs], chunksize=4)
    FR = {b: {} for b in bands}
    for (b, n), im in zip(jobs, ims):
        if b == "RGB": FR[b][n] = (*shots[n], cam, im)
        else: k = rig["poses"][n[:-6]+SUF[b]]; FR[b][n] = (np.array(k["R"]), np.array(k["C"]), rig["cams"][b], im)
    del ims; t1 = time.time()
    C = ALL @ Ai.T + o; m = 40        # frames reach about 34 m from the camera
    sn = lambda v, up: (np.ceil if up else np.floor)(v/(2*GSD))*2*GSD
    X0, Y0 = sn(C[:, 0].min()-m, 0), sn(C[:, 1].max()+m, 1); nc, nr = int(np.ceil((C[:, 0].max()+m-X0)/(T*GSD))), int(np.ceil((Y0-C[:, 1].min()+m)/(T*GSD)))
    W, H = nc*T, nr*T
    prof = dict(driver="GTiff", crs="EPSG:32617", tiled=True, blockxsize=512, blockysize=512, compress="deflate", num_threads=8, BIGTIFF="IF_SAFER")
    fr = rasterio.open(out+"/rgb.tif", "w", width=W, height=H, count=4, dtype="uint8", transform=from_origin(X0, Y0, GSD, GSD), photometric="RGB", alpha="YES", **prof)
    fm = None if q.rgb_only else rasterio.open(out+"/ms.tif", "w", width=W//2, height=H//2, count=4, dtype="uint16", nodata=0, transform=from_origin(X0, Y0, 2*GSD, 2*GSD), **prof)
    seen = np.zeros((nr, nc)); area = 0; views = []
    with Pool(q.workers) as p:
        for (r, c, b), a, ok, cnt in p.imap_unordered(tile, [(r, c, b) for b in bands for r in range(nr) for c in range(nc)]):
            if b == "RGB":
                w = Window(c*T, r*T, T, T); fr.write(np.moveaxis(a, 2, 0), [1, 2, 3], window=w); fr.write(np.uint8(ok)*255, 4, window=w); area += ok.sum()*GSD**2; views.append(cnt[ok][::997])
            else: fm.write(a[..., 0], BG.index(b), window=Window(c*T//2, r*T//2, T//2, T//2))
    fr.close()
    if fm: fm.descriptions = BG[1:]; fm.close()
    meta = dict(power=P, sigma=q.sigma, frames=len(shots), only=q.one, bands=bands, size=[W, H], area_m2=round(float(area), 1), views_median=float(np.median(np.concatenate(views))), load_s=round(t1-t0, 1), total_s=round(time.time()-t0, 1))
    json.dump(meta, open(out+"/meta.json", "w"), indent=1); print(meta)
