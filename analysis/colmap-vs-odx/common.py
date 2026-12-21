"""Shared code: frames, camera models, COLMAP model reader, ODX reader.

Conventions used everywhere here:
- pixel coordinates are COLMAP's (centre of the first pixel at 0.5, 0.5);
- poses are world -> camera, Xc = R X + t, x right, y down, z forward (COLMAP and OpenSfM agree on this);
- "enu" is a true-scale local east/north/up frame at ODX's reference point (OpenSfM's topocentric frame);
- "utm" is UTM 17N minus ODX's whole-metre offset. Horizontal scale there is about 0.99965.
"""
import json, struct
from pathlib import Path
import numpy as np

def _offset(odx="/odx"):
    """ODX's whole-metre UTM offset. Read from the run, not written here: it gives the field's location (public repo)."""
    e, n = open(f"{odx}/odm_georeferencing/coords.txt").read().split("\n")[1].split()[:2]
    return np.array([float(e), float(n), 0.0])
OFFSET = _offset()
W, H = 5280, 3956
DJI = dict(f=3713.29, cx=W / 2 + 7.02, cy=H / 2 - 8.72,
           k1=-0.11257524, k2=0.01487443, p1=-0.00008572, p2=0.0000001, k3=-0.02706411)
A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F)

# ---------- frames ----------
def ecef(lat, lon, h):
    lat, lon = np.radians(lat), np.radians(lon)
    n = A / np.sqrt(1 - E2 * np.sin(lat) ** 2)
    return np.stack([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon),
                     (n * (1 - E2) + h) * np.sin(lat)], -1)

def enu_rot(lat, lon):
    a, o = np.radians(lat), np.radians(lon)
    return np.array([[-np.sin(o), np.cos(o), 0],
                     [-np.sin(a) * np.cos(o), -np.sin(a) * np.sin(o), np.cos(a)],
                     [np.cos(a) * np.cos(o), np.cos(a) * np.sin(o), np.sin(a)]])

def ref_lla(odx="/odx"):
    r = json.load(open(f"{odx}/opensfm/reference_lla.json"))
    return r["latitude"], r["longitude"], r["altitude"]

def lla_to_enu(lat, lon, h, ref):
    return (ecef(np.asarray(lat), np.asarray(lon), np.asarray(h)) - ecef(*ref)) @ enu_rot(*ref[:2]).T

def _tf():
    import pyproj
    return (pyproj.Transformer.from_crs(4326, 32617, always_xy=True),
            pyproj.Transformer.from_crs(4978, 4979, always_xy=True))

def lla_to_utm(lat, lon, h):
    e, n = _tf()[0].transform(np.asarray(lon), np.asarray(lat))
    return np.stack([e, n, np.asarray(h, float)], -1) - OFFSET

def enu_to_utm(X, ref):
    P = np.asarray(X) @ enu_rot(*ref[:2]) + ecef(*ref)
    lon, lat, h = _tf()[1].transform(P[:, 0], P[:, 1], P[:, 2])
    return lla_to_utm(lat, lon, h)

def captures(path="/data/captures.json"):
    """name -> dict(lla, sigma east/north/up, pitch, oblique) for the 60 RGB frames."""
    out = {}
    for c in json.load(open(path)):
        b = c["bands"]["RGB"]
        out[b["filename"]] = dict(lla=(b["lat"], b["lon"], b["abs_alt"]), sigma=np.array(b["rtk_std"]),
                                  pitch=b["gimbal"][1], oblique=b["gimbal"][1] > -60)
    return dict(sorted(out.items()))

def rtk(frame, names, caps, ref):
    L = np.array([caps[n]["lla"] for n in names])
    return lla_to_enu(*L.T, ref) if frame == "enu" else lla_to_utm(*L.T)

# ---------- cameras ----------
def distort(x, y, c):
    r2 = x * x + y * y
    rad = 1 + r2 * (c["k1"] + r2 * (c["k2"] + r2 * c.get("k3", 0)))
    d = 1 + r2 * (c.get("k4", 0) + r2 * (c.get("k5", 0) + r2 * c.get("k6", 0)))
    rad = rad / d
    return (x * rad + 2 * c["p1"] * x * y + c["p2"] * (r2 + 2 * x * x),
            y * rad + 2 * c["p2"] * x * y + c["p1"] * (r2 + 2 * y * y))

def project(X, R, t, c):
    P = X @ R.T + t if R.ndim == 2 else np.einsum("nij,nj->ni", R, X) + t
    u, v = distort(P[:, 0] / P[:, 2], P[:, 1] / P[:, 2], c)
    return np.stack([c["f"] * u + c["cx"], c.get("fy", c["f"]) * v + c["cy"]], -1)

