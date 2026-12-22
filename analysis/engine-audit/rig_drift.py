"""Do Red, RedEdge and NIR keep one rotation to Green through a flight?   rig_drift.py      (in an engine run)
Shared parts as in engine/rig.py, from every other capture. Then each band also gets a rotation of its own per capture from its Green matches, as is or as
the running median over neighbours in time. Scored on the captures left out of the shared fit, with direct band-RGB matches no fit used (median offset per 3 x 3 cell, cm)."""
import json, os
from multiprocessing import Pool
import rig
from rig import *
def own(a):
    n, b = a; m = Z[f"{n}|{b}-G"]
    if len(m) < 60 or n in M["weak"]: return n, b, None
    i = sub(len(m), 600); cg = mscam("G", M["q"]["G"]); P = ground(m[i, 2:], cg, rv(M["W"][n]) @ shots[n][0], centre(n)+np.outer(row_time(m[i, 3], cg), vel(n)), S, fr); p = m[i, :2].astype(float); B = M["R"][b] @ rv(M["W"][n])
    return n, b, least_squares(lambda w: (pix(P, n, b, rv(w) @ B, M["q"][b])-p).ravel(), np.zeros(3), loss="soft_l1", f_scale=.7).x
if __name__ == "__main__":
    with Pool(12) as p: rig.G = G = dict(p.map(prep, CAP))
    nq = load("rig.json")["lens_terms"]; M = solve(CAP[::2], 2, nq)
    with Pool(12) as p: E = {b: {} for b in ("R", "RE", "NIR")}; [E[b].update({n: w}) for n, b, w in p.map(own, [(n, b) for n in CAP for b in E], chunksize=4) if w is not None]
    out = dict(run=os.environ["RUN"], lens_terms=nq)
    def sc(D):
        o = {}
        for b in D:
            c = []
            for n in CAP[1::2]:
                if b in G[n]: P, p = G[n][b]; c += cells(p, p-pix(P, n, b, rv(D[b].get(n, np.zeros(3))) @ M["R"][b] @ rv(M["W"][n]), M["q"][b]))
            o[b] = st(np.array(c)/F["cams"][b]["fx"]*F["height"]*100)
        return o
    out["one_rotation"] = sc({b: {} for b in E}); out["own"] = sc(E)
    for w in (3, 8):
        sm = {b: {n: np.median([E[b][k] for k in CAP[max(i-w, 0):i+w+1] if k in E[b]], 0) for i, n in enumerate(CAP) if any(k in E[b] for k in CAP[max(i-w, 0):i+w+1])} for b in E}; out[f"running_median_{2*w+1}"] = sc(sm)
    out["rotation_to_green_mrad_start_middle_end"] = {b: [np.median([E[b][n] for n in c if n in E[b]], 0).round(3).tolist() for c in (CAP[:15], CAP[len(CAP)//2-7:len(CAP)//2+8], CAP[-15:])] for b in E}; out["sd_after_running_median_mrad"] = {b: np.std([E[b][n]-sm[b][n] for n in E[b]], 0).round(3).tolist() for b in E}
    json.dump(out, open(f"/a/rig_drift_{os.environ['RUN']}.json", "w"), indent=1); print(json.dumps(out))
