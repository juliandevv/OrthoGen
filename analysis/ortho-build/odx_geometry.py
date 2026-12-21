"""Is an ODX run's geometry sound?   odx_geometry.py <run> [<run> ...]
Cameras against RTK and the surface against COLMAP's DSM, read straight from the files on a 4 m grid (no smoothing or filling)."""
import sys, json
from geo import *
from common import read_odx, _offset, lla_to_utm, OFFSET
import common
caps = captures(); W = rasterio.open(DSM); b = rasterio.open("/w/p60/rgb.tif").bounds; c = np.array([(b.left+b.right)/2, (b.top+b.bottom)/2])
def z(d, e, n):
    r, k = d.index(e, n); a = d.read(1, window=rasterio.windows.Window(k-15, r-15, 31, 31), boundless=True, fill_value=d.nodata); a = a[a != d.nodata]; return float(np.median(a)) if a.size > 200 else np.nan
out = {}
for run in sys.argv[1:]:
    r = f"/runs/{run}"; f = r+"/opensfm/reconstruction.json"; L = json.load(open(f)); o = _offset(r); m = read_odx("utm", r); n = m["names"]
    C = np.array([-m["shots"][k][0].T @ m["shots"][k][1] for k in n])+o; G = np.array([lla_to_utm(*[np.array([v]) for v in caps[k]["lla"]])[0] for k in n])+OFFSET; d = (C-G)*100; ob = np.array([caps[k]["oblique"] for k in n])
    D = rasterio.open(r+"/odm_dem/dsm.tif"); g = np.arange(-60, 61, 12); M = np.array([[(z(D, c[0]+x, c[1]+y)-z(W, c[0]+x, c[1]+y))*100 for x in g] for y in g[::-1]])
    q = m["cam"]; P = np.array([p for p in m["pts"].values()])
    print(f"\n{run}: {len(L)} model(s), {[len(x['shots']) for x in L]} cameras, {len(P)} points; f {q['f']:.1f} cx {q['cx']:.1f} cy {q['cy']:.1f} k1 {q['k1']:.4f} k2 {q['k2']:.4f} k3 {q['k3']:.4f}")
    print(" camera - RTK cm (E N U): median", np.median(d, 0).round(1), "sd", d.std(0).round(1), "| worst", np.abs(d).max(0).round(1), "| oblique median", np.median(d[ob], 0).round(1))
    print(" DSM - COLMAP's, cm; rows north to south, columns west to east, every 12 m"); print(np.array2string(M.round(0), max_line_width=160))
    out[run] = dict(cam={k: float(v) for k, v in q.items()}, camera_minus_rtk_cm=dict(median=np.median(d, 0).round(2).tolist(), sd=d.std(0).round(2).tolist()), dsm_minus_colmap_cm=M.round(1).tolist())
json.dump(out, open("/w/odx_geometry.json", "w"), indent=1)
