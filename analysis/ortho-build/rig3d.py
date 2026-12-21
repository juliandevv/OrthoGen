"""Give every MS frame a 3D pose (roadmap 2.5) and test it.      rig3d.py  ->  /w/rig.json

RGB pixels are dropped onto the surface with the RGB camera, which gives ground points for the MS pixels they match
(work/band_60/m_corteva.npz). An MS camera sits where the RGB camera was 1.97 x the logged gap (about 55 ms) later, and
is turned by  R_band . R_capture:  R_capture from that capture's Green matches, R_band and a full lens correction
once per flight, tied through Green. Test: shared parts from every other capture, scored on the rest with
direct band-RGB matches (Green: on the half of its matches not used for R_capture). Same score as band_strategies.py.
"""
import json, os
import numpy as np
from multiprocessing import Pool
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from scipy.spatial.transform import Rotation as Ro
from geo import *
from band_rig import MS, load
B4 = ("G", "R", "RE", "NIR"); GAP = 1.97
cam, shots = load_cameras(); A, o = utm2enu(); S = Surface(0.10)

def mscam(b, q):
    """DJI's lens plus corrections: focal length, aspect, k1, k2, p1, p2, k3, principal point (thousandths of the frame)."""
    K, d = MS[b]; q = np.r_[q, np.zeros(9-len(q))]
    return dict(fx=K[0, 0]*(1+q[0]), fy=K[1, 1]*(1+q[0]+q[1]), cx=K[0, 2]+q[7]*1e3, cy=K[1, 2]+q[8]*1e3, d=tuple(np.array(d)+q[2:7]), w=MW, h=MH)
def centre(r, b):
    v = np.array([float(r["FlightYSpeed"]), float(r["FlightXSpeed"]), 0]); return shots[r["n"]][1] + v*GAP*r["dt_"+b]
def pix(P, r, b, rot, q):
    R = rot @ shots[r["n"]][0]; X = (P - centre(r, b)) @ R.T; c = mscam(b, q); x, y = X[:, 0]/X[:, 2], X[:, 1]/X[:, 2]; r2 = x*x+y*y
    k1, k2, p1, p2, k3 = c["d"]; s = 1+r2*(k1+r2*(k2+r2*k3))
    return np.c_[c["fx"]*(x*s+2*p1*x*y+p2*(r2+2*x*x))+c["cx"], c["fy"]*(y*s+2*p2*x*y+p1*(r2+2*y*y))+c["cy"]]
