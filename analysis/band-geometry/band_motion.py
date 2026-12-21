"""Why do fixed band transforms miss on some frames? Tests motion in the RGB-MS exposure gap, acceleration, and band drift.

    band_motion.py <name=matches.npz=images dir> ...     writes band_motion.json   (nadir frames, solved RGB lens)

RGB GimbalYawDegree is 180 deg off on alternate legs, and the camera faces forward, so motion is taken as speed towards the
top of the image. Predicted motion m = f * v * gap / h in RGB px. A motion coefficient of 1 means the logged gap and speed
explain it exactly. Coefficients are fitted on the other flights and tested on this one (leave one flight out).
"""
import sys, json, math
from pathlib import Path
import numpy as np
from band_rig import *
from match_bands import xmp, sec
C0 = np.array([[MW/2, MH/2]]); F_RGB = RGB["solved"][0][0, 0]

def track(d):
    """speed and forward acceleration of every frame in a flight, from the logged speeds and exposure times"""
    M = []
    for p in sorted(Path(d).rglob("*_D.JPG")):
        try: x = xmp(p); M.append((p.name[:-6], sec(x), float(x["FlightXSpeed"]), float(x["FlightYSpeed"])))
        except Exception: pass
    out = {}
    for i, (s, t, vx, vy) in enumerate(M):
        a, b = M[max(i-1, 0)], M[min(i+1, len(M)-1)]; dt = b[1]-a[1]; v = math.hypot(vx, vy)
        if 0 < dt < 12 and v > .05: out[s] = ((b[2]-a[2])*vx + (b[3]-a[3])*vy)/v/dt
    return out

def robust(A, y):
    w = np.ones(len(y), bool)
    for _ in range(10):
        q = np.linalg.lstsq(A[w], y[w], rcond=None)[0]; e = y - A @ q; w = np.abs(e) < max(1.5, 4*1.4826*np.median(np.abs(e[w])))
    C = np.linalg.pinv(A[w].T @ A[w]) * e[w].var(); return q, np.sqrt(np.diag(C)), e, w

def design(D, names, acc):
    n = sum(len(D[k]["m"]) for k in names); X = np.zeros((n, len(names)+1+acc)); i = 0
    for j, k in enumerate(names):
        s = slice(i, i+len(D[k]["m"])); X[s, 0] = D[k]["m"]; X[s, 1+acc+j] = 1; i = s.stop
        if acc: X[s, 1] = D[k]["a"]
    return X, np.concatenate([D[k]["y"] for k in names])

if __name__ == "__main__":
    out, D = {}, {}
    for s in sys.argv[1:]:
        n, f, d = s.split("="); acc = track(d); R = [r for r in load(f) if r["pitch"] < -80 and r["stem"] in acc]; per_capture(R, "solved")
        D[n] = dict(R=R, y=np.array([pt(r["H"]["G"], C0)[0, 1] for r in R]), a=np.array([acc[r["stem"]] for r in R]),
                    m=np.array([F_RGB*r["v"]*r["dt_G"]/r["h"] for r in R]))
        print(f"{n}: {len(R)} frames, motion px {D[n]['m'].min():.1f} to {D[n]['m'].max():.1f}, acceleration m/s2 {D[n]['a'].min():.2f} to {D[n]['a'].max():.2f}")
    N = list(D)
    for acc in (0, 1):
        q, se, e, w = robust(*design(D, N, acc)); lab = ["motion"]+["accel"]*acc+["zero-speed y "+n for n in N]
        out["pooled_accel" if acc else "pooled"] = dict(zip(lab, zip(q.round(3).tolist(), se.round(3).tolist())), resid_sd=round(float(e[w].std()), 2), outliers=int((~w).sum()))
        print("\npooled fit" + (" with acceleration" if acc else ""), {k: f"{a:.2f} +- {b:.2f}" for k, a, b in zip(lab, q, se)}, "resid sd %.2f, outliers %d of %d" % (e[w].std(), (~w).sum(), len(w)))
    for n in N:
        K_ = {a: robust(*design(D, [k for k in N if k != n], a))[0] for a in (0, 1)}
        R = D[n]["R"]; ix = {r["stem"]: i for i, r in enumerate(R)}; o = out[n] = {}
        sh = dict(none=lambda r: np.zeros(2), logged_gap=lambda r: np.array([0, D[n]["m"][ix[r["stem"]]]]) * -1,
                  fitted_gap=lambda r: np.array([0, K_[0][0]*D[n]["m"][ix[r["stem"]]]]),
                  fitted_gap_accel=lambda r: np.array([0, K_[1][0]*D[n]["m"][ix[r["stem"]]] + K_[1][1]*D[n]["a"][ix[r["stem"]]]]))
        print(f"\n{n}: own fixed transform from every other frame, tested on the rest. RGB px")
        for k, s in sh.items():
            tr, te = R[::2], R[1::2]; keep = [r["H"] for r in tr]
            for r in tr:                                          # take the motion out before averaging
                T = np.eye(3); T[:2, 2] = -s(r); r["H"] = {b: T @ h for b, h in r["H"].items()}
            H = fixed(tr)
            for r, h in zip(tr, keep): r["H"] = h
            o[k] = test(te, H, "solved", s)
            print(f"  {k:17s}", " | ".join(f"{b} med {v['all_points']['median']:.2f} p95 {v['all_points']['p95']:.2f} direct p95 {v.get('direct_match_offset', {}).get('p95')}" for b, v in o[k].items()))
    json.dump(out, open("/w/band_motion.json", "w"), indent=1)
