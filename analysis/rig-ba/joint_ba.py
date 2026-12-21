"""One adjustment for RGB and Green: poses (RTK priors), RGB lens, points seen in RGB and Green, a Green rig (rotation, lens, gap D, readout T).
Gauss-Newton with the points eliminated, as colmap-vs-odx/independent_ba.py.   joint_ba.py [sites]  -> /w/results/joint_ba.json

COLMAP's tie points get a Green pixel where three band matches lie within 90 RGB px: a smooth map RGB -> Green per capture plus what those three still show. Only even matches of even captures
enter, so the other captures are held out. Cases: with and without the obliques, RGB alone or with Green, and RGB's own readout time freed.
Heights are compared point by point with the RGB-only solve that has the obliques.
"""
import sys
import scipy.sparse as sp
from scipy.spatial import cKDTree
from rs import *
from common import captures, ref_lla, lla_to_enu
from multiprocessing import Pool
import rs
RW, RH = 5280, 3956; T0, D0 = .0285, .0266
KS = np.array([1, 1, 1, 1e-3, 1e-3, 1e-4, 1e-4, 1.]); GS = np.array([1e-3, 1e-3, 1, 1, 1e-3, 1e-3, 1e-4, 1e-4, 1e-3, 1e-3, 1e-3, 1e-3, 1e-3])     # steps: f cx cy k1 k2 p1 p2 T_rgb(ms) | Green: f aspect cx cy k1 k2 p1 p2, rotation 3, D, T (ms)
def dist(x, y, k1, k2, p1, p2): r2 = x*x+y*y; s = 1+r2*(k1+r2*k2); return x*s+2*p1*x*y+p2*(r2+2*x*x), y*s+2*p2*x*y+p1*(r2+2*y*y)
def rgb(k, R, C, v, X, uv, w=None):
    y = uv[:, 1]/RH-.5; q = np.einsum("nij,nj->ni", R, X-C-v*(y*k[7]*1e-3)[:, None]); q = q if w is None else q+np.cross(w, q); a, b = dist(q[:, 0]/q[:, 2], q[:, 1]/q[:, 2], *k[3:7]); return np.c_[k[0]*a+k[1], k[0]*b+k[2]]
def green(g, R, C, v, dt, X, uv, w, dw=None):
    y = (uv[:, 1]+.5)/MH-.5; q = np.einsum("nij,nj->ni", R, X-C-v*(dt+g[11]+y*g[12])[:, None]); q = q if dw is None else q+np.cross(dw, q)
    q = (Ro.from_rotvec(g[8:11]) * Ro.from_rotvec(w)).apply(q); a, b = dist(q[:, 0]/q[:, 2], q[:, 1]/q[:, 2], *g[4:8]); K = MS["G"][0]; return np.c_[K[0, 0]*(1+g[0])*a+K[0, 2]+g[2], K[1, 1]*(1+g[0]+g[1])*b+K[1, 2]+g[3]]
def load(s):
    m = read_colmap(SOLVE[s]); names = [n.split("/")[-1][:-6] for n in m["names"]]
    if s == "corteva": c = captures(); ref = ref_lla(); P = np.array([lla_to_enu(*c[n+"_D.JPG"]["lla"], ref) for n in names]); sg = np.array([c[n+"_D.JPG"]["sigma"] for n in names]); ob = np.array([c[n+"_D.JPG"]["oblique"] for n in names]); vel = None
    else: M = json.load(open("/w/meta.json"))[s]; ref = M[min(M)]["lla"]; P = np.array([lla_to_enu(*M[n]["lla"], ref) for n in names]); sg = np.array([M[n]["sigma"] for n in names]); ob = np.array([M[n]["pitch"] > -60 for n in names]); vel = {n: M[n]["v"] for n in names}
    D, _ = load_site(s); dd = {r["n"]: r for r in D}; o = m["obs"]; X = m["pts"]
    v = np.array([[vel[n][1], vel[n][0], 0] if vel else dd[n]["v"] if n in dd else [0, 0, 0] for n in names])
    n = np.bincount(o[:, 1].astype(int), minlength=len(X)); keep = (n >= 3) & (np.random.default_rng(1).random(len(X)) < min(1, 45000/(n >= 3).sum()))
    G = []
    for i, nm in enumerate(names):
        if nm not in dd: continue
        a = o[(o[:, 0] == i) & (n[o[:, 1].astype(int)] >= 3)]; r = dd[nm]; pr, pg = r["prgb"][::2].astype(float)+.5, r["p"][::2]; u = lambda q: (q-[RW/2, RH/2])/2640
        B = lambda q: np.stack([q[:, 0]**j*q[:, 1]**k for j in range(5) for k in range(5-j)], -1); co = np.linalg.lstsq(B(u(pr)), pg, rcond=None)[0]; e = pg-B(u(pr)) @ co; ok = np.linalg.norm(e, axis=1) < 1.5     # smooth map RGB -> Green (4th order)
        d, j = cKDTree(pr[ok]).query(a[:, 2:], k=3); k = d[:, 2] < 90; G.append(np.c_[a[k, :2], B(u(a[k, 2:])) @ co+e[ok][j[k]].mean(1)])                                                                          # plus what the 3 nearest matches still show
    G = np.concatenate(G); G = G[keep[G[:, 1].astype(int)]]; new = np.cumsum(keep)-1; o = o[keep[o[:, 1].astype(int)]].copy(); o[:, 1] = new[o[:, 1].astype(int)]; G[:, 1] = new[G[:, 1].astype(int)]
    return dict(s=s, names=names, R=np.array([m["shots"][x][0] for x in m["names"]]), C=np.array([-m["shots"][x][0].T @ m["shots"][x][1] for x in m["names"]]), P=P, sg=sg, ob=ob, v=v, X=X[keep], o=o, G=G, cam=m["cam"], D=D)

