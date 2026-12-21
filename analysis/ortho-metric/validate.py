"""Do the September metric and tools/measure_align.py report known shifts?

    bash analysis/ortho-metric/run.sh analysis/ortho-metric/validate.py <ortho.tif> <name>

fake  A made-up MS band whose true shift is exact: the RGB, moved, blurred and sampled every
      1.7 px like the MS sensor, given another tone curve and noise, and brought back to the
      ortho grid. The noise is raised until fake tiles match the RGB as badly as the real
      band does, so its error at zero shift is the noise level of the metric on that band.
real  The real MS band moved by a further known amount; the change in each tile's vector is
      compared with that amount.
fail  Patches the size of one image's share of the map moved by (49.3, 21.1) px, the error of
      DJI's factory matrix, over 10, 25 and 50 % of the block, as if those images had failed.

old = the September script (phase correlation, tiles dropped without a count), new = tools/.
A result is `wrong` when it is more than 3 px from the truth. Writes validate_<name>.json. Takes about
6 minutes an ortho, so run it detached.
"""
import json, sys
from multiprocessing import Pool
import cv2
import numpy as np
import measure_align as M

SIZES = (0, 0.5, 1, 2, 5, 10, 20, 54, 100)
SHIFTS = [(0., 0.)] + [s for k in SIZES[1:] for s in ((k, 0.), (0., k), (-0.6 * k, 0.8 * k))]
MARGIN = M.SEARCH + 104                 # room for the search plus the largest shift
MS_STEP = 1.7                           # one MS pixel in RGB pixels
FACTORY = (49.3, 21.1)
HAN = cv2.createHanningWindow((M.TILE, M.TILE), cv2.CV_32F)


def move(a, dx, dy, where=None):
    """Content of `a` moved right by dx and down by dy, optionally only inside a mask."""
    if dx == dy == 0:
        return a
    n = a.shape[0]
    b = cv2.warpAffine(a.astype(np.float32), np.float32([[1, 0, dx], [0, 1, dy]]), (n, n), flags=cv2.INTER_CUBIC)
    return np.maximum(b, 1) if where is None else np.where(where, np.maximum(b, 1), a)


def fake(rgb, dx, dy, noise, rng):
    """`rgb` as an MS band that sits (dx, dy) too far right and down."""
    n = rgb.shape[0]
    a = cv2.GaussianBlur(rgb.astype(np.float32), (0, 0), 0.6 * MS_STEP)
    a = np.clip(a / np.percentile(a, 99.5), 0, 1) ** 0.6
    k = int(n / MS_STEP) + 2
    p = rng.uniform(-MS_STEP, 0, 2)     # where the MS pixel grid happens to start
    g = np.arange(k) * MS_STEP
    gx, gy = np.meshgrid(g + p[0] - dx, g + p[1] - dy)
    ms = cv2.remap(a, gx.astype(np.float32), gy.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    # half fine grain, half blobs a few pixels wide: real bands differ in both
    w = rng.standard_normal((2, k, k)).astype(np.float32)
    blobs = cv2.GaussianBlur(w[1], (0, 0), 1.5)
    ms = ms + noise * ms.std() * (w[0] * 0.5 + blobs / blobs.std()) / 1.12
    f = np.arange(n) / MS_STEP
    fx, fy = np.meshgrid(f - p[0] / MS_STEP, f - p[1] / MS_STEP)
    return np.clip(cv2.remap(ms, fx.astype(np.float32), fy.astype(np.float32), cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REFLECT) * 10000 + 5000, 1, 65535)


def norm8(a):
    a = a.astype(np.float32)
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)
    return None if hi <= lo else np.clip((a - lo) / (hi - lo) * 255.0, 0, 255)


def old(rgb, ms):
    """The September script's measurement of one tile: dx, dy, kept."""
    m, r = norm8(ms), norm8(rgb)
    if ms.max() == 0 or m is None or r is None or m.std() < 22 or r.std() < 22:
        return np.nan, np.nan, False
    (dx, dy), resp = cv2.phaseCorrelate(r * HAN / 255.0, m * HAN / 255.0)
    return dx, dy, resp >= 0.03


def both(rgb_tile, rgb_edges, ms):
    """ms: window with at least SEARCH px around the tile."""
    e = (ms.shape[0] - M.TILE) // 2
    o = old(rgb_tile, M.centre(ms, e))
    k = e - M.SEARCH
    w = ms[k:ms.shape[0] - k, k:ms.shape[1] - k]
    dx, dy, peak, _, ok = M.match(rgb_edges, M.edges(w))
    return (*o, dx, dy, ok, peak)


def prepare(xy, i):
    b = M.read(M._src, *xy, MARGIN)
    m, r = list(M.PAIRS.values())[i]
    ms, rgb = b[m - 1], b[r - 1]
    return ms, rgb, M.centre(rgb, MARGIN), M.centre(M.edges(rgb), MARGIN)


def calibrate(a):
    xy, i, noise = a
    ms, rgb, t, te = prepare(xy, i)
    return both(t, te, fake(rgb, 0, 0, noise, np.random.default_rng(xy[0] + xy[1])))[-1]


def shifts(a):
    xy, noises = a
    out = np.empty((4, 2, len(SHIFTS), 7))
    for i in range(4):
        ms, rgb, t, te = prepare(xy, i)
        for j, s in enumerate(SHIFTS):
            rng = np.random.default_rng([xy[0], xy[1], i, j])
            out[i, 0, j] = both(t, te, fake(rgb, *s, noises[i], rng))
            out[i, 1, j] = both(t, te, move(ms, *s))
    return out


