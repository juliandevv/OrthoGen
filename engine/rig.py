"""A 3D pose for every MS frame -> rig.json.   rig.py [lens terms to refit, to skip the choice]
RGB pixels are dropped onto the surface with the RGB camera, which gives ground points for the MS pixels they match. The MS
camera sits where the RGB camera was DELAY seconds later, moves on while its rows are read (lib.py), and is turned by R_band . R_capture: R_capture from that capture's Green matches; R_band and a lens correction once per flight,
tied through Green, plus a small turn of each band against Green per capture. The lens starts from the test block's; how much of it to refit (focal length, which changes per flight; 3 terms; all 9) is whatever scores
best on captures the fit hasn't seen, so a flight with few matches can't bend it. Test: shared parts from every other capture, scored on the rest with direct
band-RGB matches (Green: the half of its matches not used for R_capture), as the median offset per cell of a 3 x 3 image grid."""
import sys
from multiprocessing import Pool
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from scipy.spatial.transform import Rotation as Ro
from lib import *
F = load("frames.json"); cam, shots = cameras(); fr = frame(); S = Surface(.10); NQ = (int(sys.argv[1]),) if len(sys.argv) > 1 else (1, 3, 9); SC = np.array([1e-3, 1e-3, 1e-2, 1e-2, 1e-3, 1e-3, 1e-2, 1e-2, 1e-2])
BASE = json.load(open("/engine/calib.json"))["ms"]                     # focal length, aspect, k1, k2, p1, p2, k3, principal point (px/1000)
with np.load(W/"matches.npz") as q: Z = {k: q[k] for k in q.files}
CAP = [n for n in shots if F["captures"][n]["mapped"]]

def mscam(b, q):
    c = BASE[b]; q = np.r_[q, np.zeros(9-len(q))]; return {**c, "fx": c["fx"]*(1+q[0]), "fy": c["fy"]*(1+q[0]+q[1]), "cx": c["cx"]+q[7]*1e3, "cy": c["cy"]+q[8]*1e3, "d": np.array(c["d"])+q[2:7]}
