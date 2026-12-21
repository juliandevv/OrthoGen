"""Fit one fixed homography per MS band to RGB from match_bands.py output, and test it on frames it hasn't seen.

    band_rig.py <corteva.npz> <other flights .npz ...>     writes band_rig.json

Errors are in RGB pixels (about 1.3 cm at 50 m), at a 5 x 5 grid over the MS frame. "Truth" per capture is that
capture's own homography (band -> Green -> RGB), so its noise is included; the direct band-RGB matches are the
independent check. Nadir frames only.
"""
import sys, json, math
import numpy as np, cv2
MW, MH, RW, RH = 2592, 1944, 5280, 3956
BANDS = ("G", "R", "RE", "NIR")
def K(fx, fy, cx, cy): return np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.]])
# DJI DewarpData, the same in every flight tested
MS = dict(G=(K(2179.5, 2184.159912, 1296+5.599976, 972-39.609985), [.002927460009, -.042453899980, -.002335469937, .000732947025, 0]),
          R=(K(2180.879883, 2185.219971, 1296+7.5, 972-20.630005), [.002152859932, -.040726300329, -.001736139995, .000540079025, 0]),
          RE=(K(2193.199951, 2197.360107, 1296+9.670044, 972-30.114990), [.005012969952, -.043463401496, -.001734209945, .000727099017, 0]),
          NIR=(K(2191.360107, 2196.270020, 1296+23.619995, 972-41.560974), [.008458109573, -.050062399358, -.001927890000, .001252599992, 0]))
RGB = dict(dji=(K(3713.29, 3713.29, 2640+7.02, 1978-8.72), [-.11257524, .01487443, -.00008572, .0000001, -.02706411]))
c = json.load(open("/colmap/results/poses.json"))["inc_enu_pp"]["cam"]      # solved in Phase 1; COLMAP pixels, so -0.5
RGB["solved"] = (K(c["f"], c["fy"], c["cx"]-.5, c["cy"]-.5), [c["k1"], c["k2"], c["p1"], c["p2"], 0])

def und(p, cam): 
    k, d = cam; return cv2.undistortPointsIter(np.float64(p).reshape(-1, 1, 2), k, np.float64(d), None, k, (3, 60, 1e-10))[:, 0]
def pt(H, p): return cv2.perspectiveTransform(np.float64(p).reshape(-1, 1, 2), H)[:, 0]
def fit(a, b, thr=2.0):
    H, i = cv2.findHomography(a, b, cv2.USAC_MAGSAC, thr, maxIters=5000, confidence=.999); i = i.ravel() > 0
    return cv2.findHomography(a[i], b[i], 0)[0]
GRID = np.stack(np.meshgrid(np.linspace(150, MW-150, 5), np.linspace(150, MH-150, 5)), -1).reshape(-1, 2)

def load(f):
    R = [r for r in np.load(f, allow_pickle=True)["R"] if "error" not in r]
    for r in R:
        r["pitch"], r["h"] = float(r["GimbalPitchDegree"]), float(r["RelativeAltitude"]); r["v"] = math.hypot(float(r["FlightXSpeed"]), float(r["FlightYSpeed"]))
    return R
def per_capture(R, cam):
    for r in R:
        g = und(r["m_G-RGB"][:, :2], MS["G"]); HG = fit(g, und(r["m_G-RGB"][:, 2:], RGB[cam])); r["H"] = dict(G=HG)
        r["B"] = {}
        for b in BANDS[1:]:
            m = r[f"m_{b}-G"]
            if len(m) >= 30: r["B"][b] = fit(und(m[:, :2], MS[b]), und(m[:, 2:], MS["G"]), 1.5); r["H"][b] = HG @ r["B"][b]
def mean_H(R, key, b):
    Q = np.array([pt(r[key][b], GRID) for r in R if b in r[key]]); return cv2.findHomography(GRID, np.median(Q, 0), 0)[0]
def st(d): d = np.asarray(d); return dict(n=len(d), median=round(float(np.median(d)), 2), p95=round(float(np.percentile(d, 95)), 2), max=round(float(d.max()), 2))
def fixed(R): 
    H = dict(G=mean_H(R, "H", "G"))
    for b in BANDS[1:]: H[b] = H["G"] @ mean_H(R, "B", b)
    return H
