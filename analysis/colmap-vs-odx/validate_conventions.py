"""Do we read ODX's poses, intrinsics and pixel convention correctly? Reproject its own points with our code.

Checks: residual per observation against ODX's reported 1.34 px; deliberately shifted principal point, transposed-rotation and
swapped p1/p2 variants, which must be worse (none of these can reveal a pixel-centre slip); ODX's camera centres against RTK in both frames.
"""
import sys, json, glob
import numpy as np
from common import *
sys.path[:0] = ["/code/SuperBuild/install/bin/opensfm"]
from opensfm import pymap

caps, ref = captures(), ref_lla()
tm = pymap.TracksManager.instanciate_from_file("/odx/opensfm/tracks.csv")
out = {}
def load(m):
    n, X, uv, sh = [], [], [], []
    for s in m["names"]:
        for t, o in tm.get_shot_observations(s).items():
            if t in m["pts"]:
                X.append(m["pts"][t]); uv.append(o.point); sh.append(s)
    X, uv, sh = np.array(X), np.array(uv), np.array(sh)
    return X, uv * W + [W / 2, H / 2], sh      # OpenSfM: normalised by width, origin at the image centre
def resid(m, X, uv, sh, cam=None, transpose=False, keep=None):
    r = np.empty_like(uv)
    for s in np.unique(sh):
        i = sh == s; R, t = m["shots"][s]
        r[i] = project(X[i], R.T if transpose else R, t, cam or m["cam"]) - uv[i]
    return r
for frame in ("enu", "utm"):
    m = read_odx(frame); X, uv, sh = load(m)
    r = resid(m, X, uv, sh); e = np.linalg.norm(r, axis=1); ok = e < 4      # ODX's own histogram stops at 4 px
    c = m["cam"]
    v = {"as read": r,
         "principal point +0.5 px": resid(m, X, uv, sh, {**c, "cx": c["cx"] + .5, "cy": c["cy"] + .5}),
         "p1/p2 swapped": resid(m, X, uv, sh, {**c, "p1": c["p2"], "p2": c["p1"]}),
         "rotation transposed": resid(m, X, uv, sh, transpose=True)}
    o = {k: dict(mean_px=round(float(np.linalg.norm(a[ok], axis=1).mean()), 3), rms_px=round(float(np.sqrt((a[ok]**2).sum(1).mean())), 3),
                 mean_dx=round(float(a[ok, 0].mean()), 3), mean_dy=round(float(a[ok, 1].mean()), 3)) for k, a in v.items()}
    P = rtk(frame, m["names"], caps, ref); d = centres(m, m["names"]) - P
    o["observations"] = [len(e), int(ok.sum())]
    o["camera_minus_rtk_mm mean/std"] = [np.round(d.mean(0) * 1000, 2).tolist(), np.round(d.std(0) * 1000, 2).tolist()]
    out[frame] = o
print(json.dumps(out, indent=1)); print({k: round(v, 5) for k, v in m["cam"].items()})
json.dump(out, open("/w/results/validate_conventions.json", "w"), indent=1)
