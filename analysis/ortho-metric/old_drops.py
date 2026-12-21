"""Which tiles did the September metric leave out without saying so, and where are they?

    bash analysis/ortho-metric/run.sh analysis/ortho-metric/old_drops.py <ortho.tif> <name>

Edge = some of the 8 neighbouring tiles is off the map or has no band data. Writes old_drops_<name>.json.
"""
import json, sys
from multiprocessing import Pool
import numpy as np
import measure_align as M
import validate as V


def one(xy):
    if (M._src.read(8, window=M.Window(*xy, M.TILE, M.TILE)) == 0).mean() > 0.02:
        return None
    b = M.read(M._src, *xy, 0)
    return xy, [(*V.old(b[r - 1], b[m - 1]), (b[m - 1] == 0).mean()) for m, r in M.PAIRS.values()]


if __name__ == "__main__":
    path, name = sys.argv[1:3]
    with M.rasterio.open(path) as s:
        g = M.grid(s)
    with Pool(12, M._open, (path,)) as p:
        r = [q for q in p.map(one, g, chunksize=16) if q]
    xy, rows = M.measure(path)
    new = {tuple(p): q for p, q in zip(xy.tolist(), rows)}
    res = {}
    for i, b in enumerate(M.PAIRS):
        has = {q[0] for q in r if q[1][i][3] <= 0.02}
        inner = {p for p in has if all((p[0] + a, p[1] + c) in has for a in (-300, 0, 300) for c in (-300, 0, 300))}
        kept = [(q[0], q[1][i]) for q in r if q[1][i][2]]
        drop = {q[0] for q in r if not q[1][i][2]}
        sound = [(p, v) for p, v in kept if new[p][i][4] == 2]
        apart = [np.hypot(v[0] - new[p][i][0], v[1] - new[p][i][1]) for p, v in sound]
        res[b] = {"tiles_in_map": len(r), "kept": len(kept), "dropped": len(drop),
                  "dropped_no_band_data": len(drop - has), "dropped_edge": len((drop & has) - inner),
                  "dropped_interior": len(drop & inner), "interior_tiles": len(inner),
                  "kept_with_partly_missing_band": sum(p not in has for p, _ in kept),
                  "kept_but_unmeasurable_by_new": sum(bool(p in has and new[p][i][4] == 1) for p, _ in kept),
                  "difference_from_new_p50_p95_px": np.percentile(apart, (50, 95)).round(2).tolist(),
                  "over_3px_from_new": int((np.array(apart) > 3).sum())}
        far = [p for p, q in new.items() if q[i][4] == 2 and np.hypot(q[i][0], q[i][1]) > 20]
        res[b]["new_over_20px"], res[b]["new_over_20px_interior"] = len(far), len(set(far) & inner)
        print(b, res[b])
    json.dump(res, open(f"old_drops_{name}.json", "w"), indent=1)
