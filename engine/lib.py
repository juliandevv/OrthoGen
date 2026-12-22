"""Shared code of the engine: run folder, map frame, cameras, surface.

Conventions: poses are world -> camera (x right, y down, z forward) in a local east-north-up frame (ENU) at the flight's
mean RTK position. Map coordinates are UTM (WGS 84) with DJI's heights. Pixels are OpenCV's, centre of the first pixel at
(0, 0); COLMAP's are half a pixel larger and are converted when its files are read or written.
"""
import json, os, struct
from pathlib import Path
import numpy as np, cv2, pyproj
cv2.setNumThreads(0)                      # OpenCV's own threads deadlock in forked workers
W, DATA = Path("/w"), Path("/data")       # run folder, flight folder (read only)
RW, RH, MW, MH = 5280, 3956, 2592, 1944
BANDS = ("R", "G", "RE", "NIR")
# MS timing, measured on four flights (analysis/rig-ba): the middle row is exposed DELAY seconds after the RGB frame, whatever gap is
# logged, and the rows are read top first over READOUT seconds. RGB has a mechanical shutter: one position per frame.
DELAY, READOUT = .0536, .0285
SUF = dict(G="_MS_G.TIF", R="_MS_R.TIF", RE="_MS_RE.TIF", NIR="_MS_NIR.TIF")

def dump(o, name): json.dump(o, open(W/name, "w"), indent=1, default=lambda a: np.asarray(a).tolist())
def load(name): return json.load(open(W/name))
def st(v): v = np.asarray(v, float); return dict(n=len(v), median=round(float(np.median(v)), 2), p95=round(float(np.percentile(v, 95)), 2)) if len(v) else dict(n=0)
def gray(p): return cv2.imread(str(p), -1)

class Frame:
    """ENU <-> UTM. `fit` gives a local affine that is exact to well under a millimetre over a map tile."""
    def __init__(s, ref, epsg):
        s.ref, s.epsg = np.array(ref, float), epsg; la, lo = np.radians(ref[:2])
        s.M = np.array([[-np.sin(lo), np.cos(lo), 0], [-np.sin(la)*np.cos(lo), -np.sin(la)*np.sin(lo), np.cos(la)], [np.cos(la)*np.cos(lo), np.cos(la)*np.sin(lo), np.sin(la)]])
        s.to_ecef = pyproj.Transformer.from_crs(4979, 4978, always_xy=True); s.to_map = pyproj.Transformer.from_crs(4326, epsg, always_xy=True); s.c = s.ecef(*ref)
    def ecef(s, lat, lon, h): return np.stack(s.to_ecef.transform(lon, lat, h), -1)
    def from_lla(s, L): L = np.atleast_2d(np.asarray(L, float)); return (s.ecef(*L.T) - s.c) @ s.M.T
    def to_utm(s, X):
        lon, lat, h = s.to_ecef.transform(*(np.asarray(X) @ s.M + s.c).T, direction="INVERSE"); e, n = s.to_map.transform(lon, lat); return np.stack([e, n, h], -1)
    def from_utm(s, U): U = np.asarray(U, float); lon, lat = s.to_map.transform(U[:, 0], U[:, 1], direction="INVERSE"); return s.from_lla(np.c_[lat, lon, U[:, 2]])
    def fit(s, e, n, h, r=40.):
        """-> A, o, b with ENU = A (UTM - o) + b around a map point."""
        o = np.array([e, n, h], float); d = np.array([[x, y, z] for x in (-r, r) for y in (-r, r) for z in (-r, r)]); X = s.from_utm(o+d)
        q = np.linalg.lstsq(np.c_[d, np.ones(8)], X, rcond=None)[0]; return q[:3].T, o, q[3]
    def poly(s, c, r):
        """A fast quadratic ENU -> UTM for millions of points within r of c (the Earth curves 2 cm in 500 m). -> function"""
        g = np.stack(np.meshgrid(*[np.linspace(-1, 1, 7)]*3), -1).reshape(-1, 3)*[r, r, 60]; q = np.linalg.lstsq(s._t(g), s.to_utm(g+c)-(o := s.to_utm(np.array([c]))[0]), rcond=None)[0]
        return lambda X: s._t(X-c) @ q + o
    @staticmethod
    def _t(p): x, y, z = p.T; return np.stack([np.ones_like(x), x, y, z, x*x, x*y, y*y, x*z, y*z], -1)

def frame(): f = load("frames.json"); return Frame(f["ref"], f["epsg"])

# ---------- cameras ----------
def camera(p, w=RW, h=RH): return dict(fx=p[0], fy=p[1], cx=p[2]-.5, cy=p[3]-.5, d=[*p[4:8], 0.], w=w, h=h)     # COLMAP OPENCV parameters
def K(c): return np.array([[c["fx"], 0, c["cx"]], [0, c["fy"], c["cy"]], [0, 0, 1.]])

