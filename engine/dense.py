"""OpenMVS on COLMAP's cameras.   dense.py export: undistorted model -> scene.mvs    dense.py dsm: its depth maps -> dsm.tif"""
import sys
from lib import *
D = W/"dense"

def export():
    sys.path.append("/code/SuperBuild/install/bin/opensfm"); from opensfm import pydense
    m = read_model(D/"sparse"); assert m["model"] == 1; p = m["params"]; e = pydense.OpenMVSExporter(); w, h = m["size"]
    e.add_camera("c", np.array([[p[0], 0, p[2]-.5], [0, p[1], p[3]-.5], [0, 0, 1.]]), w, h)
    for n, (R, C) in m["shots"].items(): e.add_shot(str(D/"images"/n), "", n, "c", R, C)
    for X, v in zip(m["pts"], m["views"]): e.add_point(X, v)
    e.export(str(D/"scene.mvs")); print(len(m["shots"]), "images", (w, h), len(m["pts"]), "points")

def dmap(p):
    """One OpenMVS depth map -> K, R, C, depths (0 = none)."""
    b = np.memmap(p, np.uint8, "r"); u = lambda t, n, o: np.frombuffer(b[o:o+n*np.dtype(t).itemsize].tobytes(), t); assert bytes(b[:2]) == b"DR"; w, h = map(int, u("<u4", 2, 12)); assert (w, h) == tuple(u("<u4", 2, 4))
    o = 30+int(u("<u2", 1, 28)[0]); o += 4+4*int(u("<u4", 1, o)[0]); k = u("<f8", 21, o); return k[:9].reshape(3, 3), k[9:18].reshape(3, 3), k[18:], u("<f4", w*h, o+168).reshape(h, w)

def one(p):
    """A depth map -> its highest point per map cell, saved as a small raster of its own."""
    K, R, C, d = dmap(p); v, u = np.nonzero(d > 0); d = d[v, u].astype(float); X = np.stack([(u-K[0, 2])/K[0, 0]*d, (v-K[1, 2])/K[1, 1]*d, d], -1) @ R + C
    X = X[np.abs(X[:, :2]-c0[:2]).max(1) < FAR]; P = T(X); i, j = np.floor((Y0-P[:, 1])/g).astype(np.int64), np.floor((P[:, 0]-X0)/g).astype(np.int64); z = P[:, 2]-BASE; k = (i >= 0) & (j >= 0) & (i < H) & (j < Wd) & (np.abs(z) < 80)
    if not k.any(): return None
    i, j, z = i[k], j[k], z[k]; a, b = i.min(), j.min(); h, w = i.max()-a+1, j.max()-b+1; r = np.full(h*w, -np.inf, np.float32); np.maximum.at(r, (i-a)*w+j-b, np.float32(z)); f = p.with_suffix(".npy"); np.save(f, r.reshape(h, w)); return f, int(a), int(b), int(h), int(w)

def level(z, tol, many):
    """z: (maps, h, w) heights, -inf where a map has none. -> the mean of what lies within tol below the highest level that enough maps
    agree on: `many` maps where 5 or more see the cell, else 2. NaN where none do. One map's stray points never make surface."""
    z = np.sort(z, 0)[::-1]; n, h, w = z.shape; seen = np.isfinite(z).sum(0); y = np.concatenate([z, np.full((many-1, h, w), -np.inf, np.float32)])
    with np.errstate(invalid="ignore"): ok = np.where(seen >= 5, y[:n]-y[many-1:n+many-1] < tol, y[:n]-y[1:n+1] < tol)
    top = np.take_along_axis(z, ok.argmax(0)[None], 0)[0]; near = (z <= top) & (z > top-tol); return np.where(ok.any(0), np.where(near, z, 0).sum(0)/np.maximum(near.sum(0), 1), np.nan).astype(np.float32)

