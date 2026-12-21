"""Side-by-side pictures of the same ground.   crops.py overview <run> <ours...>  |  crops.py at <out.png> <size m> <zoom> <run> <ours,ours> <rgb|cir> E,N E,N ...
E,N are metres from the map's centre. One row per place; columns: the ODX run, then each of ours. cir = NIR, Red, Green, each
map stretched on its own. Full-resolution pixels are read, never the preview layers: ODX's are subsampled and look grainy."""
import sys, numpy as np, cv2, rasterio
from rasterio.windows import from_bounds
from rasterio.enums import Resampling
op = lambda p: rasterio.open(p, OVERVIEW_LEVEL='NONE')
def src(n): return rasterio.open(f"/w/{n}/rgb.tif"), n
def rd(name, odx, b, px, mode):
    if odx: d = op(f"/runs/{name}/odm_orthophoto/odm_orthophoto.tif"); bd = [5, 6, 7] if mode == "rgb" else [3, 1, 2]
    else: d = op(f"/w/{name}/{'rgb' if mode == 'rgb' else 'ms'}.tif"); bd = [1, 2, 3] if mode == "rgb" else [4, 1, 2]
    return d.read(bd, window=from_bounds(*b, d.transform), out_shape=(3, px[1], px[0]), boundless=True, fill_value=0, resampling=Resampling.nearest if px[2] else Resampling.average).astype(np.float32)
def show(a, lim=None):
    v = a[:, (a > 0).all(0)]
    lo, hi = lim if lim else (np.percentile(v, 1, 1), np.percentile(v, 99, 1)) if v.size else (np.zeros(3), np.ones(3))
    return np.uint8(np.clip((a-lo[:, None, None])/(hi-lo+1e-6)[:, None, None], 0, 1)*255).transpose(1, 2, 0)[..., ::-1].copy(), (lo, hi)
def tag(i, t): cv2.putText(i, t, (8, 24), 0, .65, (0, 0, 0), 4); cv2.putText(i, t, (8, 24), 0, .65, (255, 255, 255), 1); return i
if sys.argv[1] == "overview":
    run, ours = sys.argv[2], sys.argv[3:]; B = src(ours[0])[0].bounds; w = 1000; h = int(w*(B.top-B.bottom)/(B.right-B.left))
    for m in ("rgb", "cir"): cv2.imwrite(f"/w/overview_{m}.jpg", np.hstack([tag(show(rd(n, i == 0, B, (w, h, 0), m))[0], n) for i, n in enumerate([run]+ours)]), [1, 90])
else:
    out, sz, zoom, run, ours, m = sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6].split(","), sys.argv[7]; B = src(ours[0])[0].bounds; ce, cn = (B.left+B.right)/2, (B.top+B.bottom)/2; rows = []
    for s in sys.argv[8:]:
        e, n = map(float, s.split(",")); b = (ce+e-sz/2, cn+n-sz/2, ce+e+sz/2, cn+n+sz/2); g = .013 if m == "rgb" else .026; k = int(sz/g); row = []
        lim = None
        for i, nm in enumerate([run]+ours):
            im, l = show(rd(nm, i == 0, b, (k, k, 1), m), None); row.append(tag(cv2.resize(im, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST), f"{nm[-16:]} {s}")); row.append(np.full((k*zoom, 6, 3), 255, np.uint8))
        rows += [np.hstack(row[:-1]), np.full((6, np.hstack(row[:-1]).shape[1], 3), 255, np.uint8)]
    cv2.imwrite("/w/"+out, np.vstack(rows[:-1]))
