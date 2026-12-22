"""Does the surface sit where the cameras' own tie points are?   height_check.py      (in an engine run)
Tie points of the COLMAP solve (4+ frames, error under 1 px) on smooth ground, minus dsm.tif there. Independent of OpenMVS. Also split by how far the
point is from the map's centre and by local roughness."""
import os, json, rasterio
from lib import *
F = load("frames.json"); fr = frame(); m = read_model(W/"sparse/0"); k = (m["track"] >= 4) & (m["err"] < 1); U = fr.to_utm(m["pts"][k]); trk = m["track"][k]
with rasterio.open(W/"dsm.tif") as d: z = d.read(1); t = d.transform; g = t.a
i, j = ((t.f-U[:, 1])/g).astype(int), ((U[:, 0]-t.c)/g).astype(int); w = max(2, int(.3/g)); out = []
for a, b, h, n in zip(i, j, U[:, 2], trk):
    if w <= a < z.shape[0]-w and w <= b < z.shape[1]-w:
        p = z[a-w:a+w+1, b-w:b+w+1]
        if (p > -9000).all(): out.append((h-p[w, w], h-np.median(p), np.percentile(p, 90)-np.percentile(p, 10), n))
o = np.array(out)*[100, 100, 100, 1]; s = o[o[:, 2] < np.percentile(o[:, 2], 40)]; near = np.abs(s[:, 0]-np.median(s[:, 0])) < 50; s = s[near]
r = dict(run=os.environ["RUN"], points=len(o), smooth_points=len(s), tie_minus_dsm_cm=np.percentile(s[:, 0], (25, 50, 75)).round(2).tolist(), all_points_median=round(float(np.median(o[:, 0])), 2), share_of_height_ppm=round(float(np.median(s[:, 0])/F["height"]*1e4)), by_track={f"{a}-{b}": round(float(np.median(s[(s[:, 3] >= a) & (s[:, 3] <= b), 0])), 2) for a, b in ((4, 5), (6, 8), (9, 99)) if ((s[:, 3] >= a) & (s[:, 3] <= b)).any()}); print(json.dumps(r))