def failures(a):
    xy, centres, order = a
    n = M.TILE + 2 * MARGIN
    g = np.arange(n, dtype=np.float32) - MARGIN
    # which patch each pixel belongs to: the nearest centre decides
    patch = np.argmin([(g[None] + xy[0] - cx) ** 2 + (g[:, None] + xy[1] - cy) ** 2 for cx, cy in centres], 0)
    out = np.empty((4, 4, 8))
    for i in range(4):
        ms, rgb, t, te = prepare(xy, i)
        for j, share in enumerate((0, .1, .25, .5)):
            f = np.isin(patch, order[:round(share * len(centres))])
            out[i, j] = (*both(t, te, move(ms, *FACTORY, where=f) if f.any() else ms), M.centre(f, MARGIN).mean())
    return out


def report(v, kept, truth):
    """v: tiles x shifts-in-group x 2, truth the same shape."""
    e = np.where(kept[..., None], v - truth, np.nan).reshape(-1, 2)
    e = e[~np.isnan(e[:, 0])]
    if not len(e):
        return {"kept_share": 0.0}
    r = np.hypot(*e.T)
    good = e[r <= 3]
    return {"kept_share": round(float(kept.mean()), 3), "wrong_share_of_kept": round(float((r > 3).mean()), 4),
            "bias_px": np.median(e, 0).round(3).tolist(),
            "error_p50_p95_px": np.percentile(r, (50, 95)).round(3).tolist(),
            "sd_px": good.std(0).round(3).tolist() if len(good) else None}


if __name__ == "__main__":
    path, name = sys.argv[1:3]
    xy, rows = M.measure(path)
    rng = np.random.default_rng(1)
    full = np.flatnonzero((rows[:, :, 4] > 0).all(1))
    pick = np.sort(rng.choice(full, min(160, len(full)), replace=False))
    res = {"fake_noise": {}, "shifts": {}, "failures": {}}
    with Pool(12, M._open, (path,)) as p:
        noises = []
        for i, b in enumerate(M.PAIRS):
            want, lo, hi = float(np.median(rows[pick, i, 2])), 0.0, 6.0
            for _ in range(7):
                mid = (lo + hi) / 2
                got = float(np.median(p.map(calibrate, [(tuple(xy[k]), i, mid) for k in pick[::4]])))
                lo, hi = (mid, hi) if got > want else (lo, mid)
            noises.append(mid)
            res["fake_noise"][b] = {"noise_to_signal": round(mid, 2), "fake_score": round(got, 3), "real_score": round(want, 3)}
        print(res["fake_noise"], flush=True)
        S = np.array(p.map(shifts, [(tuple(xy[k]), noises) for k in pick], chunksize=2))
        print('shifts done', flush=True)
        # patches about 1500 px (20 m) apart, which is one image's share of the map
        W, H = xy.max(0) + M.TILE
        cs = [(x + rng.uniform(-400, 400), y + rng.uniform(-400, 400)) for y in range(750, H, 1500) for x in range(750, W, 1500)]
        near = [c for c in cs if np.hypot(*(xy + 128 - np.array(c)).T).min() < 600]
        order = rng.permutation(len(near))
        F = np.array(p.map(failures, [(tuple(xy[k]), near, order) for k in full], chunksize=8))
    truth = np.array(SHIFTS)
    size = np.hypot(*truth.T)
    for i, b in enumerate(M.PAIRS):
        for k, kind in enumerate(("fake", "real")):
            for c, metric in ((0, "old"), (3, "new")):
                q = S[:, i, k]
                v, kept = q[..., c:c + 2], q[..., c + 2] == 1
                if kind == "real":      # change against the same tile unmoved
                    v, kept = v - v[:, :1], kept & kept[:, :1]
                res["shifts"][f"{b}/{kind}/{metric}"] = {
                    str(s): report(v[:, g := np.isclose(size, s)], kept[:, g], np.broadcast_to(truth[g], v[:, g].shape))
                    for s in SIZES}
        for c, metric in ((0, "old"), (3, "new")):
            base, bk = F[:, i, 0, c:c + 2], F[:, i, 0, c + 2] == 1
            for j, share in enumerate((0, .1, .25, .5)):
                q = F[:, i, j]
                v, kept, part = q[:, c:c + 2], q[:, c + 2] == 1, q[:, 7]
                sz = np.hypot(*v[kept].T)
                moved, mixed = part > .98, (part > .02) & (part <= .98)
                near_truth = np.hypot(*(v - base - FACTORY).T) < 3
                res["failures"][f"{b}/{metric}/{int(share * 100)}%"] = {
                    "tiles": len(q), "kept": int(kept.sum()), "kept_unmoved_run": int(bk.sum()),
                    "median_px": round(float(np.median(sz)), 2), "p90_px": round(float(np.percentile(sz, 90)), 2),
                    "over_20px": int((sz > 20).sum()),
                    "moved": int(moved.sum()), "moved_dropped": int((moved & ~kept).sum()),
                    "moved_kept_and_right": int((moved & kept & near_truth).sum()),
                    "mixed": int(mixed.sum()), "mixed_dropped": int((mixed & ~kept).sum()),
                    "unmoved_dropped": int(((part <= .02) & ~kept).sum())}
    json.dump(res, open(f"validate_{name}.json", "w"), indent=1)
    for k, v in res["shifts"].items():
        print(k)
        for s, r in v.items():
            print("  ", s, *(f"{a}={b}" for a, b in r.items()))
    for k, v in res["failures"].items():
        print(k, *(f"{a}={b}" for a, b in v.items()))
