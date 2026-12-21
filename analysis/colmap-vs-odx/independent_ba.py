"""Independent bundle adjustment (Gauss-Newton, points eliminated by Schur complement) on ODX's or COLMAP's tie points.

Same model, robust loss and RTK priors for both, so a difference that remains comes from the observations.
Also gives formal standard deviations for focal length and for the mean surface height.
  independent_ba.py          runs the set in CASES, writes /w/results/independent_ba.json
Camera: one focal, cx, cy, k1, k2, p1, p2 and optionally k3. Cauchy loss at 1 sigma-pixel scale. ENU frame.
"""
import sys, json
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from common import *
caps, ref = captures(), ref_lla()
ITERS = 60
KEYS = ["f", "cx", "cy", "k1", "k2", "p1", "p2", "k3"]; SC = np.array([1, 1, 1, 1e-3, 1e-3, 1e-4, 1e-4, 1e-3])

def load(src):
    if src == "odx":
        sys.path[:0] = ["/code/SuperBuild/install/bin/opensfm"]
        from opensfm import pymap
        m = read_odx("enu"); tm = pymap.TracksManager.instanciate_from_file("/odx/opensfm/tracks.csv")
        ids = {k: i for i, k in enumerate(m["pts"])}; X = np.array(list(m["pts"].values())); o = []
        for i, s in enumerate(m["names"]):
            for t, q in tm.get_shot_observations(s).items():
                if t in ids: o.append((i, ids[t], q.point[0] * W + W / 2, q.point[1] * W + H / 2))
        return m["names"], m["shots"], m["cam"], X, np.array(o)
    m = read_colmap(f"/w/sparse/{src}/0"); return m["names"], m["shots"], m["cam"], m["pts"], m["obs"]

