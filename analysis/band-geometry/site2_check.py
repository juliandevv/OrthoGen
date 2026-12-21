"""Second flight: is the extra RGB-MS shift travel or rotation, and does the test block's calibration carry over?   writes site2_check.json"""
import sys, json
import numpy as np
sys.path.insert(0, "/colmap/scripts")
from common import read_colmap, rotvec, mad
M = json.load(open("/w/site2/meta.json")); out = {}; S = "/w/site2/sparse/"
def rob(x, y):
    A = np.c_[x, np.ones(len(x))]; w = np.ones(len(x), bool)
    for _ in range(10): q = np.linalg.lstsq(A[w], y[w], rcond=None)[0]; e = y - A@q; w = np.abs(e) < 4*max(mad(e[w]), 1e-9)
    se = np.sqrt(np.diag(np.linalg.inv(A[w].T@A[w]))*e[w].var()); return q, se, float(e[w].std()), int((~w).sum())
import struct
def cams(d):
    b = open(d+"/cameras.bin", "rb"); o = {}
    for _ in range(struct.unpack("<Q", b.read(8))[0]): i, m, w, h = struct.unpack("<iiQQ", b.read(24)); o["RGB" if w > 4000 else "G"] = np.round(struct.unpack("<8d", b.read(64)), 5).tolist()
    return o
R = {n: read_colmap(S+n+"/0") for n in ("rig", "rgb", "nadir_block", "nadir_dji")}
for n, r in R.items(): out[n] = dict(images=len(r["names"]), points=len(r["pts"]), cams=cams(S+n+"/0")); print(n, out[n])
r = R["rig"]; T = []
for k in M:
    g = "g/"+k[4:-6]+".png"
    if k not in r["shots"] or g not in r["shots"]: continue
    (Ra, ta), (Rb, tb) = r["shots"][k], r["shots"][g]; Ca, Cb = -Ra.T@ta, -Rb.T@tb
    v = float(np.hypot(*M[k]["v"])); vv = np.array([M[k]["v"][1], M[k]["v"][0], 0])           # east, north
    T.append([v, M[k]["pitch"], *(Ra@(Cb-Ca)*100), *np.degrees(rotvec(Rb@Ra.T)), (Cb-Ca)@vv/max(v, 1e-6)*100, (Cb-Ca)[2]*100])
T = np.array(T); nad = T[:, 1] < -80; print(f"\n{len(T)} RGB-Green pairs, {nad.sum()} nadir, speeds {T[:,0].min():.1f} to {T[:,0].max():.1f} m/s")
for lab, w in (("nadir", nad), ("all", np.ones(len(T), bool))):
    out["along_track_"+lab] = z = rob(T[w, 0], T[w, 8]); print(f" {lab}: MS ahead of RGB along track = {z[0][0]*10:.1f} +- {z[1][0]*10:.1f} ms x speed + {z[0][1]:.1f} +- {z[1][1]:.1f} cm   (resid {z[2]:.2f} cm, {z[3]} outliers)")
for i, n in ((2, "camera x cm"), (3, "camera y cm"), (4, "camera z cm"), (5, "rot x deg"), (6, "rot y deg"), (7, "rot z deg")):
    z = rob(T[nad, 0], T[nad, i]); out["nadir "+n] = z; print(f"  {n}: slope per m/s {z[0][0]:.4f} +- {z[1][0]:.4f}, at rest {z[0][1]:.3f} +- {z[1][1]:.3f}, resid {z[2]:.3f}")
def grid(P, s=2.0):
    i = np.floor(P[:, :2]/s).astype(int); o = {}
    for k, z in zip(map(tuple, i), P[:, 2]): o.setdefault(k, []).append(z)
    return {k: np.median(v) for k, v in o.items() if len(v) >= 5}
A = grid(R["rgb"]["pts"]); print("\nsparse surface minus the full RGB solve, 2 m cells")
for n in ("rig", "nadir_block", "nadir_dji"):
    B = grid(R[n]["pts"]); d = np.array([B[k]-A[k] for k in A if k in B])*100; out["height_"+n] = [float(np.median(d)), float(mad(d)), len(d)]; print(f"  {n}: median {np.median(d):+.1f} cm, spread {mad(d):.1f}, {len(d)} cells")
json.dump(out, open("/w/site2_check.json", "w"), indent=1, default=lambda a: np.asarray(a).tolist())
