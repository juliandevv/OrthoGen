"""With T fixed: (1) which lens terms differ between flights, (2) is the turning during readout real? It is fitted on Green matches only, so
if Red, RedEdge and NIR (their own cameras, direct matches to RGB, never used here) improve too, the whole head really turned.
(3) T from each band's own matches.   rs_bands.py [sites]  -> /w/results/rs_bands.json"""
import sys
from rs import *
from multiprocessing import Pool
T0, D0 = .0285, .0266
def solve(a):
    """rig3d.py's two steps on one flight: Green lens, rotations for all, then each band against Green. mode: now | T | T+turn."""
    s, D, mode = a; T, Dd = (0., None) if mode == "now" else (T0, D0); rate = mode == "T+turn"; tr, te = D[::2], D[1::2]
    M = fit(tr, "G", ("lens",), Dfix=Dd, Tfix=T, rate=False); q = M["q"][None]; G = dict(q={None: q}, D=Dd, T=T)
    if rate:                                                                                        # lens and turning together, T held
        M = fit(tr, "G", ("lens",), Dfix=Dd, Tfix=T, rate=True); q = M["q"][None]; G = dict(q={None: q}, D=Dd, T=T)
    W = {r["n"]: rot(r, G, rate) for r in D}; out = dict(lens={"G": q.tolist()}, turn_mrad=[W[r["n"]][3:].tolist() for r in D] if rate else None, G=score(te, G, rate)); fx, fy, cx, cy, k = lens("G", q)
    for b in B4[1:]:
        base, use = [], []
        for r in tr:
            m = r["g"+b]
            if len(m) < 30: continue
            w = W[r["n"]]; Rg = rv(w[:3]); pg = m[:, 2:].astype(float); K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.]]); d = np.c_[cv2.undistortPointsIter(pg.reshape(-1, 1, 2), K, k, None, None, (3, 60, 1e-12))[:, 0], np.ones(len(pg))]
            y = ycol(pg)[:, None]
            if rate: d = d-np.cross(w[3:]*1e-3*y, d)
            d = d @ Rg @ r["R"]; C = r["C"]+r["v"]*(gap(r, Dd)+y*T); lo, res, g = r["S"]; z = np.full(len(d), np.median(r["P"][:, 2]))
            for _ in range(5): P = C+d*((z-C[:, 2])/d[:, 2])[:, None]; i = np.clip(((P[:, :2]-lo)/res).astype(int), 0, np.array(g.shape)-1); z = g[i[:, 0], i[:, 1]]
            base.append((P, m[:, :2].astype(float), Rg)); use.append(r)
        if rate:                                                                                    # take the turn out of the band's pixels first (first order)
            for (P, p, Rg), r in zip(base, use): X = (P-r["C"]) @ r["R"].T @ Rg.T; dX = np.cross(W[r["n"]][3:]*1e-3*ycol(p)[:, None], X); p -= proj(X+dX, b, np.zeros(9))-proj(X, b, np.zeros(9))
        N = fit(use, b, ("lens",), Dfix=Dd, Tfix=T, base=base, groups=np.zeros(len(use), int)); qb, wb = N["q"][None], N["w"][0]; c = []; pat = []; out["lens"][b] = [*qb.tolist(), *wb.tolist()]
        for r in te:
            if "P"+b not in r: continue
            w = W[r["n"]]; P, p = r["P"+b], r["p"+b]; y = ycol(p); X = (P-r["C"]-r["v"]*(gap(r, Dd)+y*T)[:, None]) @ r["R"].T @ rv(w[:3]).T
            if rate: X = X+np.cross(w[3:]*1e-3*y[:, None], X)
            e = p-proj(X @ rv(wb).T, b, qb); c += cells(p, e); i = np.minimum((p[:, 0]//(MW/3)).astype(int), 2)+3*np.minimum((p[:, 1]//(MH/3)).astype(int), 2); pat.append([2*np.median(e[i == k], 0) if (i == k).sum() >= 10 else [np.nan]*2 for k in range(9)])
        out[b] = stat(c); pat = np.array(pat); a = np.linalg.norm(pat-np.nanmedian(pat, 0), axis=-1); out[b+" varying part"] = stat(a[np.isfinite(a)])                        # what is left once the pattern common to the flight is taken out
    return s, mode, out
def own(a):
    s, D, b = a; D = [r for r in D if "P"+b in r and len(r["P"+b]) >= 40]
    if len(D) < 15: return s, b, None
    M = fit(D, b, ("lens", "D", "T"), Dfix=None, base=[(r["P"+b], r["p"+b], np.eye(3)) for r in D]); return s, b, [round(M["T"]*1e3, 1), round(M["sd"][1]*1e3, 1), round(M["D"]*1e3, 1), len(D)]
if __name__ == "__main__":
    sites = sys.argv[1:] or SITES; out = {}
    with Pool(12) as p:
        D = dict(zip(sites, [a[0] for a in p.map(load_site, sites)]))
        for s, m, o in p.imap(solve, [(s, D[s], m) for s in sites for m in ("now", "T", "T+turn")], chunksize=1):
            out[f"{s} {m}"] = o; print(s, m, {b: o[b] for b in B4}, "varying part", {b: o[b+" varying part"][:2] for b in B4[1:]}, flush=True)
            if m != "now": print("   Green lens [f, aspect, k1, k2, p1, p2, k3, cx, cy] x1e3", np.round(np.array(o["lens"]["G"])*1e3, 2).tolist())
            if o["turn_mrad"]: t = np.array(o["turn_mrad"]); print("   turning over the readout, mrad: mean", t.mean(0).round(2), "sd", t.std(0).round(2), "= rates deg/s sd", (t.std(0)*.0573/T0).round(1))
        for s, b, v in p.imap(own, [(s, D[s], b) for s in sites for b in B4[1:]]): print("T from", b, "own matches,", s, v); out[f"T {s} {b}"] = v
    json.dump(out, open("/w/results/rs_bands.json", "w"), indent=1)
