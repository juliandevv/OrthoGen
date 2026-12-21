"""Compare every COLMAP solve in /w/sparse with ODX: registration, intrinsics, reprojection, positions, angles,
withheld priors. Writes /w/results/poses.json and prints a table.

Angles are compared two ways: raw, and as the ground point each camera looks at. Raw tilt differs whenever the
principal point differs (a tilt and a principal point shift are nearly the same thing in a nadir image).
"""
import json, sqlite3, sys
import numpy as np
from common import *

caps, ref = captures(), ref_lla()
odx = {f: read_odx(f) for f in ("enu", "utm")}
GROUND = 180.0     # metres, close to the field surface under the block

def footprint(cam, shots, names):
    """Where five image points of each camera hit the plane z = GROUND."""
    px = np.array([[W/2, H/2], [W*.2, H*.2], [W*.8, H*.2], [W*.2, H*.8], [W*.8, H*.8]])
    d = np.c_[rays(px, cam), np.ones(5)]; out = []
    for n in names:
        R, t = shots[n]; C = -R.T @ t; D = d @ R
        out.append(C + D * ((GROUND - C[2]) / D[:, 2])[:, None])
    return np.array(out)

def reproj(m):
    o = m["obs"]; R = np.array([m["shots"][n][0] for n in m["names"]]); t = np.array([m["shots"][n][1] for n in m["names"]])
    i, p = o[:, 0].astype(int), o[:, 1].astype(int)
    e = np.linalg.norm(project(m["pts"][p], R[i], t[i], m["cam"]) - o[:, 2:], axis=1)
    return e

out = {}
for d in sorted(Path("/w/sparse").iterdir()):
    subs = sorted(x for x in d.iterdir() if (x / "images.bin").exists()) if d.is_dir() else []
    if not subs: continue
    ms = sorted((read_colmap(x) for x in subs), key=lambda q: -len(q["shots"])); m = ms[0]   # largest model
    frame = "utm" if "_utm" in d.name else "enu"; n = sorted(m["shots"])
    e = reproj(m); r = dict(models=len(subs), model_sizes=[len(q["shots"]) for q in ms], cameras=len(n), points=len(m["pts"]), observations=len(m["obs"]),
        track_mean=float(m["track"].mean()), track_mean_3plus=float(m["track"][m["track"] > 2].mean()),
        reproj_mean_px=float(e.mean()), reproj_median_px=float(np.median(e)), reproj_rms_px=float(np.sqrt((e**2).mean())),
        cam={k: v for k, v in m["cam"].items()})
    if d.name != "global_pp":           # that one has no metric frame
        P = rtk(frame, n, caps, ref); C = centres(m, n); D = C - P
        r["minus_rtk_mm"] = dict(mean=(D.mean(0)*1e3).tolist(), std=(D.std(0)*1e3).tolist())
        O = odx[frame]
        dO = C - centres(O, n); r["minus_odx_mm"] = dict(mean=(dO.mean(0)*1e3).tolist(), std=(dO.std(0)*1e3).tolist(), max3d=float(np.linalg.norm(dO, axis=1).max()*1e3))
        rv = np.degrees([rotvec(m["shots"][k][0] @ O["shots"][k][0].T) for k in n])   # camera axes: x pitch-like, y roll-like, z yaw
        na = np.array([not caps[k]["oblique"] for k in n])
        r["angle_minus_odx_deg"] = dict(mean=rv.mean(0).tolist(), std=rv.std(0).tolist(), std_nadir=rv[na].std(0).tolist())
        f = np.linalg.norm((footprint(m["cam"], m["shots"], n) - footprint(O["cam"], O["shots"], n))[..., :2], axis=2)[na]
        r["nadir_footprint_minus_odx_cm"] = dict(centre_median=float(np.median(f[:, 0])*100), corners_median=float(np.median(f[:, 1:])*100), max=float(f.max()*100))
        db = Path(f"/w/db/{d.name}.db")
        if db.exists():
            c = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
            have = {x[0] for x in c.execute("select i.name from pose_priors p join images i on i.image_id=p.corr_data_id")}
            w = np.array([k not in have for k in n])
            if w.any():
                h = np.linalg.norm(D[w, :2], axis=1)
                r["withheld"] = dict(n=int(w.sum()), names=[k[-10:-6] for k, x in zip(n, w) if x], d_mm=(D[w]*1e3).round(1).tolist(),
                    oblique=[bool(caps[k]["oblique"]) for k, x in zip(n, w) if x],
                    h_median_mm=float(np.median(h)*1e3), h_max_mm=float(h.max()*1e3), v_mean_mm=float(D[w, 2].mean()*1e3), v_absmax_mm=float(np.abs(D[w, 2]).max()*1e3))
    out[d.name] = r
json.dump(out, open("/w/results/poses.json", "w"), indent=1)

print(f"{'run':22s} mod cam   pts    obs trk  trk3+ rpj   f       cx     cy      k1       k2      k3     fp(ctr/cor cm)")
for k, r in out.items():
    c = r["cam"]; fp = r.get("nadir_footprint_minus_odx_cm", {})
    print(f"{k:22s} {r['models']:2d} {r['cameras']:3d} {r['points']:6d} {r['observations']:6d} {r['track_mean']:.2f} {r['track_mean_3plus']:.2f} {r['reproj_mean_px']:.3f} "
          f"{c['f']:.2f}/{c['fy']:.2f} {c['cx']:.1f} {c['cy']:.1f} {c['k1']:.4f} {c['k2']:.4f} {c.get('k3',0):.4f} {fp.get('centre_median',0):.1f}/{fp.get('corners_median',0):.1f}")
f = lambda a: "/".join(f"{x:.2f}" for x in a)
print("\nrun  minus RTK mean|std mm ; minus ODX mean|std mm ; angles deg mean|std_nadir")
for k, r in out.items():
    if "minus_rtk_mm" in r:
        a, b, g = r["minus_rtk_mm"], r["minus_odx_mm"], r["angle_minus_odx_deg"]
        print(f"{k:22s} {f(a['mean'])}|{f(a['std'])} ; {f(b['mean'])}|{f(b['std'])} ; {f(g['mean'])}|{f(g['std_nadir'])}")
print("\nwithheld: n, horizontal median/max mm, vertical mean/absmax mm")
for k, r in out.items():
    if "withheld" in r:
        w = r["withheld"]; print(f"{k:22s} {w['n']:2d} {w['h_median_mm']:.1f} {w['h_max_mm']:.1f} {w['v_mean_mm']:.1f} {w['v_absmax_mm']:.1f}")
