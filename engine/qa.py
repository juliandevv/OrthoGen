"""Checks on the finished maps -> qa.json, run.json, preview.jpg, preview_cir.jpg.   qa.py
 frames_agree   at up to 300 places the most vertical frame is matched with up to four others, all mapped on our surface with our
                cameras. A wrong surface or pose shows as a shift between frames that look from different sides.
 bands_on_rgb   each band of ms.tif against rgb.tif in 256 px tiles: normalised cross-correlation of gradient images (the matcher
                of tools/measure_align.py). Tiles without a clear match are counted, not hidden.
"""
from multiprocessing import Pool
import rasterio
from rasterio.windows import Window
from rasterio.enums import Resampling
from lib import *
F = load("frames.json"); G = F["gsd"]; cam, shots = cameras(); FR = frame(); CAP = F["captures"]; cm = G*100

def peak(c):
    """Best place in a correlation map, to a fraction of a pixel. -> x, y, score"""
    _, p, _, (x, y) = cv2.minMaxLoc(c); f = lambda l, r: (r-l)/2/(2*p-l-r+1e-9)
    if 0 < x < c.shape[1]-1 and 0 < y < c.shape[0]-1: return x+f(c[y, x-1], c[y, x+1]), y+f(c[y-1, x], c[y+1, x]), p
    return x, y, p

