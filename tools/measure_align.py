"""Measure how far each MS band sits from the RGB on a combined ODX orthomosaic.

Bands: 1=MS Red 2=MS Green 3=MS NIR 4=MS RedEdge 5=RGB-R 6=RGB-G 7=RGB-B 8=alpha.

    bash analysis/ortho-metric/run.sh tools/measure_align.py /runs/<run>/odm_orthophoto/odm_orthophoto.tif \
        [--gsd 1.30] [--out result.json] [--tiles tiles.npz] [--workers 12]

A 256 px RGB tile every 300 px is searched for in the band, up to 128 px away in x and y, by
normalised cross-correlation of gradient images (edges look alike in bands whose brightness
does not). The shift is where the band's copy of a feature sits relative to the RGB's, x right
and y down, in ortho pixels. A tile counts as measured only if its best match is strong
(MIN_PEAK) and clearly better than the runner-up elsewhere (MIN_RATIO). The rest are COUNTED,
never dropped in silence: always read `unmeasured` next to the shifts.

    shift_*          size of the shift, median / p90 / p95 over measured tiles
    systematic_px    median (dx, dy): the part that is the same over the whole map
    spread_*         distance of each tile from that median shift
    local_noise_*    distance of each tile from the median of its measured neighbours: an upper
                     bound on measurement noise. An error that is constant within an image but
                     turns with the flight direction shows as small systematic, large spread,
                     small local_noise.

Validated 2026-12-21 with known shifts of 0 to 100 px: analysis/ortho-metric/. It replaced a
phase-correlation version from September 2026 that dropped tiles without counting them.
"""
import argparse, json
from multiprocessing import Pool
import cv2
import numpy as np
import rasterio
from rasterio.windows import Window

TILE, STRIDE, SEARCH = 256, 300, 128
MIN_PEAK, MIN_RATIO = 0.20, 1.5      # set from pairs of unrelated tiles, see analysis/ortho-metric/
PAIRS = {"Red": (1, 5), "Green": (2, 6), "NIR": (3, 6), "RedEdge": (4, 5)}   # MS band, RGB band