def test(R, H, cam, shift=None):
    out = {}
    for b in BANDS:
        e, dv, dn = [], [], []
        for r in R:
            s = shift(r) if shift else np.zeros(2)
            if b in r["H"]:
                d = pt(r["H"][b], GRID) - pt(H[b], GRID) - s; e.append(np.linalg.norm(d, axis=1)); dv.append(d[12])
            m = r[f"m_{b}-RGB"]
            if len(m) >= 12:
                q = und(m[:, 2:], RGB[cam]) - pt(H[b], und(m[:, :2], MS[b])) - s; dn.append(np.linalg.norm(np.median(q, 0)))
        o = dict(all_points=st(np.concatenate(e)), centre_offset=np.round(np.median(dv, 0), 2).tolist(), centre_sd=np.round(np.std(dv, 0), 2).tolist())
        if dn: o["direct_match_offset"] = st(dn)
        out[b] = o
    return out
def show(t, o):
    print(t)
    for b, v in o.items(): print(f"  {b:3s} n{v['all_points']['n']//25 if 0 else ''} grid med {v['all_points']['median']:.2f} p95 {v['all_points']['p95']:.2f} max {v['all_points']['max']:.2f} | centre {v['centre_offset']} sd {v['centre_sd']} | direct {v.get('direct_match_offset')}")

if __name__ == "__main__":
    F = {f.split("/")[-1][2:-4]: [r for r in load(f) if r["pitch"] < -80] for f in sys.argv[1:]}
    out = {}; main = next(iter(F))
    for cam in RGB:
        for R in F.values(): per_capture(R, cam)
        C = F[main]; tr, te = C[::2], C[1::2]
        o = out[cam] = {}
        o["held_out"] = test(te, fixed(tr), cam); show(f"\n== {cam} RGB lens model: fitted on {len(tr)} frames, tested on {len(te)} others of {main}", o["held_out"])
        H = fixed(C); o["H"] = {b: (H[b]/H[b][2, 2]).tolist() for b in BANDS}
        for n, R in F.items():
            if n == main: continue
            mv = [r for r in R if r["v"] > 1]
            print(f"\n{n}: {len(R)} nadir, h {np.median([r['h'] for r in R]):.0f} m, v {np.median([r['v'] for r in R]):.1f} m/s, gap ms", {b: round(float(np.median([r['dt_'+b] for r in R]))*1e3, 1) for b in BANDS})
            o["transfer_"+n] = test(R, H, cam); show(f"-- {main} transform used as is", o["transfer_"+n])
            o["own_"+n] = test(R[1::2], fixed(R[::2]), cam); show("-- own transform, held-out frames", o["own_"+n])
    # Does DJI's CalibratedHMatrix describe band -> Green?
    print("\nDJI CalibratedHMatrix as band -> Green, error in MS px on the grid (median over it), measured transform as truth")
    per_capture(F[main], "dji"); cal = {b: np.array(F[main][0]["cal"][b]).reshape(3, 3) for b in BANDS}
    S = lambda b, s: np.array([[1, 0, s*(MS[b][0][0, 2]-MW/2)], [0, 1, s*(MS[b][0][1, 2]-MH/2)], [0, 0, 1.]])
    T = {"undistorted frames": lambda b, H: H, "undistorted, re-centred on the image centre": lambda b, H: H @ S(b, -1)}
    o = out["calibrated_h"] = {}
    for n, f in T.items():
        for d in ("inv(G) @ band", "G @ inv(band)"):
            o[f"{n}; {d}"] = {}
            for b in BANDS[1:]:
                A, B = f(b, cal[b]), f("G", cal["G"]); X = np.linalg.inv(B) @ A if d[0] == "i" else np.linalg.inv(np.linalg.inv(A) @ B) if 0 else B @ np.linalg.inv(A)
                o[f"{n}; {d}"][b] = round(float(np.median(np.linalg.norm(pt(X, GRID) - pt(mean_H(F[main], "B", b), GRID), axis=1))), 2)
            print(f"  {n}; {d}:", o[f"{n}; {d}"])
    o["identity"] = {b: round(float(np.median(np.linalg.norm(GRID - pt(mean_H(F[main], "B", b), GRID), axis=1))), 2) for b in BANDS[1:]}; print("  no correction:", o["identity"])
    json.dump(out, open("/w/band_rig.json", "w"), indent=1)