def solve(a):
    s, lab, opt = a; L = DATA[s]; use = ~L["ob"] if opt.get("nadir") else np.ones(len(L["R"]), bool); ids = np.flatnonzero(use); nw = np.cumsum(use)-1; tr = {r["n"] for r in L["D"][::2]}
    o = L["o"][use[L["o"][:, 0].astype(int)]]; G = L["G"][use[L["G"][:, 0].astype(int)]]; G = G[[L["names"][int(i)] in tr for i in G[:, 0]]] if opt.get("green") else G[:0]; X = L["X"].copy(); c = np.bincount(o[:, 1].astype(int), minlength=len(X)); ok = c >= 2; o, G = o[ok[o[:, 1].astype(int)]], G[ok[G[:, 1].astype(int)]]; pid = np.flatnonzero(ok); np_ = np.cumsum(ok)-1; X = X[ok]
    i, p, uv, ig, pg, ug = nw[o[:, 0].astype(int)], np_[o[:, 1].astype(int)], o[:, 2:], nw[G[:, 0].astype(int)], np_[G[:, 1].astype(int)], G[:, 2:]
    R, C, P, S, v = (L[k][ids].copy() for k in ("R", "C", "P", "sg", "v")); N = len(R); cm = L["cam"]; k = np.array([cm["f"], cm["cx"], cm["cy"], cm["k1"], cm["k2"], cm["p1"], cm["p2"], 0.]); dtm = {r["n"]: r["dt"] for r in L["D"]}; dt = np.array([dtm.get(L["names"][j], .027) for j in ids])
    out_ = np.arange(N) % 5 == 2 if opt.get("withhold") else np.zeros(N, bool); S[out_] = 1e4
    g = np.r_[np.zeros(4), MS["G"][1][:4], np.zeros(3), D0, T0]; w = np.zeros((N, 3)); nk, ng = 8, 13; D = 6*N+nk+3*N+ng; Np = len(X); a_, b_ = 6*N, 6*N+nk; wsd = opt.get("wsd", 3e-3)
    if opt.get("k0") is not None: k[0] = opt["k0"]
    pin = np.zeros(D); pin[a_+7] = 0 if opt.get("Trgb") else 1e12; pin[a_] = 1/opt["fsd"]**2 if "fsd" in opt else 0; pin[a_:a_+7] += 1e-8; pin[b_:b_+3*N] = 1/wsd**2; pin[b_+3*N:] += 1e-6; pin[b_+3*N] = 1/opt["gfsd"]**2 if "gfsd" in opt else 1e-6; pin[-2:] = (1/3., 1/.5)[0]**2, (1/3., 1/.5)[1]**2
    if opt.get("Tfree"): pin[-1] = 1e-4
    if opt.get("noT"): g[12] = 0; g[11] = .0262; pin[-2:] = 1e12
    if not len(G): pin[b_:] = 1e12
    kp0, g0 = k.copy(), g.copy(); g0[0] = -2.2e-3 if "gfsd" in opt else 0.; s1 = s2 = 1.; hist = []
    def num(f, n, h): return np.stack([(f(j, h)-f(j, -h))/(2*h) for j in range(n)], -1)
    E = np.eye(13)
    for it in range(60):
        r1 = rgb(k, R[i], C[i], v[i], X[p], uv)-uv; e1 = (r1**2).sum(1); r2 = green(g, R[ig], C[ig], v[ig], dt[ig], X[pg], ug, w[ig])-ug if len(G) else np.zeros((0, 2)); e2 = (r2**2).sum(1)
        if it: s1 = max(.3, np.sqrt(np.median(e1)/1.386)); s2 = max(.2, np.sqrt(np.median(e2)/1.386)) if len(G) else 1.
        w1, w2 = 1/(1+e1/(2*s1)**2)/s1**2, 1/(1+e2/(2*s2)**2)/s2**2; U = np.zeros((D, D)); gr = np.zeros(D); V = np.zeros((Np, 3, 3)); gX = np.zeros((Np, 3)); Ws = []
        sets = [(i, p, r1, w1, [num(lambda j, h: rgb(k, R[i], C[i], v[i], X[p], uv, np.tile(E[j, :3]*h, (len(i), 1))), 3, 1e-6), num(lambda j, h: rgb(k, R[i], C[i]+E[j, :3]*h, v[i], X[p], uv), 3, 1e-4), num(lambda j, h: rgb(k+E[j, :8]*KS*h, R[i], C[i], v[i], X[p], uv), 8, 1e-2)*1.], lambda: np.c_[6*i[:, None]+np.arange(6), np.tile(a_+np.arange(8), (len(i), 1))])]
        if len(G): sets.append((ig, pg, r2, w2, [num(lambda j, h: green(g, R[ig], C[ig], v[ig], dt[ig], X[pg], ug, w[ig], np.tile(E[j, :3]*h, (len(ig), 1))), 3, 1e-6), num(lambda j, h: green(g, R[ig], C[ig]+E[j, :3]*h, v[ig], dt[ig], X[pg], ug, w[ig]), 3, 1e-4), num(lambda j, h: green(g, R[ig], C[ig], v[ig], dt[ig], X[pg], ug, w[ig]+E[j, :3]*h), 3, 1e-6), num(lambda j, h: green(g+E[j]*GS*h, R[ig], C[ig], v[ig], dt[ig], X[pg], ug, w[ig]), 13, 1e-2)], lambda: np.c_[6*ig[:, None]+np.arange(6), b_+3*ig[:, None]+np.arange(3), np.tile(b_+3*N+np.arange(13), (len(ig), 1))]))
        for ii, pp, r, wt, Js, ix in sets:
            J = np.concatenate(Js, 2); Jx = -Js[1]; ix = ix(); wJ = J*wt[:, None, None]; wX = Jx*wt[:, None, None]; m = J.shape[2]
            np.add.at(V, pp, np.swapaxes(wX, 1, 2) @ Jx); np.add.at(gX, pp, np.einsum("nki,nk->ni", wX, r)); np.add.at(gr, ix, np.einsum("nki,nk->ni", wJ, r))
            flat = (ix[:, :, None]*D+ix[:, None, :]).ravel(); U += np.bincount(flat, (np.swapaxes(wJ, 1, 2) @ J).ravel(), D*D).reshape(D, D)
            Ws.append(sp.csr_matrix(((np.swapaxes(wJ, 1, 2) @ Jx).ravel(), (np.repeat(ix.ravel(), 3), (3*pp[:, None, None]+np.arange(3)).repeat(m, 1).ravel())), shape=(D, 3*Np)))
        W = sum(Ws[1:], Ws[0]); Vi = np.linalg.inv(V+np.eye(3)*1e-6); Y = (W @ sp.bsr_matrix((Vi, np.arange(Np), np.arange(Np+1)), shape=(3*Np, 3*Np)).tocsr()).tocsr()
        c_ = (6*np.arange(N)[:, None]+[3, 4, 5]).ravel(); U[c_, c_] += (1/S**2).ravel(); gr[c_] += ((C-P)/S**2).ravel(); dg = np.arange(D); cur = np.r_[np.zeros(6*N), (k-kp0)/KS, w.ravel(), (g-g0)/GS]; U[dg, dg] += pin; gr += pin*cur
        A = U-(Y @ W.T).toarray(); dx = np.linalg.solve(A, -(gr-Y @ gX.ravel())); dX = np.einsum("nij,nj->ni", Vi, -gX-(W.T @ dx).reshape(-1, 3))
        dr = dx[:6*N].reshape(-1, 6); R = Ro.from_rotvec(dr[:, :3]).as_matrix() @ R; C = C+dr[:, 3:]; k = k+dx[a_:b_]*KS; w = w+dx[b_:b_+3*N].reshape(-1, 3); g = g+dx[b_+3*N:]*GS; X = X+np.clip(dX, -2, 2); hist.append(k[0])
        if it > 5 and abs(hist[-1]-hist[-2]) < 1e-3 and np.abs(dr).max() < 1e-5: break
    sd = np.sqrt(np.diag(np.linalg.inv(A))); res = dict(iterations=it+1, obs_rgb=len(i), obs_green=len(ig), px_rgb=round(float(np.sqrt(np.median(e1)/1.386)), 3), f=round(float(k[0]), 2), f_sd=round(float(sd[a_]), 2))
    if len(G): res.update(px_green=round(float(np.sqrt(np.median(e2)/1.386)), 3), D_ms=round(g[11]*1e3, 1), T_ms=round(g[12]*1e3, 2), T_sd_ms=round(float(sd[-1]), 2), green_f=round(g[0]*1e3, 2), green_aspect=round(g[1]*1e3, 2), rig_rotation_sd_mdeg=(np.degrees(w[np.unique(ig)].std(0))*1e3).round(1).tolist())
    if opt.get("Trgb"): res.update(T_rgb_ms=round(float(k[7]), 2), T_rgb_sd_ms=round(float(sd[a_+7]), 2))
    if opt.get("withhold"): e = (C-P)[out_]*1e2; res["withheld_rtk_cm"] = dict(horizontal_rms=round(float(np.sqrt((e[:, :2]**2).sum(1).mean())), 2), vertical_rms=round(float(np.sqrt((e[:, 2]**2).mean())), 2))
    # held-out Green: this solve's cameras and surface; Green lens from the solve, or fitted afterwards (two steps) for RGB-only solves
    cam = dict(f=k[0], fy=k[0], cx=k[1], cy=k[2], k1=k[3], k2=k[4], p1=k[5], p2=k[6]); lo, hi = P[:, :2].min(0), P[:, :2].max(0); Sf = surface(X[np.bincount(p, minlength=Np) >= 3]); at = {L["names"][j]: n for n, j in enumerate(ids)}; Dn = []
    for r in L["D"]:
        if r["n"] in at: j = at[r["n"]]; Dn.append(dict(r, R=R[j], C=C[j], P=drop(r["prgb"], cam, R[j], C[j], Sf)))
    if len(G): q = np.r_[g[0], g[1], g[4:8]-np.array(MS["G"][1][:4]), 0, g[2]*1e-3, g[3]*1e-3]; M = dict(q={None: q}, D=g[11]-0., T=g[12])
    else: T, Dd = (T0, D0); M = fit(Dn[::2], "G", ("lens",), Dfix=Dd, Tfix=T)
    res["green_held_out"] = score(Dn[1::2], M); inside = np.all((X[:, :2] > lo) & (X[:, :2] < hi), 1); return s, lab, res, (pid[inside], X[inside, 2])
