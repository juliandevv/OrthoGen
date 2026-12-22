"""Match every MS band to RGB and to Green in every mapped capture -> matches.npz (raw pixel pairs).   bands.py [workers]
SIFT on undistorted, contrast-equalised images, RGB brought onto the MS grid first. Matches from the band to RGB are used for
Green's pose and as the independent test of the others, which are tied to Green because NIR hardly matches RGB."""
import sys
from multiprocessing import Pool
from lib import *
# Green -> RGB in undistorted pixels at 50 m; only a rough start so that both images show the same scene
H_G = np.array([[1.702169, .022267579, 456.29965], [-.022688543, 1.7061357, 366.13255], [-2.6116955e-6, 1.4537611e-6, 1]])
F = load("frames.json"); CAM = F["cams"]

def raw(p, c): return np.stack(lens(*((p-[c["cx"], c["cy"]])/[c["fx"], c["fy"]]).T, c), -1)                # undistorted pixels -> raw pixels
def to_rgb(p): return raw(cv2.perspectiveTransform(p.reshape(-1, 1, 2), H_G)[:, 0], CAM["RGB"])
def grid_map(f, s=16):
    g = np.stack(np.meshgrid(np.arange(0, MW+s, s, float), np.arange(0, MH+s, s, float)), -1); q = np.float32(f(g.reshape(-1, 2)).reshape(g.shape))
    return cv2.remap(q, *np.meshgrid(np.arange(MW, dtype=np.float32)/s, np.arange(MH, dtype=np.float32)/s), cv2.INTER_LINEAR)
def n8(a): a = np.float32(a); lo, hi = np.percentile(a[::8, ::8], (1, 99)); return cv2.createCLAHE(3.0, (8, 8)).apply(np.uint8(np.clip((a-lo)/(hi-lo+1e-6)*255, 0, 255)))
def match(A, B, ra, rb):
    none = np.zeros((0, 4), np.float32)
    if A[1] is None or B[1] is None or min(len(A[0]), len(B[0])) < 12: return none
    g = [m for m, n in cv2.BFMatcher().knnMatch(A[1], B[1], k=2) if m.distance < .8*n.distance]
    if len(g) < 12: return none
    a, b = np.float64([A[0][m.queryIdx].pt for m in g]), np.float64([B[0][m.trainIdx].pt for m in g]); H, i = cv2.findHomography(a, b, cv2.USAC_MAGSAC, 2.0, maxIters=5000, confidence=.999)
    if H is None: return none
    i = i.ravel() > 0; return np.float32(np.c_[ra(a[i]), rb(b[i])])
def one(n):
    c = F["captures"][n]; sift = cv2.SIFT_create(4000); m = grid_map(to_rgb); w = cv2.remap(cv2.GaussianBlur(cv2.imread(str(DATA/c["rgb"])), (0, 0), .8), m, None, cv2.INTER_LINEAR)
    ref = dict(G=w[..., 1], R=w[..., 2], RE=cv2.cvtColor(w, cv2.COLOR_BGR2GRAY)); T = {b: sift.detectAndCompute(n8(a), None) for b, a in ref.items()}; T["NIR"] = T["RE"]; back = {b: (lambda p, b=b: raw(p, CAM[b])) for b in BANDS}
    X = {b: sift.detectAndCompute(n8(cv2.remap(gray(DATA/c["ms"][b]), grid_map(back[b]), None, cv2.INTER_LINEAR)), None) for b in BANDS}
    return n, {**{b+"-RGB": match(X[b], T[b], back[b], to_rgb) for b in BANDS}, **{b+"-G": match(X[b], X["G"], back[b], back["G"]) for b in BANDS if b != "G"}}
if __name__ == "__main__":
    N = [n for n, c in F["captures"].items() if c["mapped"]]
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 10) as p: R = dict(p.imap_unordered(one, N))
    np.savez_compressed(W/"matches.npz", **{f"{n}|{k}": v for n in N for k, v in R[n].items()})
    for k in R[N[0]]: c = [len(R[n][k]) for n in N]; print(f"{k:8s} matches per capture: min {min(c)} median {int(np.median(c))}")
