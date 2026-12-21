"""Shared code: matches on the ground, and an MS camera that moves while its rows are read out.

An MS row at height y in the frame (-.5 top .. +.5 bottom) is taken from  C_rgb + v * (logged gap + D + y * T).
D is extra delay at mid-frame, T the readout time (negative: the bottom row is read first), both in seconds, v the speed
tag. Then a rotation per capture and a lens correction (rig3d.py's 9 terms). T = 0, D = .97 x gap is what rig3d.py does.
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from scipy.spatial.transform import Rotation as Ro
import cv2; cv2.setNumThreads(0)
from common import read_colmap
from band_rig import MS
MW, MH = 2592, 1944; B4 = ("G", "R", "RE", "NIR"); SITES = ("corteva", "site2", "site3", "site4")
SC = np.array([1e-3, 1e-3, 1e-2, 1e-2, 1e-3, 1e-3, 1e-2, 1e-2, 1e-2])
SOLVE = dict(corteva="/colmap/sparse/inc_enu_pp/0", site2="/band/site2/sparse/rgb/0", site3="/w/site3/sparse/0", site4="/w/site4/sparse/0")

def surface(X, res=1.0):
    """Sparse points -> height grid: median per cell, holes filled from the nearest cell."""
    from scipy.ndimage import distance_transform_edt, median_filter
    lo = np.percentile(X[:, :2], .2, 0)-60; hi = np.percentile(X[:, :2], 99.8, 0)+60; n = ((hi-lo)/res).astype(int)+1
    X = X[np.all((X[:, :2] > lo) & (X[:, :2] < hi), 1)]; ij = ((X[:, :2]-lo)/res).astype(int); k = ij[:, 0]*n[1]+ij[:, 1]; o = np.lexsort((X[:, 2], k)); k, z = k[o], X[o, 2]
    u, s, c = np.unique(k, return_index=True, return_counts=True); g = np.full(n[0]*n[1], np.nan); g[u] = z[s+c//2]; g = g.reshape(n)
    i = distance_transform_edt(np.isnan(g), return_distances=False, return_indices=True); return lo, res, median_filter(g[tuple(i)], 5).astype(np.float32)
def drop(px, c, R, C, S, it=8):
    """RGB pixels (OpenCV) -> ground points on the surface."""
    K = np.array([[c["f"], 0, c["cx"]-.5], [0, c["fy"], c["cy"]-.5], [0, 0, 1.]]); q = cv2.undistortPointsIter(np.float64(px).reshape(-1, 1, 2), K, np.array([c[k] for k in ("k1", "k2", "p1", "p2")]), None, None, (3, 60, 1e-12))[:, 0]
    d = np.c_[q, np.ones(len(q))] @ R; lo, res, g = S; z = np.full(len(d), float(np.median(g)))
    for _ in range(it):
        P = C + d*((z-C[2])/d[:, 2])[:, None]; i = np.clip((P[:, :2]-lo)/res-.5, 0, np.array(g.shape)-1.01); a = i.astype(int); f = i-a
        z = (g[a[:, 0], a[:, 1]]*(1-f[:, 0])+g[a[:, 0]+1, a[:, 1]]*f[:, 0])*(1-f[:, 1])+(g[a[:, 0], a[:, 1]+1]*(1-f[:, 0])+g[a[:, 0]+1, a[:, 1]+1]*f[:, 0])*f[:, 1]
    return C + d*((z-C[2])/d[:, 2])[:, None]
def load_site(s):
    f = Path(f"/w/m_{s}.npz"); f = f if f.exists() else next(Path("/band").glob(f"m_{s}*.npz")); m = read_colmap(SOLVE[s]); shots = {k.split("/")[-1][:-6]: v for k, v in m["shots"].items()}; S = surface(m["pts"]); out = []
    for r in np.load(f, allow_pickle=True)["R"]:
        if "error" in r or float(r["GimbalPitchDegree"]) > -80 or r["stem"] not in shots or len(r["m_G-RGB"]) < 60: continue
        R, t = shots[r["stem"]]; C = -R.T @ t; g = r["m_G-RGB"]; v = np.array([float(r["FlightYSpeed"]), float(r["FlightXSpeed"]), 0])
        q = dict(site=s, n=r["stem"], R=R, C=C, v=v, dt=float(r["dt_G"]), P=drop(g[:, 2:], m["cam"], R, C, S), p=g[:, :2].astype(float), prgb=g[:, 2:]); q["h"] = float(C[2]-np.median(q["P"][:, 2])); q["vb"] = R @ v
        for b in B4[1:]:
            if len(r[f"m_{b}-RGB"]) >= 10: q["P"+b], q["p"+b] = drop(r[f"m_{b}-RGB"][:, 2:], m["cam"], R, C, S), r[f"m_{b}-RGB"][:, :2].astype(float)
            q["g"+b] = r[f"m_{b}-G"]
        q["S"] = S; out.append(q)
    return out, m["cam"]

rv = lambda w: Ro.from_rotvec(np.asarray(w)*1e-3).as_matrix()                                      # mrad
def lens(b, q):
    K, d = MS[b]; k = np.array(d)+q[2:7]; return K[0, 0]*(1+q[0]), K[1, 1]*(1+q[0]+q[1]), K[0, 2]+q[7]*1e3, K[1, 2]+q[8]*1e3, k
def proj(X, b, q):
    fx, fy, cx, cy, (k1, k2, p1, p2, k3) = lens(b, q); x, y = X[:, 0]/X[:, 2], X[:, 1]/X[:, 2]; r2 = x*x+y*y; s = 1+r2*(k1+r2*(k2+r2*k3))
    return np.c_[fx*(x*s+2*p1*x*y+p2*(r2+2*x*x))+cx, fy*(y*s+2*p2*x*y+p1*(r2+2*y*y))+cy]
def ycol(p): return (p[:, 1]+.5)/MH-.5
def gap(r, D): return r["dt"]*1.97 if D is None else r["dt"]+D
def pix(P, p, r, b, W, q, D, T, w1=None):
    """p: the measured pixels, used only for their row. D None: 1.97 x the logged gap."""
    y = ycol(p); X = (P-r["C"]-r["v"]*(gap(r, D)+y*T)[:, None]) @ r["R"].T @ W.T
    if w1 is not None: X = X+np.cross(np.asarray(w1)*1e-3*y[:, None], X)                           # turning during the readout
    return proj(X, b, q)
def cells(p, e):
    i = np.minimum((p[:, 0]//(MW/3)).astype(int), 2)+3*np.minimum((p[:, 1]//(MH/3)).astype(int), 2)
    return [2*float(np.linalg.norm(np.median(e[i == k], 0))) for k in range(9) if (i == k).sum() >= 10]   # RGB px, as band-geometry.md
def stat(c): c = np.asarray(c); return [round(float(np.median(c)), 2), round(float(np.percentile(c, 95)), 2), len(c)]

def fit(D_, b, free=("lens", "D", "T"), rate=False, Dfix=None, Tfix=0., per_site=False, f_site=False, m=200, base=None, groups=None, q0=None):
    """D_: captures, using (P, p) keys in base or Green's even matches. One rotation per capture, or per group if given. -> q {site or None: 9}, D, T (s), rotations, sd of D and T"""
    rng = np.random.default_rng(0); I, Ps, ps = [], [], []
    for i, r in enumerate(D_):
        P, p = (r["P"][::2], r["p"][::2]) if base is None else base[i][:2]; k = rng.permutation(len(P))[:m]; I.append(np.full(len(k), i)); Ps.append(P[k]); ps.append(p[k])
    I, Ps, ps = map(np.concatenate, (I, Ps, ps)); n = len(D_); sites = sorted({r["site"] for r in D_}) if per_site else [None]; sx = np.array([sites.index(r["site"]) if per_site else 0 for r in D_])
    grp = np.arange(n) if groups is None else np.asarray(groups); ng = grp.max()+1; NL = 9*len(sites) if "lens" in free else 0; R0 = np.array([r["R"] if base is None else base[i][2] @ r["R"] for i, r in enumerate(D_)])
    fs = sorted({r["site"] for r in D_}); fx_ = np.array([fs.index(r["site"]) for r in D_]); NF = len(fs) if f_site else 0      # f_site: one lens, but a focal length per flight
    C = np.array([r["C"] for r in D_]); v = np.array([r["v"] for r in D_]); dt = np.array([r["dt"] for r in D_]); y = ycol(ps); kr = 6 if rate else 3
    K0, d0 = MS[b]; base_q = np.zeros(9) if q0 is None else q0
    def f(x):
        q = (x[:NL].reshape(-1, 9)*SC if NL else np.zeros((1, 9))+base_q)[sx][I]
        if NF: q[:, 0] += x[-NF:][fx_][I]*1e-3
        D = x[NL]*1e-2 if "D" in free else Dfix; T = x[NL+1]*1e-2 if "T" in free else Tfix; w = x[NL+2:len(x)-NF].reshape(-1, kr)[grp]
        g = dt*1.97 if D is None else dt+D; X = np.einsum("nij,nj->ni", R0[I], Ps-C[I]-v[I]*(g[I]+y*T)[:, None]); X = np.einsum("nij,nj->ni", Ro.from_rotvec(w[:, :3]*1e-3).as_matrix()[I], X)
        if rate: X = X+np.cross(w[I, 3:]*1e-3*y[:, None], X)
        px, py = X[:, 0]/X[:, 2], X[:, 1]/X[:, 2]; r2 = px*px+py*py; k1, k2, p1, p2, k3 = (np.array(d0)+q[:, 2:7]).T; s = 1+r2*(k1+r2*(k2+r2*k3))
        e = np.c_[K0[0, 0]*(1+q[:, 0])*(px*s+2*p1*px*py+p2*(r2+2*px*px))+K0[0, 2]+q[:, 7]*1e3, K0[1, 1]*(1+q[:, 0]+q[:, 1])*(py*s+2*p2*px*py+p1*(r2+2*py*py))+K0[1, 2]+q[:, 8]*1e3]-ps
        return np.r_[e.ravel(), x*1e-3]                                                             # tiny pull to zero keeps unused columns harmless
    N = len(I); nx = NL+2+kr*ng+NF; J = lil_matrix((2*N+nx, nx), dtype=np.int8); rows = np.arange(2*N); cap = np.repeat(I, 2)
    for j in range(9 if NL else 0): J[rows, 9*sx[cap]+j] = 1
    J[:2*N, NL:NL+2] = 1
    for j in range(kr): J[rows, NL+2+kr*grp[cap]+j] = 1
    if NF: J[rows, nx-NF+fx_[cap]] = 1
    J[np.arange(nx)+2*N, np.arange(nx)] = 1; s = least_squares(f, np.zeros(nx), jac_sparsity=J, loss="soft_l1", f_scale=.7, x_scale="jac", max_nfev=40)
    H = (s.jac.T @ s.jac).toarray(); e = s.fun[:2*N]; sd = np.sqrt(np.diag(np.linalg.inv(H)))*1.4826*np.median(np.abs(e))*1e-2
    q = {k: (s.x[9*i:9*i+9]*SC if NL else base_q) for i, k in enumerate(sites)}
    if NF: q = {k: q[None]+np.r_[s.x[nx-NF+i]*1e-3, np.zeros(8)] for i, k in enumerate(fs)}
    return dict(q=q, D=s.x[NL]*1e-2 if "D" in free else Dfix, T=s.x[NL+1]*1e-2 if "T" in free else Tfix, w=s.x[NL+2:nx-NF].reshape(-1, kr), sd=(float(sd[NL]), float(sd[NL+1])), rms=float(1.4826*np.median(np.abs(e))))
def ql(M, r): return M["q"].get(r["site"], M["q"].get(None))
def rot(r, M, rate=False, P=None, p=None):
    P, p = (r["P"][::2], r["p"][::2]) if P is None else (P, p); q = ql(M, r)
    f = lambda w: (pix(P, p, r, "G", rv(w[:3]), q, M["D"], M["T"], w[3:] if rate else None)-p).ravel()
    return least_squares(f, np.zeros(6 if rate else 3), loss="soft_l1", f_scale=.7).x
def score(test, M, rate=False):
    """Green: rotation from the even matches, scored on the odd ones."""
    c = []
    for r in test: w = rot(r, M, rate); P, p = r["P"][1::2], r["p"][1::2]; c += cells(p, p-pix(P, p, r, "G", rv(w[:3]), ql(M, r), M["D"], M["T"], w[3:] if rate else None))
    return stat(c)
