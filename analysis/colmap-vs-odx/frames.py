"""4x4 matrices that take our local ENU frame to a map frame (absolute coordinates, row-major, for PDAL).

  frames.py matrix odx    ODX's georeferenced frame: rigid, fitted on ODX's own cameras in both of its files
  frames.py matrix utm    true UTM 17N, as an affine fitted over the block (within about 1.5 mm)
  frames.py report        how the two differ, and which one ODX's sparse points follow
"""
import sys, json
import numpy as np
from common import *
ref = ref_lla()

def affine(P, Q):
    M, *_ = np.linalg.lstsq(np.c_[P, np.ones(len(P))], Q, rcond=None); return M.T

def rigid(P, Q):
    p, q = P - P.mean(0), Q - Q.mean(0); U, _, Vt = np.linalg.svd(q.T @ p)
    R = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt
    return np.c_[R, Q.mean(0) - R @ P.mean(0)]

def matrix(kind):
    if kind == "odx":
        a, b = read_odx("enu"), read_odx("utm"); n = a["names"]
        M = rigid(centres(a, n), centres(b, n))
    else:
        g = np.stack(np.meshgrid(np.linspace(-120, 160, 8), np.linspace(-120, 120, 8), [170, 190, 230]), -1).reshape(-1, 3)
        M = affine(g, enu_to_utm(g, ref))
    M = np.vstack([M, [0, 0, 0, 1]]); M[:3, 3] += OFFSET
    return M

if __name__ == "__main__":
    if sys.argv[1] == "matrix":
        print(" ".join(repr(float(x)) for x in matrix(sys.argv[2]).ravel()))
    else:
        a, b = read_odx("enu"), read_odx("utm"); k = [i for i in a["pts"] if i in b["pts"]]
        A = affine(np.array([a["pts"][i] for i in k]), np.array([b["pts"][i] for i in k]))
        s = np.linalg.svd(A[:, :3])[1]
        o, u = matrix("odx"), matrix("utm")
        c = np.array([[x, y, 180, 1.] for x in (-80, 0, 120) for y in (-80, 0, 80)])
        d = (c @ o.T - c @ u.T)[:, :3] * 100
        r = dict(points_in_both=len(k), odx_points_scale_ppm=((s - 1) * 1e6).round(1).tolist(),
                 odx_minus_true_utm_cm={f"E{x[0]:.0f} N{x[1]:.0f}": y.round(2).tolist() for x, y in zip(c, d)})
        print(json.dumps(r, indent=1)); json.dump(r, open("/w/results/frames.json", "w"), indent=1)
