"""Compare ways to place MS bands on RGB, judged only on band-RGB matches that no strategy was fitted to.

    band_strategies.py <corteva.npz> <other flights .npz ...>     writes band_strategies.json   (nadir, solved RGB lens)

Green -> RGB:   fixed = one transform per flight;  motion = fixed + 1.97 x speed x gap;  rot = fixed + a 3-parameter camera
                rotation per capture from its Green matches;  free = a full homography per capture from its Green matches
band -> Green:  own = one transform per flight;  test = the test block's transform used on every flight
Fixed parts come from every other capture and are tested on the rest. Score: median offset of each 3 x 3 image cell with at
least 10 direct band-RGB matches, in RGB px. Green is scored on the half of its matches that rot and free didn't use.
"""
import sys, json, math
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Ro
from band_rig import *
KR = RGB["solved"][0]; KI = np.linalg.inv(KR); COEF = 1.97

def cells(p, e):
    i = np.minimum((p[:, 0]//(MW/3)).astype(int), 2) + 3*np.minimum((p[:, 1]//(MH/3)).astype(int), 2)
    return [float(np.linalg.norm(np.median(e[i == k], 0))) for k in range(9) if (i == k).sum() >= 10]
def rot(H, a, b):
    f = lambda w: (pt(KR @ Ro.from_rotvec(w*1e-3).as_matrix() @ KI, pt(H, a)) - b).ravel()
    s = least_squares(f, np.zeros(3), loss="soft_l1", f_scale=1.0); return KR @ Ro.from_rotvec(s.x*1e-3).as_matrix() @ KI @ H, s.x

if __name__ == "__main__":
    out, B0 = {}, None
    for f in sys.argv[1:]:
        n = f.split("/")[-1][2:-4]; R = [r for r in load(f) if r["pitch"] < -80]; per_capture(R, "solved"); tr, te = R[::2], R[1::2]
        Bf = {b: mean_H(tr, "B", b) for b in BANDS[1:]}; B0 = B0 or Bf; m = lambda r: np.array([[1, 0, 0], [0, 1, COEF*KR[0, 0]*r["v"]*r["dt_G"]/r["h"]], [0, 0, 1]])
        HF = mean_H(tr, "H", "G"); keep = [r["H"] for r in tr]
        for r in tr: r["H"] = dict(G=m(r) @ r["H"]["G"])
        HM = mean_H(tr, "H", "G")
        for r, h in zip(tr, keep): r["H"] = h
        S = {}; bad = []
        for r in te:
            g = r["m_G-RGB"]; a, b = und(g[:, :2], MS["G"]), und(g[:, 2:], RGB["solved"]); M = np.linalg.inv(m(r)) @ HM
            Hr, w = rot(M, a[::2], b[::2]); G = dict(fixed=HF, motion=M, rot=Hr, free=fit(a[::2], b[::2]))
            for k, H in G.items():
                S.setdefault((k, "own", "G"), []).append(cells(g[1::2, :2], b[1::2] - pt(H, a[1::2])))
                for bn in BANDS[1:]:
                    q = r[f"m_{bn}-RGB"]
                    if len(q) < 10: continue
                    x, y = und(q[:, :2], MS[bn]), und(q[:, 2:], RGB["solved"])
                    for t, B in (("own", Bf), ("test", B0)): S.setdefault((k, t, bn), []).append(cells(q[:, :2], y - pt(H @ B[bn], x)))
            e = np.linalg.norm(np.median(b - pt(M, a), 0)); bad.append((e, r["v"], w*1e-3*57.3, len(g)))
        o = out[n] = {}; print(f"\n{n}: fixed parts from {len(tr)} captures, tested on {len(te)}   (cell offset, RGB px: median / p95 / max, n cells)")
        for (k, t, bn), v in S.items():
            c = [x for l in v for x in l]
            if not c: continue
            z = st(c); o[f"{bn} {k} {t}"] = z
        for k in ("fixed", "motion", "rot", "free"):
            for t in ("own", "test"):
                print(f"  {k:6s} bands {t:4s}", " | ".join(f"{bn} {o[q]['median']:.2f}/{o[q]['p95']:.2f}/{o[q]['max']:.1f} n{o[q]['n']}" for bn in BANDS if (q := f"{bn} {k} {t}") in o))
        bad.sort(key=lambda z: -z[0]); print("  worst after motion:", *[f"{e:.1f}px at {v:.1f} m/s rot(deg) {np.round(w, 3)}" for e, v, w, _ in bad[:4]], sep="\n     ")
    json.dump(out, open("/w/band_strategies.json", "w"), indent=1)
