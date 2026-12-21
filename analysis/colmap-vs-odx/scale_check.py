"""Is the camera-minus-RTK scatter a scale error or noise? Best similarity fit, per frame, for ODX and COLMAP."""
import json, sys
import numpy as np
from common import *
caps, ref = captures(), ref_lla()

def fit(P, Q):
    """similarity Q ~ s R P + t; returns scale-1 in ppm, rotation angle deg, residual std (mm) per axis"""
    p, q = P - P.mean(0), Q - Q.mean(0)
    U, S, Vt = np.linalg.svd(q.T @ p); D = np.diag([1, 1, np.linalg.det(U @ Vt)]); R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (p ** 2).sum(); r = q - s * p @ R.T
    return dict(scale_ppm=round((s - 1) * 1e6, 1), rot_deg=round(float(np.degrees(np.linalg.norm(rotvec(R)))), 4), resid_std_mm=(r.std(0) * 1e3).round(2).tolist())

if __name__ == "__main__":
    n = list(caps); E, U = rtk("enu", n, caps, ref), rtk("utm", n, caps, ref)
    out = {"RTK enu -> RTK utm": fit(E, U)}
    for f, P in (("enu", E), ("utm", U)):
        out[f"RTK {f} -> ODX {f}"] = fit(P, centres(read_odx(f), n))
    out["ODX enu -> ODX utm"] = fit(centres(read_odx("enu"), n), centres(read_odx("utm"), n))
    runs = sys.argv[1:] or ["inc_enu_pp"]
    for r in runs:
        m = read_colmap(f"/w/sparse/{r}/0"); f = "utm" if "_utm" in r else "enu"; k = sorted(m["shots"])
        P = rtk(f, k, caps, ref); out[f"RTK {f} -> {r}"] = fit(P, centres(m, k))
        if r == "inc_enu_pp":
            d = (centres(m, k) - P) * 1e3
            print("COLMAP - RTK, mm, by capture:"); print(" ".join(f"{a[-10:-6]}:{x[0]:.0f},{x[1]:.0f},{x[2]:.0f}" for a, x in zip(k, d)))
    for k, v in out.items(): print(k, v)
    json.dump(out, open("/w/results/scale_check.json", "w"), indent=1)
