"""Independent check of band alignment, by a different method than engine/qa.py.   bands_check.py [tiles, default 1500]
Works on the MS grid (RGB averaged 2 x 2 onto it, so MS is never resampled). Each image becomes a field of edge directions with the
angle doubled, which looks the same when a band's contrast is reversed; two fields are correlated by FFT over a windowed tile.
Tile sizes 256 and 512 MS px (7 and 14 m), against 3.5 m in qa.py. Every tile is also put through qa.py's own matcher, so results can
be given for exactly the places it could not measure. Direct: band against RGB. Bridge: band against Green, plus Green against RGB.
Controls: null = band against RGB from another place (sets the score a real match must beat); injected = the band shifted by a known
sub-pixel amount before matching."""
import sys, json, os
from multiprocessing import Pool
import numpy as np, cv2, rasterio
from rasterio.windows import Window
import qa
from lib import *
cm2 = 2*qa.cm; SIZES = (256, 512); INJ = (1.37, -0.62)

def field(a):
    a = cv2.GaussianBlur(np.float32(a), (0, 0), 1.0); gx, gy = cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1); g = gx+1j*gy; m = np.abs(g); return np.where(m > 0, g*g/np.maximum(m, 1e-9)**1.5, 0)      # strength^0.5, angle doubled
def prep(a):
    n = a.shape[0]; w = np.hanning(n)[:, None]*np.hanning(n); f = field(a); f = (f-f.mean())*w; return np.fft.fft2(f/np.sqrt((np.abs(f)**2).sum()))
def corr(A, B, R=40):
    """-> how far B's copy sits from A's (x right, y down, MS px), score, runner-up"""
    c = np.fft.fftshift(np.real(np.fft.ifft2(np.conj(A)*B))); n = c.shape[0]//2; c = np.float32(c[n-R:n+R+1, n-R:n+R+1]); _, p, _, (x, y) = cv2.minMaxLoc(c)
    if not (0 < x < 2*R and 0 < y < 2*R): return x-R, y-R, p, p
    f = lambda l, r: (r-l)/2/(2*p-l-r+1e-9); dx, dy = f(c[y, x-1], c[y, x+1]), f(c[y-1, x], c[y+1, x]); cv2.circle(c, (x, y), 6, -1, -1); return x+dx-R, y+dy-R, p, float(c.max())