CASES = {"all, RGB": {}, "all, RGB, RGB readout free": dict(Trgb=1), "all, RGB+Green": dict(green=1, Tfree=1), "all, RGB+Green, stiff rig": dict(green=1, Tfree=1, wsd=1e-4), "all, RGB+Green, no readout": dict(green=1, noT=1),
    "nadir, RGB": dict(nadir=1), "nadir, RGB+Green": dict(nadir=1, green=1), "nadir, RGB+Green, stiff rig": dict(nadir=1, green=1, wsd=1e-4), "nadir, RGB+Green, stiff rig, Green focal from other flights": dict(nadir=1, green=1, wsd=1e-4, gfsd=1.2), "nadir, RGB, focal held at 3705 +- 2": dict(nadir=1, k0=3705., fsd=2.),
    "all, RGB, 1 in 5 RTK withheld": dict(withhold=1), "all, RGB+Green, 1 in 5 RTK withheld": dict(withhold=1, green=1)}
DATA = {}
if __name__ == "__main__":
    sites = sys.argv[1:] or SITES[:3]; out = {}
    for s in sites: DATA[s] = load(s); L = DATA[s]; print(s, len(L["names"]), "frames", int(L["ob"].sum()), "oblique", len(L["X"]), "points", len(L["o"]), "RGB obs", len(L["G"]), "Green obs", flush=True)
    with Pool(4) as p:
        ref = {}
        for s, lab, r, z in p.imap(solve, [(s, l, o) for s in sites for l, o in CASES.items()], chunksize=1):
            if lab == "all, RGB": ref[s] = dict(zip(*z))
            d = np.array([b-ref[s][a] for a, b in zip(*z) if a in ref[s]])*100; r["height_vs_reference_cm"] = [round(float(np.median(d)), 1), round(float(1.4826*np.median(np.abs(d-np.median(d)))), 1)]; out[f"{s} | {lab}"] = r; print(s, "|", lab, "|", json.dumps(r, default=float), flush=True)
    json.dump(out, open("/w/results/joint_ba.json", "w"), indent=1, default=float)
