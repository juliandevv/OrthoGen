"""Is qa.py's height error real?   parallax_check.py <offset cm> ...      (in an engine run)
The surface is moved up or down by known amounts and qa.py's frames_agree repeated. If the number follows the offset one to one, and the shift between frames
is smallest where it reads zero, the surface really sits that far from what the cameras see."""
import json, os, sys
from multiprocessing import Pool
import qa, rasterio
from lib import *
def at(a): o, p = a; qa.S.z = Z+np.float32(o/100); return qa.agree(p)
if __name__ == "__main__":
    qa.S = Surface(.05); Z = qa.S.z; rng = np.random.default_rng(3)
    with rasterio.open(W/"mask.tif") as d: k = 64; m = d.read(1, out_shape=(d.height//k, d.width//k)); T = d.transform
    ij = np.argwhere(m == 1); ij = ij[rng.permutation(len(ij))[:80]]; PT = [(T.c+(j+.5)*k*T.a, T.f+(i+.5)*k*T.e) for i, j in ij]; O = [float(v) for v in sys.argv[1:]]; out = {}
    for o in O:
        with Pool(8) as p: A = np.array(p.map(at, [(o, q) for q in PT], chunksize=4))
        ok = A[:, 4] > 0; out[o] = dict(matched=int(ok.sum()), height_error=round(float(np.median(A[ok, 6])), 2), shift=st(A[ok, 5]))
    print(json.dumps({os.environ["RUN"]: out}))
