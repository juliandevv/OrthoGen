"""How far does each band move against Green from flight to flight, at rest?  From rs_bands.json's lenses: the same Green pixels (5 x 5 grid) into the band,
flight against flight, MS px: centre and median over the grid. With T, travel during the readout is no longer hidden in the lens."""
from rs import *
L = json.load(open("/w/results/rs_bands.json")); g = np.stack(np.meshgrid(np.linspace(150, MW-150, 5), np.linspace(150, MH-150, 5)), -1).reshape(-1, 2); out = {}
for mode in ("now", "T"):
    Q = {}
    for s in SITES:
        l = L[f"{s} {mode}"]["lens"]; fx, fy, cx, cy, k = lens("G", np.array(l["G"])); r = cv2.undistortPointsIter(g.reshape(-1, 1, 2), np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.]]), k, None, None, (3, 60, 1e-12))[:, 0]
        for b in B4[1:]: Q[s, b] = proj(np.c_[r, np.ones(len(r))] @ rv(l[b][9:]).T, b, np.array(l[b][:9]))
    for b in B4[1:]:
        d = np.array([np.linalg.norm(Q[s, b]-Q[t, b], axis=1) for i, s in enumerate(SITES) for t in SITES[:i]]); m = np.array([np.linalg.norm(Q[s, b]-np.mean([Q[t, b] for t in SITES], 0), axis=1) for s in SITES])
        out[f"{mode} {b}"] = [round(float(x), 2) for x in (d[:, 12].max(), d.max(), np.median(m))]; print(mode, b, "worst pair: centre, any point; typical distance from the four-flight mean", out[f"{mode} {b}"])
json.dump(out, open("/w/results/band_shift.json", "w"))
