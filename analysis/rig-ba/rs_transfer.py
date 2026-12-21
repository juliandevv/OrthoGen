"""Can a lens be carried between flights?  Fit on the other flights, use on this one, with or without T, and with or without this flight's own
focal length (one number, from 12 of its captures).  Also: do the bands show the same turning during readout as Green?   -> /w/results/rs_transfer.json"""
import sys
from rs import *
from scipy.optimize import minimize_scalar
from multiprocessing import Pool
T0, D0 = .0285, .0266
def job(a):
    s, D, T, own_f = a; tr = sum((D[t] for t in D if t != s), []); te = D[s][1::2]; Dd = D0 if T else None
    M = fit(tr, "G", ("lens",), Dfix=Dd, Tfix=T, f_site=own_f); q = np.mean(list(M["q"].values()), 0); df = 0.
    if own_f:
        few = D[s][::max(1, len(D[s])//12)][:12]
        def cost(d):
            N = dict(q={None: q+np.r_[d*1e-3, np.zeros(8)]}, D=Dd, T=T); return np.mean([np.minimum(np.abs(r["p"][::2]-pix(r["P"][::2], r["p"][::2], r, "G", rv(rot(r, N)), N["q"][None], Dd, T)), 2).mean() for r in few])
        df = minimize_scalar(cost, bounds=(-6, 6), method="bounded", options=dict(xatol=.02)).x; q = q+np.r_[df*1e-3, np.zeros(8)]
    return f"{s} | T {T*1e3:.1f} | {'own focal' if own_f else 'nothing of its own'}", dict(score=score(te, dict(q={None: q}, D=Dd, T=T)), f_by_flight={k: round(float(v[0])*1e3, 2) for k, v in M["q"].items()}, own_f=round(float(q[0])*1e3, 2), aspect=round(float(q[1])*1e3, 2))
def turn(r):
    q = Q[r["site"]]; o = []
    for b in ("G", "R", "RE"):
        P, p = (r["P"], r["p"]) if b == "G" else (r.get("P"+b), r.get("p"+b))
        if P is None or len(p) < 80: return None
        f = lambda w: (pix(P, p, r, b, rv(w[:3]), np.array(q[b][:9]), D0, T0, w[3:])-p).ravel(); o.append(least_squares(f, np.zeros(6), loss="soft_l1", f_scale=.7).x[3:])
    return np.array(o)
Q = {}
if __name__ == "__main__":
    sites = sys.argv[1:] or SITES; out = {}; L = json.load(open("/w/results/rs_bands.json"))
    for s in sites: Q[s] = L[s+" T"]["lens"]
    print("lens per flight with T modelled, x1e3 [f, aspect, k1, k2, p1, p2, k3, cx, cy], then rotation to Green, mrad")
    for b in B4: [print(f"  {b:3s} {s:8s}", np.round(np.r_[np.array(Q[s][b][:9])*1e3, Q[s][b][9:]], 2).tolist()) for s in sites]
    with Pool(12) as p:
        D = dict(zip(sites, [a[0] for a in p.map(load_site, sites)]))
        for k, v in p.imap(job, [(s, D, T, o) for s in sites for T in (0., T0) for o in (False, True)], chunksize=1): out[k] = v; print(k, v, flush=True)
        for s in sites:
            t = np.array([a for a in p.map(turn, D[s]) if a is not None])
            if len(t) > 8: c = {b: [round(float(np.corrcoef(t[:, 0, j], t[:, i, j])[0, 1]), 2) for j in range(3)] for i, b in ((1, "R"), (2, "RE"))}; out["turn_corr_"+s] = c; print(s, len(t), "turning in Green vs in", c, "sd mrad", t.std(0).round(2).tolist())
    json.dump(out, open("/w/results/rs_transfer.json", "w"), indent=1)