def lens(x, y, c):
    """Normalised image coordinates -> pixels, with distortion."""
    r2 = x*x + y*y; k1, k2, p1, p2, k3 = c["d"]; q = 1 + r2*(k1 + r2*(k2 + r2*k3))
    return c["fx"]*(x*q + 2*p1*x*y + p2*(r2 + 2*x*x)) + c["cx"], c["fy"]*(y*q + 2*p2*x*y + p1*(r2 + 2*y*y)) + c["cy"]

def row_time(v, c): return READOUT*(np.clip((v+.5)/c["h"], -.5, 1.5)-.5)       # seconds from the middle row; clipped far outside the frame
def lens_moving(x, y, z, c, vc):
    """Point in camera axes -> pixels, for a camera moving at vc (m/s, camera axes) while its rows are read."""
    u, v = lens(x/z, y/z, c); a, b, d = map(float, vc)
    for _ in range(2): t = row_time(v, c); q = z-d*t; u, v = lens((x-a*t)/q, (y-b*t)/q, c)
    return u, v

def rays(p, c):
    """Raw pixels -> undistorted (x, y, 1)."""
    q = cv2.undistortPointsIter(np.float64(p).reshape(-1, 1, 2), K(c), np.float64(c["d"]), None, None, (3, 60, 1e-12))[:, 0]; return np.c_[q, np.ones(len(q))]

def project(X, Y, Z, R, C, c, vel=None):
    """ENU arrays -> pixels (float32) and the cosine of the angle from vertical. vel: ENU speed of a rolling-shutter (MS) camera."""
    dx, dy, dz = X-C[0], Y-C[1], Z-C[2]; R = np.float32(R)
    x, y, z = (R[i, 0]*dx + R[i, 1]*dy + R[i, 2]*dz for i in range(3)); ok = z > 0; z = np.where(ok, z, 1); ok &= x*x + y*y < 1.2*z*z                                                    # the lens polynomial folds back far outside the frame
    u, v = lens(x/z, y/z, c) if vel is None else lens_moving(x, y, z, c, R @ np.float32(vel)); u[~ok] = v[~ok] = -1e4
    return np.float32(u), np.float32(v), np.float32(-dz/np.sqrt(dx*dx + dy*dy + dz*dz))

def read_model(d):
    """COLMAP binary model -> dict(params, model id, shots {name: (R, C)}, pts, err, track, views (image names per point), rms counts)."""
    d = Path(d); b = open(d/"cameras.bin", "rb"); assert struct.unpack("<Q", b.read(8))[0] == 1; _, mid, w, h = struct.unpack("<iiQQ", b.read(24)); par = np.frombuffer(b.read(), "<f8").tolist()
    b = open(d/"images.bin", "rb"); shots, ids = {}, {}
    for _ in range(struct.unpack("<Q", b.read(8))[0]):
        v = struct.unpack("<I7dI", b.read(64)); s = b""
        while (ch := b.read(1)) != b"\0": s += ch
        w_, x, y, z = v[1:5]; R = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w_), 2*(x*z+y*w_)], [2*(x*y+z*w_), 1-2*(x*x+z*z), 2*(y*z-x*w_)], [2*(x*z-y*w_), 2*(y*z+x*w_), 1-2*(x*x+y*y)]])
        ids[v[0]] = s.decode(); shots[s.decode()] = (R, -R.T @ np.array(v[5:8])); b.seek(24*struct.unpack("<Q", b.read(8))[0], 1)
    b = open(d/"points3D.bin", "rb"); n = struct.unpack("<Q", b.read(8))[0]; X, err, views = np.empty((n, 3)), np.empty(n), []
    for i in range(n):
        v = struct.unpack("<QdddBBBd", b.read(43)); X[i], err[i] = v[1:4], v[7]; m = struct.unpack("<Q", b.read(8))[0]; views.append(sorted({ids[k] for k in struct.unpack(f"<{2*m}i", b.read(8*m))[::2]}))
    return dict(params=par, model=mid, size=(w, h), shots=shots, pts=X, err=err, track=np.array([len(v) for v in views]), views=views)

def cameras():
    """-> RGB camera, {capture: (R, C)} for the nadir captures (the only ones used for maps and band fits)."""
    s = load("solve.json"); return s["cam"], {k: (np.array(v["R"]), np.array(v["C"])) for k, v in s["shots"].items() if not v["oblique"]}