def vel(n): return np.array([*F["captures"][n]["vel"], 0.])
def centre(n): return shots[n][1] + vel(n)*DELAY
def pix(P, n, b, rot, q): R = rot @ shots[n][0]; return np.stack(lens_moving(*((P-centre(n)) @ R.T).T, mscam(b, q), R @ vel(n)), -1)
rv = lambda w: Ro.from_rotvec(np.asarray(w)*1e-3).as_matrix()            # mrad
def cells(p, e):
    i = np.minimum((p[:, 0]//(MW/3)).astype(int), 2)+3*np.minimum((p[:, 1]//(MH/3)).astype(int), 2); return [float(np.linalg.norm(np.median(e[i == k], 0))) for k in range(9) if (i == k).sum() >= 10]
def fit_shared(D, b, each, nq):
    """D: [(ground points, pixels, capture, rotation so far)]. each: a rotation per capture (Green), else one for the flight. nq lens terms."""
    n = len(D); L = [len(d[0]) for d in D]; J = lil_matrix((2*sum(L), nq+3*(n if each else 1)), dtype=int); J[:, :nq] = 1; k = 0
    for i, m in enumerate(L): j = nq+3*(i if each else 0); J[k:k+2*m, j:j+3] = 1; k += 2*m
    def f(x): return np.concatenate([(pix(P, c, b, rv(x[nq+3*(i if each else 0):][:3]) @ R0, x[:nq]*SC[:nq])-p).ravel() for i, (P, p, c, R0) in enumerate(D)])
    x = least_squares(f, np.zeros(J.shape[1]), jac_sparsity=J, loss="soft_l1", f_scale=.7, x_scale="jac").x; return x[:nq]*SC[:nq], x[nq:nq+3]
def fit_rot(P, p, n, q, b="G", R0=np.eye(3)): return least_squares(lambda w: (pix(P, n, b, rv(w) @ R0, q)-p).ravel(), np.zeros(3), loss="soft_l1", f_scale=.7).x
sub = lambda n, m=250: np.random.default_rng(0).permutation(n)[:m]

def prep(n):
    r = {}
    for b in BANDS:
        m = Z[f"{n}|{b}-RGB"]
        if len(m) >= 10: r[b] = (ground(m[:, 2:], cam, *shots[n], S, fr), m[:, :2].astype(float))
    return n, r
def solve(train, step, nq):
    """Shared parts from `train` (at most 60 captures), then a rotation for every capture from every step-th Green match."""
    train = [n for n in train if len(G[n].get("G", ((),))[0]) >= 60]; train = train[::max(1, -(-len(train)//60))]; k = {n: sub(len(G[n]["G"][0])) for n in train}
    q = {}; R = {"G": np.eye(3)}; E = {b: {} for b in BANDS}; q["G"], _ = fit_shared([(G[n]["G"][0][k[n]], G[n]["G"][1][k[n]], n, np.eye(3)) for n in train], "G", True, nq)
    Q = {n: fit_rot(G[n]["G"][0][::step], G[n]["G"][1][::step], n, q["G"]) for n in CAP if len(G[n].get("G", ((),))[0]) >= 30}; mid = np.median(list(Q.values()), 0); weak = [n for n in CAP if n not in Q]; Q.update({n: mid for n in weak}); cg = mscam("G", q["G"])
    for b in BANDS:
        D = []; on_green = lambda n, m, i: (ground(m[i, 2:], cg, rv(Q[n]) @ shots[n][0], centre(n) + np.outer(row_time(m[i, 3], cg), vel(n)), S, fr), m[i, :2].astype(float), n, rv(Q[n]))
        for n in train if b != "G" else []:
            m = Z[f"{n}|{b}-G"]
            if len(m) >= 30: D.append(on_green(n, m, sub(len(m))))
        if D:
            q[b], w = fit_shared(D, b, False, nq); R[b] = rv(w)
            for n in CAP:                                               # bands drift against Green while the drone is in the air, by up to 0.05 deg
                m = Z[f"{n}|{b}-G"]
                if len(m) >= 60 and n not in weak: P, p, _, g = on_green(n, m, sub(len(m), 600)); E[b][n] = fit_rot(P, p, n, q[b], b, R[b] @ g)
    return dict(q=q, R=R, W=Q, weak=weak, E=E)
def turn(M, n, b): return rv(M["E"][b].get(n, np.zeros(3))) @ M["R"][b] @ rv(M["W"][n])          # RGB -> band
def score(M, test):
    out = {}
    for b in BANDS:
        c = []
        for n in test:
            if b in G[n]: P, p = G[n][b]; P, p = (P[1::2], p[1::2]) if b == "G" else (P, p); c += cells(p, p-pix(P, n, b, turn(M, n, b), M["q"][b]))
        out[b] = st(np.array(c)/F["cams"][b]["fx"]*F["height"]*100)
    return out
if __name__ == "__main__":
    with Pool(12) as p: G = dict(p.map(prep, CAP))
    with Pool(3) as p: half = dict(zip(NQ, p.starmap(solve, [(CAP[::2], 2, k) for k in NQ])))
    tried = {k: score(m, CAP[1::2]) for k, m in half.items()}; cost = {k: np.mean([v["p95"] for v in t.values() if v["n"] >= 9]) for k, t in tried.items()}; nq = next(k for k in NQ if cost[k] <= 1.05*min(cost.values()))
    print("lens terms refitted -> mean held-out p95, cm:", {k: round(float(v), 2) for k, v in cost.items()}, "-> using", nq); held = tried[nq]; full = solve(CAP, 1, nq); W_ = np.array([full["W"][n] for n in CAP])*.0573
    for b in BANDS: print(f"{b:3s} held-out offset, cm: {held[b]} | lens change {np.round(full['q'][b], 5)} | rotation to Green, deg {np.round(Ro.from_matrix(full['R'][b]).as_rotvec(degrees=True), 3)}")
    print("RGB -> Green rotation, deg: mean", W_.mean(0).round(3), "sd", W_.std(0).round(3), "| captures on the flight's mean rotation:", len(full["weak"]))
    dump(dict(held_out_cm=held, lens_terms=nq, tried=tried, weak=full["weak"], rotation_sd_deg=W_.std(0), cams={b: mscam(b, full["q"][b]) for b in BANDS}, poses={n: {b: dict(R=turn(full, n, b) @ shots[n][0], C=centre(n), v=vel(n)) for b in BANDS} for n in CAP}), "rig.json")