def shift(a, d): return cv2.warpAffine(np.float32(a), np.float32([[1, 0, d[0]], [0, 1, d[1]]]), a.shape[::-1], flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
def cut(x, y, n):
    """centre (x, y) in RGB px -> RGB on the MS grid (3, n, n), MS (4, n, n), or None"""
    r, m = rasterio.open(W/"rgb.tif", OVERVIEW_LEVEL="NONE"), rasterio.open(W/"ms.tif", OVERVIEW_LEVEL="NONE"); x, y = x//2-n//2, y//2-n//2
    if min(x, y) < 0 or x+n > m.width or y+n > m.height: return None
    a = r.read(window=Window(2*x, 2*y, 2*n, 2*n)); b = m.read(window=Window(x, y, n, n))
    if (a[3] == 0).mean() > .01 or (b == 0).mean() > .01: return None
    return a[:3].astype(np.float32).reshape(3, n, 2, n, 2).mean((2, 4)), b
def one(xy):
    q = qa.tile(xy); c = (xy[0]+128, xy[1]+128)
    if q is None: return None
    out = [[v[0]/cm2, -v[1]/cm2, bool(v[2])] for v in q[0]]; res = {}
    for n in SIZES:
        t = cut(*c, n)
        if t is None: continue
        rgb, ms = t; g = prep(rgb[1]); rd = prep(rgb[0]); F_ = [prep(a) for a in ms]
        r = {"R": corr(rd, F_[0]), "G": corr(g, F_[1]), "RE": corr(g, F_[2]), "NIR": corr(g, F_[3]), "RE-G": corr(F_[1], F_[2]), "NIR-G": corr(F_[1], F_[3])}
        for b, i in (("RE", 2), ("NIR", 3)): r["inj "+b] = corr(g, prep(shift(ms[i], INJ))); r["inj "+b+"-G"] = corr(F_[1], prep(shift(ms[i], INJ)))
        o = cut(*FAR[xy], n)
        if o is not None: h = prep(o[0][1]); k = prep(o[1][1]); r.update({"null RE": corr(h, F_[2]), "null NIR": corr(h, F_[3]), "null RE-G": corr(k, F_[2]), "null NIR-G": corr(k, F_[3])})
        res[n] = r
    return dict(xy=xy, qa=out, relief=q[1], filled=q[2], r=res)
def s(v): v = np.asarray(v); return dict(n=len(v), median=round(float(np.median(v)), 2), p95=round(float(np.percentile(v, 95)), 2), max=round(float(v.max()), 1)) if len(v) else dict(n=0)
if __name__ == "__main__":
    NT = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    qa.S = Surface(.05); rng = np.random.default_rng(1)
    with rasterio.open(W/"rgb.tif") as d: XY = [(x, y) for y in range(0, d.height-256, 300) for x in range(0, d.width-256, 300)]; al = d.read(4, out_shape=(d.height//32, d.width//32))
    XY = [p for p in XY if al[min((p[1]+128)//32, al.shape[0]-1), min((p[0]+128)//32, al.shape[1]-1)]]; XY = [XY[i] for i in rng.permutation(len(XY))[:NT]]; FAR = {p: (q[0]+128, q[1]+128) for p, q in zip(XY, XY[7:]+XY[:7])}
    with Pool(12) as p: R = [r for r in p.map(one, XY, chunksize=8) if r]
    out = dict(run=os.environ.get("RUN"), tiles=len(R), unit="cm")
    for n in SIZES:
        Q = [r for r in R if n in r["r"]]; o = out[f"tile_{n}"] = dict(tiles=len(Q))
        ratio = lambda v: v[2]/max(v[3], 1e-6)
        for key in ("R", "G", "RE", "NIR", "RE-G", "NIR-G"):
            nul = [r["r"][n]["null "+(key if key in ("RE", "NIR", "RE-G", "NIR-G") else "RE")] for r in Q if "null RE" in r["r"][n]]; th = max(1.15, np.percentile([ratio(v) for v in nul], 99)); b = {"R": 0, "G": 1, "RE": 2, "NIR": 3}[key.split("-")[0]]; e = o[key] = dict(ratio_needed=round(float(th), 2))
            for nm, sel in (("qa_measured", [r for r in Q if r["qa"][b][2]]), ("qa_unmeasured", [r for r in Q if not r["qa"][b][2]])):
                v = np.array([r["r"][n][key] for r in sel]).reshape(-1, 4); k = np.array([ratio(a) > th for a in v], bool); h = v[k, :2]*cm2; e[nm] = dict(tiles=len(v), matched=int(k.sum()), shift=s(np.hypot(*h.T)), mean_east_north=[round(float(np.median(h[:, 0])), 2), round(float(-np.median(h[:, 1])), 2)] if k.any() else None)
                if "-G" in key and k.any():
                    g = np.array([r["r"][n]["G"] for r in sel]); kk = k & np.array([ratio(a) > 1.3 for a in g]); e[nm]["bridge_to_rgb"] = s(np.hypot(*((v[kk, :2]+g[kk, :2])*cm2).T))
            if "inj "+key in Q[0]["r"][n]:
                for nm, sel in (("qa_measured", [r for r in Q if r["qa"][b][2]]), ("qa_unmeasured", [r for r in Q if not r["qa"][b][2]])):
                    d = [(np.array(r["r"][n]["inj "+key][:2])-r["r"][n][key][:2]-INJ)*cm2 for r in sel if ratio(r["r"][n][key]) > th and ratio(r["r"][n]["inj "+key]) > th]
                    if d: e[nm]["injected_%.1f_cm_error" % (np.hypot(*INJ)*cm2)] = s(np.hypot(*np.array(d).T))
        # same tiles, qa against ours
        e = [np.hypot(*(np.array(r["qa"][i][:2])-r["r"][n][b][:2]))*cm2 for r in Q for i, b in enumerate(BANDS) if r["qa"][i][2] and ratio(r["r"][n][b]) > 1.5]; o["difference_from_qa"] = s(e)
    json.dump(out, open(f"/a/bands_{os.environ['RUN']}.json", "w"), indent=1); print(json.dumps(out))