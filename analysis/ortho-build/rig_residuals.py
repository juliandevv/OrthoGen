"""What is left between the MS bands and RGB: lens (the same in every capture) or pose (different per capture)?   rig_residuals.py"""
import rig3d as G
from rig3d import *
R = [r for r in load("/band/m_corteva.npz") if r["pitch"] < -80]
for r in R: r["n"] = r["stem"]+"_D.JPG"
R = [r for r in R if r["n"] in shots]
with Pool(10) as p: R = p.map(prep, R)
M = solve(R, R); NX, NY = 6, 5
def grid(b, src):
    out = []
    for r in R:
        P, p = (r["PG"], r["pG"]) if b == "G" else (r.get("P"+b), r.get("p"+b))
        g = np.full((NY, NX, 2), np.nan)
        if P is not None:
            e = p-pix(P, r, b, M["R"][b] @ rv(M["W"][r["n"]]), M["q"][b]); i, j = (p[:, 0]//(MW/NX)).astype(int), (p[:, 1]//(MH/NY)).astype(int)
            for y in range(NY):
                for x in range(NX):
                    k = (i == x) & (j == y)
                    if k.sum() >= 8: g[y, x] = np.median(e[k], 0)
        out.append(g)
    return np.array(out)
for b in B4:
    g = grid(b, 0); m = np.nanmedian(g, 0); s = lambda a: np.nanpercentile(np.linalg.norm(a, axis=-1), (50, 95)).round(2)
    print(f"\n{b}: cells {np.isfinite(g[..., 0]).sum()}  residual MS px 50/95%: all {s(g)}, after removing the pattern common to all captures {s(g-m)}, the pattern itself {s(m)}")
    print(" common pattern dx\n", m[..., 0].round(2), "\n common pattern dy\n", m[..., 1].round(2))
    if b == "G":
        X, Y = np.meshgrid(np.linspace(-1, 1, NX), np.linspace(-1, 1, NY)); K = np.array([np.r_[np.nanmean(q[..., 0]), np.nanmean(q[..., 1])] for q in g-m]); print(" per-capture mean offset sd", K.std(0).round(3))
        A_ = np.c_[np.ones(NX*NY), X.ravel(), Y.ravel()]; r_ = []
        for q in g-m:
            f = np.isfinite(q[..., 0]).ravel(); c = np.linalg.lstsq(A_[f], q.reshape(-1, 2)[f], rcond=None)[0]; r_.append(np.r_[c.ravel(), np.nanpercentile(np.linalg.norm(q.reshape(-1, 2)[f]-A_[f] @ c, axis=1), 95)])
        r_ = np.array(r_); print(" per-capture linear terms sd (offset, d/dx, d/dy) x (dx, dy):", r_[:, :6].std(0).round(3), "| p95 left after them", np.median(r_[:, 6]).round(2)); print(" alternate captures' d/dy dy:", r_[:16, 5].round(2))
