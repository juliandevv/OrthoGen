"""Were the MS carriers put in the right place, and why are they 4 px off?

    bash analysis/ortho-metric/run.sh analysis/ortho-metric/carriers.py measure <run>    # e.g. combined_prewarp_60_full
    bash analysis/ortho-metric/run.sh analysis/ortho-metric/carriers.py rebuild          # about 12 minutes, detach it

measure  Every carrier in <run>/images against the RGB image beside it, with the matcher of
         tools/measure_align.py: 256 px tiles every 400 px. Writes carriers_<run>.json and .npz.
rebuild  Aligns every band again with the pipeline's own ECC (orthogen/rig.py) at working widths
         900 (what the runs used) and 1600 (the function's default), then measures the 900 result
         warped with the shipped `_redistort_map` and with the same map read at the right pixels.
         That function computes every 8th pixel and enlarges the result with cv2.resize, which
         takes sample i for pixel 8i + 3.5 instead of 8i, so bands land about 3.5 px off.
         Writes carriers_rebuild.json.

A capture is misplaced when its median shift is over 5 px. Shifts are in RGB image pixels.
"""
import glob, json, sys
from multiprocessing import Pool
from pathlib import Path
import cv2
import numpy as np
import measure_align as M

SUFFIX = {"Red": "R", "Green": "G", "NIR": "NIR", "RedEdge": "RE"}
S, T = M.SEARCH, M.TILE


def tiles(rgb, ms):
    """x, y, dx, dy, peak, ok for every tile whose search window has band data throughout."""
    out = []
    for y in range(S, ms.shape[0] - T - S, 400):
        for x in range(S, ms.shape[1] - T - S, 400):
            w = np.s_[y - S:y + T + S, x - S:x + T + S]
            if (ms[w] <= 0).any():
                continue
            dx, dy, peak, _, ok = M.match(M.centre(M.edges(rgb[w]), S), M.edges(ms[w]))
            out.append((x, y, dx, dy, peak, ok))
    return np.array(out, float)


def short(q):
    k = q[q[:, 5] == 1]
    size = np.hypot(k[:, 2], k[:, 3])
    return {"tiles": len(q), "unmeasured": int(len(q) - len(k)),
            "shift": np.median(k[:, 2:4], 0).round(2).tolist() if len(k) else None,
            "median_px": round(float(np.median(size)), 2) if len(k) else None,
            "p95_px": round(float(np.percentile(size, 95)), 2) if len(k) else None}


def summary(per_capture):
    """per_capture: {capture: {band: short()}}"""
    res = {}
    for b in SUFFIX:
        v = [c[b] for c in per_capture.values()]
        m = np.array([q["median_px"] if q["median_px"] is not None else np.nan for q in v])
        s = np.array([q["shift"] or (np.nan, np.nan) for q in v])
        res[b] = {"captures": len(v), "misplaced_over_5px": int((m > 5).sum()), "not_measurable": int(np.isnan(m).sum()),
                  "median_px": round(float(np.nanmedian(m)), 2), "worst_capture_px": round(float(np.nanmax(m)), 2),
                  "median_shift": np.nanmedian(s, 0).round(2).tolist(),
                  "unmeasured_tiles": sum(q["unmeasured"] for q in v), "tiles": sum(q["tiles"] for q in v)}
    return res


def measure_one(jpg):
    cv2.setNumThreads(1)
    bgr = cv2.imread(jpg)
    return jpg[-10:-6], {b: tiles(bgr[:, :, 1 if M.PAIRS[b][1] == 6 else 2],
                                  cv2.imread(jpg.replace("_D.JPG", f"_MS_{s}.TIF"), -1)) for b, s in SUFFIX.items()}


def exact(m, step=8):
    """Undo the offset cv2.resize gave a map that was sampled at pixels 0, step, 2 step, ..."""
    h, w = m.shape
    at = [((np.arange(n) / step + 0.5) * n / len(range(0, n, step)) - 0.5).astype(np.float32) for n in (w, h)]
    return cv2.remap(m, *np.meshgrid(*at), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def rebuild_one(jpg):
    from orthogen import prewarp, rig
    from orthogen.metadata import BandImage
    cv2.setNumThreads(1)
    rgb = BandImage.from_file(Path(jpg))
    bgr = cv2.imread(jpg)
    h, w = bgr.shape[:2]
    ri = rig.parse_dewarp(rgb, (w, h))
    grey = rig.undistort(rig._read_gray(jpg), ri)
    out = {k: {} for k in ("ecc900_shipped_map", "ecc900_exact_map", "ecc1600_exact_map")}
    for b, s in SUFFIX.items():
        ms = BandImage.from_file(Path(jpg.replace("_D.JPG", f"_MS_{s}.TIF")))
        raw = cv2.imread(ms.path, -1).astype(np.float32)
        mi = rig.parse_dewarp(ms, (raw.shape[1], raw.shape[0]))
        ref = bgr[:, :, 1 if M.PAIRS[b][1] == 6 else 2]
        for px, maps in ((900, ("shipped", "exact")), (1600, ("exact",))):
            H, _ = rig.refine_alignment(rgb, ms, work_px=px, rgbu=grey)
            for name in maps:
                mx, my = prewarp._redistort_map(H, ri, mi, w, h)
                if name == "exact":
                    mx, my = exact(mx), exact(my)
                out[f"ecc{px}_{name}_map"][b] = short(tiles(ref, cv2.remap(raw, mx, my, cv2.INTER_LINEAR)))
    return jpg[-10:-6], out


if __name__ == "__main__":
    if sys.argv[1] == "measure":
        run = sys.argv[2]
        with Pool(10) as p:
            r = dict(p.imap_unordered(measure_one, sorted(glob.glob(f"/runs/{run}/images/*_D.JPG")), 1))
        r = {k: r[k] for k in sorted(r)}
        np.savez_compressed(f"carriers_{run}.npz", **{f"{c}_{b}": q for c, d in r.items() for b, q in d.items()})
        per = {c: {b: short(q) for b, q in d.items()} for c, d in r.items()}
        res = {"summary": summary(per), "captures": per}
        json.dump(res, open(f"carriers_{run}.json", "w"))
    else:
        with Pool(5) as p:
            r = dict(p.imap_unordered(rebuild_one, sorted(glob.glob("/data/*_D.JPG")), 1))
        per = {k: {c: r[c][k] for c in sorted(r)} for k in next(iter(r.values()))}
        res = {"summary": {k: summary(v) for k, v in per.items()}, "captures": per}
        json.dump(res, open("carriers_rebuild.json", "w"))
    print(json.dumps(res["summary"], indent=1))
