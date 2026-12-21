"""Model-free look: how much each Green frame is stretched and sheared against its RGB frame, against speed / height.
Each capture gets a rotation and then a free 2 x 2 row/column stretch; its slope on v/h is the readout time.   -> /w/results/stretch.json"""
import sys
from rs import *
from multiprocessing import Pool
def one(r):
    M = dict(q={None: Q[r["site"]]}, D=None, T=0.); w = rot(r, M, P=r["P"], p=r["p"]); e = r["p"]-pix(r["P"], r["p"], r, "G", rv(w), M["q"][None], None, 0.)
    A = np.c_[np.ones(len(e)), r["p"][:, 0]/MW-.5, ycol(r["p"])]; k = np.ones(len(e), bool)
    for _ in range(5): c = np.linalg.lstsq(A[k], e[k], rcond=None)[0]; d = np.linalg.norm(e-A @ c, axis=1); k = d < 3*np.median(d)+.2
    f = 2182.; return [*(r["vb"][:2]/r["h"]*f), c[2, 1]-c[1, 0]*MH/MW, c[2, 0]+c[1, 1]*MH/MW, k.mean(), np.linalg.norm(r["v"])]      # px/s; y stretch over x stretch; shear
Q = {}
if __name__ == "__main__":
    out = {}; sites = sys.argv[1:] or SITES
    for s in sites:
        D, cam = load_site(s); print(s, len(D), "captures, h", round(np.median([r["h"] for r in D]), 1), "RGB f, fy, fy/f-1 (1e-4)", round(cam["f"], 2), round(cam["fy"], 2), round((cam["fy"]/cam["f"]-1)*1e4, 2)); Q[s] = np.zeros(9)
        with Pool(12) as p: a = np.array(p.map(one, D))
        out[s] = a.tolist()
        for lab, x, y in (("y stretch on forward speed", a[:, 1], a[:, 2]), ("shear on sideways speed", a[:, 0], a[:, 3])):
            X = np.c_[x, np.ones(len(x))]; k = np.ones(len(x), bool)
            for _ in range(8): c = np.linalg.lstsq(X[k], y[k], rcond=None)[0]; d = y-X @ c; k = np.abs(d) < 4*1.4826*np.median(np.abs(d[k]))
            se = np.sqrt(np.diag(np.linalg.inv(X[k].T @ X[k]))*d[k].var()); print(f"  {lab}: slope {c[0]*1e3:.1f} +- {se[0]*1e3:.1f} ms, at rest {c[1]:.2f} px, sd {d[k].std():.2f} px, x range {x.min():.0f}..{x.max():.0f} px/s, {k.sum()} of {len(k)}")
    json.dump(out, open("/w/results/stretch.json", "w"))
