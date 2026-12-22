"""qa.py's height error split by ground cover (raw-DN NDVI of ms.tif, terciles) on smooth ground.   parallax_cover.py      (in an engine run)
A camera or stereo fault would show on bare soil too; a canopy effect (stereo sees leaf tops, the match also sees the gaps) would not."""
import json, os
from multiprocessing import Pool
import qa, rasterio
from rasterio.windows import Window
from lib import *
if __name__ == "__main__":
    qa.S = Surface(.05); rng = np.random.default_rng(5)
    with rasterio.open(W/"mask.tif") as d: k = 64; m = d.read(1, out_shape=(d.height//k, d.width//k)); T = d.transform
    ij = np.argwhere(m == 1); ij = ij[rng.permutation(len(ij))[:260]]; PT = [(T.c+(j+.5)*k*T.a, T.f+(i+.5)*k*T.e) for i, j in ij]; V = []
    with rasterio.open(W/"ms.tif") as d:
        for p in PT: r, c = d.index(*p); a = d.read([1, 4], window=Window(c-64, r-64, 128, 128), boundless=True, fill_value=0).astype(float); V.append(np.median((a[1]-a[0])/(a[1]+a[0]+1)))
    with Pool(8) as p: A = np.array(p.map(qa.agree, PT, chunksize=4))
    V = np.array(V); ok = (A[:, 4] > 1) & (A[:, 2] < .6); q = np.percentile(V[ok], (33, 67)); g = np.digitize(V, q)
    print(json.dumps({os.environ["RUN"]: [dict(places=int((ok & (g == i)).sum()), ndvi_raw=round(float(np.median(V[ok & (g == i)])), 2), height_error_cm=round(float(np.median(A[ok & (g == i), 6])), 2)) for i in range(3)]}))
