"""Measure ODM band-alignment residual on the combined ortho via tiled phase-correlation.

Ortho band layout (combined_prelim):
  1=MS Red 2=MS Green 3=MS NIR 4=MS RedEdge 5=RGB-R 6=RGB-G 7=RGB-B 8=alpha
RGB (5-7) is the SfM-solved geometric reference. Each MS band was warped onto it by
ODM's global-homography band alignment. We tile the scene, phase-correlate each MS
band tile against a matched RGB reference tile, and get a local (dx,dy) shift field.

NOT VALIDATED. Recovered 2026-12-21 from the September session, unchanged except for
this note. Tiles whose correlation response is low are dropped, so badly misaligned
areas may be missing from the result. Prove it with known shifts before quoting its
numbers (docs/roadmap.md, task 2.1).

    tools/container.sh tools/measure_align.py work/<run>/odm_orthophoto/odm_orthophoto.tif [GSD_CM]

A pure 2D-registration error is a constant shift everywhere; scale/rotation/projective
error makes the shift grow with distance from an origin. We fit a similarity model
(translation+scale+rotation) to the field to separate the two.
"""
import sys, json
import numpy as np
import rasterio
from rasterio.windows import Window
import cv2

ORTHO = sys.argv[1]
GSD_CM = float(sys.argv[2]) if len(sys.argv) > 2 else 1.30
TILE = 256          # px per tile
STRIDE = 300        # grid spacing
MIN_STD = 22.0      # skip flat (low-texture) tiles (uint16 stretched to 0-255)
MIN_RESP = 0.03     # cv2.phaseCorrelate response floor

# MS band -> matched RGB reference band (closest wavelength / best structural match)
PAIRS = {
    "Red":     (1, 5),   # MS Red   vs RGB R
    "Green":   (2, 6),   # MS Green vs RGB G
    "NIR":     (3, 6),   # MS NIR   vs RGB G (structure; no NIR in RGB)
    "RedEdge": (4, 5),   # MS RedEdge vs RGB R
}

src = rasterio.open(ORTHO)
W, H = src.width, src.height
alpha = src.read(8)

def norm8(a):
    a = a.astype(np.float32)
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)
    if hi <= lo: return None
    a = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255)
    return a

han = cv2.createHanningWindow((TILE, TILE), cv2.CV_32F)

results = {}
centers = []
for name, (mb, rb) in PAIRS.items():
    shifts = []
    for y0 in range(0, H - TILE, STRIDE):
        for x0 in range(0, W - TILE, STRIDE):
            win = Window(x0, y0, TILE, TILE)
            al = alpha[y0:y0+TILE, x0:x0+TILE]
            if (al == 0).mean() > 0.02:      # require ~fully valid tile
                continue
            ms = src.read(mb, window=win)
            rg = src.read(rb, window=win)
            if ms.max() == 0 or rg.max() == 0:
                continue
            msn, rgn = norm8(ms), norm8(rg)
            if msn is None or rgn is None:
                continue
            if msn.std() < MIN_STD or rgn.std() < MIN_STD:
                continue
            (dx, dy), resp = cv2.phaseCorrelate(rgn.astype(np.float32)*han/255.0,
                                                msn.astype(np.float32)*han/255.0)
            if resp < MIN_RESP:
                continue
            cx, cy = x0 + TILE/2, y0 + TILE/2
            shifts.append((cx, cy, dx, dy, resp))
    if not shifts:
        results[name] = {"n_tiles": 0}
        continue
    arr = np.array(shifts)
    mag = np.hypot(arr[:,2], arr[:,3])
    # similarity fit: [dx;dy] = s*R*[x-cx0; y-cy0] + t   (linearised affine)
    cx0, cy0 = arr[:,0].mean(), arr[:,1].mean()
    X = arr[:,0]-cx0; Y = arr[:,1]-cy0
    A = np.zeros((2*len(arr), 4)); b = np.zeros(2*len(arr))
    # params p=[a,b,tx,ty] with dx=a*X - b*Y + tx ; dy=b*X + a*Y + ty  (scale+rot)
    A[0::2,0]=X; A[0::2,1]=-Y; A[0::2,2]=1
    A[1::2,0]=Y; A[1::2,1]= X; A[1::2,3]=1
    b[0::2]=arr[:,2]; b[1::2]=arr[:,3]
    p,_,_,_ = np.linalg.lstsq(A, b, rcond=None)
    a_,b_,tx,ty = p
    scale_dev = np.hypot(a_,b_)      # per-px extra scale (a_≈scale-1 component)
    rot_deg = np.degrees(np.arctan2(b_,a_))
    resid = A@p - b
    resid_mag = np.hypot(resid[0::2], resid[1::2])
    # shift explained by scale across the scene half-diagonal
    halfdiag = np.hypot(W,H)/2
    scale_edge_px = scale_dev*halfdiag
    # radial binning: median |shift| vs distance from scene center
    rc = np.hypot(arr[:,0]-W/2, arr[:,1]-H/2)
    rmax = rc.max() if rc.max()>0 else 1
    radial = []
    for k in range(4):
        m = (rc >= k/4*rmax) & (rc < (k+1)/4*rmax)
        if m.sum():
            radial.append({"r_frac": f"{k/4:.2f}-{(k+1)/4:.2f}",
                           "n": int(m.sum()),
                           "median_shift_px": round(float(np.median(mag[m])),2),
                           "median_shift_cm": round(float(np.median(mag[m])*GSD_CM),1)})
    results[name] = {
        "radial_shift": radial,
        "n_tiles": int(len(arr)),
        "median_shift_px": float(np.median(mag)),
        "p90_shift_px": float(np.percentile(mag,90)),
        "max_shift_px": float(mag.max()),
        "median_shift_cm": float(np.median(mag)*GSD_CM),
        "p90_shift_cm": float(np.percentile(mag,90)*GSD_CM),
        "global_translation_px": [float(tx),float(ty)],
        "global_translation_cm": [float(tx*GSD_CM),float(ty*GSD_CM)],
        "scale_dev_ppm": float(scale_dev*1e6),
        "rotation_deg": float(rot_deg),
        "edge_shift_from_scale_px": float(scale_edge_px),
        "edge_shift_from_scale_cm": float(scale_edge_px*GSD_CM),
        "residual_after_similarity_median_px": float(np.median(resid_mag)),
        "residual_after_similarity_median_cm": float(np.median(resid_mag)*GSD_CM),
    }

print(json.dumps(results, indent=2))