def agree(p, N=512):
    ax = (np.arange(N)-N/2+.5)*G; z, _ = S.grid(p[0]+ax, p[1]-ax); A, o, b = FR.fit(*p, S.base, 10.); P = [np.float32(A[i, 0]*ax + A[i, 1]*-ax[:, None] + A[i, 2]*z + b[i]) for i in range(3)]; c = np.array([a[N//2, N//2] for a in P]); T = []
    for k in sorted(shots, key=lambda k: np.hypot(*(shots[k][1]-c)[:2]))[:12]:
        u, v, _ = project(*P, *shots[k], cam)
        if u.min() < 1 or v.min() < 1 or u.max() > RW-2 or v.max() > RH-2: continue
        f = cv2.remap(np.float32(cv2.imread(str(DATA/CAP[k]["rgb"]))[..., 1]), u, v, cv2.INTER_LINEAR); f = cv2.GaussianBlur(f, (0, 0), 1.5)-cv2.GaussianBlur(f, (0, 0), 24); d = shots[k][1]-c; T.append((f, d[:2]/d[2]))
        if len(T) == 5: break
    r = []
    for f, a in T[1:]:
        c = cv2.matchTemplate(f, T[0][0][64:-64, 64:-64], cv2.TM_CCOEFF_NORMED); x, y, q = peak(c)
        if q > .3: b = a-T[0][1]; s = np.array([x-64, 64-y])*cm; r.append([np.hypot(*s), -s @ b/(b @ b)])                # shift, and the height error that would explain it
    return [*p, float(np.ptp(z)), len(T), len(r), *(np.median(r, 0) if r else (np.nan, np.nan))]

def edges(a): a = cv2.GaussianBlur(np.float32(a), (0, 0), 1.5); return cv2.magnitude(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))
def tile(xy, N=256, D=64):
    x, y = xy; w = N+2*D; r, m = rasterio.open(W/"rgb.tif", OVERVIEW_LEVEL="NONE"), rasterio.open(W/"ms.tif", OVERVIEW_LEVEL="NONE"); g = r.read([1, 2, 3, 4], window=Window(x-D, y-D, w, w), boundless=True, fill_value=0)
    a = m.read(window=Window((x-D)//2-8, (y-D)//2-8, w//2+16, w//2+16), boundless=True, fill_value=0)
    if (g[3] == 0).any() or (a == 0).any(): return None
    e = np.stack([edges(g[0]), edges(g[1])]); out = []
    for b, B in enumerate(BANDS):
        c = cv2.matchTemplate(edges(cv2.resize(np.float32(a[b]), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)[16:-16, 16:-16]), e[0 if B in ("R", "RE") else 1][D:-D, D:-D], cv2.TM_CCOEFF_NORMED); x_, y_, p = peak(c); i, j = round(x_), round(y_); inside = 0 < i < 2*D and 0 < j < 2*D; cv2.circle(c, (i, j), 12, -1, -1); out.append([(x_-D)*cm, (D-y_)*cm, inside and p > .2 and p > 1.5*c.max()])
    x0, y0 = r.transform*(x, y); z, d = S.grid(x0+np.arange(0, N, 8)*G, y0-np.arange(0, N, 8)*G); return out, float(np.ptp(z)), float(d.max())

def preview():
    for n, f, bd in (("preview.jpg", "rgb.tif", [1, 2, 3]), ("preview_cir.jpg", "ms.tif", [4, 1, 2])):
        with rasterio.open(W/f) as d: s = max(d.width, d.height)/2000; a = d.read(bd, out_shape=(3, int(d.height/s), int(d.width/s)), resampling=Resampling.average).astype(np.float32)
        v = a[:, (a > 0).all(0)]; lo, hi = np.percentile(v, (1, 99), 1); cv2.imwrite(str(W/n), np.uint8(np.clip((a-lo[:, None, None])/(hi-lo+1e-6)[:, None, None], 0, 1)*255*(a > 0).all(0)).transpose(1, 2, 0)[..., ::-1], [1, 90])

if __name__ == "__main__":
    S = Surface(.05); rng = np.random.default_rng(0)
    with rasterio.open(W/"mask.tif") as d: k = 64; m = d.read(1, out_shape=(d.height//k, d.width//k)); T = d.transform
    under = np.zeros(m.shape, np.uint8); [cv2.circle(under, (int((u[0]-T.c)/T.a/k), int((T.f-u[1])/T.a/k)), int(.3*F["height"]/T.a/k), 1, -1) for u in FR.to_utm(np.array([v[1] for v in shots.values()]))]; cover = float((m[under > 0] > 0).mean())      # each frame sees this circle well
    ij = np.argwhere(m == 1); ij = ij[rng.permutation(len(ij))[:300]]; PT = [(T.c+(j+.5)*k*T.a, T.f+(i+.5)*k*T.e) for i, j in ij]
    with rasterio.open(W/"rgb.tif") as d: XY = [(x, y) for y in range(0, d.height-256, 300) for x in range(0, d.width-256, 300)]; al = cv2.resize(d.read(4, out_shape=(d.height//32, d.width//32)), (d.width//8, d.height//8), interpolation=cv2.INTER_NEAREST)
    XY = [p for p in XY if al[(p[1]+128)//8, (p[0]+128)//8]]; XY = [XY[i] for i in rng.permutation(len(XY))[:2500]]
    with Pool(12) as p: A = np.array(p.map(agree, PT, chunksize=4)); B = [b for b in p.map(tile, XY, chunksize=16) if b]
    ok = A[:, 4] > 0; q = dict(ms_cover_under_cameras=round(cover, 4)); rough = A[:, 2] > 1.
    q["frames_agree"] = dict(places=len(A), matched=int(ok.sum()), shift_cm=st(A[ok, 5]), height_error_cm_5_50_95=np.percentile(A[ok, 6], (5, 50, 95)).round(1), flat_ground_shift_cm=st(A[ok & ~rough, 5]), relief_over_1m_shift_cm=st(A[ok & rough, 5]), relief_places=int(rough.sum()), relief_matched=int((ok & rough).sum()))
    V, rel, far = np.array([b[0] for b in B], float), np.array([b[1] for b in B]), np.array([b[2] for b in B]); flat = (rel < 1) & (far < .4); kinds = dict(all=flat | True, flat_ground=flat, relief_or_filled_surface=~flat)
    def bands(k): return {b: dict(unmeasured=int((V[k, i, 2] == 0).sum()), shift_cm=st(np.hypot(*(v := V[k & (V[:, i, 2] > 0), i, :2]).T)), mean_east_north_cm=np.median(v, 0).round(2) if len(v) else None) for i, b in enumerate(BANDS)}
    q["bands_on_rgb"] = {n: dict(tiles=int(k.sum()), **bands(k)) for n, k in kinds.items()}
    s, o, r = load("solve.json")["stats"], load("ortho.json"), load("rig.json"); preview(); f = q["frames_agree"]; ms_cm = 100*F["height"]/F["cams"]["G"]["fx"]
    checks = dict(all_nadir_solved=not s["nadir_lost"], focal_within_5px_of_usual=abs(s["focal_minus_usual_px"]) <= 5, cameras_on_rtk=max(np.abs(s["camera_minus_rtk_cm"]["mean"])) < 2 and max(s["camera_minus_rtk_cm"]["std"]) < 3, frames_agree_within_2_px=f["shift_cm"].get("median", 99) < 2*cm,
        surface_matches_cameras=abs(f["height_error_cm_5_50_95"][1]) < 3, bands_within_1_ms_px_p95_on_flat_ground=all(v["shift_cm"].get("p95", 99) < ms_cm for v in (q["bands_on_rgb"]["flat_ground"][b] for b in BANDS)), every_capture_has_own_ms_pose=not r["weak"],
        focal_solved_on_this_flight=not s["focal_held"], enough_places_measured=f["matched"] >= .5*f["places"] and all(v["unmeasured"] <= .4*q["bands_on_rgb"]["flat_ground"]["tiles"] for v in (q["bands_on_rgb"]["flat_ground"][b] for b in BANDS)), ms_map_covers_98_pct_under_cameras=q["ms_cover_under_cameras"] >= .98)
    q["checks"] = {k: bool(v) for k, v in checks.items()}; dump(q, "qa.json"); t = [json.loads(p.read_text()) for p in sorted((W/"logs").glob("*.json"), key=lambda p: p.stat().st_mtime)]
    dump(dict(flight=dict(captures=len(CAP), oblique=sum(c["oblique"] for c in CAP.values()), without_fixed_rtk=sum(not c["fixed"] for c in CAP.values()), height_m=F["height"], epsg=F["epsg"]), solve=s, surface=load("dsm.json"), ms_poses=dict(held_out_cm=r["held_out_cm"], lens_terms_refitted=r["lens_terms"], captures_on_mean_rotation=r["weak"]), ortho=o, **q,
        stages=t, wall_min=round(sum(v["wall_s"] for v in t)/60, 1), peak_ram_mib=max(v["peak_ram_mib"] for v in t)), "run.json"); print(json.dumps(q, indent=1, default=lambda a: np.asarray(a).tolist()))
