"""Where does the COLMAP-ODX height difference come from: the cameras or the image points?
Triangulate each tool's tie points (3+ images) with each tool's cameras held fixed, and compare surfaces with ODX's DSM.
Also moves one camera parameter group at a time from ODX to COLMAP. Writes /w/results/swap_cameras.json"""
import sys, json
import numpy as np
from common import *
from independent_ba import load
from sparse_surface import test
RUN = sys.argv[1] if len(sys.argv) > 1 else "inc_enu_pp"
src = {"odx": load("odx"), "colmap": load(RUN)}
names = sorted(src["odx"][0])

def tri(o_src, shots, cam):
    n0, _, _, X, o = src[o_src]; i, p, uv = o[:, 0].astype(int), o[:, 1].astype(int), o[:, 2:]
    k = np.bincount(p, minlength=len(X))[p] >= 3; i, p, uv = i[k], p[k], uv[k]
    R = np.array([shots[n][0] for n in n0]); t = np.array([shots[n][1] for n in n0])
    X = X.copy(); X += 0; I3, z3 = np.eye(3), np.zeros(3)
    for it in range(12):
        q = np.einsum("nij,nj->ni", R[i], X[p]) + t[i]; r = project(q, I3, z3, cam) - uv
        w = 1 / (1 + (r ** 2).sum(1) / 4)
        J = np.empty((len(q), 2, 3))
        for a in range(3):
            d = np.zeros(3); d[a] = 1e-4; J[..., a] = (project(q + d, I3, z3, cam) - project(q - d, I3, z3, cam)) / 2e-4
        J = J @ R[i]; wJ = J * w[:, None, None]
        A = np.zeros((len(X), 3, 3)); b = np.zeros((len(X), 3))
        np.add.at(A, p, np.swapaxes(wJ, 1, 2) @ J); np.add.at(b, p, np.einsum("nki,nk->ni", wJ, r))
        used = np.unique(p); X[used] -= np.clip(np.linalg.solve(A[used] + np.eye(3) * 1e-9, b[used][..., None])[..., 0], -2, 2)
    e = np.linalg.norm(r, axis=1); good = np.bincount(p, weights=e < 4, minlength=len(X)) >= 3
    return X, good, float(np.median(e))

def ground_scale(a, d):
    """Horizontal scale of the ground, COLMAP's cameras against ODX's, from the shift of the same points."""
    ok = np.linalg.norm(d - np.median(d, 0), axis=1) < .1; x, y = (a[ok, :2] - a[ok, :2].mean(0)).T
    F = np.r_[np.c_[np.ones_like(x), 0*x, x, -y], np.c_[0*x, np.ones_like(x), y, x]]
    return round(float(np.linalg.lstsq(F, np.r_[d[ok, 0], d[ok, 1]], rcond=None)[0][2] * 1e6), 1)

O, C = (src["odx"][1], src["odx"][2]), (src["colmap"][1], src["colmap"][2]); out = {}
def rec(k, o_src, shots, cam):
    X, g, e = tri(o_src, shots, cam); out[k] = dict(median_err_px=round(e, 3), **test(X[g])); print(f"{k:58s}", json.dumps(out[k], default=float), flush=True); return X, g
XO = {}
for o_src in ("odx", "colmap"):
    a, ga = rec(f"{o_src} points, ODX cameras", o_src, *O); b, gb = rec(f"{o_src} points, COLMAP cameras", o_src, *C)
    g = ga & gb; d = (b - a)[g]; out[f"{o_src} points: same point, COLMAP minus ODX cameras"] = v = dict(n=int(g.sum()), median_dz_cm=round(float(np.median(d[:, 2]) * 100), 2), nmad_dz_cm=round(float(mad(d[:, 2]) * 100), 2), median_dxy_cm=np.round(np.median(d[:, :2], 0) * 100, 2).tolist(), ground_scale_ppm=ground_scale(a[g], d))
    print("   same points, camera change only:", v)
lens = lambda a, b, keys: {**a, **{k: b.get(k, 0) for k in keys}}
rec("colmap points, ODX poses, COLMAP intrinsics", "colmap", O[0], C[1])
rec("colmap points, COLMAP poses, ODX intrinsics", "colmap", C[0], O[1])
json.dump(out, open("/w/results/swap_cameras.json", "w"), indent=1, default=float)