def run(case):
    name, src, sig_scale, k3, thin, prior_axes = case
    names, shots, cam, X, o = load(src)
    if thin:                                    # keep only points seen by 3+ images, then a random share
        n = np.bincount(o[:, 1].astype(int), minlength=len(X)); keep = n >= 3
        keep &= np.random.default_rng(1).random(len(X)) < thin
        o = o[keep[o[:, 1].astype(int)]]; X = X[keep]; new = np.cumsum(keep) - 1; o[:, 1] = new[o[:, 1].astype(int)]
    R = np.array([shots[n][0] for n in names]); C = np.array([-shots[n][0].T @ shots[n][1] for n in names])
    P = rtk("enu", names, caps, ref); S = np.array([caps[n]["sigma"] for n in names]) * sig_scale * np.array(prior_axes)
    c = np.array([cam["f"]] + [cam.get(k, 0) for k in KEYS[1:]]); nk = 8 if k3 else 7
    if not k3 and abs(c[7]) > 0: c[7] = 0
    i, p, uv = o[:, 0].astype(int), o[:, 1].astype(int), o[:, 2:]
    Nc, Np = len(R), len(X); D = 6 * Nc + nk
    def proj(c, R, C, X):
        q = np.einsum("nij,nj->ni", R[i], X[p] - C[i]); return project(q, np.eye(3), np.zeros(3), dict(zip(KEYS, c))), q
    s0 = 1.0
    last = []
    for it in range(ITERS):
        u, q = proj(c, R, C, X); r = u - uv; e2 = (r ** 2).sum(1)
        if it: s0 = max(.3, np.sqrt(np.median(e2) / 1.386))      # observation sigma from the data
        w = 1 / (1 + e2 / (2 * s0) ** 2) / s0 ** 2
        # d(u,v)/dq by central difference in q, then chain rule
        cd = dict(zip(KEYS, c)); J = np.empty((len(q), 2, 3)); I3, z3 = np.eye(3), np.zeros(3)
        for a in range(3):
            d = np.zeros(3); d[a] = 1e-4; J[..., a] = (project(q + d, I3, z3, cd) - project(q - d, I3, z3, cd)) / 2e-4
        Ri = R[i]; Jx = J @ Ri; Jc = -Jx
        sk = np.zeros((len(q), 3, 3)); sk[:, 0, 1], sk[:, 0, 2], sk[:, 1, 2] = q[:, 2], -q[:, 1], q[:, 0]; sk -= np.swapaxes(sk, 1, 2)
        Jr = J @ sk                                                # left rotation update exp(w) R:  dq = w x q
        Jk = np.empty((len(q), 2, nk))
        for a in range(nk):
            h = SC[a] * 1e-2; cp, cm = c.copy(), c.copy(); cp[a] += h; cm[a] -= h
            Jk[..., a] = (project(q, I3, z3, dict(zip(KEYS, cp))) - project(q, I3, z3, dict(zip(KEYS, cm)))) / (2 * h) * SC[a]
        A = np.concatenate([Jr, Jc, Jk], 2); wA = A * w[:, None, None]; wX = Jx * w[:, None, None]
        V = np.zeros((Np, 3, 3)); np.add.at(V, p, np.swapaxes(wX, 1, 2) @ Jx); gX = np.zeros((Np, 3)); np.add.at(gX, p, np.einsum("nki,nk->ni", wX, r))
        V += np.eye(3) * 1e-9; Vi = np.linalg.inv(V)
        idx = np.concatenate([6 * i[:, None] + np.arange(6), np.broadcast_to(6 * Nc + np.arange(nk), (len(i), nk))], 1)
        U = np.zeros((D, D)); g = np.zeros(D)
        AA = np.swapaxes(wA, 1, 2) @ A; np.add.at(U, (idx[:, :, None], idx[:, None, :]), AA); np.add.at(g, idx, np.einsum("nki,nk->ni", wA, r))
        import scipy.sparse as sp
        Wb = np.swapaxes(wA, 1, 2) @ Jx                             # n x (6+nk) x 3
        n_, a_, b_ = Wb.shape
        Wm = sp.csr_matrix((Wb.ravel(), (np.repeat(idx.ravel(), 3), (3 * p[:, None, None] + np.arange(3)).repeat(a_, 1).ravel())), shape=(D, 3 * Np))
        Vb = sp.bsr_matrix((Vi, np.arange(Np), np.arange(Np + 1)), shape=(3 * Np, 3 * Np)).tocsr()
        Y = (Wm @ Vb).tocsr()
        k = (6 * np.arange(Nc)[:, None] + [3, 4, 5]).ravel(); U[k, k] += (1 / S ** 2).ravel(); g[k] += ((C - P) / S ** 2).ravel()
        Sc = U - (Y @ Wm.T).toarray(); b = -(g - Y @ gX.ravel()); dx = np.linalg.solve(Sc, b)
        dX = np.einsum("nij,nj->ni", Vi, -gX - (Wm.T @ dx).reshape(-1, 3))
        for a in range(Nc): R[a] = rodrigues(dx[6 * a:6 * a + 3]) @ R[a]
        C += dx[:6 * Nc].reshape(-1, 6)[:, 3:]; c[:nk] += dx[6 * Nc:] * SC[:nk]; X = X + np.clip(dX, -1, 1)
        last.append(float(c[0]))
        if it > 4 and np.abs(dx[6 * Nc:]).max() < 1e-3 and np.abs(dx[:6 * Nc]).max() < 1e-5: break
    Cov = np.linalg.inv(Sc); sf = np.sqrt(np.diag(Cov)[6 * Nc:]) * SC[:nk]
    # mean height of well-seen points inside the block and its formal sigma: h = m.X, X depends on dx through -Vi W^T
    n = np.bincount(p, weights=w * s0 ** 2, minlength=Np); lo, hi = P[:, :2].min(0), P[:, :2].max(0)
    good = (n > 2.5) & np.all((X[:, :2] > lo) & (X[:, :2] < hi), 1)
    m = np.zeros((Np, 3)); m[good, 2] = 1 / good.sum(); G = -(Y @ m.ravel()); sh = float(np.sqrt(G @ Cov @ G))
    u, _ = proj(c, R, C, X); e = np.linalg.norm(u - uv, axis=1); d = (C - P) * 1e3; ob = np.array([caps[x]["oblique"] for x in names])
    np.savez(f"/w/results/ba_{name}.npz", X=X[good])
    return name, dict(iterations=it + 1, f_change_last_5=round(last[-1] - last[-6], 4), observations=len(o), points=Np, sigma_px=round(float(s0), 3), median_err_px=round(float(np.median(e)), 3),
        f=round(float(c[0]), 2), f_sd=round(float(sf[0]), 2), cx=round(float(c[1]), 2), cy=round(float(c[2]), 2), cx_sd=round(float(sf[1]), 2), k=np.round(c[3:], 5).tolist(),
        surface_height_sd_cm=round(sh * 100, 2), cam_minus_rtk_std_mm=np.round(d.std(0), 1).tolist(),
        oblique_minus_nadir_height_mm=round(float(d[ob, 2].mean() - d[~ob, 2].mean()), 1) if ob.any() else None)

CASES = [  # name, tie points, RTK sigma scale, k3 free, share of points, per-axis scale
    ("colmap", "staged_enu_pp", 1, 0, .4, (1, 1, 1)), ("colmap_k3", "staged_enu_pp", 1, 1, .4, (1, 1, 1)),
    ("colmap_looseZ", "staged_enu_pp", 1, 0, .4, (1, 1, 20)),
    ("odx", "odx", 1, 0, 0, (1, 1, 1)), ("odx_k3", "odx", 1, 1, 0, (1, 1, 1)), ("odx_tight", "odx", .1, 1, 0, (1, 1, 1)),
    ("odx_looseZ", "odx", 1, 1, 0, (1, 1, 20)), ("nadir_colmap", "staged_nadir_pp", 1, 0, .4, (1, 1, 1))]
if __name__ == "__main__":
    out = {}
    from sparse_surface import test
    with ProcessPoolExecutor(5) as ex:
        for n, r in ex.map(run, CASES):
            r["surface_minus_odx_dsm"] = test(np.load(f"/w/results/ba_{n}.npz")["X"]); out[n] = r; print(n, json.dumps(r, default=float), flush=True)
    json.dump(out, open("/w/results/independent_ba.json", "w"), indent=1, default=float)