def block(q, m=8):
    """All depth maps over one block of cells: 3 maps within 10 cm. Tree crowns rarely agree that well, so gaps take 2 maps within 40 cm,
    then the same on cells 8 times as large."""
    r, c, n = q; h, w = min(n, H-r), min(n, Wd-c); L = []
    for f, a, b, fh, fw in MAPS:
        i0, i1, j0, j1 = max(r, a), min(r+h, a+fh), max(c, b), min(c+w, b+fw)
        if i0 < i1 and j0 < j1: z = np.full((h, w), -np.inf, np.float32); z[i0-r:i1-r, j0-c:j1-c] = np.load(f, mmap_mode="r")[i0-a:i1-a, j0-b:j1-b]; L.append(z)
    if len(L) < 2: return r, c, None
    L = np.stack(L); z = level(L, .1, 3); gap = np.isnan(z)
    if gap.any():
        z = np.where(gap, level(L, .4, 2), z); ph, pw = -h % m, -w % m; k = np.pad(L, ((0, 0), (0, ph), (0, pw)), constant_values=-np.inf).reshape(len(L), (h+ph)//m, m, (w+pw)//m, m).max((2, 4)); k = level(k, .6, 2)
        z = np.where(np.isnan(z), np.repeat(np.repeat(k, m, 0), m, 1)[:h, :w], z)
    return r, c, z

def despike(z):
    """Median with holes: a cell that sticks out from the median of a hole-filled copy is dropped, the rest stay within 5 cm of it."""
    ok = np.isfinite(z); z = np.where(ok, z, 0); b, v = cv2.blur(z, (5, 5)), cv2.blur(np.float32(ok), (5, 5)); md = cv2.medianBlur(np.float32(np.where(ok, z, b/np.maximum(v, 1e-6))), 5)
    ok &= np.abs(z-md) < .5; return np.where(ok, np.clip(z, md-.05, md+.05), 0), ok

def dsm():
    """Depth maps -> dsm.tif at twice the RGB pixel. OpenMVS's own fusion holds every map in memory (over 13 GB for 60 frames); this works block by block."""
    import rasterio
    from multiprocessing import Pool
    from rasterio.transform import from_origin
    global c0, BASE, FAR, T, X0, Y0, H, Wd, g, MAPS
    F = load("frames.json"); fr = frame(); s = load("solve.json")["shots"]; C = np.array([v["C"] for v in s.values() if not v["oblique"]]); g = 2*F["gsd"]
    c0 = np.array([*C[:, :2].mean(0), C[:, 2].mean()-F["height"]]); m = F["height"]; FAR = np.abs(C[:, :2]-c0[:2]).max()+1.2*m; T = fr.poly(c0, FAR); BASE = float(fr.to_utm(c0[None])[0, 2])
    U = fr.to_utm(C); X0, Y0 = np.floor((U[:, 0].min()-m)/g)*g, np.ceil((U[:, 1].max()+m)/g)*g; Wd, H = (int(v/g)//16*16+16 for v in (U[:, 0].max()+m-X0, Y0-U[:, 1].min()+m)); z = np.full((H, Wd), np.nan, np.float32); n = 512
    with Pool(8) as p: MAPS = [r for r in p.imap_unordered(one, sorted((D/"maps").glob("depth????.dmap"))) if r]
    assert MAPS, "no usable depth maps"
    with Pool(6) as p:
        for r, c, a in p.imap_unordered(block, [(r, c, n) for r in range(0, H, n) for c in range(0, Wd, n)]):
            if a is not None: z[r:r+a.shape[0], c:c+a.shape[1]] = a
    for r in MAPS: r[0].unlink()
    h, w, x0, y0 = H, Wd, X0, Y0; out = np.zeros_like(z); ok = np.zeros(z.shape, bool)
    for r in range(0, h, 2048):                                 # in strips, or a large flight takes ten copies of the map in memory
        a = max(r-8, 0); f, k = despike(z[a:r+2056]); out[r:r+2048], ok[r:r+2048] = f[r-a:r-a+2048], k[r-a:r-a+2048]
    del z; q = 4; lab, sp = cv2.connectedComponentsWithStats(np.uint8(cv2.dilate(np.uint8(ok), np.ones((q, q), np.uint8))[::q, ::q]))[1:3]; big = np.uint8(sp[:, 4] > (1/g/q)**2)[lab]       # floating scraps under 1 m2
    ok &= cv2.resize(big, (w, h), interpolation=cv2.INTER_NEAREST) > 0; out += np.float32(BASE); out[~ok] = -9999
    with rasterio.open(W/"dsm.tif", "w", driver="GTiff", crs=f"EPSG:{F['epsg']}", transform=from_origin(x0, y0, g, g), width=w, height=h, count=1, dtype="float32", nodata=-9999, tiled=True, compress="deflate", predictor=3, num_threads=8, BIGTIFF="IF_SAFER") as d: d.write(out, 1)
    r = dict(depth_maps=len(MAPS), cell_m=g, size=[w, h], filled_m2=round(float(ok.sum()*g*g))); print(r); dump(r, "dsm.json")

if __name__ == "__main__": export() if sys.argv[1] == "export" else dsm()
