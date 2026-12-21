"""Do the carriers' own shifts explain the shifts seen on the ortho?

    bash analysis/ortho-metric/run.sh analysis/ortho-metric/explain.py <run> <tiles.npz>

Takes each ortho tile measured by tools/measure_align.py (--tiles), finds the nadir image whose
centre is nearest, looks up how far that image's carrier is off at that spot (carriers.py
measure) and turns it into ortho directions. ODX's own choice of image is not read, so tiles
near a seam can get the wrong neighbour. Prints and writes explain_<run>.json, no coordinates.
"""
import json, sys
import cv2
import numpy as np
import rasterio
from pyproj import Transformer
import measure_align as M

run, tiles = sys.argv[1:3]
D = f"/runs/{run}/"
rec = json.load(open(D + "opensfm/reconstruction.topocentric.json"))[0]
ref = rec["reference_lla"]
src = rasterio.open(D + "odm_orthophoto/odm_orthophoto.tif")

shots = {}
for n, s in rec["shots"].items():
    if n.endswith("_D.JPG") and n[-10:-6] < "0385":
        R = cv2.Rodrigues(np.array(s["rotation"], float))[0]
        shots[n[-10:-6]] = (R, np.array(s["translation"], float), rec["cameras"][s["camera"]])
ground = float(np.median([p["coordinates"][2] for p in rec["points"].values()]))
to_ll = Transformer.from_crs(src.crs, 4326, always_xy=True)
to_xyz = Transformer.from_crs(4979, 4978, always_xy=True)
o = np.array(to_xyz.transform(ref["longitude"], ref["latitude"], ref["altitude"]))
lo, la = np.radians([ref["longitude"], ref["latitude"]])
E = np.array([[-np.sin(lo), np.cos(lo), 0], [-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)],
              [np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]])


def local(px, py):
    lon, lat = to_ll.transform(*(src.transform * (px, py)))
    p = E @ (np.array(to_xyz.transform(lon, lat, ref["altitude"] + ground)) - o)
    return np.array([p[0], p[1], ground])


def image(X, shot):
    R, t, cam = shot
    c = R @ X + t
    f = cam.get("focal_x", cam.get("focal"))
    m = max(cam["width"], cam["height"])
    return np.array([c[0] / c[2] * f * m + cam["width"] / 2, c[1] / c[2] * f * m + cam["height"] / 2])


z = np.load(tiles)
car = np.load(f"carriers_{run}.npz")
res = {}
for i, b in enumerate(M.PAIRS):
    got, want = [], []
    for (x, y), r in zip(z["xy"], z["rows"][:, i]):
        if r[4] != 2:
            continue
        a, c = local(x + 128, y + 128), None
        uv = {k: image(a, s) for k, s in shots.items()}
        k = min(uv, key=lambda q: np.hypot(*(uv[q] - (2640, 1978))))
        q = car[f"{k}_{b}"]
        q = q[q[:, 5] == 1]
        d = np.hypot(q[:, 0] + 128 - uv[k][0], q[:, 1] + 128 - uv[k][1])
        if d.min() > 500:
            continue
        v = np.median(q[np.argsort(d)[:4], 2:4], 0)
        J = np.stack([image(local(x + 228, y + 128), shots[k]) - uv[k], image(local(x + 128, y + 228), shots[k]) - uv[k]], 1) / 100
        got.append(r[:2])
        want.append(np.linalg.solve(J, v))
    got, want = np.array(got), np.array(want)
    left = np.hypot(*(got - want).T)
    res[b] = {"tiles": len(got), "ortho_median_px": round(float(np.median(np.hypot(*got.T))), 2),
              "predicted_median_px": round(float(np.median(np.hypot(*want.T))), 2),
              "left_over_median_px": round(float(np.median(left)), 2), "left_over_p90_px": round(float(np.percentile(left, 90)), 2),
              "within_2px_share": round(float((left < 2).mean()), 3),
              "left_over_mean_xy": np.median(got - want, 0).round(2).tolist()}
print(json.dumps(res, indent=1))
json.dump(res, open(f"explain_{run}.json", "w"), indent=1)
