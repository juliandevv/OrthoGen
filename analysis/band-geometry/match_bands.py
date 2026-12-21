"""Match every MS band to RGB and to Green, per capture, and save the matches as RAW pixel pairs.

    match_bands.py <images dir> <out.npz> [--step N] [--workers N]

Pairs: G-RGB, R-RGB, RE-RGB, NIR-RGB (direct) and R-G, RE-G, NIR-G (between MS bands). Saving raw pixels keeps
the lens model out of the data: band_rig.py can undistort them with any intrinsics. Pixels are OpenCV's
(centre of the first pixel at 0, 0). Runs in the ODX container on office; see run_office.sh.
"""
import re, sys, time, math, argparse
from pathlib import Path
from multiprocessing import Pool
import numpy as np, cv2

SUF = dict(G="_MS_G.TIF", R="_MS_R.TIF", RE="_MS_RE.TIF", NIR="_MS_NIR.TIF")
MW, MH, RW, RH = 2592, 1944, 5280, 3956
# Green -> RGB in DJI-undistorted pixels, from fixed_offset.py. Only brings RGB onto the MS grid before matching.
H_G = np.array([[1.702169, .022267579, 456.29965], [-.022688543, 1.7061357, 366.13255], [-2.6116955e-6, 1.4537611e-6, 1]])
KEEP = ("GimbalPitchDegree", "RelativeAltitude", "FlightXSpeed", "FlightYSpeed", "GimbalYawDegree", "UTCAtExposure")

def xmp(p):
    b = open(p, "rb").read(); i = b.find(b"<x:xmpmeta")
    return dict(re.findall(r'drone-dji:(\w+)="([^"]*)"', b[i:b.find(b"</x:xmpmeta>", i)].decode("utf8", "replace")))

def intr(x, w, h):
    v = [float(a) for a in x["DewarpData"].split(";")[1].split(",")]
    return np.array([[v[0], 0, w/2+v[2]], [0, v[1], h/2+v[3]], [0, 0, 1]]), np.array(v[4:9])

def distort(p, K, d):
    r = np.c_[(p - [K[0, 2], K[1, 2]]) / [K[0, 0], K[1, 1]], np.ones(len(p))]
    return cv2.projectPoints(r, np.zeros(3), np.zeros(3), K, d)[0][:, 0]

def grid_map(f, st=16):
    """Dense remap from a smooth point function, computed every st pixels on the MS grid."""
    gx, gy = np.meshgrid(np.arange(0, MW+st, st, float), np.arange(0, MH+st, st, float))
    q = f(np.c_[gx.ravel(), gy.ravel()]).reshape(gx.shape + (2,)).astype(np.float32)
    mx, my = np.meshgrid(np.arange(MW, dtype=np.float32)/st, np.arange(MH, dtype=np.float32)/st)
    return cv2.remap(q, mx, my, cv2.INTER_LINEAR)

def n8(a):
    a = a.astype(np.float32); lo, hi = np.percentile(a[::8, ::8], (1, 99))
    return cv2.createCLAHE(3.0, (8, 8)).apply(np.clip((a-lo)/(hi-lo+1e-6)*255, 0, 255).astype(np.uint8))

def sec(x):
    h, m, s = x["UTCAtExposure"].split("T")[1].split(":"); return int(h)*3600 + int(m)*60 + float(s)

def one(a):
    d, stem = a; cv2.setNumThreads(1); d = Path(d); out = dict(stem=stem)
    try:
        rp = next(p for p in (d/f"{stem}_D.JPG", d/"jpg_files"/f"{stem}_D.JPG") if p.exists())
        xr = xmp(rp); Kr, dr = intr(xr, RW, RH); out.update({k: xr.get(k) for k in KEEP})
        rgb = cv2.GaussianBlur(cv2.imread(str(rp)), (0, 0), .8)
        m = grid_map(lambda p: distort(cv2.perspectiveTransform(p.reshape(-1, 1, 2), H_G)[:, 0], Kr, dr))
        warp = cv2.remap(rgb, m, None, cv2.INTER_LINEAR); del rgb
        ref = dict(G=warp[:, :, 1], R=warp[:, :, 2], RE=cv2.cvtColor(warp, cv2.COLOR_BGR2GRAY)); ref["NIR"] = ref["RE"]
        sift = cv2.SIFT_create(4000); F, cam = {}, {}
        for b, s in SUF.items():
            p = next(q for q in (d/(stem+s), d/"tif_files"/(stem+s)) if q.exists())
            x = xmp(p); cam[b] = intr(x, MW, MH); out["dt_"+b] = sec(x) - sec(xr)
            u = cv2.remap(cv2.imread(str(p), -1), grid_map(lambda q: distort(q, *cam[b])), None, cv2.INTER_LINEAR)
            F[b] = sift.detectAndCompute(n8(u), None)
        T = {}
        for b in SUF:
            k = "RE" if b == "NIR" else b
            if k not in T: T[k] = sift.detectAndCompute(n8(ref[k]), None)
        def match(A, B, ra, rb):
            g = [m for m, n in cv2.BFMatcher().knnMatch(A[1], B[1], k=2) if m.distance < .8*n.distance]
            if len(g) < 12: return np.zeros((0, 4), np.float32)
            pa = np.float64([A[0][m.queryIdx].pt for m in g]); pb = np.float64([B[0][m.trainIdx].pt for m in g])
            H, i = cv2.findHomography(pa, pb, cv2.USAC_MAGSAC, 2.0, maxIters=5000, confidence=.999)
            if H is None: return np.zeros((0, 4), np.float32)
            i = i.ravel() > 0
            return np.c_[ra(pa[i]), rb(pb[i])].astype(np.float32)
        raw = lambda b: (lambda p: distort(p, *cam[b]))
        to_rgb = lambda p: distort(cv2.perspectiveTransform(p.reshape(-1, 1, 2), H_G)[:, 0], Kr, dr)
        for b in SUF:
            out["m_"+b+"-RGB"] = match(F[b], T["RE" if b == "NIR" else b], raw(b), to_rgb)
            if b != "G": out["m_"+b+"-G"] = match(F[b], F["G"], raw(b), raw("G"))
        out["cal"] = {b: [float(v) for v in xmp(next(q for q in (d/(stem+s), d/"tif_files"/(stem+s)) if q.exists()))["CalibratedHMatrix"].split(",")] for b, s in SUF.items()}
    except Exception as e:
        out["error"] = repr(e)
    return out

if __name__ == "__main__":
    q = argparse.ArgumentParser(); q.add_argument("dir"); q.add_argument("out"); q.add_argument("--step", type=int, default=1); q.add_argument("--workers", type=int, default=8)
    a = q.parse_args(); t = time.time()
    stems = sorted({p.name[:-6] for p in Path(a.dir).rglob("*_D.JPG")})[::a.step]
    with Pool(a.workers) as p: R = p.map(one, [(a.dir, s) for s in stems], chunksize=1)
    np.savez_compressed(a.out, R=np.array(R, dtype=object))
    ok = [r for r in R if "error" not in r]
    print(a.out, len(ok), "of", len(R), "captures,", round(time.time()-t), "s", [r["error"] for r in R if "error" in r][:3])
    for k in ("G-RGB", "R-RGB", "RE-RGB", "NIR-RGB", "R-G", "RE-G", "NIR-G"):
        n = [len(r["m_"+k]) for r in ok]; print(f"  {k:8s} matches min {min(n)} median {int(np.median(n))}")
