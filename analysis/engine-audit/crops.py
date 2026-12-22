"""Full-resolution pictures of the same ground from several maps, plain labels.   crops.py <out> <size m> <zoom> <rgb|cir|both> <fx,fy> <map=label> ...
fx, fy: place as a fraction of the first map's width and height (no coordinates in files). A map is an engine run, or odx:<run> for a combined ODX map.
Every map of a row is stretched with the same rule on its own values (2 to 98 %)."""
import sys, numpy as np, cv2, rasterio
from rasterio.windows import from_bounds
from rasterio.enums import Resampling
op = lambda p: rasterio.open(p, OVERVIEW_LEVEL="NONE")
def path(m, k): return (f"/runs/{m[4:]}/odm_orthophoto/odm_orthophoto.tif", [5, 6, 7] if k == "rgb" else [3, 1, 2]) if m.startswith("odx:") else (f"/runs/{m}/{'rgb' if k == 'rgb' else 'ms'}.tif", [1, 2, 3] if k == "rgb" else [4, 1, 2])
out, size, zoom, mode, at = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4], [float(v) for v in sys.argv[5].split(",")]; M = [a.split("=") for a in sys.argv[6:]]
d = op(path(M[0][0], "rgb")[0]); b = d.bounds; e, n = b.left+at[0]*(b.right-b.left), b.top-at[1]*(b.top-b.bottom); box = (e-size/2, n-size/2, e+size/2, n+size/2); g = d.res[0]; px = int(round(size/g*zoom)); rows = []
for k in (["rgb", "cir"] if mode == "both" else [mode]):
    row = []
    for m, lab in M:
        p, bd = path(m, k); x = op(p); a = x.read(bd, window=from_bounds(*box, x.transform), boundless=True, fill_value=0).astype(np.float32); v = a[:, (a > 0).all(0)]; lo, hi = np.percentile(v, (2, 98), 1) if v.size else (np.zeros(3), np.ones(3))
        i = np.uint8(np.clip((a-lo[:, None, None])/(hi-lo+1e-6)[:, None, None], 0, 1)*255*(a > 0).any(0)).transpose(1, 2, 0)[..., ::-1]; i = cv2.resize(i, (px, px), interpolation=cv2.INTER_NEAREST if zoom >= 1 else cv2.INTER_AREA)
        i = cv2.copyMakeBorder(i, 34, 4, 4, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255)); cv2.putText(i, f"{lab}, {'RGB' if k == 'rgb' else 'NIR/red/green'}, {size:g} m", (8, 24), 0, .62, (0, 0, 0), 1, cv2.LINE_AA); row.append(i)
    rows.append(np.hstack(row))
cv2.imwrite("/a/crops/"+out, np.vstack(rows), [1, 92])