rv = lambda w: Ro.from_rotvec(np.asarray(w)*1e-3).as_matrix()          # mrad
def cells(p, e):
    i = np.minimum((p[:, 0]//(MW/3)).astype(int), 2)+3*np.minimum((p[:, 1]//(MH/3)).astype(int), 2)
    return [float(np.linalg.norm(np.median(e[i == k], 0))) for k in range(9) if (i == k).sum() >= 10]
SC = np.array([1e-3, 1e-3, 1e-2, 1e-2, 1e-3, 1e-3, 1e-2, 1e-2, 1e-2]); NQ = int(os.environ.get("NQ", 9)); SC = SC[:NQ]
def fit_shared(D, b, free_rot, x0=None):
    """D: [(P, px, r, base rotation)]. free_rot: a rotation per capture (Green); otherwise one for the flight."""
    n = len(D); nr = n if free_rot else 1; N = [len(d[0]) for d in D]
    def f(x):
        q = x[:NQ]*SC; return np.concatenate([(pix(P, r, b, rv(x[NQ+3*(i if free_rot else 0):][:3]) @ base, q)-px).ravel() for i, (P, px, r, base) in enumerate(D)])
    J = lil_matrix((2*sum(N), NQ+3*nr), dtype=int); J[:, :NQ] = 1; k = 0
    for i, m in enumerate(N): j = NQ+3*(i if free_rot else 0); J[k:k+2*m, j:j+3] = 1; k += 2*m
    s = least_squares(f, np.zeros(NQ+3*nr) if x0 is None else x0, jac_sparsity=J, loss="soft_l1", f_scale=.7, x_scale="jac"); return s.x[:NQ]*SC, s.x[NQ:].reshape(-1, 3)
def fit_rot(P, px, r, b, q):
    w = least_squares(lambda w: (pix(P, r, b, rv(w), q)-px).ravel(), np.zeros(3), loss="soft_l1", f_scale=.7).x; return w
def sub(n, m=250): return np.random.default_rng(0).permutation(n)[:m]

def prep(r):
    n = r["n"]; g = r["m_G-RGB"]; r["PG"] = ground(g[:, 2:], cam, *shots[n], S, A, o); r["pG"] = g[:, :2].astype(float)
    for b in B4[1:]:
        m = r[f"m_{b}-RGB"]
        if len(m) >= 10: r["P"+b], r["p"+b] = ground(m[:, 2:], cam, *shots[n], S, A, o), m[:, :2].astype(float)
    return r
def solve(train, every):
    """Shared parts from `train`; then rotations for `every` capture."""
    D = [(r["PG"][k], r["pG"][k], r, np.eye(3)) for r in train if (k := sub(len(r["PG"]))) is not None]
    qG, _ = fit_shared(D, "G", True); out = dict(q=dict(G=qG), R={"G": np.eye(3)}); W = {}
    for r in every: W[r["n"]] = fit_rot(r["PG"][::2], r["pG"][::2], r, "G", qG)
    out["W"] = W; cg = mscam("G", qG)
    for b in B4[1:]:
        D = []
        for r in train:
            m = r[f"m_{b}-G"]
            if len(m) < 30: continue
            k = sub(len(m)); Rg = rv(W[r["n"]]) @ shots[r["n"]][0]
            D.append((ground(m[k, 2:], cg, Rg, centre(r, "G"), S, A, o), m[k, :2].astype(float), r, rv(W[r["n"]])))
        q, w = fit_shared(D, b, False); out["q"][b] = q; out["R"][b] = rv(w[0])
    return out
def score(M, test):
    out = {}
    for b in B4:
        c, md = [], []
        for r in test:
            if "P"+b not in r: continue
            P, p = (r["PG"][1::2], r["pG"][1::2]) if b == "G" else (r["P"+b], r["p"+b])
            e = p - pix(P, r, b, M["R"][b] @ rv(M["W"][r["n"]]), M["q"][b]); c += cells(p, e); md.append(np.median(e, 0))
        c = np.array(c)*2.0                                               # MS px -> RGB px, as in band-geometry.md
        out[b] = dict(n_cells=len(c), median=round(float(np.median(c)), 2), p95=round(float(np.percentile(c, 95)), 2), max=round(float(c.max()), 2), mean_offset_ms_px=np.round(np.mean(md, 0), 2).tolist())
    return out

if __name__ == "__main__":
    R = [r for r in load("/band/m_corteva.npz") if r["pitch"] < -80]
    for r in R: r["n"] = r["stem"]+"_D.JPG"
    R = [r for r in R if r["n"] in shots]
    with Pool(12) as p: R = p.map(prep, R)
    print(len(R), "nadir captures")
    with Pool(2) as p: h, full = p.starmap(solve, [(R[::2], R), (R, R)])
    res = dict(held_out=score(h, R[1::2]))
    for b, v in res["held_out"].items(): print(" held out", b, v)
    for b in B4: print(b, "lens correction", np.round(full["q"][b], 5), "rotation to Green, deg", np.round(Ro.from_matrix(full["R"][b]).as_rotvec(degrees=True), 3))
    W = np.array([full["W"][r["n"]] for r in R])*.0573; print("RGB->Green rotation deg: mean", W.mean(0).round(3), "sd", W.std(0).round(3))
    poses = {}
    for r in R:
        for b in B4:
            c = mscam(b, full["q"][b]); poses[r["stem"]+SUF[b]] = dict(R=(full["R"][b] @ rv(full["W"][r["n"]]) @ shots[r["n"]][0]).tolist(), C=centre(r, b).tolist())
    json.dump(dict(lens_terms=NQ, test=res, cams={b: mscam(b, full["q"][b]) for b in B4}, poses=poses, rot_sd_deg=W.std(0).tolist()), open("/w/"+os.environ.get("RIG", "rig.json"), "w"), indent=1, default=lambda a: np.asarray(a).tolist())
