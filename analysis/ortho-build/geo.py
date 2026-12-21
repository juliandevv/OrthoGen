"""Shared code for our orthophoto: cameras, surface and ground grid.

Ground points are UTM 17N (EPSG:32617), projected into images through the local east-north-up frame the cameras were
solved in. Image pixels here are OpenCV's (centre of the first pixel at 0, 0); COLMAP's are shifted by half a pixel on
reading. Needs /colmap (work/colmap_60), /odx (reference run, for the local frame), /data and /w (work/ortho_60).
"""
import sys
import numpy as np, cv2, rasterio
cv2.setNumThreads(0)                 # its thread pool deadlocks in forked workers
sys.path[:0] = ["/colmap/scripts", "/band/scripts"]
from common import read_colmap, captures
from frames import matrix

SOLVE, DSM = "/colmap/sparse/inc_enu_pp/0", "/colmap/dsm/inc_enu_pp_2640_utm/dsm.tif"
RW, RH, MW, MH = 5280, 3956, 2592, 1944
GSD = 0.013
SUF = dict(RGB="_D.JPG", G="_MS_G.TIF", R="_MS_R.TIF", RE="_MS_RE.TIF", NIR="_MS_NIR.TIF")

def load_cameras():
    m = read_colmap(SOLVE); c = m["cam"]
    cam = dict(fx=c["f"], fy=c["fy"], cx=c["cx"] - .5, cy=c["cy"] - .5, d=(c["k1"], c["k2"], c["p1"], c["p2"], 0.), w=RW, h=RH)
    caps = captures(); nadir = [n for n in sorted(m["shots"]) if not caps[n]["oblique"]]
    return cam, {n: (m["shots"][n][0], -m["shots"][n][0].T @ m["shots"][n][1]) for n in nadir}      # R, centre (ENU)

def utm2enu():
    """Affine, UTM (absolute) -> ENU: 3x3 A and offsets so that enu = A (utm - o) + b, kept apart for precision."""
    M = matrix("utm"); A = np.linalg.inv(M[:3, :3]); return A, M[:3, 3]

def project(X, Y, Z, R, C, cam):
    """ENU arrays -> pixel maps (float32) and cosine of the angle from vertical. float64 inside is not needed: coords are local."""
    dx, dy, dz = X - C[0], Y - C[1], Z - C[2]
    R = R.astype(np.float32)
    x, y, z = (R[i, 0]*dx + R[i, 1]*dy + R[i, 2]*dz for i in range(3))
    x, y = x/z, y/z
    r2 = x*x + y*y; k1, k2, p1, p2, k3 = cam["d"]
    ok = (z > 0) & (r2 < 1.2)                                # the lens polynomial folds back far outside the frame
    q = 1 + r2*(k1 + r2*(k2 + r2*k3))
    u = cam["fx"]*(x*q + 2*p1*x*y + p2*(r2 + 2*x*x)) + cam["cx"]
    v = cam["fy"]*(y*q + 2*p2*x*y + p1*(r2 + 2*y*y)) + cam["cy"]
    u[~ok] = v[~ok] = -1e4
    return u.astype(np.float32), v.astype(np.float32), (-dz/np.sqrt(dx*dx + dy*dy + dz*dz)).astype(np.float32)

def rays(p, cam):
    """Raw pixels -> undistorted normalised coordinates (x, y, 1)."""
    K = np.array([[cam["fx"], 0, cam["cx"]], [0, cam["fy"], cam["cy"]], [0, 0, 1.]])
    q = cv2.undistortPointsIter(np.float64(p).reshape(-1, 1, 2), K, np.float64(cam["d"]), None, None, (3, 60, 1e-12))[:, 0]
    return np.c_[q, np.ones(len(q))]

class Surface:
    """The DSM as heights on a ground grid. Read once, optionally smoothed; holes inside the block are filled."""
    def __init__(s, sigma_m=0.05, path=DSM):
        with rasterio.open(path) as d:
            z = d.read(1); t = d.transform; nod = d.nodata
        s.x0, s.y0, s.res = t.c, t.f, t.a
        ok = (z != nod) & np.isfinite(z)
        s.base = float(np.median(z[ok][::1000])); z = np.where(ok, z - s.base, 0).astype(np.float32)
        s.raw_ok = ok
        k = np.float32(ok)
        if sigma_m:
            g = sigma_m/s.res; a = cv2.GaussianBlur(z, (0, 0), g); w = cv2.GaussianBlur(k, (0, 0), g); z = np.where(w > .3, a/np.maximum(w, 1e-6), 0); have = w > .3
        else: have = ok
        # holes: wide normalised blur at 1/16 scale. The support mask keeps the edge of the map within 1 m of real surface.
        sm = lambda a: cv2.resize(a, None, fx=1/16, fy=1/16, interpolation=cv2.INTER_AREA)
        a, w = sm(z*have), sm(np.float32(have)); A, Wt = a.copy(), w.copy(); lvl = None
        for g in (3, 10, 40, 160):
            b, c = cv2.GaussianBlur(a, (0, 0), g), cv2.GaussianBlur(w, (0, 0), g); f = np.where(c > .02, b/np.maximum(c, 1e-6), np.nan)
            lvl = f if lvl is None else np.where(np.isnan(lvl), f, lvl)
        lvl = np.nan_to_num(lvl); big = cv2.resize(lvl.astype(np.float32), z.shape[::-1], interpolation=cv2.INTER_LINEAR)
        s.z = np.where(have, z, big)
        m = np.uint8(w > .5); r = int(round(1/(16*s.res))); el = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r+1, 2*r+1))
        m = cv2.morphologyEx(cv2.copyMakeBorder(m, 40, 40, 40, 40, cv2.BORDER_CONSTANT), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))[40:-40, 40:-40]
        n, lab, stt, _ = cv2.connectedComponentsWithStats(m); m = np.uint8(lab == 1 + np.argmax(stt[1:, 4]))
        s.support = cv2.resize(cv2.dilate(m, el), z.shape[::-1], interpolation=cv2.INTER_NEAREST) > 0
    def at(s, e, n):
        """Height above s.base at UTM points."""
        if len(e) > 30000: return np.concatenate([s.at(e[i:i+30000], n[i:i+30000]) for i in range(0, len(e), 30000)])      # OpenCV's row limit
        q = cv2.remap(s.z, np.float32((e - s.x0)/s.res - .5).reshape(1, -1), np.float32((s.y0 - n)/s.res - .5).reshape(1, -1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return q.ravel().astype(float)

def ground(px, cam, R, C, S, A, o, it=6):
    """Raw pixels of a frame -> ENU points on the surface."""
    d = rays(px, cam) @ R; B = np.linalg.inv(A); u = np.array([0, 0, 1.])
    z = np.full(len(d), float((A @ (np.array([S.x0 + 100, S.y0 - 100, S.base]) - o))[2]))
    for _ in range(it):
        P = C + d*((z - C[2])/d[:, 2])[:, None]; U = P @ B.T + o
        U[:, 2] = S.base + S.at(U[:, 0], U[:, 1]); z = (U - o) @ A[2]
    return C + d*((z - C[2])/d[:, 2])[:, None]
