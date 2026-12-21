"""Image lists and starting intrinsics for the COLMAP runs, and pose priors for one run's database.

  prepare.py init                                   lists + OPENCV start from DJI's DewarpData -> /w/start.json
  prepare.py db <base.db> <out.db> [options]        copy base.db and write RTK position priors into it
     --frame enu|utm      --withhold name,name      --model OPENCV|FULL_OPENCV
     --sigma-scale X   multiply the RTK sigma
"""
import sys, json, shutil, sqlite3, argparse
import numpy as np
from common import *

def init():
    caps = captures()
    (Path("/w/lists")).mkdir(exist_ok=True)
    open("/w/lists/all.txt", "w").write("\n".join(caps) + "\n")
    open("/w/lists/nadir.txt", "w").write("\n".join(n for n in caps if not caps[n]["oblique"]) + "\n")
    # DJI gives a k3 that COLMAP's OPENCV model lacks: refit k1, k2 (f, cx, cy, p1, p2 kept) on a pixel grid.
    from scipy.optimize import least_squares
    u, v = np.meshgrid(np.linspace(0, W, 60), np.linspace(0, H, 45)); px = np.stack([u.ravel(), v.ravel()], -1)
    n = rays(px, DJI); X = np.c_[n, np.ones(len(n))]
    res = lambda p: (project(X, np.eye(3), np.zeros(3), {**DJI, "k1": p[0], "k2": p[1], "k3": 0}) - px).ravel()
    s = least_squares(res, [DJI["k1"], DJI["k2"]], x_scale=0.01)
    start = [DJI["f"], DJI["f"], DJI["cx"], DJI["cy"], *s.x, DJI["p1"], DJI["p2"]]
    json.dump(dict(opencv=start, fit_rms_px=float(np.sqrt(np.mean(s.fun**2))), fit_max_px=float(np.abs(s.fun).max())),
              open("/w/start.json", "w"), indent=1)
    print(open("/w/start.json").read(), len(caps), sum(c["oblique"] for c in caps.values()), "oblique")

def db(a):
    caps, ref = captures(), ref_lla()
    shutil.copy(a.base, a.out)
    con = sqlite3.connect(a.out)
    ims = con.execute("select image_id, name, camera_id from images").fetchall()
    names = [r[1] for r in ims]; P = rtk(a.frame, names, caps, ref)
    out = set(x for x in a.withhold.split(",") if x)
    assert out <= set(names)
    con.execute("delete from pose_priors")
    for (iid, n, cid), p in zip(ims, P):
        if n in out: continue
        cov = np.diag((a.sigma_scale * caps[n]["sigma"]) ** 2)
        con.execute("insert into pose_priors values (?,?,?,?,?,?,?,?)",
                    (iid, iid, cid, 0, p.astype("<f8").tobytes(), cov.astype("<f8").tobytes(),
                     np.full(3, np.nan).tobytes(), 1))   # sensor type 0 = camera, coordinate system 1 = cartesian
    if a.model == "FULL_OPENCV":
        p = [DJI[k] for k in ("f", "f", "cx", "cy", "k1", "k2", "p1", "p2", "k3")] + [0, 0, 0]
        con.execute("update cameras set model=6, params=?", (np.array(p, "<f8").tobytes(),))
    con.commit()
    print(a.out, "priors", con.execute("select count(*) from pose_priors").fetchone()[0], "withheld", len(out))

if __name__ == "__main__":
    if sys.argv[1] == "init": init(); sys.exit()
    q = argparse.ArgumentParser(); q.add_argument("_"); q.add_argument("base"); q.add_argument("out")
    q.add_argument("--frame", default="enu"); q.add_argument("--withhold", default=""); q.add_argument("--model", default="OPENCV"); q.add_argument("--sigma-scale", type=float, default=1)
    db(q.parse_args())
