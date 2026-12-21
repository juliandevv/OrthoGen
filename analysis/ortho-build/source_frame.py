"""Which raw frame did ODX paint each place from?   source_frame.py <odx run>
Every frame that sees a place, oblique ones included, is mapped onto our surface and matched to ODX's pixels (6.7 m tiles, up
to 60 cm of shift). The best match names the source. --own maps them with ODX's own cameras and surface instead. Writes /w/source_<run>.json and .png (red = oblique)."""
import sys, json
from multiprocessing import Pool
import numpy as np, cv2, rasterio
import geo
from geo import *
run = sys.argv[1]; OWN = "--own" in sys.argv; FX = f"/runs/{run}/odm_orthophoto/odm_orthophoto.tif"; N, D = 512, 48
def op(): global X; X = rasterio.open(FX)
def half(q):
    """half scale, patterns of roughly 15 to 60 cm: at 45 degrees a few cm of surface error scrambles anything finer"""
    q = cv2.resize(q, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA); return cv2.GaussianBlur(q, (0, 0), 2.5)-cv2.GaussianBlur(q, (0, 0), 12)
def job(n):
    """one frame against every place it sees"""
    im = cv2.imread("/data/"+n)[..., 1]; out = []; g = (np.arange(N)-N/2+.5)*GSD; R, C = SH[n]
    for i, (e, nn) in enumerate(PT):
        E, Nn = np.meshgrid(e+g, nn-g); z = S.at(E.ravel(), Nn.ravel())+S.base; Q = np.float32((np.c_[E.ravel(), Nn.ravel(), z]-o) @ A.T).reshape(N, N, 3)
        u, v, c = project(Q[..., 0], Q[..., 1], Q[..., 2], R, C, cam)
        if u.min() < 1 or v.min() < 1 or u.max() > RW-2 or v.max() > RH-2: continue
        x0, y0 = int(u.min())-1, int(v.min())-1; f = cv2.remap(im[y0:int(v.max())+3, x0:int(u.max())+3].astype(np.float32), u-x0, v-y0, cv2.INTER_LINEAR)
        r, k = X.index(e, nn); b = X.read(6, window=rasterio.windows.Window(k-N//2, r-N//2, N, N), boundless=True, fill_value=0).astype(np.float32)
        if (b == 0).mean() > .02: continue
        m = D//2; t = half(f)[m:-m, m:-m]; s = cv2.matchTemplate(half(b), t, cv2.TM_CCOEFF_NORMED); _, p, _, (x, y) = cv2.minMaxLoc(s)
        out.append((i, float(p), (x-m)*2.6, (y-m)*2.6, float(np.degrees(np.arccos(c[N//2, N//2])))))
    return n, out
if __name__ == "__main__":
    cam, _ = load_cameras(); m = read_colmap(SOLVE); caps = captures(); SH = {n: (r, -r.T @ t) for n, (r, t) in m["shots"].items()}; A, o = utm2enu(); S = Surface(.05)
    if OWN:                                       # ODX's own cameras and surface instead of ours, both in its map frame
        from common import read_odx, _offset
        r = f"/runs/{run}"; m = read_odx("utm", r); q = m["cam"]; cam = dict(fx=q["f"], fy=q["fy"], cx=q["cx"]-.5, cy=q["cy"]-.5, d=tuple(q[k] for k in ("k1", "k2", "p1", "p2", "k3")), w=RW, h=RH)
        SH = {n: (a, -a.T @ t) for n, (a, t) in m["shots"].items()}; A, o = np.eye(3), _offset(r); S = Surface(.10, r+"/odm_dem/dsm.tif"); run += "_own"
    B = rasterio.open("/w/p60/rgb.tif"); b = B.bounds; c = np.array([(b.left+b.right)/2, (b.top+b.bottom)/2]); al = B.read(4, out_shape=(B.height//16, B.width//16))
    PT = [(x, y) for x in np.arange(c[0]-76, c[0]+77, 8) for y in np.arange(c[1]-76, c[1]+77, 8) if al[tuple(np.array(B.index(x, y))//16)] > 0]
    with Pool(10, op) as p: L = p.map(job, list(SH), chunksize=1)
    best = {}
    for n, l in L:
        for i, s, dx, dy, a in l: best.setdefault(i, []).append((s, n, dx, dy, a))
    rows = []
    for i, l in best.items():
        l.sort(reverse=True); s, n, dx, dy, a = l[0]; non = [q for q in l if not caps[q[1]]["oblique"]]; obl = [q for q in l if caps[q[1]]["oblique"]]; rows.append(dict(e=round(PT[i][0]-c[0], 1), n=round(PT[i][1]-c[1], 1), frame=n, oblique=bool(caps[n]["oblique"]), score=round(s, 3), best_oblique=round(obl[0][0], 3) if obl else None, best_nadir=round(non[0][0], 3) if non else None, shift_cm=[round(dx, 1), round(dy, 1)], off_vertical=round(a, 1)))
    ob = [r for r in rows if r["oblique"] and r["score"] > .4]; na = [r for r in rows if not r["oblique"] and r["score"] > .4]
    q = lambda l, f: np.percentile([f(r) for r in l], (50, 95)).round(2).tolist() if l else None; sh = lambda r: float(np.hypot(*r["shift_cm"]))
    res = dict(places=len(rows), oblique=len(ob), nadir=len(na), unclear=len(rows)-len(ob)-len(na), oblique_shift_cm=q(ob, sh), nadir_shift_cm=q(na, sh), oblique_angle=q(ob, lambda r: r["off_vertical"]), nadir_angle=q(na, lambda r: r["off_vertical"]), oblique_score=q(ob, lambda r: r["score"]), best_nadir_score_there=q([r for r in ob if r["best_nadir"]], lambda r: r["best_nadir"]))
    w = [r for r in rows if r["score"] <= .4]; res["unclear_best_scores"] = q(w, lambda r: r["score"]); res["unclear_seen_by_oblique"] = sum(r["best_oblique"] is not None for r in w)
    print(json.dumps(res)); print(*[r for r in rows if r["oblique"]][:4], *w[::12][:6], sep="\n"); json.dump(dict(summary=res, rows=rows), open(f"/w/source_{run}.json", "w"))
    im = np.full((400, 400, 3), 30, np.uint8)
    for r in rows: x, y = int(200+r["e"]*2.5), int(200-r["n"]*2.5); cv2.rectangle(im, (x-9, y-9), (x+9, y+9), (90, 90, 90) if r["score"] <= .4 else (40, 40, 220) if r["oblique"] else (80, 180, 60), -1)
    cv2.imwrite(f"/w/source_{run}.png", cv2.resize(im, None, fx=2, fy=2, interpolation=0))