# ---------- surface ----------
class Surface:
    """Heights on a map grid (dsm.tif), lightly smoothed, holes filled, extended outwards. `dist` is the distance in metres
    to the nearest real surface point on a coarse grid (step 16 cells)."""
    Q = 16
    def __init__(s, sigma_m=.05):
        import rasterio
        q, n, p = s.Q, 2048, 64
        with rasterio.open(W/"dsm.tif") as d: z = d.read(1); t = d.transform; nod = d.nodata
        s.x0, s.y0, s.res = t.c, t.f, t.a; v = z[::32, ::32]; s.base = float(np.median(v[v != nod])); h, w = z.shape; s.z = np.zeros_like(z); have = np.zeros(z.shape, bool); g = max(sigma_m/s.res, .5)
        for r in range(0, h, n):                                        # in strips: a large flight has hundreds of millions of cells
            a = max(r-p, 0); f, k = s.smooth(z[a:r+n+p], nod, s.base, g, s.res); s.z[r:r+n], have[r:r+n] = f[r-a:r-a+n], k[r-a:r-a+n]
        del z
        # holes and the rim: normalised blurs of growing width on the coarse grid, the narrowest that reaches a place wins
        H, V = -(-h//q), -(-w//q); sm = lambda a: cv2.resize(np.float32(a), (V, H), interpolation=cv2.INTER_AREA); a, k = sm(s.z), sm(np.uint8(have)); f = np.full(a.shape, np.nan, np.float32); m = q*s.res
        for r in (.5, 1.5, 5, 20, 80):
            b, c = cv2.GaussianBlur(a, (0, 0), r/m), cv2.GaussianBlur(k, (0, 0), r/m); f = np.where(np.isnan(f) & (c > .03), b/np.maximum(c, 1e-6), f)
        f = cv2.resize(cv2.GaussianBlur(np.nan_to_num(f), (0, 0), 1), (w, h), interpolation=cv2.INTER_LINEAR); np.copyto(s.z, f, where=~have)
        s.dist = cv2.distanceTransform(np.uint8(k < .3), cv2.DIST_L2, 5)*m
    @staticmethod
    def smooth(z, nod, base, g, res):
        """Heights above base, lightly smoothed. Tall things keep sharp edges, or they would turn into ramps with squeezed texture."""
        ok = z != nod; z = np.where(ok, z-np.float32(base), 0).astype(np.float32); k = cv2.GaussianBlur(np.float32(ok), (0, 0), g); have = k > .2; b = np.where(have, cv2.GaussianBlur(z, (0, 0), g)/np.maximum(k, 1e-6), 0); z = np.where(ok, z, b)
        # close narrow gaps and drop thin twigs, only where that changes the height by over 1.5 m
        n = 2*int(.3/res)+1; e = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)); c = cv2.morphologyEx(np.where(have, z, -1e3).astype(np.float32), cv2.MORPH_CLOSE, e); t = (c-z > 1.5) & (c > -500); z[t] = c[t]; have |= t
        c = cv2.morphologyEx(np.where(have, z, 1e3).astype(np.float32), cv2.MORPH_OPEN, e); m = have & (z-c > 1.5) & (c < 500); z[m] = c[m]
        f = np.where(have, z, b).astype(np.float32); e = np.ones((2*int(np.ceil(1.5*g))+1,)*2, np.uint8); return np.where(have, np.where((cv2.dilate(f, e)-cv2.erode(f, e) > .5) | t | m, cv2.medianBlur(f, 5), b), 0), have
    def grid(s, e, n):
        """Heights (above s.base) and distance to real surface on a north-up grid of map coordinates e (columns), n (rows)."""
        mx, my = np.meshgrid(np.float32((e-s.x0)/s.res-.5), np.float32((s.y0-n)/s.res-.5)); z = cv2.remap(s.z, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return z, cv2.remap(s.dist, (mx+.5)/s.Q-.5, (my+.5)/s.Q-.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=1e3)
    def at(s, e, n):
        """Heights at map points. In chunks: cv2.remap takes at most 32767 columns."""
        f = lambda a, b: cv2.remap(s.z, np.float32((a-s.x0)/s.res-.5)[None], np.float32((s.y0-b)/s.res-.5)[None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]
        return np.concatenate([f(e[i:i+30000], n[i:i+30000]) for i in range(0, len(e), 30000)]).astype(float)

def ground(px, cam, R, C, S, F, it=6):
    """Raw pixels of one frame -> ENU points on the surface. C: camera position, or one per pixel (rolling shutter)."""
    d = rays(px, cam) @ R; u = F.to_utm(np.atleast_2d(C)[:1])[0]; A, o, b = F.fit(u[0], u[1], S.base, 100.); B = np.linalg.inv(A); z = np.full(len(d), b[2])
    for _ in range(it):
        P = C + d*((z-C[..., 2])/d[:, 2])[:, None]; U = (P-b) @ B.T; U[:, 2] = S.at(U[:, 0]+o[0], U[:, 1]+o[1]); z = U @ A[2] + b[2]
    return C + d*((z-C[..., 2])/d[:, 2])[:, None]