def edges(a):
    """Gradient size of an image. Pixels without data (0), and those near them, are neutral."""
    a = a.astype(np.float32)
    hole = a == 0
    if hole.any():
        a[hole] = a[~hole].mean() if not hole.all() else 0
    a = cv2.GaussianBlur(a, (0, 0), 1.5)
    g = cv2.magnitude(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))
    if hole.any() and not hole.all():
        hole = cv2.dilate(hole.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        g[hole] = np.median(g[~hole]) if not hole.all() else 0
    return g


def match(rgb_edges, ms_edges):
    """Find a TILE-sized patch in a (TILE + 2*SEARCH) window: dx, dy, best score, runner-up, ok."""
    c = cv2.matchTemplate(ms_edges, rgb_edges, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (x, y) = cv2.minMaxLoc(c)
    sx = sy = 0.0
    inside = 0 < x < c.shape[1] - 1 and 0 < y < c.shape[0] - 1
    if inside:                        # parabola through the neighbours for the sub-pixel part
        l, r, u, d = c[y, x - 1], c[y, x + 1], c[y - 1, x], c[y + 1, x]
        sx = (r - l) / 2 / (2 * peak - l - r + 1e-9)
        sy = (d - u) / 2 / (2 * peak - u - d + 1e-9)
    cv2.circle(c, (x, y), 12, -1, -1)
    second = float(c.max())
    ok = inside and peak >= MIN_PEAK and peak >= MIN_RATIO * second
    return x + sx - SEARCH, y + sy - SEARCH, float(peak), second, bool(ok)


def grid(src):
    return [(x, y) for y in range(0, src.height - TILE, STRIDE) for x in range(0, src.width - TILE, STRIDE)]


def read(src, x, y, margin):
    """All bands around a tile, zero beyond the raster."""
    n = TILE + 2 * margin
    return src.read(window=Window(x - margin, y - margin, n, n), boundless=True, fill_value=0)


def centre(a, margin):
    return a[margin:margin + TILE, margin:margin + TILE]


def _open(path):
    global _src
    cv2.setNumThreads(1)
    _src = rasterio.open(path)


def _tile(xy):
    """None outside the RGB map, else one row per band: dx, dy, peak, second, status."""
    x, y = xy
    if (_src.read(8, window=Window(x, y, TILE, TILE)) == 0).mean() > 0.02:
        return None
    b = read(_src, x, y, SEARCH)
    out = []
    for m, r in PAIRS.values():
        ms = b[m - 1]
        if (centre(ms, SEARCH) == 0).mean() > 0.02:
            out.append((np.nan,) * 4 + (0,))                       # 0: no band data here
            continue
        *v, ok = match(centre(edges(b[r - 1]), SEARCH), edges(ms))
        out.append((*v, 2 if ok else 1))                           # 1: not measurable, 2: measured
    return x, y, out


def summarise(xy, rows, gsd_cm):
    """xy: tile corners. rows: dx, dy, peak, second, status of one band."""
    st, v = rows[:, 4], rows[:, :2]
    ok, has = st == 2, st > 0
    res = {"tiles_in_map": len(st), "no_band_data": int((st == 0).sum()), "unmeasured": int((st == 1).sum()),
           "measured": int(ok.sum()), "unmeasured_share": round(float((st == 1).sum() / max(has.sum(), 1)), 4)}
    if not ok.any():
        return res
    at = {tuple(p): i for i, p in enumerate(xy.tolist())}
    near = [[at[q] for a in (-1, 0, 1) for b in (-1, 0, 1) if (a or b)
             and (q := (x + a * STRIDE, y + b * STRIDE)) in at] for x, y in xy.tolist()]
    res["unmeasured_at_edge"] = int(sum(st[i] == 1 and sum(has[j] for j in near[i]) < 8 for i in range(len(st))))
    med = np.median(v[ok], 0)
    local = [np.hypot(*(v[i] - np.median(v[k], 0))) for i in np.flatnonzero(ok)
             if len(k := [j for j in near[i] if ok[j]]) >= 5]
    size, spread = np.hypot(*v[ok].T), np.hypot(*(v[ok] - med).T)
    for name, a, qs in (("shift", size, (50, 90, 95)), ("spread", spread, (50, 95)), ("local_noise", local, (50, 95))):
        for q in qs:
            p = float(np.percentile(a, q)) if len(a) else float("nan")
            k = f"{name}_{'median' if q == 50 else f'p{q}'}"
            res[k + "_px"], res[k + "_cm"] = round(p, 2), round(p * gsd_cm, 2)
    res["systematic_px"] = [round(float(m), 2) for m in med]
    res["over_5px_share"] = round(float((size > 5).mean()), 4)
    res["over_20px"] = int((size > 20).sum())
    res["median_match_score"] = round(float(np.median(rows[ok, 2])), 3)
    return res


def measure(path, workers=12):
    with rasterio.open(path) as s:
        g = grid(s)
    with Pool(workers, _open, (path,)) as p:
        r = [q for q in p.map(_tile, g, chunksize=16) if q]
    return np.array([q[:2] for q in r]), np.array([q[2] for q in r], float)   # (n, 2), (n, 4 bands, 5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ortho")
    ap.add_argument("--gsd", type=float, default=1.30, help="cm per pixel")
    ap.add_argument("--out")
    ap.add_argument("--tiles", help="save every tile's result as .npz")
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    xy, rows = measure(a.ortho, a.workers)
    if a.tiles:
        np.savez_compressed(a.tiles, xy=xy, rows=rows, bands=list(PAIRS))
    res = {b: summarise(xy, rows[:, i], a.gsd) for i, b in enumerate(PAIRS)}
    txt = json.dumps(res, indent=1)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