def rays(px, c, it=30):
    """Undistorted normalised image coordinates of pixels (fixed-point inversion)."""
    xd, yd = (px[:, 0] - c["cx"]) / c["f"], (px[:, 1] - c["cy"]) / c.get("fy", c["f"])
    x, y = xd.copy(), yd.copy()
    for _ in range(it):
        a, b = distort(x, y, c)
        x, y = x + xd - a, y + yd - b
    return np.stack([x, y], -1)

def rodrigues(v):
    v = np.asarray(v, float); a = np.linalg.norm(v)
    if a < 1e-12: return np.eye(3)
    k = v / a; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K

def rotvec(R):
    from scipy.spatial.transform import Rotation
    return Rotation.from_matrix(R).as_rotvec()

def q2R(q):
    w, x, y, z = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])

# ---------- readers ----------
MODELS = {4: ("OPENCV", ["f", "fy", "cx", "cy", "k1", "k2", "p1", "p2"]),
          6: ("FULL_OPENCV", ["f", "fy", "cx", "cy", "k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6"])}

def read_colmap(d):
    """-> dict(cam, shots{name:(R,t)}, pts Nx3, obs arrays (img index, pt index, u, v), names)."""
    d = Path(d)
    b = open(d / "cameras.bin", "rb"); n = struct.unpack("<Q", b.read(8))[0]
    cams = {}
    for _ in range(n):
        cid, mid, w, h = struct.unpack("<iiQQ", b.read(24))
        name, keys = MODELS[mid]
        cams[cid] = dict(zip(keys, struct.unpack(f"<{len(keys)}d", b.read(8 * len(keys)))), model=name)
    b = open(d / "points3D.bin", "rb"); n = struct.unpack("<Q", b.read(8))[0]
    pid, X, err, tl = np.empty(n, np.int64), np.empty((n, 3)), np.empty(n), np.empty(n, int)
    for i in range(n):
        v = struct.unpack("<QdddBBBd", b.read(43)); pid[i], X[i], err[i] = v[0], v[1:4], v[7]
        tl[i] = struct.unpack("<Q", b.read(8))[0]; b.seek(8 * tl[i], 1)
    order = np.argsort(pid); pid, X, err, tl = pid[order], X[order], err[order], tl[order]
    b = open(d / "images.bin", "rb"); n = struct.unpack("<Q", b.read(8))[0]
    shots, names, ob = {}, [], []
    for i in range(n):
        v = struct.unpack("<I7dI", b.read(64)); s = b""
        while (ch := b.read(1)) != b"\0": s += ch
        s = s.decode(); names.append(s); shots[s] = (q2R(v[1:5]), np.array(v[5:8]))
        m = struct.unpack("<Q", b.read(8))[0]
        a = np.frombuffer(b.read(24 * m), dtype=[("x", "<f8"), ("y", "<f8"), ("p", "<i8")])
        a = a[a["p"] >= 0]
        ob.append(np.stack([np.full(len(a), i), np.searchsorted(pid, a["p"]), a["x"], a["y"]], -1))
    return dict(cam=next(iter(cams.values())), ncam=len(cams), shots=shots, names=names, pts=X, track=tl,
                obs=np.concatenate(ob))

def read_odx(frame="enu", odx="/odx"):
    """ODX's OpenSfM solution. "enu" is the frame it was solved in, "utm" is ODX's georeferenced copy."""
    f = "reconstruction.topocentric.json" if frame == "enu" else "reconstruction.json"
    r = json.load(open(f"{odx}/opensfm/{f}"))[0]
    s0 = next(iter(r["shots"].values()))
    c = r["cameras"][s0["camera"]]; S = max(c["width"], c["height"])
    cam = dict(f=c["focal_x"] * S, fy=c["focal_y"] * S, cx=c["width"] / 2 + c["c_x"] * S,
               cy=c["height"] / 2 + c["c_y"] * S, **{k: c[k] for k in ("k1", "k2", "k3", "p1", "p2")})
    shots = {n: (rodrigues(s["rotation"]), np.array(s["translation"])) for n, s in r["shots"].items()}
    return dict(cam=cam, shots=shots, names=sorted(shots), pts={k: np.array(p["coordinates"]) for k, p in r["points"].items()})

def centres(m, names):
    return np.array([-m["shots"][n][0].T @ m["shots"][n][1] for n in names])

def mad(a):
    a = np.asarray(a); return 1.4826 * np.median(np.abs(a - np.median(a)))
