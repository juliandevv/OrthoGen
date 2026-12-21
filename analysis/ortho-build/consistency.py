"""Do different nadir frames put the same ground in the same place on our map?   consistency.py
At places on an 8 m grid the most vertical frame is matched to up to four others, each mapped on our surface with our poses.
A wrong surface or pose shows as a shift between frames seen from different sides. Also reports ODX's DSM minus ours there."""
import json
from multiprocessing import Pool
from geo import *
N = 512
def job(i):
    e, n = PT[i]; g = (np.arange(N)-N/2+.5)*GSD; E, Nn = np.meshgrid(e+g, n-g); z = S.at(E.ravel(), Nn.ravel())+S.base; Q = np.float32((np.c_[E.ravel(), Nn.ravel(), z]-o) @ A.T).reshape(N, N, 3); P = Q[N//2, N//2]; T = []
    for k in sorted(shots, key=lambda q: np.hypot(*(shots[q][1]-P)[:2])):
        u, v, c = project(Q[..., 0], Q[..., 1], Q[..., 2], *shots[k], cam)
        if u.min() < 1 or v.min() < 1 or u.max() > RW-2 or v.max() > RH-2: continue
        f = cv2.remap(cv2.imread("/data/"+k)[..., 1].astype(np.float32), u, v, cv2.INTER_LINEAR); f = cv2.GaussianBlur(f, (0, 0), 1.5)-cv2.GaussianBlur(f, (0, 0), 24); d = shots[k][1]-P; T.append((f, d[:2]/d[2]))
        if len(T) == 5: break
    r = []
    for f, a in T[1:]:
        c = cv2.matchTemplate(f, T[0][0][64:-64, 64:-64], cv2.TM_CCOEFF_NORMED); _, p, _, (x, y) = cv2.minMaxLoc(c)
        if p > .3: b = a-T[0][1]; s = np.array([x-64, -(y-64)])*1.3; r.append([*s, p, float(np.linalg.norm(b)), float(-s @ b/(b @ b))])        # last: height error that would explain it, cm
    return [e, n, r]
if __name__ == "__main__":
    cam, shots = load_cameras(); A, o = utm2enu(); S = Surface(.05); B = rasterio.open("/w/p60/rgb.tif"); b = B.bounds; c = np.array([(b.left+b.right)/2, (b.top+b.bottom)/2]); al = B.read(4, out_shape=(B.height//16, B.width//16)); B.close()
    PT = [(x, y) for x in np.arange(c[0]-76, c[0]+77, 8) for y in np.arange(c[1]-76, c[1]+77, 8) if al[tuple(np.array([(b.top-y)/GSD, (x-b.left)/GSD]).astype(int)//16)] > 0]
    with Pool(10) as p: R = p.map(job, range(len(PT)), chunksize=4)
    del S.z; own = Surface(.3); X = Surface(.3, "/runs/combined_prewarp_60_odx388/odm_dem/dsm.tif"); out = []
    for e, n, r in R:
        dz = float((X.base+X.at(np.array([e]), np.array([n]))-own.base-own.at(np.array([e]), np.array([n])))[0]*100)
        out.append(dict(e=round(e-c[0], 1), n=round(n-c[1], 1), pairs=len(r), shift_cm=round(float(np.median([np.hypot(*q[:2]) for q in r])), 2) if r else None, height_error_cm=round(float(np.median([q[4] for q in r])), 1) if r else None, odx_dsm_minus_ours_cm=round(dz, 1)))
    f = lambda l, k: np.percentile([q[k] for q in l if q[k] is not None], (5, 50, 95)).round(2).tolist() if any(q[k] is not None for q in l) else None
    for t, l in (("all", out), ("west, E < 0", [q for q in out if q["e"] < 0]), ("east, E > 15", [q for q in out if q["e"] > 15 and abs(q["n"]) < 55])): print(t, len(l), "places, matched", sum(q["pairs"] > 0 for q in l), "| shift between frames cm 5/50/95%", f(l, "shift_cm"), "| height error", f(l, "height_error_cm"), "| ODX DSM - ours", f(l, "odx_dsm_minus_ours_cm"))
    json.dump(out, open("/w/consistency.json", "w"))
